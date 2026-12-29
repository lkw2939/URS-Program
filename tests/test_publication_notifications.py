import sys,tempfile,unittest,json,threading
from pathlib import Path
from http.client import HTTPConnection
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from urs.workspace import Workspace,AccessDenied
from urs.account_admin import designate
from urs import publications as pub
from urs.web import make_app
from publication_fixtures import upload_request
PASSWORD='fixture-password-only-123'
class PublicationNotificationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'fixture.sqlite';self.w=Workspace(self.path)
  for name in ['boss','alice','bob']:self.w.add_user(name,PASSWORD)
  designate(self.w,'boss')
 def approve(self):
  row=pub.submit(self.w,'alice',upload_request());pub.decide(self.w,'boss',row['id'],{'decision':'approve','note':'','reviewed':True});return row['id']
 def test_only_new_approved_items_count_and_approver_is_already_informed(self):
  pending=pub.submit(self.w,'alice',upload_request());self.assertEqual(pub.listing(self.w,'bob')['new_count'],0);identifier=self.approve()
  self.assertEqual(pub.listing(self.w,'bob')['new_count'],1);self.assertTrue(pub.get(self.w,'alice',identifier)['is_new']);self.assertEqual(pub.listing(self.w,'boss')['new_count'],0)
  with self.assertRaises(AccessDenied):pub.mark_seen(self.w,'alice',pending['id'])
 def test_seen_is_account_scoped_idempotent_and_persists_on_restart(self):
  identifier=self.approve();before=pub.file(self.w,'alice',identifier,'report')['payload'];self.assertEqual(pub.mark_seen(self.w,'alice',identifier)['new_count'],0);pub.mark_seen(self.w,'alice',identifier)
  w=Workspace(self.path);self.assertFalse(pub.get(w,'alice',identifier)['is_new']);self.assertTrue(pub.get(w,'bob',identifier)['is_new']);self.assertEqual(pub.listing(w,'bob')['new_count'],1);self.assertEqual(pub.file(w,'alice',identifier,'report')['payload'],before)
  with w.workflow.connect() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM publication_seen WHERE username='alice'").fetchone()[0],1)
 def test_upgrade_does_not_label_all_old_posts_new_or_invent_read_history(self):
  old=self.approve()
  with self.w.workflow.connect() as db:db.execute('DROP TABLE publication_notice_baseline');db.execute('DROP TABLE publication_seen')
  w=Workspace(self.path);self.assertEqual(pub.listing(w,'bob')['new_count'],0);self.assertFalse(pub.get(w,'bob',old)['is_new'])
  with w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM publication_seen').fetchone()[0],0)
  new=pub.submit(w,'alice',upload_request());pub.decide(w,'boss',new['id'],{'decision':'approve','note':'','reviewed':True});self.assertEqual(pub.listing(w,'bob')['new_count'],1)
 def test_marking_seen_never_changes_source_documents_decisions_or_events(self):
  identifier=self.approve()
  with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('publications','publication_events','users','artifacts','ai_usage')}
  pub.mark_seen(self.w,'alice',identifier)
  with self.w.workflow.connect() as db:
   for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)
 def test_seen_http_requires_session_csrf_and_cannot_target_another_account(self):
  identifier=self.approve();server=make_app(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def req(path,body=None,cookie='',csrf=''):
   c=HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),{'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':csrf});r=c.getresponse();out=r.status,dict(r.getheaders()),r.read();c.close();return out
  try:
   route='/api/library/submissions/'+identifier+'/seen';self.assertEqual(req(route,{})[0],401);_,h,b=req('/api/login',{'username':'alice','password':PASSWORD});cookie=h['Set-Cookie'].split(';')[0];csrf=json.loads(b)['csrf'];self.assertEqual(req(route,{},cookie)[0],403);self.assertEqual(req(route,{'username':'bob'},cookie,csrf)[0],400);self.assertEqual(req(route,{},cookie,csrf)[0],200);self.assertTrue(pub.get(self.w,'bob',identifier)['is_new'])
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
