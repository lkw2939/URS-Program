"""Deleted login reuse creates a distinct account, never inherits archived access."""
import sys,tempfile,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from urs.workspace import Workspace,Unauthorized,AccessDenied
from urs.account_admin import designate,create,delete_account,set_access,account_access,can_confirm,resolve_login,display_name,AccountInputError
from urs import publications as pub
from urs.workflow import Blocked
from publication_fixtures import upload_request,visual_pdf
OLD='old-fixture-password-123';NEW='new-fixture-password-456'
class AccountReuse(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'fixture.sqlite';self.w=Workspace(self.path)
  for name in ('boss','employee','other'):self.w.add_user(name,OLD)
  designate(self.w,'boss');set_access(self.w,'boss',{'username':'employee','role':'reviewer'})
 def ref(self):
  with self.w.workflow.connect() as db:return resolve_login(db,'employee')
 def create(self,**kw):return create(self.w,'boss',{'username':'employee','password':NEW,'password_confirm':NEW,**kw})
 def test_recreate_login_new_password_no_old_projects_or_private_submissions(self):
  project=self.w.create_project('employee','old private project');doc=self.w.upload('employee',project,'fixture.pdf',visual_pdf());pending=pub.submit(self.w,'employee',upload_request());published=pub.submit(self.w,'employee',upload_request());pub.decide(self.w,'boss',published['id'],{'decision':'approve','note':'','reviewed':True});token,_=self.w.login('employee',OLD)
  with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('projects','documents','publications','publication_events')}
  delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':self.ref()});self.assertEqual(self.create()['username'],'employee');fresh,_=self.w.login('employee',NEW);account,_=self.w.session(fresh)
  for stale in (lambda:delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':'employee'}),lambda:set_access(self.w,'boss',{'username':'employee','role':'reviewer','account_ref':'employee'})):
   with self.assertRaises(Blocked):stale()
  self.assertNotEqual(account,'employee');self.assertEqual(display_name(self.w,account),'employee');self.assertEqual(self.w.projects(account),[]);self.assertFalse(can_confirm(self.w,account))
  for bad in (lambda:self.w.session(token),lambda:self.w.login('employee',OLD)):
   with self.assertRaises(Unauthorized):bad()
  for bad in (lambda:self.w.original(account,doc),lambda:self.w.documents(account,project),lambda:pub.get(self.w,account,pending['id']),lambda:pub.file(self.w,account,pending['id'],'report')):
   with self.assertRaises(AccessDenied):bad()
  listed=pub.listing(self.w,account)['items'];self.assertEqual(len(listed),1);self.assertFalse(listed[0]['is_mine']);self.assertIn('삭제된 계정',listed[0]['owner_label']);self.assertEqual(pub.get(self.w,account,published['id'])['owner'],'employee')
  with self.w.workflow.connect() as db:
   for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table)],rows,table)
 def test_live_duplicate_refused_and_repeated_recreation_has_new_identity(self):
  with self.assertRaises(Blocked):self.create()
  identities=[]
  for _ in range(3):
   delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':self.ref()});self.create();token,_=self.w.login('employee',NEW);account,_=self.w.session(token);identities.append(account)
   self.assertEqual([r['username'] for r in account_access(self.w,'boss')].count('employee'),1)
   with self.assertRaises(Blocked):self.create()
  self.assertEqual(len(set(identities)),3)
  w=Workspace(self.path);token,_=w.login('employee',NEW);self.assertEqual(w.session(token)[0],identities[-1])
 def test_recreated_role_management_and_delete_use_visible_login(self):
  delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':self.ref()});self.create();token,_=self.w.login('employee',NEW);account,_=self.w.session(token)
  set_access(self.w,'boss',{'username':'employee','role':'reviewer','account_ref':account});self.assertTrue(can_confirm(self.w,account));self.assertEqual(next(r['role'] for r in account_access(self.w,'boss') if r['username']=='employee'),'reviewer')
  delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':self.ref()})
  with self.assertRaises(Unauthorized):self.w.session(token)
  with self.assertRaises(AccountInputError):set_access(self.w,'boss',{'username':'employee','role':'reviewer'})
 def test_internal_account_key_is_not_another_login_and_reset_targets_active_identity(self):
  delete_account(self.w,'boss',{'username':'employee','confirmed':True,'account_ref':self.ref()});self.create();token,_=self.w.login('employee',NEW);account,_=self.w.session(token)
  with self.assertRaises(Unauthorized):self.w.login(account,NEW)
  self.w.reset_password('employee','reset-fixture-password-789')
  with self.assertRaises(Unauthorized):self.w.session(token)
  with self.assertRaises(Unauthorized):self.w.login('employee',NEW)
  token,_=self.w.login('employee','reset-fixture-password-789');self.assertEqual(self.w.session(token)[0],account)
if __name__=='__main__':unittest.main()
