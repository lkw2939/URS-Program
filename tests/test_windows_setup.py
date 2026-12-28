"""Migration core on temporary data; not a real Windows/Tk/Task Scheduler validation."""
import sys,tempfile,unittest,subprocess,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows_setup as setup
from urs.workspace import Workspace,Unauthorized
from urs.backup import backup_database,inspect_database
from test_workspace import pdf
class WindowsMigrationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name);self.source=root/'downloaded-source';self.source.mkdir();(self.source/'start.py').write_text('# fixture only');(self.source/'requirements.lock').write_text('# no real installs');(self.source/'urs').mkdir();(self.source/'urs'/'marker.py').write_text('# source fixture');self.target=root/'installed';self.backup=root/'transfer.sqlite'
  self.w=Workspace(root/'original.sqlite');self.w.add_user('fixture','fixture-password-123');project=self.w.create_project('fixture','existing project');self.doc=self.w.upload('fixture',project,'fixture.pdf',pdf());self.token,_=self.w.login('fixture','fixture-password-123');backup_database(root/'original.sqlite',self.backup);self.original_sha=setup.sha(self.backup);self.commands=[]
 def runner(self,args,*,cwd,check):
  self.assertEqual(cwd,self.target);self.assertTrue(check);self.commands.append(args)
  if args[1:3]==['-m','venv']:
   v=Path(args[3]);(v/'bin').mkdir(parents=True,exist_ok=True);(v/'bin/python').touch()
 def install(self,**kw):return setup.install(self.source,self.target,self.backup,Path('/fixture/python312'),run=kw.get('run',self.runner))
 def test_full_install_restores_accounts_and_documents_and_preserves_backup(self):
  result=self.install();self.assertFalse(result['already_installed']);self.assertEqual(result['counts']['projects'],1);self.assertEqual(result['counts']['documents'],1);self.assertTrue(result['restored']['old_sessions_invalidated']);self.assertEqual(self.original_sha,setup.sha(self.backup));self.assertEqual(len(self.commands),4);self.assertIn(['-m','playwright','install','chromium'],[a[1:] for a in self.commands]);self.assertFalse(result['api_called'])
  w=Workspace(self.target/'.runtime/workspace.sqlite');token,_=w.login('fixture','fixture-password-123');self.assertEqual(w.session(token)[0],'fixture');self.assertEqual(w.original('fixture',self.doc)['original'],self.w.original('fixture',self.doc)['original'])
  with self.assertRaises(Unauthorized):w.session(self.token)
  self.assertEqual(self.w.session(self.token)[0],'fixture')
 def test_pip_failure_never_publishes_live_db_and_same_install_can_resume(self):
  def fail(args,**kw):
   self.runner(args,**kw)
   if args[1:4]==['-m','pip','install']:raise subprocess.CalledProcessError(1,args)
  with self.assertRaises(subprocess.CalledProcessError):self.install(run=fail)
  self.assertFalse((self.target/'.runtime/workspace.sqlite').exists());self.assertEqual(self.original_sha,setup.sha(self.backup));self.assertFalse(self.install()['already_installed'])
 def test_repeated_install_keeps_new_local_changes_and_does_not_reinstall(self):
  self.install();w=Workspace(self.target/'.runtime/workspace.sqlite');w.create_project('fixture','new local project');count=len(self.commands);result=self.install();self.assertTrue(result['already_installed']);self.assertEqual(result['counts']['projects'],2);self.assertEqual(len(self.commands),count);self.assertEqual(self.original_sha,setup.sha(self.backup))
 def test_existing_unowned_folder_and_db_are_never_overwritten(self):
  self.target.mkdir();db=self.target/'existing.sqlite';db.write_bytes(b'keep existing bytes')
  with self.assertRaises(setup.SetupError):self.install()
  self.assertEqual(db.read_bytes(),b'keep existing bytes');self.assertEqual(list(self.target.iterdir()),[db])
 def test_different_source_is_rejected_without_touching_restored_db(self):
  self.install();before=setup.sha(self.target/'.runtime/workspace.sqlite');(self.source/'start.py').write_text('# different source')
  with self.assertRaises(setup.SetupError):self.install()
  self.assertEqual(before,setup.sha(self.target/'.runtime/workspace.sqlite'))
 def test_source_copy_omits_runtime_secrets_databases_and_source_venv(self):
  for name,data in [('.env',b'PRIVATE'),('secret.pem',b'PRIVATE'),('transfer.sqlite',b'PRIVATE'),('renamed-backup.bin',b'SQLite format 3\x00PRIVATE'),('.runtime/private.txt',b'PRIVATE'),('.venv/bin/python',b'PRIVATE')]:
   p=self.source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
  self.install()
  for name in ('.env','secret.pem','transfer.sqlite','renamed-backup.bin','.runtime/private.txt'):self.assertFalse((self.target/name).exists(),name)
  self.assertNotEqual((self.target/'.venv/bin/python').read_bytes(),b'PRIVATE')
 def test_missing_or_damaged_backup_does_not_create_target(self):
  self.backup.write_bytes(b'not a database')
  with self.assertRaises(ValueError):self.install()
  self.assertFalse(self.target.exists())
 def test_target_cannot_be_inside_source(self):
  with self.assertRaises(setup.SetupError):setup.install(self.source,self.source/'nested',self.backup,'unused',self.runner)
if __name__=='__main__':unittest.main()
