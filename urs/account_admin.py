"""One operator-designated account may create employees; no public signup or roles API."""
import secrets,uuid
from datetime import datetime,timezone
from urs.workspace import AccessDenied
from urs.workflow import Blocked

class AccountInputError(ValueError):
    pass

def schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS account_admin(
      singleton INTEGER PRIMARY KEY CHECK(singleton=1), username TEXT NOT NULL REFERENCES users(name));
    CREATE TABLE IF NOT EXISTS account_login_alias(login TEXT PRIMARY KEY,account TEXT UNIQUE NOT NULL REFERENCES users(name));
    CREATE TABLE IF NOT EXISTS account_labels(account TEXT PRIMARY KEY REFERENCES users(name),login TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS account_deleted(username TEXT PRIMARY KEY REFERENCES users(name),actor TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS account_confirmers(username TEXT PRIMARY KEY REFERENCES users(name));
    CREATE TABLE IF NOT EXISTS account_admin_events(
      id INTEGER PRIMARY KEY, actor TEXT NOT NULL, subject TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL);
    ''')

def resolve_login(db,login):
    row=db.execute('SELECT account FROM account_login_alias WHERE login=?',(login,)).fetchone()
    if row:return row['account']
    # Replacement identities are not alternative public login IDs.
    row=db.execute('SELECT name FROM users WHERE name=? AND NOT EXISTS(SELECT 1 FROM account_labels WHERE account=users.name)',(login,)).fetchone()
    return row['name'] if row else None

def display_name_db(db,account,mark_deleted=False):
    row=db.execute('SELECT login FROM account_labels WHERE account=?',(account,)).fetchone()
    label=row['login'] if row else account
    if mark_deleted and db.execute('SELECT 1 FROM account_deleted WHERE username=?',(account,)).fetchone():label+=' (삭제된 계정)'
    return label

def display_name(w,account):
    with w.workflow.connect() as db:return display_name_db(db,account)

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
        username=resolve_login(db,username)
        if not username or db.execute('SELECT 1 FROM account_deleted WHERE username=?',(username,)).fetchone():raise AccountInputError('활성 직원 ID를 확인하세요.')
        if allowed_db(db,username):return
        db.execute('INSERT INTO account_admin VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET username=excluded.username',(username,))
        db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',('local-operator',username,'designated',datetime.now(timezone.utc).isoformat()))

def create(w,owner,request):
    # Authorize before validation and hashing; actor/role can never come from JSON.
    if not allowed(w,owner):raise AccessDenied('직원 계정은 지정된 관리자만 만들 수 있습니다.')
    if not isinstance(request,dict) or set(request) not in ({'username','password','password_confirm'},{'username','password','password_confirm','role'}):raise AccountInputError('직원 ID와 비밀번호·비밀번호 확인만 입력하세요.')
    role=request.get('role','user')
    if role not in ('user','reviewer'):raise AccountInputError('새 계정 권한은 유저 또는 관계자로 선택하세요.')
    name=request['username'];password=request['password']
    if not isinstance(name,str) or not name.strip() or len(name)>80 or any(ord(c)<32 or ord(c)==127 for c in name):raise AccountInputError('직원 ID는 1~80자의 일반 문자로 입력하세요.')
    name=name.strip()
    if not isinstance(password,str) or not 12<=len(password)<=256:raise AccountInputError('비밀번호는 12~256자로 입력하세요.')
    if not isinstance(request['password_confirm'],str) or not secrets.compare_digest(password.encode(),request['password_confirm'].encode()):raise AccountInputError('비밀번호 확인이 일치하지 않습니다.')
    salt=secrets.token_bytes(16);digest=w._password(password,salt)
    with w.workflow.connect() as db:
        if not allowed_db(db,owner):raise AccessDenied('계정 생성 권한이 변경됐습니다. 관리자에게 확인하세요.')
        existing=resolve_login(db,name)
        if existing and not db.execute('SELECT 1 FROM account_deleted WHERE username=?',(existing,)).fetchone():raise Blocked('이미 사용 중인 직원 ID입니다. 다른 ID를 입력하세요. 기존 계정은 변경하지 않았습니다.')
        if not existing and db.execute('SELECT 1 FROM users WHERE name=?',(name,)).fetchone():raise Blocked('사용할 수 없는 직원 ID입니다. 다른 ID를 입력하세요.')
        account='urs-account-'+uuid.uuid4().hex if existing else name
        db.execute('INSERT INTO users VALUES(?,?,?)',(account,salt,digest))
        if existing:
            db.execute('INSERT INTO account_labels VALUES(?,?)',(account,name))
            db.execute('INSERT INTO account_login_alias VALUES(?,?) ON CONFLICT(login) DO UPDATE SET account=excluded.account',(name,account))
        db.execute('DELETE FROM attempts WHERE name=?',(name,))
        if role=='reviewer':db.execute('INSERT INTO account_confirmers VALUES(?)',(account,))
        db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',(owner,account,'recreated' if existing else 'created',datetime.now(timezone.utc).isoformat()))
    return {'username':name,'created':True,'can_create_accounts':False}

def settings_owner(db,owner):
    """Administrator-owned active configuration; old per-user rows remain historical."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='account_admin'").fetchone():return owner
    row=db.execute('SELECT username FROM account_admin WHERE singleton=1').fetchone()
    return row['username'] if row else owner

def can_confirm_db(db,owner):
    if db.execute('SELECT 1 FROM account_deleted WHERE username=?',(owner,)).fetchone():return False
    return allowed_db(db,owner) or bool(db.execute('SELECT 1 FROM account_confirmers WHERE username=?',(owner,)).fetchone())

def can_confirm(w,owner):
    with w.workflow.connect() as db:return can_confirm_db(db,owner)

def account_access(w,owner):
    with w.workflow.connect() as db:
        if not allowed_db(db,owner):raise AccessDenied('이 작업은 관리자만 사용할 수 있습니다.')
        return [{'username':display_name_db(db,r['name']),'account_ref':r['name'],'role':'admin' if allowed_db(db,r['name']) else 'reviewer' if can_confirm_db(db,r['name']) else 'user'} for r in db.execute('SELECT name FROM users WHERE NOT EXISTS(SELECT 1 FROM account_deleted WHERE username=users.name) ORDER BY name').fetchall()]

def check_account_ref(target,request):
    if ('account_ref' in request and request['account_ref']!=target) or (target!=request['username'] and 'account_ref' not in request):
        raise Blocked('계정이 삭제 후 다시 생성됐습니다. 계정 목록을 새로 열고 현재 계정을 확인하세요.')

def set_access(w,owner,request):
    with w.workflow.connect() as db:
        if not allowed_db(db,owner):raise AccessDenied('이 작업은 관리자만 사용할 수 있습니다.')
        if not isinstance(request,dict) or set(request) not in ({'username','role'},{'username','role','account_ref'}) or not isinstance(request['username'],str) or request['role'] not in ('user','reviewer'):raise AccountInputError('직원 ID와 권한을 확인하세요.')
        target=resolve_login(db,request['username'])
        if db.execute('SELECT 1 FROM account_deleted WHERE username=?',(target,)).fetchone():raise AccountInputError('삭제된 계정입니다.')
        if not db.execute('SELECT 1 FROM users WHERE name=?',(target,)).fetchone():raise AccountInputError('등록된 직원이 아닙니다.')
        check_account_ref(target,request)
        if allowed_db(db,target):raise AccountInputError('관리자 계정의 권한은 이 화면에서 변경하지 않습니다.')
        before=can_confirm_db(db,target);after=request['role']=='reviewer'
        if after:db.execute('INSERT OR IGNORE INTO account_confirmers VALUES(?)',(target,))
        else:db.execute('DELETE FROM account_confirmers WHERE username=?',(target,))
        if before!=after:db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',(owner,target,'confirm_granted' if after else 'confirm_revoked',datetime.now(timezone.utc).isoformat()))
    return {'saved':True}


def ensure_designated(w,username):
    """Local patch setup: initialize the explicitly named owner, never replace another."""
    with w.workflow.connect() as db:
        username=resolve_login(db,username)
        if not username or db.execute('SELECT 1 FROM account_deleted WHERE username=?',(username,)).fetchone():raise AccountInputError('지정할 활성 관리자 ID를 확인하세요.')
        row=db.execute('SELECT username FROM account_admin WHERE singleton=1').fetchone()
        if row:
            if row['username']!=username:raise AccountInputError('다른 관리자가 이미 지정돼 있어 변경하지 않았습니다.')
            return
        if not db.execute('SELECT 1 FROM users WHERE name=?',(username,)).fetchone():raise AccountInputError('지정할 기존 관리자 ID를 찾지 못했습니다.')
        db.execute('INSERT INTO account_admin VALUES(1,?)',(username,))
        db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',('local-operator',username,'designated',datetime.now(timezone.utc).isoformat()))


def delete_account(w,owner,request):
    with w.workflow.connect() as db:
        if not allowed_db(db,owner):raise AccessDenied('계정 삭제는 관리자만 할 수 있습니다.')
        if not isinstance(request,dict) or set(request) not in ({'username','confirmed'},{'username','confirmed','account_ref'}) or not isinstance(request['username'],str) or request['confirmed'] is not True:raise AccountInputError('삭제할 계정을 확인하세요.')
        target=resolve_login(db,request['username'])
        if target==owner or allowed_db(db,target):raise AccountInputError('관리자 본인 계정은 삭제할 수 없습니다.')
        if not db.execute('SELECT 1 FROM users WHERE name=?',(target,)).fetchone():raise AccountInputError('등록된 직원이 아닙니다.')
        check_account_ref(target,request)
        if not db.execute('SELECT 1 FROM account_deleted WHERE username=?',(target,)).fetchone():
            stamp=datetime.now(timezone.utc).isoformat()
            db.execute('INSERT INTO account_deleted VALUES(?,?,?)',(target,owner,stamp))
            db.execute('INSERT INTO account_admin_events(actor,subject,action,created) VALUES(?,?,?,?)',(owner,target,'deleted',stamp))
        db.execute('DELETE FROM sessions WHERE name=?',(target,))
        db.execute('DELETE FROM account_confirmers WHERE username=?',(target,))
    return {'deleted':True,'username':request['username'],'documents_preserved':True}
