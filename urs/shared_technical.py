"""Approved same-version technical report snapshots using the existing reader/email UI."""
import json,uuid
from datetime import datetime,timezone
from urs.workflow import Blocked
from urs.workspace import AccessDenied
from urs.account_admin import can_confirm_db
KEYS=('document','name','revision','analysis_record','analysis_body','completed','fingerprint','question_fingerprint','questions','page_count','html_sha256')

def matching(w,owner,source,report_sha256,strict=False):
 from urs.unified_technical import saved_data
 try:
  if source.get('kind')!='stored':raise Blocked('프로그램 저장 보고서의 연결 정보가 없습니다.')
  data=saved_data(w,owner,source['document'],revision=source['revision'])
  if data['revision']!=source['revision'] or data['html_sha256']!=report_sha256:raise Blocked('공유한 URS와 저장 보고서의 버전 또는 파일 지문이 다릅니다. 다른 결과로 바꾸지 않았습니다.')
  if not data['completed']:
   record=data.get('analysis_record') or {}
   reason=record.get('reason') or '해당 버전에 저장된 기술분석 결과가 없습니다.'
   raise Blocked('공유 보고서 버전 '+str(source['revision'])+' 연결 불가: '+reason+' 기술분석을 자동 실행하지 않았습니다.')
 except Blocked:
  if strict:raise
  return None
 result={k:data[k] for k in KEYS};payload=json.dumps(result,ensure_ascii=False).encode()
 if len(payload)>10*1024*1024:raise Blocked('기술분석 결과가 공유 저장 한도를 넘습니다.')
 return payload

def store(db,identifier,payload,actor):
 from urs.publications import sha,now
 if payload is None:return
 db.execute('INSERT OR IGNORE INTO publication_technical VALUES(?,?,?,?,?)',(identifier,payload,sha(payload),actor,now()))

def link(w,owner,identifier,request):
 from urs import publications as pub
 if not isinstance(request,dict) or request!={'confirmed':True} or request['confirmed'] is not True:raise ValueError('공유할 기술분석 결과 연결을 확인하세요.')
 row=pub.get(w,owner,identifier)
 with w.workflow.connect() as db:
  if not can_confirm_db(db,owner):raise AccessDenied('게시된 기술분석 연결은 관리자와 지정 관계자만 할 수 있습니다.')
  if db.execute('SELECT 1 FROM publication_technical WHERE publication=?',(identifier,)).fetchone():return {'linked':True}
 payload=matching(w,row['owner'],row['source'],row['report_sha256'],strict=True)
 if payload is None:raise Blocked('이 공유 URS와 같은 저장 버전의 기술분석 결과를 확인하지 못했습니다. 다른 버전으로 연결하거나 분석을 다시 실행하지 않았습니다.')
 with w.workflow.connect() as db:
  pub.require_user(db,owner)
  if not can_confirm_db(db,owner) or pub.is_removed(db,identifier):raise AccessDenied('연결 권한 또는 공유 문서 상태가 변경됐습니다.')
  exists=db.execute('SELECT 1 FROM publication_technical WHERE publication=?',(identifier,)).fetchone()
  if not exists:
   store(db,identifier,payload,owner)
   db.execute('INSERT INTO publication_events(publication,actor,action,note,created) VALUES(?,?,?,?,?)',(identifier,owner,'technical_linked','같은 보고서 버전의 저장 기술분석 결과 연결',pub.now()))
 return {'linked':True}

def data(w,owner,identifier):
 from urs import publications as pub
 row=pub.get(w,owner,identifier)
 with w.workflow.connect() as db:
  snap=db.execute('SELECT * FROM publication_technical WHERE publication=?',(identifier,)).fetchone()
  if not snap:raise Blocked('연결된 기술분석 결과가 없습니다. 새 분석은 실행하지 않았습니다.')
  payload=bytes(snap['payload'])
  if pub.sha(payload)!=snap['sha256']:raise Blocked('공유 기술분석 결과의 지문이 일치하지 않습니다.')
  result=json.loads(payload)
  if result['revision']!=row['source'].get('revision') or result['html_sha256']!=row['report_sha256']:raise Blocked('공유 보고서 버전과 기술분석 결과가 다릅니다.')
  caches=db.execute('SELECT payload FROM publication_email WHERE publication=? ORDER BY rowid',(identifier,)).fetchall()
 from urs.email_translation import attach
 attach(w,result)  # Reuse exact-source existing English; never bill again just to open a shared view.
 for cache in caches:
  record=json.loads(cache['payload'])
  if record['source']!=result['question_fingerprint']:continue
  for q in result['questions']:
   if q['key'] in record['questions']:q['email_en']=record['questions'][q['key']]
 return result

def render(w,owner,identifier):
 from urs.unified_technical import document
 return document(data(w,owner,identifier),publication=identifier)

def save_translation(w,owner,identifier,record):
 from urs import publications as pub
 pub.get(w,owner,identifier)
 with w.workflow.connect() as db:
  pub.require_user(db,owner)
  if pub.is_removed(db,identifier):raise AccessDenied('삭제된 공유 문서입니다.')
  db.execute('INSERT INTO publication_email VALUES(?,?,?)',(uuid.uuid4().hex,identifier,json.dumps(record,ensure_ascii=False).encode()))
