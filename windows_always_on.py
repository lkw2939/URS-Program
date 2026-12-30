"""Owner-run unattended host; never force-stop a document job or retry a paid call."""
import argparse,json,os,subprocess,sys,threading,time,uuid,urllib.request
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

STARTUP_BLOCKED=78
class StartupBlocked(RuntimeError):pass

def write(path,value):
    path=Path(path);temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8');temporary.replace(path)

@contextmanager
def instance_lock(path):
    with Path(path).open('a+b') as handle:
        handle.seek(0,os.SEEK_END)
        if handle.tell()==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            take=lambda:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            release=lambda:msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            take=lambda:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            release=lambda:fcntl.flock(handle,fcntl.LOCK_UN)
        try:take()
        except OSError:yield False;return
        try:yield True
        finally:handle.seek(0);release()

def health(port):
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}/',timeout=1) as r:return r.status==200 and b'URS AI REPORT SYSTEM' in r.read(32768)
    except (OSError,ValueError):return False

def attach_stop(server,stop):
    """The existing server already tracks accepted writes and all paid job kinds."""
    previous=server.service_actions
    def actions():
        if not stop.exists():previous();return
        with server.patch_lock:
            server.draining=True
            if server.closing or server.writes:return
            if server.busy():return
            server.closing=True
        threading.Thread(target=server.shutdown,daemon=True).start()
    server.service_actions=actions

def worker(root,control,port,instance):
    # Paths only, never API keys or passwords, in the service environment receipt.
    config=control/'environment.json'
    if config.exists():
        values=json.loads(config.read_text(encoding='utf-8-sig'))
        for name in ('PLAYWRIGHT_BROWSERS_PATH','TEMP','TMP'):
            if values.get(name):os.environ[name]=values[name]
    # Import the installed application, never a sibling downloaded source tree.
    sys.path.insert(0,str(root));os.chdir(root)
    from dotenv import load_dotenv
    load_dotenv(root/'.env',override=False,interpolate=False)
    os.environ['URS_AUTO_RELOAD']='1';os.environ['URS_SERVICE_ROOT']=str(root)
    from urs.browser_setup import PROBE
    try:
        flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        subprocess.run([sys.executable,'-c',PROBE],cwd=root,check=True,timeout=25,**flags)
    except (OSError,subprocess.SubprocessError) as error:
        write(control/'startup-failure.json',{'instance':instance,'stage':'browser_probe','reason':'Playwright 시작 점검에 실패했습니다. 경로 권한과 server.log 앞부분을 확인하세요.','error_type':type(error).__name__})
        raise StartupBlocked('Playwright 시작 점검 실패. 자동 반복 재시작하지 않습니다.') from None
    from urs.workspace import Workspace
    from urs.web import make_app
    server=make_app(Workspace(root/'.runtime/workspace.sqlite'),port)
    attach_stop(server,control/'stop.requested')
    write(control/'bound.json',{'instance':instance,'pid':os.getpid(),'port':server.server_port})
    try:server.serve_forever()
    finally:server.server_close()
    return 0

def bound_worker(receipt,instance,port):
    """The Windows venv launcher PID can differ from the Python worker PID.

    Trust only the receipt for this fresh launch nonce and requested bound port.
    The protected receipt is written after the worker binds; HTTP is checked too.
    """
    if not isinstance(receipt,dict) or receipt.get('instance')!=instance or receipt.get('port')!=port:return None
    pid=receipt.get('pid')
    return pid if type(pid) is int and pid>0 else None

def supervise(root,control,port,popen=None,sleep=time.sleep,probe=health):
    control.mkdir(parents=True,exist_ok=True)
    with instance_lock(control/'host.lock') as acquired:
        if not acquired:return 0
        if (control/'stop.requested').exists():return 0
        if os.name=='nt':python=root/'.venv/Scripts/python.exe'
        else:python=Path(sys.executable)
        if not (root/'.runtime/workspace.sqlite').is_file():raise RuntimeError('복원한 URS DB가 없습니다. 새 빈 DB를 만들지 않았습니다.')
        popen=popen or subprocess.Popen;delay=1
        def state(phase,**kw):write(control/'status.json',{'phase':phase,'port':port,'root':str(root),'supervisor_pid':os.getpid(),'updated':datetime.now(timezone.utc).isoformat(),**kw})
        while not (control/'stop.requested').exists():
            instance=uuid.uuid4().hex;started=time.monotonic()
            state('starting',instance=instance)
            with (control/'server.log').open('ab',buffering=0) as output:
                flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
                child=popen([str(python),str(Path(__file__).resolve()),'--worker','--root',str(root),'--control',str(control),'--port',str(port),'--instance',instance],cwd=root,stdin=subprocess.DEVNULL,stdout=output,stderr=output,env={**os.environ,'PYTHONIOENCODING':'utf-8'},**flags)
                announced=False;stopping=False;worker_pid=None
                state('starting',instance=instance,launcher_pid=child.pid)
                while child.poll() is None:
                    if (control/'stop.requested').exists():
                        if not stopping:state('stopping',instance=instance,child_pid=worker_pid or child.pid,launcher_pid=child.pid);stopping=True
                    elif not announced:
                        try:bound=json.loads((control/'bound.json').read_text(encoding='utf-8'))
                        except (OSError,ValueError):bound={}
                        worker_pid=bound_worker(bound,instance,port)
                        if worker_pid and probe(port):state('ready',instance=instance,child_pid=worker_pid,launcher_pid=child.pid);announced=True
                    # No liveness timeout or terminate(): the worker drains accepted jobs.
                    sleep(.3)
            if (control/'stop.requested').exists():break
            if child.returncode==STARTUP_BLOCKED:
                try:failure=json.loads((control/'startup-failure.json').read_text(encoding='utf-8'))
                except (OSError,ValueError):failure={}
                reason=failure.get('reason') if failure.get('instance')==instance else None
                state('blocked',last_exit=child.returncode,reason=reason or '시작 환경 점검에 실패했습니다. 로그 확인 후 명시적으로 다시 켜세요.')
                return 0  # Scheduler must not endlessly restart a broken environment.
            state('restarting',last_exit=child.returncode)
            end=time.monotonic()+delay
            while time.monotonic()<end and not (control/'stop.requested').exists():sleep(.2)
            delay=1 if time.monotonic()-started>=60 else min(delay*2,30)
        state('stopped');return 0

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--control',required=True);p.add_argument('--port',type=int,default=8795);p.add_argument('--worker',action='store_true');p.add_argument('--instance',default='');a=p.parse_args()
    root=Path(a.root).resolve();control=Path(a.control).resolve()
    if not (root/'start.py').is_file() or not (root/'.runtime/workspace.sqlite').is_file():raise RuntimeError('설치한 URS 폴더와 복원 DB를 확인하세요.')
    return worker(root,control,a.port,a.instance) if a.worker else supervise(root,control,a.port)
if __name__=='__main__':
    try:raise SystemExit(main())
    except StartupBlocked as error:
        print(str(error),flush=True);raise SystemExit(STARTUP_BLOCKED)
