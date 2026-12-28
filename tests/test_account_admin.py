"""Owner-only provisioning and authorization persistence; temporary data only."""
import contextlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs.account_admin import allowed,create,designate,AccountInputError
from urs.__main__ import main
PASSWORD='fixture-password-only-123'
class AccountsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'fixture.sqlite';self.w=Workspace(self.path)
  for name in ('boss','employee'):self.w.add_user(name,PASSWORD)
 def request(self,name='new-employee',**kw):return {'username':name,'password':PASSWORD,'password_confirm':PASSWORD,**kw}
 def test_no_implicit_admin_or_first_user_promotion(self):
  self.assertFalse(allowed(self.w,'boss'));self.assertFalse(allowed(self.w,'employee'))
  with self.assertRaises(AccessDenied):create(self.w,'boss',self.request())
 def test_only_existing_exactly_designated_account_has_access_after_restart(self):
  designate(self.w,'boss');self.assertTrue(allowed(Workspace(self.path),'boss'));self.assertFalse(allowed(self.w,'employee'))
  for who in ('employee','missing'):
   with self.assertRaises(AccessDenied):create(self.w,who,self.request())
  with self.assertRaises(AccountInputError):designate(self.w,'missing')
  self.assertTrue(allowed(self.w,'boss'))
 def test_create_login_and_default_employee_role_preserves_existing_sessions(self):
  designate(self.w,'boss');boss,_=self.w.login('boss',PASSWORD);employee,_=self.w.login('employee',PASSWORD)
  result=create(self.w,'boss',self.request());self.assertEqual(result,{'username':'new-employee','created':True,'can_create_accounts':False})
  token,_=self.w.login('new-employee',PASSWORD);self.assertEqual(self.w.session(token)[0],'new-employee');self.assertFalse(allowed(self.w,'new-employee'));self.assertEqual(self.w.session(boss)[0],'boss');self.assertEqual(self.w.session(employee)[0],'employee')
  with self.w.workflow.connect() as db:
   row=db.execute('SELECT salt,digest FROM users WHERE name=?',('new-employee',)).fetchone();self.assertNotIn(PASSWORD.encode(),tuple(row));event=dict(db.execute("SELECT * FROM account_admin_events WHERE action='created'").fetchone());self.assertNotIn(PASSWORD,json.dumps(event))
 def test_duplicate_does_not_change_credentials_or_create_privilege(self):
  designate(self.w,'boss')
  with self.w.workflow.connect() as db:before=tuple(db.execute('SELECT * FROM users WHERE name=?',('employee',)).fetchone())
  with self.assertRaises(Blocked):create(self.w,'boss',self.request('employee',password='different-fixture-password',password_confirm='different-fixture-password'))
  with self.w.workflow.connect() as db:self.assertEqual(before,tuple(db.execute('SELECT * FROM users WHERE name=?',('employee',)).fetchone()))
 def test_invalid_inputs_and_role_injection_never_create_accounts(self):
  designate(self.w,'boss')
  for request in [self.request('',password=PASSWORD),self.request('bad\nname'),self.request(password='short',password_confirm='short'),self.request(password_confirm='different'),self.request(role='admin'),self.request(username=['invalid']),self.request(password=None)]:
   with self.subTest(request_keys=list(request)):
    with self.assertRaises(AccountInputError):create(self.w,'boss',request)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM users').fetchone()[0],2)
 def test_role_reassignment_removes_old_rights_and_rechecks_at_write_boundary(self):
  designate(self.w,'boss');actual=self.w._password
  def concurrent_change(password,salt):designate(self.w,'employee');return actual(password,salt)
  with patch.object(self.w,'_password',side_effect=concurrent_change):
   with self.assertRaises(AccessDenied):create(self.w,'boss',self.request())
  self.assertFalse(allowed(self.w,'boss'));self.assertTrue(allowed(self.w,'employee'))
  with self.w.workflow.connect() as db:self.assertFalse(db.execute('SELECT 1 FROM users WHERE name=?',('new-employee',)).fetchone())
 def test_cli_assignment_has_no_web_self_promotion_or_password_prompt(self):
  output=io.StringIO()
  with patch('sys.argv',['urs','--data',str(self.path),'set-account-admin','boss']),patch('getpass.getpass',side_effect=AssertionError('No password prompt')),contextlib.redirect_stdout(output):main()
  self.assertTrue(allowed(self.w,'boss'));self.assertNotIn(PASSWORD,output.getvalue())
if __name__=='__main__':unittest.main()
