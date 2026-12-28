"""Current-report customer questions, isolated from correction lists and old review ancestry."""
import json,re,hashlib
from datetime import datetime,timezone
from html import escape
from urs.workflow import Blocked

def _text(*values):
 return next((v.strip() for v in values if isinstance(v,str) and v.strip()),'')
def _pages(item,count):
 values=[item.get('page')]+(item.get('pages') if isinstance(item.get('pages'),list) else [])
 for ref in item.get('evidence',item.get('references',[])) or []:
  if isinstance(ref,dict):values.append(ref.get('page'))
 return sorted({int(v) for v in values if (type(v) is int or isinstance(v,str) and v.isdigit()) and 0<int(v)<=count})
def _when(value):
 try:return datetime.fromisoformat(value).replace(tzinfo=timezone.utc) if datetime.fromisoformat(value).tzinfo is None else datetime.fromisoformat(value)
 except (TypeError,ValueError):return None

def collect(workspace,owner,document):
 original=workspace.original(owner,document);selected=workspace.report_availability(owner,document)['selected']
 if not selected:raise Blocked('열람 가능한 저장 보고서가 없습니다.')
 revision=selected['revision'];html=workspace.report_html(owner,document,revision=revision);target=f'displayed:{document}:{revision}'
 from urs.review_policy import customer_context
 from urs.review_state import assessment
 source=assessment(workspace,owner,document,revision).get('source');findings=customer_context(workspace,target)
 questions=[];seen={};notes=[]
 def add(item,origin):
  if isinstance(item,str):item={'question_ko':item}
  if not isinstance(item,dict):return
  question=_text(item.get('question_ko'),item.get('question'))
  if not question:return
  pages=_pages(item,original['pages']);key=(re.sub(r'[\s?.。]+','',question),tuple(pages),_text(item.get('requirement_ko'),item.get('requirement')),_text(item.get('concern_ko'),item.get('problem_ko')),_text(item.get('source_en')),json.dumps(item.get('evidence',item.get('references',[])),ensure_ascii=False,sort_keys=True))
  refs=item.get('evidence',item.get('references',[]));refs=refs if isinstance(refs,list) else []
  why=_text(item.get('why_ko'),item.get('reason_ko'),item.get('why'),item.get('problem_ko'),item.get('problem'),item.get('concern_ko'),item.get('reason'),item.get('purpose_ko'),item.get('rationale'),item.get('impact_ko'))
  quote=_text(item.get('report_quote_ko'),item.get('current_ko'),item.get('before'))
  details=[]
  for label,keys in [('원문 조건',('requirement_ko','requirement','specification')),('확인할 내용',('concern_ko','problem_ko','description')),('실무에 미치는 영향',('impact_ko','impact')),('필요한 답변·자료',('expected_answer_ko','required_information_ko')),('확인 후 결정할 내용',('decision_effect_ko',))]:
   value=_text(*(item.get(k) for k in keys))
   if value and value not in (why,question) and value not in [d['text'] for d in details]:details.append({'label':label,'text':value})
  record={'origin':origin,'reason':why,'details':details}
  if key in seen:
   q=questions[seen[key]];q['pages']=sorted(set(q['pages']+pages));q['origins'].append(origin)
   if why and why not in q['reason'].split('\n\n'):q['reason']='\n\n'.join(v for v in (q['reason'],why) if v)
   q['records'].append(record)
   if not q.get('question_en') and _text(item.get('question_en')):q['question_en']=_text(item.get('question_en'))
   if not q['report_quote_ko']:q['report_quote_ko']=quote
   q['evidence']+=refs
   for detail in details:
    if detail not in q['details']:q['details'].append(detail)
   return
  seen[key]=len(questions);questions.append({'id':'Q'+str(len(questions)+1),'title':_text(item.get('title_ko'),item.get('title'),question),'question':question,**({'question_en':_text(item.get('question_en'))} if _text(item.get('question_en')) else {}),'reason':why,'pages':pages,'source_en':_text(item.get('source_en')),'evidence':refs,'report_quote_ko':quote,'origins':[origin],'details':details,'records':[record]})
 for item in findings:add(item,{'kind':'verify','target':item['origin_target'],'attempt':item['origin_attempt']})
 with workspace.workflow.connect() as db:
  verification=db.execute('SELECT * FROM target_reviews WHERE id=?',(source['attempt'],)).fetchone() if source else None
  analysis=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(target,)).fetchone()
 analysis_used=False;analysis_body=None
 if analysis:
  from urs.review_policy import analysis_matches
  valid=analysis_matches(analysis,verification)
  if valid:
   body=json.loads(analysis['payload']);analysis_body=body;groups=[body.get(k,[]) for k in ('questions','customer_questions','conflicts','sections','issues')]
   if isinstance(body.get('report'),dict):groups.append(body['report'].get('sections',[]))
   for group in groups:
    if isinstance(group,list):
     for item in group:
      if isinstance(item,str) and group is not body.get('questions'):continue
      add(item,{'kind':'analyze','target':target,'attempt':analysis['id']})
   analysis_used=True
  else:notes.append('저장된 기술분석은 최신 독립검증과 연결되지 않았거나 완료되지 않아 현재 질문에 섞지 않았습니다. 이전 결과는 이력에 보존됩니다.')
 if verification and verification['state']!='finished':notes.append('최근 독립검증이 완료되지 않아 이전 질문을 현재 질문으로 재사용하지 않았습니다.')
 data={'page_count':original['pages'],'document':document,'name':original['name'],'revision':revision,'html':html,'html_sha256':hashlib.sha256(html).hexdigest(),'questions':questions,'review_source':source,'analysis_used':analysis_used,'analysis_body':analysis_body,'analysis_record':{'attempt':analysis['id'],'created':analysis['created'],'status':analysis['status'],'state':analysis['state'],'reason':json.loads(analysis['evidence'] or '{}').get('reason','')} if analysis else None,'notes':notes}
 data['question_fingerprint']=hashlib.sha256(json.dumps({'report':data['html_sha256'],'questions':questions,'source':source},ensure_ascii=False,sort_keys=True).encode()).hexdigest()
 return data

