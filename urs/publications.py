"""Immutable submitted document pairs, human publication decisions and logged-in library."""
import base64,hashlib,io,json,re,uuid
from pathlib import PurePosixPath
from datetime import datetime,timezone
from html import escape
from pypdf import PdfReader
from urs.workspace import AccessDenied
from urs.workflow import Blocked
from urs.account_admin import can_confirm_db
MAX_FILE=10*1024*1024
class PublicationInputError(ValueError):pass

def schema(db):
 db.executescript('''
 CREATE TABLE IF NOT EXISTS publications(
 id TEXT PRIMARY KEY,owner TEXT NOT NULL,title TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','approved','rejected')),
 created TEXT NOT NULL,decided TEXT,decided_by TEXT,note TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,
 report_name TEXT NOT NULL,report_mime TEXT NOT NULL,report_payload BLOB NOT NULL,report_sha256 TEXT NOT NULL,
 analysis_name TEXT NOT NULL,analysis_mime TEXT NOT NULL,analysis_payload BLOB NOT NULL,analysis_sha256 TEXT NOT NULL,
 request_id TEXT NOT NULL,request_fingerprint TEXT NOT NULL,UNIQUE(owner,request_id));
 CREATE TABLE IF NOT EXISTS publication_technical(publication TEXT PRIMARY KEY,payload BLOB NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS publication_email(id TEXT PRIMARY KEY,publication TEXT NOT NULL,payload BLOB NOT NULL);
 CREATE TRIGGER IF NOT EXISTS publication_technical_keep_update BEFORE UPDATE ON publication_technical BEGIN SELECT RAISE(ABORT,'technical snapshot is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_technical_keep_delete BEFORE DELETE ON publication_technical BEGIN SELECT RAISE(ABORT,'technical snapshot is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_email_keep_update BEFORE UPDATE ON publication_email BEGIN SELECT RAISE(ABORT,'email translation audit is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_email_keep_delete BEFORE DELETE ON publication_email BEGIN SELECT RAISE(ABORT,'email translation audit is immutable'); END;
 CREATE TABLE IF NOT EXISTS publication_removed(publication TEXT PRIMARY KEY,actor TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TRIGGER IF NOT EXISTS publication_removed_keep_update BEFORE UPDATE ON publication_removed BEGIN SELECT RAISE(ABORT,'removal history is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_removed_keep_delete BEFORE DELETE ON publication_removed BEGIN SELECT RAISE(ABORT,'removal history is immutable'); END;
 CREATE TABLE IF NOT EXISTS publication_seen(publication TEXT NOT NULL,username TEXT NOT NULL,seen TEXT NOT NULL,PRIMARY KEY(publication,username));
 CREATE TABLE IF NOT EXISTS publication_events(id INTEGER PRIMARY KEY,publication TEXT NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,note TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS publication_notice_baseline(singleton INTEGER PRIMARY KEY CHECK(singleton=1),last_event INTEGER NOT NULL);
 INSERT OR IGNORE INTO publication_notice_baseline VALUES(1,(SELECT COALESCE(MAX(id),0) FROM publication_events));
 CREATE INDEX IF NOT EXISTS publication_seen_user ON publication_seen(username,publication);
 CREATE TRIGGER IF NOT EXISTS publication_bytes_immutable BEFORE UPDATE OF owner,title,created,source,report_name,report_mime,report_payload,report_sha256,analysis_name,analysis_mime,analysis_payload,analysis_sha256,request_id,request_fingerprint ON publications BEGIN SELECT RAISE(ABORT,'submitted documents are immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_keep BEFORE DELETE ON publications BEGIN SELECT RAISE(ABORT,'publication history is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_event_keep_update BEFORE UPDATE ON publication_events BEGIN SELECT RAISE(ABORT,'publication audit is immutable'); END;
 CREATE TRIGGER IF NOT EXISTS publication_event_keep_delete BEFORE DELETE ON publication_events BEGIN SELECT RAISE(ABORT,'publication audit is immutable'); END;
 ''')
def now():return datetime.now(timezone.utc).isoformat()
def sha(value):return hashlib.sha256(value).hexdigest()
def summary(row):
 return {k:row[k] for k in ('id','owner','title','state','created','decided','decided_by','note','report_name','report_mime','report_sha256','analysis_name','analysis_mime','analysis_sha256')}|{'source':json.loads(row['source'])}
