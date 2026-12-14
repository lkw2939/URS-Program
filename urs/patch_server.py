"""Drain writes and paid jobs before restarting for a locally received patch."""
import ast,hashlib,os,sqlite3,subprocess,threading,time
from http.server import ThreadingHTTPServer
from pathlib import Path


def snapshot(root):
    paths=[*root.glob('urs/*.py'),*root.glob('static/*.*'),*root.glob('prompts/*.txt'),root/'service.py',root/'requirements.lock']
    digest=hashlib.sha256()
    for path in sorted(paths):
        if path.is_file():digest.update(str(path.relative_to(root)).encode());digest.update(path.read_bytes())
    return digest.hexdigest()


def commit(root):
    try:return subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=root,stderr=subprocess.DEVNULL,timeout=2).decode().strip()
    except (OSError,subprocess.SubprocessError):return '미확인'


class PatchServer(ThreadingHTTPServer):
    daemon_threads=False
    def __init__(self,address,handler,workspace,tasks,target_tasks):
        self.workspace=workspace;self.tasks=tasks;self.target_tasks=target_tasks
        self.patch_root=Path(os.environ.get('URS_SERVICE_ROOT',Path(__file__).resolve().parents[1]))
        self.auto_reload=os.environ.get('URS_AUTO_RELOAD')=='1'
        self.loaded_commit=commit(self.patch_root);self.loaded_snapshot=snapshot(self.patch_root)
        self.patch_lock=threading.Lock();self.writes=0;self.draining=False;self.patch_error='';self.closing=False
        self.candidate=None;self.changed_at=0;self.next_probe=0
        super().__init__(address,handler)

    def busy(self):
        with self.tasks.lock:
            if any(v.get('state')=='running' for v in self.tasks.tasks.values()):return True
        with self.target_tasks.lock:
            if self.target_tasks.active:return True
        with self.workspace._locks_guard:
            if any(lock.locked() for lock in self.workspace._run_locks.values()):return True
        with self.workspace.workflow.connect() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='layout_edit_attempts'").fetchone():
                if db.execute("SELECT 1 FROM layout_edit_attempts WHERE state IN ('queued','running') LIMIT 1").fetchone():return True
        return False

    def patch_status(self):
        with self.patch_lock:return {'automatic_restart':self.auto_reload,'update_pending':self.draining,'loaded_commit':self.loaded_commit,'loaded_version':self.loaded_commit+':'+self.loaded_snapshot[:12],'error':self.patch_error}

    def service_actions(self):
        if not self.auto_reload or self.closing or time.monotonic()<self.next_probe:return
        self.next_probe=time.monotonic()+1
        try:
            current=snapshot(self.patch_root)
            if current==self.loaded_snapshot:
                with self.patch_lock:self.draining=False;self.patch_error=''
                self.candidate=None;return
            if (self.patch_root/'.git/index.lock').exists():return
            if current!=self.candidate:
                self.candidate=current;self.changed_at=time.monotonic();return
            if time.monotonic()-self.changed_at<3:return
            # A partially copied or invalid Python patch must not stop the working process.
            for path in [*self.patch_root.glob('urs/*.py'),*self.patch_root.glob('service.py')]:ast.parse(path.read_bytes(),filename=str(path))
            with self.patch_lock:
                self.draining=True;self.patch_error=''
                if self.writes or self.busy():return
                self.closing=True
            print('Patch received; active jobs finished. Restarting web server.',flush=True)
            threading.Thread(target=self.shutdown,daemon=True).start()
        except (OSError,SyntaxError,ValueError,sqlite3.Error):
            with self.patch_lock:self.draining=False;self.patch_error='패치 확인에 실패해 기존 서버를 유지합니다. 코드·저장소 상태를 확인하세요.'
