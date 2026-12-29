import sys,unittest,tempfile,json,base64,sqlite3,threading,uuid,os
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs.account_admin import designate,create,set_access,account_access,can_confirm,ensure_designated,AccountInputError
from urs import publications as pub
from urs.web import make_app
from urs.ai_settings import effective
from publication_fixtures import upload_request,HTML,ANALYSIS,stored_fixture,visual_pdf,PROMPT
PASSWORD='fixture-password-only-123'
class PublicationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.w=Workspace(Path(self.tmp.name)/'fixture.sqlite')
  for name in ['boss','author','reader','reviewer']:self.w.add_user(name,PASSWORD)
  designate(self.w,'boss');set_access(self.w,'boss',{'username':'reviewer','role':'reviewer'})
 def test_roles_only_admin_can_assign_and_no_role_labels_to_users(self):
  for owner in ('author','reviewer'):
   with self.assertRaises(AccessDenied):account_access(self.w,owner)
   with self.assertRaises(AccessDenied):set_access(self.w,owner,{'username':owner,'role':'reviewer'})
  with self.assertRaises(AccountInputError):set_access(self.w,'boss',{'username':'boss','role':'user'})
  result=create(self.w,'boss',{'username':'new-reviewer','password':PASSWORD,'password_confirm':PASSWORD,'role':'reviewer'});self.assertNotIn('role',result);self.assertTrue(can_confirm(Workspace(self.w.workflow.path),'new-reviewer'))
  self.assertEqual({r['username']:r['role'] for r in account_access(self.w,'boss')}['reader'],'user')
 def test_pending_is_private_and_approval_allows_every_logged_in_user(self):
  row=pub.submit(self.w,'author',upload_request());identifier=row['id'];self.assertEqual(pub.listing(self.w,'reader')['items'],[])
  for action in [lambda:pub.get(self.w,'reader',identifier),lambda:pub.file(self.w,'reader',identifier,'report'),lambda:pub.decide(self.w,'author',identifier,{'decision':'approve','note':'','reviewed':True})]:
   with self.assertRaises(AccessDenied):action()
  self.assertEqual(pub.file(self.w,'reviewer',identifier,'report')['payload'],HTML);pub.decide(self.w,'reviewer',identifier,{'decision':'approve','note':'확인했습니다.','reviewed':True});self.assertEqual(pub.file(self.w,'reader',identifier,'analysis')['payload'],ANALYSIS);self.assertEqual(pub.listing(self.w,'reader')['items'][0]['state'],'approved')
 def test_self_approval_allowed_only_to_authorized_confirmer(self):
  r=pub.submit(self.w,'reviewer',upload_request());pub.decide(self.w,'reviewer',r['id'],{'decision':'approve','note':'','reviewed':True});self.assertEqual(pub.get(self.w,'reader',r['id'])['decided_by'],'reviewer')
 def test_revocation_is_rechecked_even_when_a_result_was_already_open(self):
  r=pub.submit(self.w,'author',upload_request());self.assertTrue(pub.get(self.w,'reviewer',r['id'])['can_decide']);set_access(self.w,'boss',{'username':'reviewer','role':'user'})
  with self.assertRaises(AccessDenied):pub.decide(self.w,'reviewer',r['id'],{'decision':'approve','note':'','reviewed':True})
  with self.assertRaises(AccessDenied):pub.file(self.w,'reviewer',r['id'],'report')
  self.assertEqual(pub.get(self.w,'author',r['id'])['state'],'pending')
 def test_rejection_needs_note_and_does_not_publish_or_overwrite(self):
  r=pub.submit(self.w,'author',upload_request())
  with self.assertRaises(pub.PublicationInputError):pub.decide(self.w,'boss',r['id'],{'decision':'reject','note':'','reviewed':True})
  pub.decide(self.w,'boss',r['id'],{'decision':'reject','note':'사진을 확인해 주세요.','reviewed':True});self.assertEqual(pub.get(self.w,'author',r['id'])['note'],'사진을 확인해 주세요.');self.assertEqual(pub.listing(self.w,'reader')['items'],[])
  with self.assertRaises(Blocked):pub.decide(self.w,'boss',r['id'],{'decision':'approve','note':'','reviewed':True})
 def test_double_click_and_retry_are_idempotent_but_changed_retry_is_refused(self):
  request=upload_request();r=pub.submit(self.w,'author',request);self.assertEqual(pub.submit(self.w,'author',request)['id'],r['id'])
  with self.assertRaises(Blocked):pub.submit(self.w,'author',{**request,'title':'different'})
  body={'decision':'approve','note':'','reviewed':True};pub.decide(self.w,'boss',r['id'],body);pub.decide(self.w,'boss',r['id'],body)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM publications').fetchone()[0],1);self.assertEqual(db.execute('SELECT COUNT(*) FROM publication_events').fetchone()[0],2)
 def test_submission_bytes_and_audit_cannot_be_updated_or_deleted(self):
  r=pub.submit(self.w,'author',upload_request())
  for sql in ["UPDATE publications SET report_payload=x'00'","DELETE FROM publications","UPDATE publication_events SET note='changed'","DELETE FROM publication_events"]:
   with self.assertRaises(sqlite3.IntegrityError):
    with self.w.workflow.connect() as db:db.execute(sql)
  self.assertEqual(pub.file(self.w,'author',r['id'],'report')['payload'],HTML)
 def test_types_sizes_required_pair_and_pdf_validation(self):
  valid=pub.validate_file({'name':'analysis.pdf','content':base64.b64encode(visual_pdf()).decode()});self.assertEqual(valid['mime'],'application/pdf')
  for value in [{'name':'bad.docx','content':'eA=='},{'name':'../x.html','content':'eA=='},{'name':'x.pdf','content':'eA=='},{'name':'x.html','content':base64.b64encode(b'<p>fragment</p>').decode()},{'name':'x.html','content':'!'}]:
   with self.assertRaises(pub.PublicationInputError):pub.validate_file(value)
  request=upload_request();del request['analysis']
  with self.assertRaises(pub.PublicationInputError):pub.submit(self.w,'author',request)
 def test_admin_configuration_is_inherited_without_rewriting_history(self):
  self.w.save_report_settings('author','old private fixture prompt');self.w.save_report_settings('boss',PROMPT);config={'model':'fixture-model','effort':'low','max_output_tokens':16000};self.w.save_ai_settings('boss',config)
  self.assertEqual(self.w.report_settings('author')['prompt'],PROMPT);self.assertEqual(effective(self.w.workflow,owner='author')['max_output_tokens'],16000)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute("SELECT prompt FROM report_settings WHERE owner='author'").fetchone()[0],'old private fixture prompt')
 def test_existing_stored_pair_submits_without_workflow_pass_or_paid_calls(self):
  with patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('no paid calls')) as paid:
   doc=stored_fixture(self.w);data=pub.candidate(self.w,'author',doc);self.assertFalse(data['source']['workflow_approved']);self.assertEqual(data['source']['revision'],1)
   with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','results','report_settings','ai_usage')}
   r=pub.submit(self.w,'author',{'mode':'stored','title':'모의 저장 결과','request_id':str(uuid.uuid4()),'document':doc,'report_sha256':data['report_sha256'],'analysis_sha256':data['analysis_sha256']});pub.decide(self.w,'boss',r['id'],{'decision':'approve','note':'사람이 두 문서를 확인했습니다.','reviewed':True});self.assertEqual(pub.file(self.w,'reader',r['id'],'report')['payload'],self.w.report_html('author',doc,revision=1));self.assertFalse(self.w.status('author',doc)['approved'])
   with self.w.workflow.connect() as db:
    for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)
   self.assertFalse(paid.called)
 def test_stored_answers_are_exported_and_stale_candidate_is_refused(self):
  with patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('no paid calls')):
   from urs.unified_technical import saved_data
   doc=stored_fixture(self.w);before=pub.candidate(self.w,'author',doc);data=saved_data(self.w,'author',doc);q=data['questions'][0]
   note={'question_key':q['key'],'question':q['question'],'pages':q['pages'],'source':data['fingerprint'],'note':'고객 답변 모의 기록: 시험 시간 확인 대기','state':'waiting','owner':'author','created':'2026-12-29T00:00:00+00:00'}
   with self.w.workflow.connect() as db:db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(doc,1,'technical-question-note:'+str(uuid.uuid4()),json.dumps(note,ensure_ascii=False).encode()))
   req={'mode':'stored','title':'모의 답변 보존','request_id':str(uuid.uuid4()),'document':doc,'report_sha256':before['report_sha256'],'analysis_sha256':before['analysis_sha256']}
   with self.assertRaises(Blocked):pub.submit(self.w,'author',req)
   after=pub.candidate(self.w,'author',doc);self.assertIn('고객 답변 모의 기록'.encode(),after['files']['analysis']['payload']);self.assertIn('답변 대기'.encode(),after['files']['analysis']['payload']);self.assertNotEqual(after['analysis_sha256'],before['analysis_sha256'])
   saved=pub.submit(self.w,'author',{**req,'analysis_sha256':after['analysis_sha256']});self.assertEqual(pub.file(self.w,'author',saved['id'],'analysis')['payload'],after['files']['analysis']['payload'])
 def test_operator_bootstrap_does_not_replace_someone_else_or_create_user(self):
  ensure_designated(self.w,'boss')
  for who in ('author','missing'):
   with self.assertRaises(AccountInputError):ensure_designated(self.w,who)
 def test_actual_http_admin_settings_auth_csrf_origin_and_html_isolation(self):
  server=make_app(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def http(path,body=None,cookie='',csrf='',origin=None):
   c=HTTPConnection('127.0.0.1',server.server_port,timeout=5);headers={'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':csrf};
   if origin:headers['Origin']=origin
   c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),headers);r=c.getresponse();out=(r.status,dict(r.getheaders()),r.read());c.close();return out
  def login(who):
   s,h,b=http('/api/login',{'username':who,'password':PASSWORD});self.assertEqual(s,200);return h['Set-Cookie'].split(';')[0],json.loads(b)['csrf']
  try:
   self.assertEqual(http('/api/library')[0],401)
   for who in ['author','reviewer']:
    cookie,csrf=login(who);me=json.loads(http('/api/me',cookie=cookie)[2]);self.assertNotIn('role',me);self.assertFalse(me['can_manage_settings'])
    for route in ['/api/settings/ai','/api/settings/report','/api/settings/report-timeout']:
     self.assertEqual(http(route,cookie=cookie)[0],403);self.assertEqual(http(route,{},cookie,csrf)[0],403)
    self.assertEqual(http('/api/admin/account-access',cookie=cookie)[0],403)
   cookie,csrf=login('boss');self.assertEqual(http('/api/settings/report',cookie=cookie)[0],200);self.assertEqual(http('/api/admin/account-access',cookie=cookie)[0],200)
   cookie,csrf=login('author');req=upload_request();self.assertEqual(http('/api/library/submissions',req,cookie)[0],403);self.assertEqual(http('/api/library/submissions',req,cookie,csrf,'https://other.invalid')[0],403);s,h,b=http('/api/library/submissions',req,cookie,csrf);self.assertEqual(s,201);identifier=json.loads(b)['id'];s,h,data=http('/api/library/submissions/'+identifier+'/report',cookie=cookie);self.assertEqual(s,200);self.assertEqual(data,HTML);self.assertIn("sandbox; default-src 'none'",h['Content-Security-Policy']);self.assertNotIn('allow-scripts',h['Content-Security-Policy']);self.assertNotIn('allow-same-origin',h['Content-Security-Policy']);self.assertEqual(http('/api/library/submissions/'+identifier+'/report')[0],401)
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
