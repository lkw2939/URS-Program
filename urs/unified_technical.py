"""Read-only integrated stage-four report and explicit append-only customer notes."""
import json,hashlib,uuid,re
from datetime import datetime,timezone,timedelta
from html import escape as esc,unescape
from urs.workflow import Blocked
from urs.customer_questions import collect
from urs.technical_analysis import contents,technical_view,FIELDS,_METADATA,_TITLES,_ENGLISH,prose_texts

BACKGROUND={'검토배경과주요사양','검토배경','주요사양','설비개요','공정개요','개요','서론'}
def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def when(value):
 try:return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M (한국시간)')
 except (ValueError,TypeError):return str(value or '기록 일시 미확인')
def question_id(q):return digest({k:q[k] for k in ('question','pages','title','source_en','details')})
def saved_data(w,owner,document,revision=None):
 """Read recorded prose/answers without entering a workflow stage or granting approval."""
 data=collect(w,owner,document,revision=revision)
 record=data['analysis_record'];body=data['analysis_body'];data['completed']=bool(body is not None and data['analysis_used'])
 data['fingerprint']=digest({'report':data['html_sha256'],'questions':data['question_fingerprint'],'analysis':{k:record.get(k) for k in ('attempt','created','status','state','reason')} if record else None,'body':body})
 with w.workflow.connect() as db:rows=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind LIKE 'technical-question-note:%' ORDER BY rowid",(document,data['revision'])).fetchall()
 for q in data['questions']:
  q['key']=question_id(q);q['history']=[v for r in rows if (v:=json.loads(r['payload'])).get('question_key')==q['key'] and v.get('source')==data['fingerprint']];q['note']=q['history'][-1] if q['history'] else None
  q['older_notes']=[v for r in rows if (v:=json.loads(r['payload'])).get('question')==q['question'] and v.get('pages')==q['pages'] and v.get('source')!=data['fingerprint']]
 from urs.email_translation import attach
 attach(w,data)
 return data

def load(w,owner,document):
 data=saved_data(w,owner,document)
 from urs.flow import enter
 data['flow']=enter(w,owner,document,3,data['revision'])
 return data

def save_note(w,owner,document,request):
 data=load(w,owner,document)
 if request.get('revision')!=data['revision'] or request.get('source')!=data['fingerprint']:raise Blocked('보고서나 분석 자료가 바뀌었습니다. 새로 확인한 뒤 메모를 저장하세요.')
 q=next((q for q in data['questions'] if q['key']==request.get('question_key')),None)
 if q is None:raise Blocked('현재 보고서의 고객 질문을 선택하세요.')
 state=request.get('state');note=request.get('note','')
 if state not in ('waiting','answered','internal_checked') or not isinstance(note,str) or len(note)>20000:raise ValueError('메모 상태와 내용을 확인하세요.')
 if state!='waiting' and not note.strip():raise ValueError('받은 답변이나 내부 검토 내용을 입력하세요.')
 token=request.get('request_id')
 if not isinstance(token,str) or not re.fullmatch(r'[a-f0-9-]{32,36}',token):raise ValueError('저장 요청을 다시 확인하세요.')
 value={'question_key':q['key'],'question':q['question'],'pages':q['pages'],'question_context':{k:q[k] for k in ('title','details','source_en','origins')},'revision':data['revision'],'source':data['fingerprint'],'state':state,'note':note.strip(),'owner':owner,'created':datetime.now(timezone.utc).isoformat(),'request_id':token,'approval_granted':False}
 # Re-check the immutable source at the write boundary. This is a note, never a report edit.
 with w._locks_guard:lock=w._run_locks.setdefault(document,__import__('threading').Lock())
 if not lock.acquire(False):raise Blocked('다른 작업이 실행 중입니다. 완료 후 메모를 저장하세요. 작성한 내용은 유지됩니다.')
 try:
  fresh=load(w,owner,document)
  if fresh['fingerprint']!=data['fingerprint']:raise Blocked('분석 자료가 변경되어 저장하지 않았습니다. 다시 확인하세요.')
  with w.workflow.connect() as db:
   old=db.execute('SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind=?',(document,data['revision'],'technical-question-note:'+token)).fetchone()
   if old:
    prior=json.loads(old['payload'])
    if any(prior[k]!=value[k] for k in ('source','question_key','state','note','owner')):raise Blocked('이미 사용한 저장 요청입니다. 다시 저장하세요.')
    return prior
   db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(document,data['revision'],'technical-question-note:'+token,json.dumps(value,ensure_ascii=False).encode()))
 finally:lock.release()
 return value

