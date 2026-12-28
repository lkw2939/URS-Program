"""Separate source/customer questions from translation acceptance, without rewriting history."""
import json

VERSION='translation-only-v1'
CONTEXT_FIELDS=('question_en','requirement_ko','requirement','specification','concern_ko','description','impact_ko','impact','expected_answer_ko','required_information_ko','decision_effect_ko')

def decision(body):
    from urs.review_results import issues
    entries=issues(body)
    deferred=[i for i in entries if i['customer_confirmation']]
    for item in deferred:
        raw=body.get('issues',[])[int(item['id'])]
        if isinstance(raw,dict):
            item.update({k:raw[k] for k in CONTEXT_FIELDS if k in raw})
            item['report_quote_ko']=raw.get('report_quote_ko') or raw.get('current_ko') or raw.get('before') or ''
    extra=body.get('customer_questions',[])
    if isinstance(extra,list):
        for index,raw in enumerate(extra):
            if not isinstance(raw,dict):continue
            parsed=issues({'issues':[{**raw,'issue_type':'customer'}]})
            if parsed:deferred.append({**{k:raw[k] for k in CONTEXT_FIELDS if k in raw},**parsed[0],'id':'customer:'+str(index),'report_quote_ko':raw.get('report_quote_ko') or ''})
    blocking=[i for i in entries if not i['customer_confirmation']]
    status=body.get('status','UNVERIFIED')
    # A bare failure, unknown finding, program defect or uncertain translation stays blocked.
    if deferred and not blocking and status in ('PASS','FAIL','NEEDS_REVIEW'):status='PASS'
    elif status=='PASS' and blocking:status='NEEDS_REVIEW'
    return {'status':status,'model_status':body.get('status','UNVERIFIED'),'policy':VERSION,'customer_findings':deferred,'blocking_count':len(blocking)}

def for_row(row):
    if not row or row['state']!='finished' or not row['payload']:return row['status'] if row else 'UNVERIFIED'
    return decision(json.loads(row['payload']))['status']

def customer_context(workspace,target):
    """Use the nearest latest review only; an empty/new result supersedes old questions."""
    current=target;visited=set()
    while current and current not in visited and len(visited)<100:
        visited.add(current)
        with workspace.workflow.connect() as db:
            row=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='verify' ORDER BY id DESC LIMIT 1",(current,)).fetchone()
            meta=None
            if current.startswith('displayed:'):
                _,document,revision=current.split(':')
                meta=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind='report-metadata'",(document,int(revision))).fetchone()
            if row:
                if row['state']!='finished' or not row['payload']:return []
                return [{**item,'origin_target':current,'origin_attempt':row['id']} for item in decision(json.loads(row['payload']))['customer_findings']]
            value=json.loads(meta['payload']) if meta else {};parent=value.get('parent_revision')
            if value.get('generation_kind') not in ('model_layout_edit','employee_selected_correction','employee_free_edit') or type(parent) is not int or not 0<parent<int(revision):return []
            from urs.saved_reports import read_final
            read_final(db,document,int(revision))
        current=f'displayed:{document}:{parent}'
    return []


def context_part(findings):
    return {'type':'input_text','text':'독립검증에서 기술분석으로 이관한 고객 확인 사항입니다. 원문과 대조하여 questions에 중복 없이 포함하고 필요한 이유를 설명하세요. 고객 답변을 받은 것으로 간주하거나 보고서 문장을 임의로 바꾸지 마세요.\n'+json.dumps(findings,ensure_ascii=False)}


def analysis_body(body,findings):
    """Render carried questions once even if the model omitted them; preserve raw model JSON."""
    result=dict(body);questions=[dict(q) if isinstance(q,dict) else q for q in body.get('questions',[])]
    def key(value):
        text=value.get('question_ko',value.get('question','')) if isinstance(value,dict) else str(value)
        return ''.join(str(text).split()).rstrip('?.。')
    seen={key(q) for q in questions}
    for item in findings:
        question=item['question'] or item['problem'] or item['title']
        q={'page':item['page'],'question_ko':question,'reason_ko':item['why'] or item['problem'],'origin':'독립검증에서 이관 · 고객 답변 미확인'}
        if item['references']:q['evidence']=item['references']
        if item['source_en']:q['source_en']=item['source_en']
        if item.get('pages'):q['pages']=list(item['pages'])
        if key(q) not in seen:questions.append(q);seen.add(key(q))
        else:
            index=next(i for i,value in enumerate(questions) if key(value)==key(q))
            if isinstance(questions[index],dict):
                for field,value in q.items():
                    if not questions[index].get(field) and value:questions[index][field]=value
    result['questions']=questions
    return result


def analysis_matches(row,verification):
    """A finished analysis belongs to the latest verification, never a newer verification."""
    if not row or row['state']!='finished' or not row['payload']:return False
    evidence=json.loads(row['evidence'] or '{}');handoff=evidence.get('customer_handoff',{}).get('findings',[])
    if not verification:return not bool(handoff)
    if verification['state']!='finished' or not verification['payload']:return False
    from datetime import datetime,timezone
    try:
        a=datetime.fromisoformat(row['created']);v=datetime.fromisoformat(verification['created'])
        if a.tzinfo is None:a=a.replace(tzinfo=timezone.utc)
        if v.tzinfo is None:v=v.replace(tzinfo=timezone.utc)
        if a<v:return False
    except (TypeError,ValueError):return False
    basis=evidence.get('review_basis',{}).get('source')
    if basis and (basis.get('attempt')!=verification['id'] or basis.get('target')!=verification['target']):return False
    return all(item.get('origin_attempt')==verification['id'] for item in handoff if isinstance(item,dict))