def render(data,locations=None,workspace=None):
 from urs.analysis_email import composer,CSS as EMAIL_CSS
 from urs.unified_technical import question_id,email_text
 from urs.email_translation import english,attach
 if workspace is not None:
  from copy import deepcopy
  data=deepcopy(data)
  for q in data['questions']:q['key']=question_id(q)
  attach(workspace,data)
 doc=escape(data['document'],quote=True);base='/api/documents/'+doc;marked_url=base+'/customer-report.html?revision='+str(data['revision'])+'&amp;source='+data['question_fingerprint']
 s='<header><p>고객 질문 문서</p><h1>'+escape(data['name'])+'</h1><p>현재 보고서 버전 '+str(data['revision'])+'</p><a class="button" target="_blank" rel="noopener" href="'+marked_url+'">고객 확인 표시 보고서 보기 · 사진 포함</a> <a target="_blank" rel="noopener" href="'+base+'/report.html?revision='+str(data['revision'])+'">저장 원본 HTML 보기</a> · <a href="'+marked_url+'&amp;download=1">표시본 HTML 내려받기</a></header>'
 for note in data['notes']:s+='<p class="notice">'+escape(note)+'</p>'
 if not data['questions']:s+='<p>현재 보고서의 최신 자료에 저장된 고객 질문이 없습니다. 이전 질문을 가져와 채우지 않았습니다.</p>'
 email=[]
 for q in data['questions']:
  s+='<section class="question" id="'+q['id']+'"><h2>'+q['id']+'. '+escape(q['title'])+'</h2><p class="pages">'+('원문 '+'·'.join(map(str,q['pages']))+'쪽' if q['pages'] else '원문 쪽 미기록')+'</p><p>'+escape(q['question'])+'</p><p class="reason"><strong>질문이 필요한 이유</strong><br>'+escape(q['reason'] or '저장된 기록에 사유가 없습니다. 이유를 임의로 만들지 않았습니다.')+'</p>'
  for detail in q['details']:s+='<p class="question-detail"><strong>'+escape(detail['label'])+'</strong><br>'+escape(detail['text'])+'</p>'
  if locations is not None:
   result=locations.get(q['id'],{});s+='<p class="pages">보고서 표시: '+('문구 위치 확인' if 'exact_report_quote' in result.get('methods',[]) else '기록 수치·용어 일치 · 문맥 확인 필요' if result.get('matched_pages') else '문구 위치 미확인')+(' · 일부 쪽 위치 미확인' if result.get('unlocated_pages') and result.get('matched_pages') else '')+'</p>'
  quotes=[q['source_en']]+[r.get('source_en',r.get('quote','')) for r in q['evidence'] if isinstance(r,dict)]
  quotes=list(dict.fromkeys(v for v in quotes if v))
  if quotes:s+='<details><summary>영어 원문 근거</summary>'+''.join('<blockquote>'+escape(v)+'</blockquote>' for v in quotes)+'</details>'
  s+='</section>';email.append({'question_ko':email_text(q,data['questions']),'question_key':question_id(q),'question_en':english(q,data['questions']), 'pages':q['pages']})
 s+=composer({'questions':email},data['name'],translation_context={'document':data['document'],'revision':data['revision'],'source':data['question_fingerprint']})
 return ('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>고객 질문 문서</title><style>body{margin:0;background:#edf2f5;color:#18374a;font:16px/1.9 Arial,sans-serif}main{max-width:210mm;margin:24px auto;background:white;padding:32px 40px;box-sizing:border-box}h1{font-size:23px}h2{font-size:19px;margin:0 0 12px}.question{padding:24px 0;border-bottom:1px solid #d9e3ea}.pages{font-size:13px;color:#577288}.question-detail{white-space:pre-line;font-size:15px;margin:20px 0}.reason{white-space:pre-line;font-size:14px;background:#fffbd6;padding:12px 16px}.notice{padding:12px;background:#fdf0df}a{color:#087778}.button{display:inline-block;border:1px solid #8daebb;padding:8px 12px;border-radius:6px}blockquote{font-size:14px} @page{size:A4 portrait;margin:16mm} @media print{body{background:white}main{margin:0;padding:0;max-width:none}.question{break-inside:avoid}}'+EMAIL_CSS+'</style><main>'+s+'</main></html>').encode()
