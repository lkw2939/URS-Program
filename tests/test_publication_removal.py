"""Report-only sharing and authorized removal; all data is temporary."""
import sys,tempfile,unittest,threading,json,sqlite3,uuid
from pathlib import Path
from http.client import HTTPConnection
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs.account_admin import designate,set_access
from urs import publications as pub
from urs.web import make_app
from publication_fixtures import upload_request,stored_fixture,HTML
PASSWORD='fixture-password-only-123'
class RemovalTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'fixture.sqlite';self.w=Workspace(self.path)
  for name in ['boss','author','reader','reviewer']:self.w.add_user(name,PASSWORD)
  designate(self.w,'boss');set_access(self.w,'boss',{'username':'reviewer','role':'reviewer'})
 def report(self,approved=True):
  req=upload_request();del req['analysis'];row=pub.submit(self.w,'author',req)
  if approved:pub.decide(self.w,'boss',row['id'],{'decision':'approve','note':'','reviewed':True})
  return row['id']
 def test_report_only_and_legacy_pair_preserved(self):
  identifier=self.report();self.assertEqual(pub.file(self.w,'reader',identifier,'report')['payload'],HTML)
  with self.assertRaises(AccessDenied):pub.file(self.w,'reader',identifier,'analysis')
  legacy=pub.submit(self.w,'author',upload_request());self.assertTrue(pub.file(self.w,'author',legacy['id'],'analysis')['payload'])
 def test_only_admin_and_reviewer_remove_and_repeated_delete_is_safe(self):
  for actor in ('boss','reviewer'):
   identifier=self.report();self.assertEqual(pub.listing(self.w,'reader')['new_count'],1)
   for denied in ('author','reader'):
    with self.assertRaises(AccessDenied):pub.remove(self.w,denied,identifier,{'confirmed':True})
   pub.remove(self.w,actor,identifier,{'confirmed':True});pub.remove(self.w,actor,identifier,{'confirmed':True})
   for owner in ('boss','reviewer','author','reader'):
    self.assertNotIn(identifier,[r['id'] for r in pub.listing(self.w,owner)['items']])
    for action in (lambda:pub.get(self.w,owner,identifier),lambda:pub.file(self.w,owner,identifier,'report'),lambda:pub.mark_seen(self.w,owner,identifier)):
     with self.assertRaises(AccessDenied):action()
   self.assertEqual(pub.listing(self.w,'reader')['new_count'],0)
   with self.w.workflow.connect() as db:
    self.assertEqual(db.execute("SELECT COUNT(*) FROM publication_events WHERE publication=? AND action='removed'",(identifier,)).fetchone()[0],1)
 def test_revocation_and_pending_delete_preserve_bytes_and_history(self):
  identifier=self.report(False)
  with self.w.workflow.connect() as db:before=tuple(db.execute('SELECT * FROM publications WHERE id=?',(identifier,)).fetchone())
  set_access(self.w,'boss',{'username':'reviewer','role':'user'})
  with self.assertRaises(AccessDenied):pub.remove(self.w,'reviewer',identifier,{'confirmed':True})
  pub.remove(self.w,'boss',identifier,{'confirmed':True})
  with self.assertRaises(Blocked):pub.decide(self.w,'boss',identifier,{'decision':'approve','note':'','reviewed':True})
  w=Workspace(self.path)
  with w.workflow.connect() as db:self.assertEqual(tuple(db.execute('SELECT * FROM publications WHERE id=?',(identifier,)).fetchone()),before)
  for sql in ('DELETE FROM publication_removed',"UPDATE publication_removed SET actor='x'"):
   with self.assertRaises(sqlite3.IntegrityError):
    with w.workflow.connect() as db:db.execute(sql)
 def test_stored_report_submission_without_analysis_or_workflow_completion(self):
  with patch.dict('os.environ',{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('No paid API')):
   doc=stored_fixture(self.w)
   with self.w.workflow.connect() as db:
    # Remove only fixture analysis to prove this is not a submission prerequisite.
    db.execute("DELETE FROM artifacts WHERE kind='analysis'")
    before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','results','ai_usage','target_reviews')}
   candidate=pub.report_candidate(self.w,'author',doc);self.assertEqual(set(candidate['files']),{'report'})
   row=pub.submit(self.w,'author',{'mode':'stored','title':'모의 URS','request_id':str(uuid.uuid4()),'document':doc,'report_sha256':candidate['report_sha256']});pub.remove(self.w,'boss',row['id'],{'confirmed':True})
   self.assertEqual(self.w.report_html('author',doc,revision=1),candidate['files']['report']['payload'])
   with self.w.workflow.connect() as db:
    for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)
 def test_http_authorization_csrf_and_validation(self):
  identifier=self.report();server=make_app(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def req(path,body=None,cookie='',csrf=''):
   c=HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),{'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':csrf});r=c.getresponse();out=r.status,dict(r.getheaders()),r.read();c.close();return out
  try:
   route='/api/library/submissions/'+identifier+'/remove';self.assertEqual(req(route,{'confirmed':True})[0],401)
   for actor in ('author','reviewer'):
    _,h,b=req('/api/login',{'username':actor,'password':PASSWORD});cookie=h['Set-Cookie'].split(';')[0];csrf=json.loads(b)['csrf']
    self.assertEqual(req(route,{'confirmed':True},cookie)[0],403)
    if actor=='author':self.assertEqual(req(route,{'confirmed':True},cookie,csrf)[0],403)
    else:
     for bad in ({},{'confirmed':False},{'confirmed':True,'actor':'boss'}):self.assertEqual(req(route,bad,cookie,csrf)[0],400)
     self.assertEqual(req(route,{'confirmed':True},cookie,csrf)[0],200);self.assertEqual(req('/api/library/submissions/'+identifier+'/report',cookie=cookie)[0],403)
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
