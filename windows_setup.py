"""Local Windows migration wizard. Never overwrite a live DB or call a paid model."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
from urs.backup import inspect_database,restore_database

VERSION=1
class SetupError(RuntimeError):pass

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def source_files(source):
    source=Path(source).resolve()
    excluded={'.git','.runtime','.venv','__pycache__','.pytest_cache','node_modules'}
    for p in sorted(source.rglob('*')):
        relative=p.relative_to(source)
        if any(part in excluded for part in relative.parts) or p.is_symlink() or not p.is_file():continue
        name=p.name.lower()
        if name.startswith('.env') or p.suffix.lower() in {'.sqlite','.sqlite3','.db','.zip','.key','.pem'} or name.endswith(('-wal','-shm','-journal')):continue
        with p.open('rb') as stream:
            if stream.read(16)==b'SQLite format 3\x00':continue
        yield p,relative

def install(source,target,backup,python,run=None):
    """Dependencies may be mocked; the SQLite migration always uses real checked bytes."""
    source=Path(source).resolve();target=Path(target).resolve();backup=Path(backup).resolve()
    if source==target or source in target.parents:raise SetupError('설치 대상은 다운로드한 소스 폴더 밖에 있어야 합니다.')
    if not (source/'start.py').is_file() or not (source/'requirements.lock').is_file():raise SetupError('프로그램 ZIP의 압축을 먼저 모두 풀고 실행하세요.')
    counts=inspect_database(backup);backup_sha=sha(backup)
    files=list(source_files(source));code_sha=hashlib.sha256(''.join(str(rel)+':'+sha(p)+'\n' for p,rel in files).encode()).hexdigest()
    runtime=target/'.runtime';marker=runtime/'pc-install.json';database=runtime/'workspace.sqlite'
    identity={'version':VERSION,'backup_sha256':backup_sha,'source_sha256':code_sha}
    if target.exists():
        try:prior=json.loads(marker.read_text())
        except (OSError,ValueError):raise SetupError('설치 대상 폴더가 이미 있습니다. 기존 파일은 건드리지 않았습니다. 폴더 위치를 알려주세요.') from None
        if any(prior.get(k)!=v for k,v in identity.items()):raise SetupError('이전 설치 자료와 다릅니다. 기존 파일은 덮어쓰지 않았습니다.')
        if database.exists():
            if prior.get('state')!='complete':raise SetupError('데이터 파일이 있지만 완료 기록을 확인하지 못했습니다. 덮어쓰지 않았습니다.')
            return {'already_installed':True,'path':str(target),'counts':inspect_database(database),'api_called':False}
    else:target.mkdir(parents=True,exist_ok=False)
    runtime.mkdir(exist_ok=True)
    marker.write_text(json.dumps({**identity,'state':'installing'}),encoding='utf-8')
    for p,relative in files:
        dest=target/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    run=run or subprocess.run
    def command(args):run([str(x) for x in args],cwd=target,check=True)
    venv=target/'.venv';exe=venv/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not exe.is_file():command([python,'-m','venv',venv])
    command([exe,'-m','pip','install','-r','requirements.lock'])
    command([exe,'-m','pip','check'])
    command([exe,'-m','playwright','install','chromium'])
    (venv/'urs-requirements.sha256').write_text(sha(target/'requirements.lock'))
    # Restore last: failed downloads leave the original backup untouched and no live DB.
    if sha(backup)!=backup_sha:raise SetupError('설치 중 백업 파일이 바뀌었습니다. 복원을 중단했습니다.')
    restored=restore_database(backup,database)
    marker.write_text(json.dumps({**identity,'state':'complete','counts':counts},ensure_ascii=False),encoding='utf-8')
    return {'already_installed':False,'path':str(target),'counts':counts,'restored':restored,'api_called':False}

def main():
    if os.name!='nt':raise SetupError('이 설치 도우미는 윈도우 PC에서 실행하세요.')
    if sys.version_info[:2]!=(3,12):raise SetupError('Python 3.12로 실행해야 합니다.')
    import tkinter as tk
    from tkinter import filedialog,messagebox
    window=tk.Tk();window.withdraw();window.attributes('-topmost',True)
    try:
        messagebox.showinfo('URS PC 설치','다운로드한 urs-pc-transfer.sqlite 백업 파일을 선택하세요.\n기존 Codespaces 서버는 변경하지 않습니다.',parent=window)
        selected=filedialog.askopenfilename(parent=window,title='URS 백업 파일 선택',initialdir=str(Path.home()/'Downloads'),filetypes=[('URS 백업','*.sqlite *.sqlite3 *.db'),('모든 파일','*.*')])
        if not selected:return 0
        backup=Path(selected);counts=inspect_database(backup);target=Path(os.environ['LOCALAPPDATA'])/'URS-Program'
        if not messagebox.askokcancel('설치할 자료 확인',f"프로젝트 {counts['projects']}개 · 문서 {counts['documents']}개\n설치 위치: {target}\n\n필요한 패키지와 Chromium을 내려받고 백업을 복원합니다.\n유료 API는 호출하지 않습니다. 계속할까요?",parent=window):return 0
        print('설치 중입니다. 이 창을 닫지 마세요.',flush=True)
        result=install(Path(__file__).resolve().parent,target,backup,sys.executable)
        print('기존 PC 설치를 확인했습니다.' if result['already_installed'] else '계정·문서 복원 완료.',flush=True)
        # Secrets are not part of the database. An existing file may be copied locally,
        # never displayed, uploaded, replaced, or included in the source copy.
        if not (target/'.env').exists() and messagebox.askyesno('기존 환경설정 이전 (선택)','기존 Codespaces에서 내려받은 .env 파일이 있나요?\n있다면 선택해 비공개로 복사할 수 있습니다. 파일 내용은 표시하지 않습니다.\n\n없으면 아니요를 누르세요. 보고서 열람은 가능하지만 유료 생성 연결은 별도 이전이 필요합니다.',parent=window):
            env=filedialog.askopenfilename(parent=window,title='기존 환경설정 .env 선택',initialdir=str(Path.home()/'Downloads'),filetypes=[('환경설정 파일','*.*')])
            if env:
                if Path(env).name!='.env':raise SetupError('이름이 .env인 기존 환경설정 파일만 선택하세요. 복원된 DB는 그대로 보존했습니다.')
                with open(env,'rb') as origin,open(target/'.env','xb') as dest:shutil.copyfileobj(origin,dest)
        messagebox.showinfo('PC 설치 확인',f"프로젝트 {result['counts']['projects']}개 · 문서 {result['counts']['documents']}개 확인\n이제 PC에서 http://127.0.0.1:8795 를 엽니다. 기존 URS ID로 로그인하세요.\n\n현재는 PC 동작 확인 단계입니다. 이 실행 창을 닫으면 웹이 종료됩니다.\n부팅 자동 실행과 외부 접속 주소는 아직 설정되지 않았습니다.",parent=window)
    finally:window.destroy()
    exe=target/'.venv/Scripts/python.exe'
    return subprocess.call([str(exe),str(target/'start.py')],cwd=target)

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        # Dependency errors contain command arguments/paths, never credential contents.
        print('설치/실행을 완료하지 못했습니다:',str(error),flush=True)
        print('기존 백업은 보존했습니다. 위 오류를 알려주세요.',flush=True)
        raise SystemExit(1)
