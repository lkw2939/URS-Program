"""Portable host checks, including actual local child restarts; native Windows is pending."""
import sys,tempfile,unittest,threading,socket,time,json,subprocess,os,signal
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows_always_on as host
from urs.workspace import Workspace
ROOT=Path(__file__).resolve().parents[1]
class FakeServer:
 def __init__(self):self.patch_lock=threading.Lock();self.draining=False;self.closing=False;self.writes=0;self.is_busy=False;self.stops=0;self.actions=0
 def busy(self):return self.is_busy
 def shutdown(self):self.stops+=1
 def service_actions(self):self.actions+=1
class HostTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.stop=self.root/'stop.requested'
 def test_stop_drains_existing_paid_job_and_blocks_new_writes_without_timeout(self):
  server=FakeServer();host.attach_stop(server,self.stop);self.stop.touch();server.is_busy=True
  for _ in range(6):server.service_actions()
  self.assertTrue(server.draining);self.assertFalse(server.closing);self.assertEqual(server.stops,0)
  server.is_busy=False;server.writes=1;server.service_actions();self.assertEqual(server.stops,0)
  server.writes=0;server.service_actions()
  for _ in range(30):
   if server.stops:break
   time.sleep(.01)
  self.assertTrue(server.closing);self.assertEqual(server.stops,1);server.service_actions();self.assertEqual(server.stops,1)
 def test_normal_patch_lifecycle_is_preserved(self):
  server=FakeServer();host.attach_stop(server,self.stop);server.service_actions();self.assertEqual(server.actions,1);self.assertFalse(server.draining)
 def test_only_one_supervisor_and_manual_stop_survives_restart(self):
  with host.instance_lock(self.root/'lock') as first:
   self.assertTrue(first)
   with host.instance_lock(self.root/'lock') as second:self.assertFalse(second)
  with host.instance_lock(self.root/'lock') as again:self.assertTrue(again)
  self.stop.touch()
  with patch('windows_always_on.subprocess.Popen',side_effect=AssertionError('Manual stop must remain stopped')):self.assertEqual(host.supervise(self.root,self.root,8795),0)
 def test_missing_db_does_not_create_empty_database(self):
  with self.assertRaises(RuntimeError):host.supervise(self.root,self.root,8795)
  self.assertFalse((self.root/'.runtime/workspace.sqlite').exists())
 def test_foreign_http200_cannot_be_announced_as_owned_ready(self):
  control=self.root/'control';control.mkdir();app=self.root/'app';(app/'.runtime').mkdir(parents=True);(app/'.runtime/workspace.sqlite').touch();host.write(control/'bound.json',{'instance':'another-instance','pid':123})
  records=[];actual=host.write
  def capture(path,value):records.append(value);actual(path,value)
  class Child:
   pid=123;returncode=0;checks=0
   def poll(inner):
    inner.checks+=1
    if inner.checks==3:(control/'stop.requested').touch();return 0
    return None
   def terminate(inner):raise AssertionError('Never force-stop')
  with patch('windows_always_on.write',side_effect=capture):host.supervise(app,control,8795,popen=lambda *a,**k:Child(),sleep=lambda _:None,probe=lambda _:True)
  self.assertNotIn('ready',[r['phase'] for r in records]);self.assertEqual(records[-1]['phase'],'stopped')
 def test_startup_preflight_failure_blocks_once_instead_of_restarting_forever(self):
  control=self.root/'control';control.mkdir();app=self.root/'app';(app/'.runtime').mkdir(parents=True);(app/'.runtime/workspace.sqlite').touch()
  calls=[]
  class BlockedChild:
   pid=456;returncode=host.STARTUP_BLOCKED
   def poll(inner):return host.STARTUP_BLOCKED
   def terminate(inner):raise AssertionError('Never force stop')
  def popen(*args,**kw):calls.append(args);return BlockedChild()
  self.assertEqual(host.supervise(app,control,8795,popen=popen,sleep=lambda _:None),0)
  self.assertEqual(len(calls),1);status=json.loads((control/'status.json').read_text());self.assertEqual(status['phase'],'blocked');self.assertNotIn('child_pid',status)
 def test_browser_permission_failure_records_stage_before_opening_workspace(self):
  control=self.root/'control';control.mkdir();cwd=os.getcwd();original_path=list(sys.path)
  try:
   with patch.dict(os.environ,{},clear=False),patch('windows_always_on.subprocess.run',side_effect=subprocess.CalledProcessError(1,['fixture-browser-probe'])),patch('urs.web.make_app',side_effect=AssertionError('No server after failed startup')):
    with self.assertRaises(host.StartupBlocked):host.worker(self.root,control,8795,'fixture-instance')
   failure=json.loads((control/'startup-failure.json').read_text());self.assertEqual(failure['stage'],'browser_probe');self.assertEqual(failure['instance'],'fixture-instance');self.assertFalse((self.root/'.runtime/workspace.sqlite').exists())
  finally:os.chdir(cwd);sys.path[:]=original_path
 def test_current_receipt_does_not_require_launcher_pid_and_rejects_stale_or_wrong_port(self):
  self.assertEqual(host.bound_worker({'instance':'new','pid':7742,'port':8795},'new',8795),7742)
  for record in ({'instance':'old','pid':7742,'port':8795},{'instance':'new','pid':7742,'port':9999},{'instance':'new','pid':True,'port':8795},{'instance':'new','pid':0,'port':8795},[]):self.assertIsNone(host.bound_worker(record,'new',8795))

 def test_real_redirecting_launcher_reports_actual_worker_pid(self):
  app=self.root/'wrapper-app';app.mkdir();(app/'urs').symlink_to(ROOT/'urs',target_is_directory=True);(app/'start.py').write_text('# fixture');(app/'static').mkdir();control=self.root/'wrapper-control';control.mkdir()
  w=Workspace(app/'.runtime/workspace.sqlite');w.add_user('fixture','fixture-password-123');w.create_project('fixture','preserved wrapper fixture')
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  wrapper=self.root/'launcher.py';wrapper.write_text('import sys,subprocess\nraise SystemExit(subprocess.Popen(sys.argv[1:]).wait())\n')
  runner=self.root/'supervisor.py';runner.write_text('import sys,subprocess\nfrom pathlib import Path\nsys.path.insert(0,'+repr(str(ROOT))+')\nimport windows_always_on as host\ndef launch(command,**kw):return subprocess.Popen([sys.executable,'+repr(str(wrapper))+',*command],**kw)\nraise SystemExit(host.supervise(Path('+repr(str(app))+'),Path('+repr(str(control))+'),'+str(port)+',popen=launch))\n')
  env={**os.environ,'URS_OPENAI_API_KEY':'','OPENAI_API_KEY':'','URS_OPENAI_MODEL':'fixture-model'}
  with (self.root/'wrapper.log').open('wb') as log:
   process=subprocess.Popen([sys.executable,str(runner)],stdout=log,stderr=log,start_new_session=True,env=env)
   try:
    end=time.monotonic()+25;state={}
    while time.monotonic()<end:
     try:state=json.loads((control/'status.json').read_text())
     except (OSError,ValueError):state={}
     if state.get('phase')=='ready':break
     if process.poll() is not None:self.fail((self.root/'wrapper.log').read_text())
     time.sleep(.1)
    self.assertEqual(state.get('phase'),'ready',(control/'server.log').read_text() if (control/'server.log').exists() else state)
    bound=json.loads((control/'bound.json').read_text());self.assertEqual(state['child_pid'],bound['pid']);self.assertNotEqual(state['child_pid'],state['launcher_pid']);self.assertEqual(bound['instance'],state['instance']);self.assertTrue(host.health(port))
    # Test the real PowerShell loopback HTTP probe with a deliberately broken proxy.
    pwsh=Path('/tmp/urs-pwsh-parser/runtime/pwsh')
    if pwsh.exists():
     psenv={**env,'XDG_CACHE_HOME':'/tmp/urs-pwsh-parser/cache','XDG_CONFIG_HOME':'/tmp/urs-pwsh-parser/config','XDG_DATA_HOME':'/tmp/urs-pwsh-parser/data','POWERSHELL_TELEMETRY_OPTOUT':'1'}
     result=subprocess.run([str(pwsh),'-NoProfile','-File',str(ROOT/'tests/check_update_local_health.ps1'),'-Url',f'http://127.0.0.1:{port}/'],env=psenv,capture_output=True,text=True,timeout=15);self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    (control/'stop.requested').touch();self.assertEqual(process.wait(timeout=15),0);self.assertFalse(host.health(port))
    with w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM projects').fetchone()[0],1);self.assertEqual(db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0],0)
   finally:
    if process.poll() is None:os.killpg(process.pid,signal.SIGTERM);process.wait(timeout=5) # isolated fixture process group only

 def test_real_worker_restart_and_graceful_manual_stop_without_api(self):
  app=self.root/'app';app.mkdir();(app/'urs').symlink_to(ROOT/'urs',target_is_directory=True);(app/'start.py').write_text('# fixture');(app/'static').mkdir();(app/'static/test.css').write_text('/* fixture */');control=self.root/'control';control.mkdir()
  w=Workspace(app/'.runtime/workspace.sqlite');w.add_user('fixture','fixture-password-123');w.create_project('fixture','preserved fixture project')
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  env={**os.environ,'URS_OPENAI_API_KEY':'','OPENAI_API_KEY':'','URS_OPENAI_MODEL':'fixture-model'}
  with (self.root/'test.log').open('wb') as log:
   process=subprocess.Popen([sys.executable,str(ROOT/'windows_always_on.py'),'--root',str(app),'--control',str(control),'--port',str(port)],stdout=log,stderr=log,start_new_session=True,env=env)
   def ready(previous=None):
    end=time.monotonic()+25
    while time.monotonic()<end:
     if process.poll() is not None:self.fail((self.root/'test.log').read_text())
     try:value=json.loads((control/'status.json').read_text())
     except (OSError,ValueError):value={}
     if value.get('phase')=='ready' and value.get('instance')!=previous:return value
     time.sleep(.1)
    text=(control/'server.log').read_text() if (control/'server.log').exists() else ''
    self.fail('Host not ready: '+text)
   try:
    first=ready();self.assertTrue(host.health(port));self.assertEqual(first['root'],str(app))
    # Only an idle synthetic worker is terminated to test recovery; production never calls kill.
    os.kill(first['child_pid'],signal.SIGTERM);second=ready(first['instance']);self.assertNotEqual(first['child_pid'],second['child_pid']);self.assertTrue(host.health(port))
    (control/'stop.requested').touch();self.assertEqual(process.wait(timeout=15),0);self.assertFalse(host.health(port));self.assertEqual(json.loads((control/'status.json').read_text())['phase'],'stopped')
    with w.workflow.connect() as db:
     self.assertEqual(db.execute('SELECT COUNT(*) FROM projects').fetchone()[0],1);self.assertEqual(db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0],0)
   finally:
    if process.poll() is None:
     # Fixture-only cleanup. Never an installed/customer process.
     os.killpg(process.pid,signal.SIGTERM);process.wait(timeout=5)
if __name__=='__main__':unittest.main()