def analysis_view(body):
 value=technical_view(body)
 sections=[]
 for item in value.get('sections',[]):
  if isinstance(item,str) and item.strip():sections.append({'text':item})
  if isinstance(item,dict):
   title=str(item.get('title_ko',item.get('title','')));title=re.sub(r'\s+','',title)
   if title not in BACKGROUND:sections.append(item)
 value['conflicts']=[*value.get('conflicts',[]),*sections]
 known={'status','report','sections','conflicts','questions','customer_questions','issues','usage','model','effort','created','schema_version','version'}
 value['issues']=[*value.get('issues',[]),*[{k:v} for k,v in value.items() if k not in known and v not in (None,'',[],{})]]
 question_fields={alias for aliases,_ in FIELDS for alias in aliases}|_METADATA|set(_TITLES)|_ENGLISH|{'question_ko','question','customer_question_ko','report_quote_ko','evidence','references','confidence','score'}
 for group in ('questions','customer_questions'):
  for item in body.get(group,[]) if isinstance(body.get(group),list) else []:
   if not isinstance(item,dict):continue
   extra={k:v for k,v in item.items() if k not in question_fields}
   if prose_texts(extra):value['issues'].append({**{k:item[k] for k in (*_TITLES,'page','pages','source_en','evidence') if k in item},**extra})
 return value

def email_text(q,questions):
 if sum(other['question']==q['question'] for other in questions)<2:return q['question']
 context=' · '.join(dict.fromkeys([q['title']]+[d['text'] for d in q['details'] if d['label'] in ('원문 조건','확인할 내용')]))
 return '['+context+'] '+q['question']