COLUMNS='id,owner,title,state,created,decided,decided_by,note,source,report_name,report_mime,report_sha256,analysis_name,analysis_mime,analysis_sha256'
def require_user(db,owner):
 if not db.execute('SELECT 1 FROM users WHERE name=?',(owner,)).fetchone() or db.execute('SELECT 1 FROM account_deleted WHERE username=?',(owner,)).fetchone():raise AccessDenied('로그인이 필요합니다.')
def listing(w,owner):
 with w.workflow.connect() as db:
  require_user(db,owner);reviewer=can_confirm_db(db,owner)
  rows=db.execute('SELECT '+COLUMNS+' FROM publications '+('' if reviewer else "WHERE state='approved' OR owner=? ")+'ORDER BY created DESC,id DESC',() if reviewer else (owner,)).fetchall()
  removed={r['publication'] for r in db.execute('SELECT publication FROM publication_removed')}
  rows=[r for r in rows if r['id'] not in removed]
  seen={r['publication'] for r in db.execute('SELECT publication FROM publication_seen WHERE username=?',(owner,)).fetchall()}
  fresh={r['publication'] for r in db.execute("SELECT publication FROM publication_events WHERE action='approved' AND id>(SELECT last_event FROM publication_notice_baseline WHERE singleton=1)").fetchall()}
  snapshots={r['publication'] for r in db.execute('SELECT publication FROM publication_technical')}
  from urs.account_admin import display_name_db
  items=[summary(r)|{'owner_label':display_name_db(db,r['owner'],True),'is_mine':r['owner']==owner,'has_technical':r['id'] in snapshots,'can_link_technical':reviewer and r['id'] not in snapshots and json.loads(r['source']).get('kind')=='stored','is_new':r['state']=='approved' and r['id'] in fresh and r['id'] not in seen} for r in rows]
  return {'can_confirm':reviewer,'can_delete':reviewer,'items':items,'new_count':sum(r['is_new'] for r in items)}
def get(w,owner,identifier):
 with w.workflow.connect() as db:
  require_user(db,owner);row=db.execute('SELECT '+COLUMNS+' FROM publications WHERE id=?',(identifier,)).fetchone()
  if not row or is_removed(db,identifier) or not(row['state']=='approved' or row['owner']==owner or can_confirm_db(db,owner)):raise AccessDenied('이 제출 문서를 열람할 수 없습니다.')
  from urs.account_admin import display_name_db
  result=summary(row);result['owner_label']=display_name_db(db,row['owner'],True);result['is_mine']=row['owner']==owner;result['has_technical']=bool(db.execute('SELECT 1 FROM publication_technical WHERE publication=?',(identifier,)).fetchone());result['is_new']=row['state']=='approved' and bool(db.execute("SELECT 1 FROM publication_events WHERE publication=? AND action='approved' AND id>(SELECT last_event FROM publication_notice_baseline WHERE singleton=1)",(identifier,)).fetchone()) and not bool(db.execute('SELECT 1 FROM publication_seen WHERE publication=? AND username=?',(identifier,owner)).fetchone());result['can_delete']=can_confirm_db(db,owner);result['can_decide']=can_confirm_db(db,owner) and row['state']=='pending'
  result['history']=[dict(r)|{'actor_label':display_name_db(db,r['actor'],True)} for r in db.execute('SELECT actor,action,note,created FROM publication_events WHERE publication=? ORDER BY id',(identifier,)).fetchall()]
  return result

def mark_seen(w,owner,identifier):
 with w.workflow.connect() as db:
  require_user(db,owner)
  row=db.execute('SELECT state FROM publications WHERE id=?',(identifier,)).fetchone()
  if not row or is_removed(db,identifier) or row['state']!='approved':raise AccessDenied('이 공유 문서의 새 문서 표시를 처리할 수 없습니다.')
  db.execute('INSERT OR IGNORE INTO publication_seen VALUES(?,?,?)',(identifier,owner,now()))
  remaining=db.execute("SELECT COUNT(*) FROM publications p WHERE state='approved' AND NOT EXISTS(SELECT 1 FROM publication_removed d WHERE d.publication=p.id) AND EXISTS(SELECT 1 FROM publication_events e WHERE e.publication=p.id AND e.action='approved' AND e.id>(SELECT last_event FROM publication_notice_baseline WHERE singleton=1)) AND NOT EXISTS(SELECT 1 FROM publication_seen s WHERE s.publication=p.id AND s.username=?)",(owner,)).fetchone()[0]
  return {'seen':True,'new_count':remaining}

def is_removed(db,identifier):
 return bool(db.execute('SELECT 1 FROM publication_removed WHERE publication=?',(identifier,)).fetchone())

