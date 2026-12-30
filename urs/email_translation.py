"""Explicit translation of selected saved questions only; never report generation.

Viewing/selecting/copying is free. A separate quoted, confirmed request may make
one model call, with the same per-execution cap and actual-usage settlement.
"""
import json,uuid,re
from datetime import datetime,timezone
from urs.workflow import Blocked
from urs.read_scope import scoped

INSTRUCTION='''Translate only the supplied Korean customer questions into English. Preserve every quantity, unit, product/model code, scope, condition, uncertainty and obligation. Do not answer questions or add analysis, facts or recommendations. Preserve bracketed context. Return JSON {questions:[{key,question_en}]}, exactly one entry per supplied key. question_en must be the complete English translation of that question_ko, not an English source quotation. No report HTML or source PDF is provided or needed.'''

def english(q,questions):
    from urs.unified_technical import email_text
    # A shared short question gains context in the Korean email. Do not pair that
    # expanded text with a shorter, unqualified historical English question.
    return q.get('email_en') or (q.get('question_en','') if email_text(q,questions)==q['question'] else '')

def attach(w,data):
    with w.workflow.connect() as db:
        rows=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind LIKE 'email-translation:%' ORDER BY rowid",(data['document'],data['revision'])).fetchall()
    for row in rows:
        record=json.loads(row['payload'])
        if record.get('source')!=data['question_fingerprint']:continue
        for q in data['questions']:
            if q['key'] in record.get('questions',{}):q['email_en']=record['questions'][q['key']]

@scoped
def execute(w,owner,document,body,count=False,publication=None):
    from urs.unified_technical import load,email_text
    from urs import costing
    from urs.ai import OpenAI
    from urs.ai_settings import effective
    if publication:
        from urs.shared_technical import data as shared_data
        data=shared_data(w,owner,publication);document=data['document']
    else:data=load(w,owner,document)
    if body.get('revision')!=data['revision'] or body.get('source')!=data['question_fingerprint']:raise Blocked('질문이나 보고서가 바뀌었습니다. 현재 기술분석을 다시 열어 주세요.')
    keys=body.get('question_keys')
    if not isinstance(keys,list) or not keys or len(keys)>100 or any(not isinstance(k,str) for k in keys) or len(set(keys))!=len(keys):raise ValueError('영문으로 만들 질문을 선택하세요.')
    selected=[q for q in data['questions'] if q['key'] in keys]
    if len(selected)!=len(keys):raise Blocked('현재 저장된 질문만 선택하세요.')
    missing=[q for q in selected if not english(q,data['questions'])]
    if not missing:return {'questions':{q['key']:english(q,data['questions']) for q in selected},'cached':True,'paid_calls':0}
    items=[{'key':q['key'],'question_ko':email_text(q,data['questions']),'pages':q['pages']} for q in missing]
    parts=[{'type':'input_text','text':INSTRUCTION},{'type':'input_text','text':json.dumps(items,ensure_ascii=False)}]
    config=effective(w.workflow,document=document);config={**config,'max_output_tokens':min(config['max_output_tokens'],8192)}
    request=costing.payload(config,None,None,parts,True)
    quote=costing.quote(w.workflow,request,count)
    if count:return {**quote,'question_count':len(missing),'pdf_count':0,'report_content_sent':False}
    if quote['status']!='READY' or body.get('quote_fingerprint')!=quote['fingerprint']:raise Blocked('영문 질문 비용 확인이 바뀌었습니다. 영문 만들기를 다시 눌러 확인하세요.')
    with w._locks_guard:lock=w._run_locks.setdefault(document,__import__('threading').Lock())
    if not lock.acquire(False):raise Blocked('다른 작업이 실행 중입니다. 완료 후 다시 눌러 주세요.')
    try:
        current=shared_data(w,owner,publication) if publication else load(w,owner,document)
        if current['question_fingerprint']!=data['question_fingerprint']:raise Blocked('질문 자료가 변경됐습니다. 다시 확인하세요. 유료 호출하지 않았습니다.')
        selected_now=[q for q in current['questions'] if q['key'] in keys]
        if all(english(q,current['questions']) for q in selected_now):return {'questions':{q['key']:english(q,current['questions']) for q in selected_now},'cached':True,'paid_calls':0}
        if any(english(q,current['questions']) for q in selected_now if q['key'] in {q['key'] for q in missing}):raise Blocked('다른 창에서 영문 일부가 저장됐습니다. 다시 선택하면 저장된 영문을 무료로 불러옵니다. 유료 호출하지 않았습니다.')
        provider=OpenAI(w.workflow,document,settings=config,authorized_quotes={(document,'customer_email_translate'):quote['fingerprint']})
        result=provider._pdf_request('customer_email_translate',None,None,parts,True)
        entries=result.get('questions');translated={}
        if not isinstance(entries,list):raise ValueError('영문 질문 응답 형식을 확인하지 못했습니다. 기존 질문은 보존했습니다.')
        for item in entries:
            if not isinstance(item,dict) or item.get('key') not in {q['key'] for q in missing}:raise ValueError('영문 질문 응답의 대상이 다릅니다. 기존 질문은 보존했습니다.')
            key=item['key'];text=item.get('question_en')
            if key in translated or not isinstance(text,str) or not text.strip() or len(text)>20000 or not re.search('[A-Za-z]',text):raise ValueError('영문 질문이 누락되거나 중복되었습니다. 자동 재호출하지 않습니다.')
            translated[key]=text.strip()
        if len(translated)!=len(missing):raise ValueError('선택한 영문 질문이 모두 돌아오지 않았습니다. 자동 재호출하지 않습니다.')
        fresh=shared_data(w,owner,publication) if publication else load(w,owner,document)
        if fresh['question_fingerprint']!=data['question_fingerprint']:raise Blocked('질문 자료가 바뀌어 현재 초안에 적용하지 않았습니다. 재호출하지 말고 사용 기록을 확인하세요.')
        record={'source':data['question_fingerprint'],'questions':translated,'owner':owner,'created':datetime.now(timezone.utc).isoformat()}
        if publication:
            from urs.shared_technical import save_translation
            save_translation(w,owner,publication,record)
        else:
            with w.workflow.connect() as db:db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(document,data['revision'],'email-translation:'+uuid.uuid4().hex,json.dumps(record,ensure_ascii=False).encode()))
        return {'questions':{q['key']:translated.get(q['key']) or english(q,data['questions']) for q in selected},'cached':False,'paid_calls':1}
    finally:lock.release()