def fragment(data,publication=None):
 from urs.email_translation import english
 base='/api/documents/'+data['document'];record=data['analysis_record'];body=data['analysis_body'];completed=data['completed']
 state=('저장된 기술분석 확인 · 재실행 없이 다음 단계로 이동 가능' if record.get('reused') else '기술분석 완료 · 저장 결과') if completed else '기술분석 전 · 독립검증에서 넘겨온 확인사항'
 if record and not completed:state=('기술분석 실행 중' if record['state']=='running' else '최근 기술분석 실패 · 이전 기록은 보존됩니다' if record['state']=='failed' else '현재 독립검증 기준으로 기술분석이 필요합니다')
 s='<article id="unified-technical" class="unified-technical" data-completed="'+str(completed).lower()+'" data-source="'+data['fingerprint']+'" data-revision="'+str(data['revision'])+'"><header class="unified-heading"><p class="unified-phase">4단계 · 기술분석 보고서</p><h2>'+esc(data['name'])+'</h2><p>보고서 버전 '+str(data['revision'])+'</p><p class="unified-state'+(' review-needed' if completed and record['status']!='PASS' else '')+'" id="unified-status">'+esc(state)+'</p>'
 if completed:s+='<p class="unified-date" data-ai-verdict="'+esc(record['status'],quote=True)+'">분석 일시 '+esc(when(record['created']))+' · AI 판정: '+esc({'PASS':'통과','NEEDS_REVIEW':'확인 필요','FAIL':'오류 발견'}.get(record['status'],'미확인'))+'</p>'
 elif record and record.get('reason'):s+='<p class="unified-warning">'+esc(record['reason'])+'</p>'
 if completed and record.get('reused'):s+='<p class="unified-warning">'+esc(record['reason'])+' 입력: '+esc(record['input_label'])+'</p>'
 if not completed:s+='<p>아래는 저장된 확인사항입니다. 원문 전체의 기술분석은 위 실행 버튼을 눌러 진행하세요. 화면을 여는 것만으로 API를 호출하지 않습니다.</p>'
 if publication:s+='<div class="unified-links"><a target="_blank" rel="noopener" href="/api/library/submissions/'+esc(publication,quote=True)+'/report">번역 URS 보기 · 사진 포함</a></div></header>'
 else:s+='<div class="unified-links"><a target="_blank" rel="noopener" href="'+base+'/customer-report.html?revision='+str(data['revision'])+'&amp;source='+data['question_fingerprint']+'">한국어 보고서의 질문 표시 보기 · 사진 포함</a><a target="_blank" rel="noopener" href="'+base+'/technical-report.html">통합 보고서 새 탭으로 보기</a></div></header>'
 narrative=contents(analysis_view(body),data.get('page_count'),None if publication else data['document']) if completed else ''
 if narrative:s+='<section id="technical-findings">'+narrative+'</section>'
 visible=re.sub(r'\s+','',unescape(re.sub(r'<[^>]*>',' ',narrative)))
 def covered(text):
  normalized=re.sub(r'\s+','',text)
  return len(normalized)>=24 and normalized in visible
 s+='<section class="unified-questions"><h2>고객 확인과 후속 조치</h2>'
 if not data['questions']:s+='<p>현재 자료에 저장된 고객 질문이 없습니다.</p>'
 for i,q in enumerate(data['questions'],1):
  pages='원문 '+'·'.join(map(str,q['pages']))+'쪽' if q['pages'] else '원문 쪽 미기록'
  s+='<section class="unified-question" data-question-key="'+q['key']+'"><p class="unified-origin">'+esc(pages)+' · '+esc(' · '.join(dict.fromkeys('독립검증 이관' if o['kind']=='verify' else '기술분석 발견' for o in q['origins'])))+'</p><h3>'+str(i)+'. '+esc(q['title'])+'</h3>'
  if q['title']!=q['question']:s+='<p class="unified-question-text">'+esc(q['question'])+'</p>'
  linked=False;shown=set()
  for rec in q['records']:
   label='독립검증에서 기록한 사유' if rec['origin']['kind']=='verify' else '기술분석에서 기록한 사유'
   values=([{'label':label,'text':rec['reason']}] if rec['reason'] else [])+rec['details']
   for item in values:
    if item['text'] in shown:continue
    shown.add(item['text'])
    if covered(item['text']):linked=True;continue
    s+='<p class="unified-explanation"><strong>'+esc(item['label'])+'</strong><br>'+esc(item['text'])+'</p>'
  if linked:s+='<p><a href="#technical-findings">질문 사유와 실무 영향은 위 기술 쟁점의 설명에서 확인하세요.</a></p>'
  if not shown:s+='<p class="unified-warning">이 기록에는 질문 사유가 없습니다.</p>'
  quotes=list(dict.fromkeys([q['source_en']]+[r.get('quote',r.get('source_en','')) for r in q['evidence'] if isinstance(r,dict)]))
  if any(quotes):s+='<details><summary>영어 원문 근거</summary>'+''.join('<blockquote>'+esc(v)+'</blockquote>' for v in quotes if v)+'</details>'
  s+='<label class="unified-mail-check"><input type="checkbox" data-email-question data-email-key="'+esc(q['key'],quote=True)+'" data-email-en="'+esc(english(q,data['questions']),quote=True)+'" data-email-page="'+esc(pages,quote=True)+'" value="'+esc(email_text(q,data['questions']),quote=True)+'"> 이메일에 이 질문 넣기</label>'
  note=q['note'];labels={'waiting':'답변 대기','answered':'답변 기록됨','internal_checked':'내부 검토 기록됨'}
  if publication:
   s+='<p class="question-note-state">'+(esc(labels.get(note['state'],'상태 미기록')+' · '+note['note']) if note else '답변 대기')+'</p>'
   for h in q.get('history',[]):s+='<p>'+esc(when(h['created'])+' · '+h['note'])+'</p>'
   for h in q.get('older_notes',[]):s+='<p>이전 자료 메모 · '+esc(h['note'])+'</p>'
   s+='</section>';continue
  s+='<p class="question-note-state" role="status">'+(labels[note['state']]+' · '+esc(note['note']) if note else '답변 대기')+'</p><details class="question-note"><summary>답변·검토 메모 남기기</summary><label>상태<select data-note-state>'+''.join('<option value="'+k+'"'+(' selected' if note and note['state']==k else '')+'>'+v+'</option>' for k,v in labels.items())+'</select></label><label>받은 답변 또는 내부 검토 내용<textarea data-note-text rows="3" maxlength="20000">'+esc(note['note'] if note else '')+'</textarea></label><button type="button" data-note-save>메모 저장</button><p class="muted">메모만 저장합니다. 번역문·AI 판정은 바꾸지 않습니다.</p>'
  if q['history']:s+='<details><summary>이 메모의 저장 이력 '+str(len(q['history']))+'건</summary>'+''.join('<p>'+esc(h['created']+' · '+labels[h['state']]+' · '+h['note'])+'</p>' for h in q['history'])+'</details>'
  if q['older_notes']:s+='<details><summary>이전 자료에 남긴 메모 '+str(len(q['older_notes']))+'건 · 현재 답변으로 자동 적용하지 않음</summary>'+''.join('<p>'+esc(when(h['created'])+' · '+h['note'])+'</p>' for h in q['older_notes'])+'</details>'
  s+='</details></section>'
 from urs.analysis_email import composer
 s+='</section>'
 if data['questions']:s+=composer({'questions':[{'question_ko':email_text(q,data['questions']),'pages':q['pages']} for q in data['questions']]},data['name'],external_choices=True,translation_context={'document':data['document'],'revision':data['revision'],'source':data['question_fingerprint']},publication=publication)
 else:s+='<section id="customer-email" class="customer-email"><h2>고객 문의 이메일</h2><p>현재 자료에는 보낼 고객 질문이 없습니다.</p></section>'
 s=s.replace('<script defer src="/analysis-email.js?v=english-first-4"></script>','')
 return s+'</article>'

def document(data,publication=None):
 return ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>통합 기술분석 보고서</title><link rel="stylesheet" href="/technical-report.css"><script defer src="/analysis-email.js"></script>'+('' if publication else '<script defer src="/technical-report.js"></script>')+'</head><body><main>'+fragment(data,publication)+'</main></body></html>').encode()