def remove(w,owner,identifier,request):
 with w.workflow.connect() as db:
  require_user(db,owner)
  if not can_confirm_db(db,owner):raise AccessDenied('공유 문서 삭제는 관리자와 지정 관계자만 할 수 있습니다.')
  if not isinstance(request,dict) or set(request)!={'confirmed'} or request['confirmed'] is not True:raise PublicationInputError('삭제할 문서를 확인해 주세요.')
  if not db.execute('SELECT 1 FROM publications WHERE id=?',(identifier,)).fetchone():raise Blocked('제출 문서가 없습니다.')
  if not is_removed(db,identifier):
   stamp=now();db.execute('INSERT INTO publication_removed VALUES(?,?,?)',(identifier,owner,stamp))
   db.execute('INSERT INTO publication_events(publication,actor,action,note,created) VALUES(?,?,?,?,?)',(identifier,owner,'removed','공유 문서 삭제',stamp))
 return {'removed':True,'id':identifier}

def file(w,owner,identifier,kind):
 if kind not in ('report','analysis'):raise PublicationInputError('문서 종류를 확인하세요.')
 with w.workflow.connect() as db:
  require_user(db,owner);row=db.execute('SELECT * FROM publications WHERE id=?',(identifier,)).fetchone()
  if not row or is_removed(db,identifier) or not(row['state']=='approved' or row['owner']==owner or can_confirm_db(db,owner)):raise AccessDenied('이 제출 문서를 열람할 수 없습니다.')
  if not row[kind+'_name']:raise AccessDenied('이 제출에는 해당 문서가 없습니다.')
  payload=bytes(row[kind+'_payload'])
  if sha(payload)!=row[kind+'_sha256']:raise Blocked('저장 문서의 파일 지문이 일치하지 않습니다. 관리자에게 확인하세요.')
  return {'payload':payload,'name':row[kind+'_name'],'mime':row[kind+'_mime']}

def validate_file(value):
 if not isinstance(value,dict) or set(value)!={'name','content'} or not isinstance(value['name'],str) or not isinstance(value['content'],str):raise PublicationInputError('문서 파일 이름과 데이터를 확인하세요.')
 name=value['name'].strip()
 if not name or len(name)>200 or '/' in name or '\\' in name or any(ord(c)<32 for c in name):raise PublicationInputError('파일 이름을 확인하세요.')
 try:payload=base64.b64decode(value['content'],validate=True)
 except ValueError:raise PublicationInputError('파일 데이터를 읽을 수 없습니다.') from None
 if not 0<len(payload)<=MAX_FILE:raise PublicationInputError('문서는 파일당 10MB 이하로 올려 주세요.')
 suffix=PurePosixPath(name).suffix.lower()
 if suffix=='.pdf':
  try:
   if not payload.startswith(b'%PDF-'):raise ValueError()
   reader=PdfReader(io.BytesIO(payload));pages=len(reader.pages)
   if not 1<=pages<=1000:raise ValueError()
  except Exception:raise PublicationInputError('열 수 있는 PDF 파일을 선택하세요.') from None
  mime='application/pdf'
 elif suffix in ('.html','.htm'):
  try:text=payload.decode('utf-8-sig')
  except UnicodeError:raise PublicationInputError('HTML은 UTF-8 형식으로 저장해 주세요.') from None
  if not re.search(r'<html\b',text,re.I) or not re.search(r'</html\s*>',text,re.I):raise PublicationInputError('전체 HTML 문서 파일을 선택하세요.')
  mime='text/html; charset=utf-8'
 else:raise PublicationInputError('HTML 또는 PDF 파일을 선택하세요.')
 return {'name':name,'mime':mime,'payload':payload,'sha256':sha(payload)}

