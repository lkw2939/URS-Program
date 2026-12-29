"""Run the ngrok agent without recording credentials or inspecting URS requests."""
import argparse,json,os,re,socket,subprocess,sys,threading,time,urllib.request,uuid
from pathlib import Path
from urllib.parse import urlparse

def atomic(path,value):
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        for attempt in range(40):
            try:temporary.replace(path);return
            except PermissionError:
                if attempt==39:raise
                time.sleep(.05)
    finally:temporary.unlink(missing_ok=True)

def redact(text,token):return text.replace(token,'[REDACTED]') if token else text

def public_url(body):
    values=[]
    for tunnel in body.get('tunnels',[]):
        value=tunnel.get('public_url','');parsed=urlparse(value)
        if parsed.scheme=='https' and parsed.hostname and not parsed.username and parsed.path in ('','/') and not parsed.query and not parsed.fragment and any(parsed.hostname.endswith(s) for s in ('.ngrok-free.app','.ngrok-free.dev','.ngrok.app','.ngrok.dev','.ngrok.io')):
            values.append(value.rstrip('/'))
    if not values:raise ValueError('HTTPS 외부 주소가 아직 없습니다.')
    return values[0]

def protected_config(token):
    token=token.strip()
    # Accept a pasted official command by extracting its value, never executing it.
    token=re.sub(r'^ngrok(?:\.exe)?\s+config\s+add-authtoken\s+','',token,flags=re.I).strip("\"'")
    if not re.fullmatch(r'[A-Za-z0-9_-]{25,}',token) or token.startswith(('sk-','ghp_','github_pat_')):raise ValueError('ngrok의 Your Authtoken 값을 입력하세요. OpenAI 키나 Windows PIN을 입력하지 않습니다.')
    return {'version':'2','authtoken':token,'web_addr':'127.0.0.1:4049','log':'stdout','log_format':'json','log_level':'warn'}

def run(root):
    root=Path(root).resolve();config=root/'agent.json';runtime=root/'runtime';runtime.mkdir(exist_ok=True)
    secret=json.loads(config.read_text(encoding='utf-8-sig'));token=secret['authtoken'];status=runtime/'status.json'
    def state(phase,**kw):
        # No token/config content or document text in status/logs.
        atomic(status,{'phase':phase,**kw})
    with socket.socket() as sock:
        try:sock.bind(('127.0.0.1',4049))
        except OSError:state('blocked',reason='4049 확인 포트를 다른 프로그램이 사용 중입니다. 자동 종료하지 않았습니다.');return 0
    args=[str(root/'ngrok.exe'),'http','http://127.0.0.1:8795','--config',str(config),'--inspect=false']
    flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
    state('starting')
    child=subprocess.Popen(args,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,**flags)
    def collect():
        with (runtime/'agent.log').open('a',encoding='utf-8') as out:
            for raw in iter(child.stdout.readline,b''):
                line=redact(raw.decode('utf-8',errors='replace'),token)
                out.write(line);out.flush()
    reader=threading.Thread(target=collect,daemon=True);reader.start();ready=False;deadline=time.monotonic()+60
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        while child.poll() is None:
            if not ready:
                try:
                    with opener.open('http://127.0.0.1:4049/api/tunnels',timeout=2) as response:url=public_url(json.load(response))
                    state('connected',url=url,agent_pid=child.pid);ready=True
                except (OSError,ValueError,KeyError):pass
            if not ready and time.monotonic()>deadline:
                # Stop only our tunnel child, never the URS server/document jobs.
                child.terminate();child.wait(timeout=10)
                state('blocked',reason='외부 주소 발급 시간이 지났습니다. 네트워크와 계정 인증을 확인한 뒤 다시 시작하세요.');return 0
            time.sleep(1)
    finally:reader.join(timeout=3)
    if not ready:state('blocked',reason='ngrok 연결에 실패했습니다. 토큰·무료 한도·삭제되지 않은 기존 연결을 확인하세요. 로그에서는 토큰을 가립니다.');return 0
    state('disconnected',reason='외부 연결이 종료됐습니다.');return 1

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--save-config',action='store_true');a=p.parse_args()
    if a.save_config:
        config=protected_config(sys.stdin.read());atomic(Path(a.root)/'agent.json',config);print('ngrok 설정을 PC에 저장했습니다.');raise SystemExit(0)
    raise SystemExit(run(a.root))
