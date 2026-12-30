"""Model-bound admin pricing restoration, no external API or customer data."""
import http.client,json,os,sqlite3,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from urs.workspace import Workspace,AccessDenied
from urs.account_admin import designate,set_access
from urs import cost_settings as c,costing
from urs.workflow import Blocked
from urs.web import make_app
from html_fixtures import visual_pdf

PRICING={'cap_usd':10,'input_rate':1,'output_rate':5,'cached_input_rate':None}
MODEL={'model':'fixture-model','effort':None,'max_output_tokens':16000}
class CostSettingsTests(unittest.TestCase):
 def setUp(self):
  self.enterContext(patch.dict(os.environ,{},clear=True));self.tmp=self.enterContext(tempfile.TemporaryDirectory());self.path=Path(self.tmp)/'fixture.sqlite';self.w=Workspace(self.path)
  for name in ('boss','worker','reviewer'):self.w.add_user(name,'fixture-password-only-123')
  designate(self.w,'boss');set_access(self.w,'boss',{'username':'reviewer','role':'reviewer'});self.w.save_ai_settings('boss',MODEL)
  self.doc=self.w.upload('worker',self.w.create_project('worker','Fixture'),'source.pdf',visual_pdf())
 def save(self,pricing=PRICING,version=0,model='fixture-model'):return c.save(self.w,'boss',{'model':model,'pricing':pricing,'version':version})
 def seed(self,model='fixture-model',pricing=PRICING):
  with self.w.workflow.connect() as db:
   ident=db.execute('INSERT INTO ai_usage(document,task,model,reserved,state) VALUES(?,?,?,?,?)',(self.doc,'technical_analysis',model,.09,'completed')).lastrowid
   db.execute('INSERT INTO ai_call_costs VALUES(?,?)',(ident,json.dumps({'quote':{'model':model,'pricing':pricing},'actual_cost_usd':.01,'settlement_state':'settled'})))
  return ident
 def request(self):return costing.payload(MODEL,None,None,[{'type':'input_text','text':'Anonymous fixture'}])
 def test_missing_environment_detailed_status_and_no_network(self):
  with patch('urllib.request.urlopen',side_effect=AssertionError('No network')):
   state=c.status(self.w,'boss');self.assertEqual(state['status'],'MISSING');self.assertIsNone(state['pricing']);self.assertIsNone(state['candidate'])
   with self.assertRaisesRegex(costing.CostError,'1회 실행 한도, 입력 단가, 출력 단가'):costing.quote(self.w.workflow,self.request(),True)
  self.assertEqual(c.status(self.w,'boss')['version'],0)
 def test_same_model_history_is_candidate_only_then_explicit_save(self):
  ident=self.seed();self.seed('another-model');self.seed(pricing={**PRICING,'input_rate':'bad'})
  with self.w.workflow.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM ai_call_costs')]
  state=c.status(self.w,'boss');self.assertEqual(state['candidate']['call_id'],ident);self.assertIsNone(state['pricing'])
  self.save(state['candidate']['pricing']);self.assertEqual(costing.rates(self.w.workflow,'fixture-model'),PRICING)
  with self.w.workflow.connect() as db:self.assertEqual(before,[tuple(r) for r in db.execute('SELECT * FROM ai_call_costs')])
 def test_persistence_all_employee_quotes_cap_and_stale_preview(self):
  self.save();restored=Workspace(self.path)
  with patch('urs.costing.count_input_tokens',return_value=100) as counter:
   q=costing.quote(restored.workflow,self.request(),True);self.assertEqual(q['cap_usd'],10);self.assertFalse(q['blocked'])
   self.save({**PRICING,'cap_usd':.001},1)
   changed=costing.quote(restored.workflow,self.request());self.assertNotEqual(q['fingerprint'],changed['fingerprint']);self.assertEqual(changed['status'],'UNVERIFIED')
   with self.assertRaisesRegex(costing.CostError,'실행 한도'):costing.reserve(restored.workflow,self.doc,'fixture',self.request())
  with restored.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0],0)
 def test_model_change_cannot_inherit_wrong_price_and_return_restores_same_model(self):
  self.save();self.w.save_ai_settings('boss',{**MODEL,'model':'next-model'})
  state=c.status(self.w,'boss');self.assertEqual(state['status'],'MISSING');self.assertIsNone(state['candidate'])
  with self.assertRaises(Blocked):self.save(version=1)
  self.w.save_ai_settings('boss',MODEL);self.assertEqual(c.status(self.w,'boss')['pricing'],PRICING)
 def test_active_server_environment_preserved_until_explicit_save(self):
  env={'URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5','URS_OPENAI_API_KEY':'never-display-fixture-secret'}
  with patch.dict(os.environ,env):
   state=c.status(self.w,'boss');self.assertEqual(state['source'],'server_environment');self.assertEqual(state['pricing'],PRICING);self.assertNotIn(env['URS_OPENAI_API_KEY'],json.dumps(state));self.assertEqual(state['version'],0)
 def test_validation_stale_tab_idempotence_and_immutable_history(self):
  for value in (True,0,-1,'NaN','inf','$5',None):
   with self.subTest(value=value),self.assertRaises(costing.CostError):self.save({**PRICING,'input_rate':value})
  self.save();self.save(version=1);self.assertEqual(c.status(self.w,'boss')['version'],1)
  with self.assertRaises(Blocked):self.save(version=0)
  with self.w.workflow.connect() as db:
   with self.assertRaises(sqlite3.IntegrityError):db.execute('UPDATE ai_pricing_settings SET model=?',('bad',))
 def test_direct_authorization_reviewer_and_revoked_admin(self):
  for who in ('worker','reviewer'):
   with self.assertRaises(AccessDenied):c.status(self.w,who)
   with self.assertRaises(AccessDenied):c.save(self.w,who,{})
  designate(self.w,'worker')
  with self.assertRaises(AccessDenied):self.save()
 def test_http_auth_csrf_readonly_and_save_without_count_or_inference(self):
  server=make_app(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def call(path,data=None,cookie='',csrf=''):
   conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=10);headers={'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':csrf};conn.request('POST' if data is not None else 'GET',path,None if data is None else json.dumps(data),headers);res=conn.getresponse();value=json.loads(res.read());code=res.status;conn.close();return code,value
  try:
   with patch('urs.costing.count_input_tokens',side_effect=AssertionError('No count')),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('No paid API')):
    self.assertEqual(call('/api/settings/cost')[0],401)
    for who in ('worker','reviewer','boss'):
     token,csrf=self.w.login(who,'fixture-password-only-123');cookie='urs_session='+token
     expected=200 if who=='boss' else 403;self.assertEqual(call('/api/settings/cost',cookie=cookie)[0],expected)
     self.assertEqual(call('/api/settings/cost',{},cookie,'bad')[0],403)
     if who=='boss':self.assertEqual(call('/api/settings/cost',{'model':'fixture-model','pricing':PRICING,'version':0},cookie,csrf)[0],200)
     else:self.assertEqual(call('/api/settings/cost',{},cookie,csrf)[0],403)
  finally:server.shutdown();server.server_close();thread.join()