def candidate(w,owner,document):
 from urs.unified_technical import saved_data
 from urs.technical_analysis import contents
 from urs.unified_technical import analysis_view
 data=saved_data(w,owner,document)
 if not data['analysis_used'] or data['analysis_body'] is None:raise Blocked('이 보고서 버전에는 저장된 기술분석 결과가 없습니다. 두 문서를 직접 올리거나 저장된 결과가 있는 문서를 선택하세요.')
 # A read-only export of recorded prose; no enter(), approval or AI generation.
 body=contents(analysis_view(data['analysis_body']),data['page_count'],None)
 for i,q in enumerate(data['questions'],1):
  body+='<section><h3>'+str(i)+'. '+escape(q['title'])+'</h3><p>'+escape(q['question'])+'</p>'
  if q['pages']:body+='<p>원문 '+escape('·'.join(map(str,q['pages'])))+'쪽</p>'
  if q['reason']:body+='<p>'+escape(q['reason'])+'</p>'
  for detail in q['details']:body+='<p><strong>'+escape(detail['label'])+'</strong> '+escape(detail['text'])+'</p>'
  if q.get('source_en'):body+='<blockquote>'+escape(q['source_en'])+'</blockquote>'
  if q.get('note'):
   note=q['note'];label={'waiting':'답변 대기','answered':'답변 기록됨','internal_checked':'내부 검토 기록됨'}.get(note.get('state'),'상태 미기록')
   body+='<p><strong>'+escape(label)+'</strong> · '+escape(str(note.get('owner','')))+' · '+escape(str(note.get('created','')))+'</p><p>'+escape(note['note'])+'</p>'
  for note in q.get('older_notes',[]):body+='<p><strong>이전 자료의 메모 · 현재 답변으로 자동 적용하지 않음</strong> '+escape(note['note'])+'</p>'
 css=(__import__('pathlib').Path(__file__).resolve().parents[1]/'static/technical-report.css').read_text()
 html=('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>기술분석 보고서</title><style>'+css+'\nbody{margin:0;background:#f4f6f8}article{max-width:210mm;margin:20px auto;padding:32px;background:white;font:16px/1.9 sans-serif;overflow-wrap:anywhere}p{white-space:pre-line;margin:18px 0}@page{size:A4;margin:16mm}@media print{body{background:white}article{margin:0;padding:0}}</style></head><body><article><h1>'+escape(data['name'])+' · 기술분석</h1><p>보고서 버전 '+str(data['revision'])+' · 저장된 AI 판정 '+escape(str(data['analysis_record'].get('status') or '미기록'))+'</p>'+body+'</article></body></html>').encode()
 files={'report':{'name':'report.html','mime':'text/html; charset=utf-8','payload':data['html'],'sha256':sha(data['html'])},'analysis':{'name':'technical-analysis.html','mime':'text/html; charset=utf-8','payload':html,'sha256':sha(html)}}
 if any(len(f['payload'])>MAX_FILE for f in files.values()):raise Blocked('저장 문서가 파일당 10MB를 넘습니다. 관리자에게 확인하세요.')
 source={'kind':'stored','document':document,'document_name':data['name'],'revision':data['revision'],'analysis_record':data['analysis_record'],'workflow_approved':bool(w.status(owner,document).get('approved'))}
 return {'title':data['name'],'source':source,'report_sha256':files['report']['sha256'],'analysis_sha256':files['analysis']['sha256'],'files':files}

def report_candidate(w,owner,document):
 # Only read the current stored employee HTML; no technical-analysis prerequisite or AI call.
 original=w.original(owner,document)
 selected=w.report_availability(owner,document)['selected']
 if not selected:raise Blocked('정상 저장된 보고서가 없습니다.')
 if selected.get('integrity')!='verified':raise Blocked('저장 보고서의 무결성을 확인할 수 없습니다.')
 revision=selected['revision'];payload=w.report_html(owner,document,revision=revision)
 if not payload or len(payload)>MAX_FILE:raise Blocked('저장 보고서가 없거나 10MB를 넘습니다.')
 name=original['name']
 source={'kind':'stored','document':document,'document_name':name,'revision':revision,'workflow_approved':bool(w.status(owner,document).get('approved'))}
 file={'name':'report.html','mime':'text/html; charset=utf-8','payload':payload,'sha256':sha(payload)}
 return {'title':name,'source':source,'report_sha256':file['sha256'],'files':{'report':file}}

def candidates(w,owner):
 return [{'document':d['id'],'name':d['name']} for p in w.projects(owner) for d in w.documents(owner,p['id'])]

