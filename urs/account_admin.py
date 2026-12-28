"""One operator-designated account may create employees; no public signup or roles API."""
import secrets
from datetime import datetime,timezone
from urs.workspace import AccessDenied
from urs.workflow import Blocked

class AccountInputError(ValueError):
    pass

def schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS account_admin(
      singleton INTEGER PRIMARY KEY CHECK(singleton=1), username TEXT NOT NULL REFERENCES users(name));
    CREATE TABLE IF NOT EXISTS account_admin_events(
      id INTEGER PRIMARY KEY, actor TEXT NOT NULL, subject TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL);
    ''')

def allowed_db(db,owner):
    row=db.execute('SELECT username FROM account_admin WHERE singleton=1').fetchone()
    return bool(row and row['username']==owner)

def allowed(w,owner):
    with w.workflow.connect() as db:return allowed_db(db,owner)

def designate(w,username):
    """Local operator CLI only. Never exposed through an authenticated web route."""
    if not isinstance(username,str) or not username.strip():raise AccountInputError('관리자로 지정할 기존 직원 ID를 입력하세요.')
    username=username.strip()
    with w.workflow.connect() as db:
        if not db.execute('SELECT 1 FROM users WHERE name=?',(username,)).fetchone():raise AccountInputError('등록된 직원 ID가 아닙니다. 기존 로그인 ID를 확인하세요.')
        if allowed_db(db,username):return
        db.execute('INSERT INTO account_admin VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET username=excluded.username',(username,))
        db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',('local-operator',username,'designated',datetime.now(timezone.utc).isoformat()))

def create(w,owner,request):
    # Authorize before validation and hashing; actor/role can never come from JSON.
    if not allowed(w,owner):raise AccessDenied('직원 계정은 지정된 관리자만 만들 수 있습니다.')
    if not isinstance(request,dict) or set(request)!={'username','password','password_confirm'}:raise AccountInputError('직원 ID와 비밀번호·비밀번호 확인만 입력하세요.')
    name=request['username'];password=request['password']
    if not isinstance(name,str) or not name.strip() or len(name)>80 or any(ord(c)<32 or ord(c)==127 for c in name):raise AccountInputError('직원 ID는 1~80자의 일반 문자로 입력하세요.')
    name=name.strip()
    if not isinstance(password,str) or not 12<=len(password)<=256:raise AccountInputError('비밀번호는 12~256자로 입력하세요.')
    if not isinstance(request['password_confirm'],str) or not secrets.compare_digest(password.encode(),request['password_confirm'].encode()):raise AccountInputError('비밀번호 확인이 일치하지 않습니다.')
    salt=secrets.token_bytes(16);digest=w._password(password,salt)
    with w.workflow.connect() as db:
        if not allowed_db(db,owner):raise AccessDenied('계정 생성 권한이 변경됐습니다. 관리자에게 확인하세요.')
        if db.execute('SELECT 1 FROM users WHERE name=?',(name,)).fetchone():raise Blocked('이미 사용 중인 직원 ID입니다. 다른 ID를 입력하세요. 기존 계정은 변경하지 않았습니다.')
        db.execute('INSERT INTO users VALUES(?,?,?)',(name,salt,digest))
        db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',(owner,name,'created',datetime.now(timezone.utc).isoformat()))
    return {'username':name,'created':True,'can_create_accounts':False}
