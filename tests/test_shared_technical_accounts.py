"""Same-version shared reader/email and administrator account deletion, fixtures only."""
import sys,tempfile,unittest,uuid,json,sqlite3,os,threading
from pathlib import Path
from unittest.mock import patch
from http.client import HTTPConnection
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from urs.workspace import Workspace,AccessDenied,Unauthorized
from urs.account_admin import designate,set_access,delete_account,create,account_access,AccountInputError
from urs import publications as pub,shared_technical as shared
from urs.email_translation import execute
from urs.workflow import Blocked
from urs.web import make_app
from publication_fixtures import stored_fixture
PASSWORD='fixture-password-only-123'
ENV={'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
class SharedTechnicalAccounts(unittest.TestCase):
 def setUp(self):
  self.env=patch.dict(os.environ,ENV,clear=True);self.env.start();self.addCleanup(self.env.stop)
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.w=Workspace(Path(self.tmp.name)/'fixture.sqlite')
  for name in ('boss','author','reader','reviewer'):self.w.add_user(name,PASSWORD)
  designate(self.w,'boss');set_access(self.w,'boss',{'username':'reviewer','role':'reviewer'})
 def stored(self,legacy=False):
  doc=stored_fixture(self.w);candidate=pub.report_candidate(self.w,'author',doc);request={'mode':'stored','title':'SG4 모의 연결 시험','request_id':str(uuid.uuid4()),'document':doc,'report_sha256':candidate['report_sha256']}
  if legacy:
   with patch('urs.shared_technical.matching',return_value=None):row=pub.submit(self.w,'author',request)
  else:row=pub.submit(self.w,'author',request)
  return doc,row['id']
 def approve(self,identifier):pub.decide(self.w,'boss',identifier,{'decision':'approve','note':'','reviewed':True})
 def test_same_renderer_private_pending_and_immutable_snapshot(self):
  doc,identifier=self.stored()
  with self.assertRaises(AccessDenied):shared.render(self.w,'reader',identifier)
  self.approve(identifier);data=shared.data(self.w,'reader',identifier);html=shared.render(self.w,'reader',identifier).decode()
  self.assertTrue(data['completed']);self.assertIn('모의 운전 조건',html);self.assertIn('이메일에 이 질문 넣기',html);self.assertIn('WOODO ENTERPRISE CO., LTD.',html);self.assertIn('data-publication="'+identifier+'"',html);self.assertNotIn('data-note-save',html);self.assertNotIn('/api/documents/'+doc,html);self.assertNotIn('/technical-report.js',html)
  with self.w.workflow.connect() as db:
   before=bytes(db.execute('SELECT payload FROM publication_technical').fetchone()[0]);db.execute("INSERT INTO artifacts VALUES(?,1,'technical-question-note:future',?)",(doc,b'{}'))
  self.assertEqual(shared.data(self.w,'reader',identifier)['fingerprint'],data['fingerprint'])
  with self.assertRaises(sqlite3.IntegrityError):
   with self.w.workflow.connect() as db:db.execute("UPDATE publication_technical SET payload=x'00'")
  pub.remove(self.w,'boss',identifier,{'confirmed':True})
  with self.assertRaises(AccessDenied):shared.data(self.w,'reader',identifier)
 def test_existing_approved_link_only_confirmer_and_wrong_version_refused(self):
  doc,identifier=self.stored(True);self.approve(identifier)
  self.assertFalse(pub.get(self.w,'reader',identifier)['has_technical'])
  with self.assertRaises(AccessDenied):shared.link(self.w,'author',identifier,{'confirmed':True})
  with patch('urs.shared_technical.matching',return_value=None):
   with self.assertRaises(Blocked):shared.link(self.w,'boss',identifier,{'confirmed':True})
  shared.link(self.w,'reviewer',identifier,{'confirmed':True});shared.link(self.w,'reviewer',identifier,{'confirmed':True});self.assertTrue(pub.get(self.w,'reader',identifier)['has_technical'])
  with self.w.workflow.connect() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM publication_events WHERE action='technical_linked'").fetchone()[0],1)
 def test_published_historical_revision_links_without_switching_current_report(self):
  from urs.report_edits import save
  doc,identifier=self.stored(True);self.approve(identifier);old=self.w.report_html('author',doc,revision=1)
  save(self.w,'author',doc,{'expected_revision':1,'expected_sha256':pub.sha(old),'before':'120 mm','after':'125 mm','delete':False,'all_matches':True,'request_id':uuid.uuid4().hex})
  self.assertEqual(self.w.report_availability('author',doc)['selected']['revision'],2)
  with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','results','events','target_reviews')}
  shared.link(self.w,'boss',identifier,{'confirmed':True});snapshot=shared.data(self.w,'reader',identifier)
  self.assertEqual(snapshot['revision'],1);self.assertEqual(snapshot['html_sha256'],pub.sha(old));self.assertEqual(self.w.report_availability('author',doc)['selected']['revision'],2)
  with self.assertRaises(Blocked):shared.matching(self.w,'author',{'kind':'stored','document':doc,'revision':1},'wrong-hash',strict=True)
  with self.assertRaises(Blocked):shared.matching(self.w,'author',{'kind':'stored','document':doc,'revision':2},pub.sha(self.w.report_html('author',doc,revision=2)),strict=True)
  with self.w.workflow.connect() as db:
   for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)

 def test_shared_email_quote_selected_only_mock_translate_and_cached_no_recall(self):
  doc,identifier=self.stored();self.approve(identifier);data=shared.data(self.w,'reader',identifier);q=data['questions'][0];body={'revision':data['revision'],'source':data['question_fingerprint'],'question_keys':[q['key']]}
  with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','publications','target_reviews','results')}
  with patch('urs.costing.count_input_tokens',return_value=300):quote=execute(self.w,'reader',None,body,count=True,publication=identifier)
  self.assertFalse(quote['report_content_sent']);self.assertEqual(quote['pdf_count'],0)
  def provider(stage,pdf,name,parts,json_response):
   self.assertEqual(stage,'customer_email_translate');self.assertIsNone(pdf);self.assertIsNone(name);self.assertEqual(json.loads(parts[-1]['text'])[0]['key'],q['key']);return {'questions':[{'key':q['key'],'question_en':'What operating duration is required for the acceptance test?'}]}
  with patch('urs.costing.count_input_tokens',return_value=300),patch('urs.ai.OpenAI._pdf_request',side_effect=provider) as mock:
   result=execute(self.w,'reader',None,{**body,'quote_fingerprint':quote['fingerprint']},publication=identifier);self.assertEqual(mock.call_count,1);self.assertEqual(result['paid_calls'],1) # simulated response only
   cached=execute(self.w,'reviewer',None,body,count=True,publication=identifier);self.assertTrue(cached['cached']);self.assertEqual(mock.call_count,1)
  with self.w.workflow.connect() as db:
   for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)
  with self.assertRaises(Blocked):execute(self.w,'reader',None,{**body,'revision':999},count=True,publication=identifier)
 def test_account_delete_owner_only_sessions_revoked_and_content_kept(self):
  token,_=self.w.login('reader',PASSWORD);self.w.create_project('reader','모의 기존 프로젝트')
  for owner in ('reader','reviewer'):
   with self.assertRaises(AccessDenied):delete_account(self.w,owner,{'username':'author','confirmed':True})
  with self.assertRaises(AccountInputError):delete_account(self.w,'boss',{'username':'boss','confirmed':True})
  with self.w.workflow.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM projects')]
  delete_account(self.w,'boss',{'username':'reader','confirmed':True});delete_account(self.w,'boss',{'username':'reader','confirmed':True})
  with self.assertRaises(Unauthorized):self.w.session(token)
  with self.assertRaises(Unauthorized):self.w.login('reader',PASSWORD)
  create(self.w,'boss',{'username':'reader','password':'new-fixture-password-456','password_confirm':'new-fixture-password-456'})
  fresh,_=self.w.login('reader','new-fixture-password-456');self.assertNotEqual(self.w.session(fresh)[0],'reader');self.assertEqual(self.w.projects(self.w.session(fresh)[0]),[])
  self.assertEqual([r['username'] for r in account_access(self.w,'boss')].count('reader'),1)
  with self.w.workflow.connect() as db:self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM projects')],before);self.assertEqual(db.execute("SELECT COUNT(*) FROM account_admin_events WHERE action='deleted'").fetchone()[0],1)
 def test_http_shared_access_and_account_delete_csrf(self):
  doc,identifier=self.stored();self.approve(identifier);server=make_app(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def req(path,body=None,cookie='',csrf=''):
   c=HTTPConnection('127.0.0.1',server.server_port,timeout=10);c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),{'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':csrf});r=c.getresponse();out=r.status,dict(r.getheaders()),r.read();c.close();return out
  try:
   route='/api/library/submissions/'+identifier+'/technical-report.html';self.assertEqual(req(route)[0],401)
   _,h,b=req('/api/login',{'username':'reader','password':PASSWORD});cookie=h['Set-Cookie'].split(';')[0];csrf=json.loads(b)['csrf'];status,headers,html=req(route,cookie=cookie);self.assertEqual(status,200);self.assertIn("script-src 'self'",headers['Content-Security-Policy']);self.assertEqual(req('/api/documents/'+doc+'/technical-report.html',cookie=cookie)[0],403)
   self.assertEqual(req('/api/admin/account-delete',{'username':'author','confirmed':True},cookie,csrf)[0],403)
   _,h,b=req('/api/login',{'username':'boss','password':PASSWORD});admin=h['Set-Cookie'].split(';')[0];csrf=json.loads(b)['csrf'];self.assertEqual(req('/api/admin/account-delete',{'username':'reader','confirmed':True},admin)[0],403);self.assertEqual(req('/api/admin/account-delete',{'username':'reader','confirmed':True},admin,csrf)[0],200);self.assertEqual(req(route,cookie=cookie)[0],401)
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