def submit(w,owner,request):
 if not isinstance(request,dict) or request.get('mode') not in ('upload','stored'):raise PublicationInputError('제출 방법을 선택하세요.')
 required={'title','mode','request_id'}|({'report'} if request['mode']=='upload' else {'document','report_sha256'})
 legacy='analysis' if request['mode']=='upload' else 'analysis_sha256'
 if set(request) not in (required,required|{legacy}):raise PublicationInputError('번역 URS와 제출 내용을 확인하세요.')
 title=request['title'];token=request['request_id'];fingerprint=sha(json.dumps(request,sort_keys=True,ensure_ascii=False).encode())
 if not isinstance(title,str) or not title.strip() or len(title)>200 or any(ord(c)<32 for c in title):raise PublicationInputError('문서 제목은 1~200자로 입력하세요.')
 if not isinstance(token,str) or not re.fullmatch(r'[a-f0-9-]{32,36}',token):raise PublicationInputError('제출 요청 번호를 확인하세요.')
 with w.workflow.connect() as db:
  require_user(db,owner);old=db.execute('SELECT '+COLUMNS+',request_fingerprint FROM publications WHERE owner=? AND request_id=?',(owner,token)).fetchone()
  if old:
   if old['request_fingerprint']!=fingerprint:raise Blocked('이미 저장된 제출 요청입니다. 문서를 바꾸려면 새 제출 창을 여세요.')
   if is_removed(db,old['id']):raise Blocked('삭제된 제출 요청입니다. 새 제출 창에서 다시 제출하세요.')
   return summary(old)
 if request['mode']=='upload':
  files={k:validate_file(request[k]) for k in ('report','analysis') if k in request};source={'kind':'upload','workflow_approved':None}
 else:
  data=(candidate if 'analysis_sha256' in request else report_candidate)(w,owner,request['document'])
  if any(request[k+'_sha256']!=data[k+'_sha256'] for k in ('report','analysis') if k+'_sha256' in request):raise Blocked('선택한 저장 결과가 변경됐습니다. 다시 확인한 뒤 제출하세요.')
  files=data['files'];source=data['source']
 from urs.shared_technical import matching,store
 technical=matching(w,owner,source,files['report']['sha256'])
 files.setdefault('analysis',{'name':'','mime':'','payload':b'','sha256':sha(b'')})
 identifier=uuid.uuid4().hex;created=now();values=[identifier,owner,title.strip(),'pending',created,json.dumps(source,ensure_ascii=False)]
 for k in ('report','analysis'):values.extend(files[k][f] for f in ('name','mime','payload','sha256'))
 values.extend([token,fingerprint])
 with w.workflow.connect() as db:
  require_user(db,owner)
  old=db.execute('SELECT '+COLUMNS+',request_fingerprint FROM publications WHERE owner=? AND request_id=?',(owner,token)).fetchone()
  if old:
   if old['request_fingerprint']!=fingerprint:raise Blocked('이미 저장된 제출 요청입니다. 문서를 바꾸려면 새 제출 창을 여세요.')
   if is_removed(db,old['id']):raise Blocked('삭제된 제출 요청입니다. 새 제출 창에서 다시 제출하세요.')
   return summary(old)
  db.execute('INSERT INTO publications(id,owner,title,state,created,source,report_name,report_mime,report_payload,report_sha256,analysis_name,analysis_mime,analysis_payload,analysis_sha256,request_id,request_fingerprint) VALUES('+','.join('?'*16)+')',values)
  db.execute('INSERT INTO publication_events(publication,actor,action,note,created) VALUES(?,?,?,?,?)',(identifier,owner,'submitted','',created))
  store(db,identifier,technical,owner)
 return get(w,owner,identifier)

def decide(w,owner,identifier,request):
 with w.workflow.connect() as db:
  require_user(db,owner)
  if not can_confirm_db(db,owner):raise AccessDenied('이 문서의 게시 승인을 처리할 수 없습니다.')
  if not isinstance(request,dict) or set(request)!={'decision','note','reviewed'} or request['decision'] not in ('approve','reject') or request['reviewed'] is not True or not isinstance(request['note'],str) or len(request['note'])>4000:raise PublicationInputError('번역 URS 확인 표시와 결정 내용을 확인하세요.')
  if request['decision']=='reject' and not request['note'].strip():raise PublicationInputError('수정이 필요한 내용을 입력하세요.')
  row=db.execute('SELECT * FROM publications WHERE id=?',(identifier,)).fetchone()
  if not row or is_removed(db,identifier):raise Blocked('제출 문서가 없거나 삭제됐습니다.')
  state='approved' if request['decision']=='approve' else 'rejected'
  if row['state']==state:return {'saved':True,'state':state}
  if row['state']!='pending':raise Blocked('이미 처리된 제출입니다. 기존 결정은 변경하지 않았습니다.')
  if any(sha(bytes(row[k+'_payload']))!=row[k+'_sha256'] for k in ('report','analysis')):raise Blocked('제출 문서의 파일 지문이 달라 승인하지 않았습니다.')
  stamp=now();note=request['note'].strip();db.execute('UPDATE publications SET state=?,decided=?,decided_by=?,note=? WHERE id=?',(state,stamp,owner,note,identifier))
  db.execute('INSERT INTO publication_events(publication,actor,action,note,created) VALUES(?,?,?,?,?)',(identifier,owner,state,note,stamp))
  if state=='approved':db.execute('INSERT OR IGNORE INTO publication_seen VALUES(?,?,?)',(identifier,owner,stamp))
 return {'saved':True,'state':state}
