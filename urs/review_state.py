"""One post-CSS review and explicit employee completion; never rewrite AI verdicts."""
import hashlib,json,re,uuid
from datetime import datetime,timezone
from urs.workflow import Blocked

def artifact(w,doc,rev,kind):
    with w.workflow.connect() as db:r=db.execute('SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind=?',(doc,rev,kind)).fetchone()
    return json.loads(r['payload']) if r else {}

def lineage(w,owner,doc,rev):
    """Only byte-verified CSS/correction edges, never unrelated generation attempts."""
    seen=set()
    while type(rev) is int and rev>0 and rev not in seen and len(seen)<100:
        seen.add(rev);yield rev
        meta=artifact(w,doc,rev,'report-metadata');parent=meta.get('parent_revision')
        if meta.get('generation_kind') not in ('employee_selected_correction','model_layout_edit','employee_free_edit') or type(parent) is not int or parent>=rev:return
        # read_final validates receipts and reproduces the current artifact.
        try:w.report_html(owner,doc,revision=rev);w.report_html(owner,doc,revision=parent)
        except Blocked:return
        rev=parent

def layout(w,owner,doc,rev):
    digest=hashlib.sha256(w.report_html(owner,doc,revision=rev)).hexdigest()
    audit=artifact(w,doc,rev,'layout-audit') or {'status':'UNVERIFIED','reason':'기존 보고서는 A4 화면 검사를 받지 않았습니다. 사진 표시·배치를 점검해야 합니다.'};confirmed=False;checked_at=None
    with w.workflow.connect() as db:
        rows=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind LIKE 'layout-check:%' ORDER BY rowid",(doc,rev)).fetchall()
    for row in rows:
        check=json.loads(row['payload'])
        if check.get('sha256')==digest:
            audit=check['audit'];confirmed=check.get('accepted',False);checked_at=check.get('created')
    from urs.css_only import layout_policy
    good=layout_policy(audit).get('status')=='PASS'
    prepared=confirmed;prepared_at=checked_at if confirmed else None;model_prepared=False
    for parent in lineage(w,owner,doc,rev):
        if artifact(w,doc,parent,'report-metadata').get('generation_kind')=='model_layout_edit':prepared=True;model_prepared=True
        with w.workflow.connect() as db:prior=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind LIKE 'layout-check:%' ORDER BY rowid DESC",(doc,parent)).fetchall()
        parent_hash=hashlib.sha256(w.report_html(owner,doc,revision=parent)).hexdigest()
        for item in prior:
            receipt=json.loads(item['payload'])
            if receipt.get('sha256')==parent_hash:
                if receipt.get('accepted'):
                    prepared=True
                    when=receipt.get('created')
                    if when and (not prepared_at or when<prepared_at):prepared_at=when
    return {'ok':good,'prepared':bool(good and prepared),'audit':audit,'sha256':digest,'checked_at':checked_at,'prepared_at':prepared_at,'model_prepared':model_prepared}

def check_layout(w,owner,doc,revision,expected_sha256):
    """Explicit free check, append-only and hash-bound. No AI/network or HTML edits."""
    import threading
    w.original(owner,doc)
    with w._locks_guard:lock=w._run_locks.setdefault(doc,threading.Lock())
    if not lock.acquire(False):raise Blocked('다른 작업이 실행 중입니다. 완료 후 배치를 확인하세요.')
    try:
        current=w.report_availability(owner,doc)['selected']
        html=w.report_html(owner,doc,revision=revision)
        digest=hashlib.sha256(html).hexdigest()
        if not current or current['revision']!=revision or digest!=expected_sha256:raise Blocked('보고서가 변경됐습니다. 현재 보고서를 다시 확인하세요.')
        from urs.layout_audit import inspect
        from urs.css_only import layout_policy
        audit=layout_policy(inspect(html.decode(),w.original(owner,doc)['pages']))
        record={'sha256':digest,'revision':revision,'audit':audit,'accepted':audit['status']=='PASS','owner':owner,'created':datetime.now(timezone.utc).isoformat()}
        with w.workflow.connect() as db:
            db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(doc,revision,'layout-check:'+uuid.uuid4().hex,json.dumps(record,ensure_ascii=False).encode()))
            w.workflow._event(db,doc,revision,'free_layout_checked',{'sha256':digest,'status':audit['status']})
        return record
    finally:lock.release()

def assessment(w,owner,doc,rev):
    quality=layout(w,owner,doc,rev)
    result={'complete':False,'status':'UNVERIFIED','reason':'현재 보고서에 저장된 독립검증 결과가 없습니다. 실행 기록에서 접수·실패 여부를 확인하세요.','source':None,'layout_ok':quality['ok'],'css_prepared':quality['prepared'],'pending':[],'reverification_recommended':False}
    free_edit=any(artifact(w,doc,r,'report-metadata').get('generation_kind')=='employee_free_edit' for r in lineage(w,owner,doc,rev))
    if free_edit:result.update(status='EMPLOYEE_EDITED',reason='직원 문구 수정본 · 열람·다운로드할 수 있습니다. 이전 검증·분석·승인은 수정 전 이력이며, 재검증은 선택·유료입니다.')
    from urs.correction_context import continuation,decisions
    from urs.review_results import issues
    from urs.review_policy import for_row
    for source in lineage(w,owner,doc,rev):
        with w.workflow.connect() as db:row=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='verify' ORDER BY id DESC LIMIT 1",(f'displayed:{doc}:{source}',)).fetchone()
        if not row:continue
        result['source']={'target':row['target'],'attempt':row['id'],'revision':source,'model_status':json.loads(row['payload']).get('status') if row['payload'] else None}
        if row['state']!='finished' or not row['payload']:
            result['reason']=('현재 보고서의 독립검증이 실행 중입니다. 결과 저장을 기다리세요.' if row['state']=='running' else '최근 독립검증 실행에 실패했습니다. '+json.loads(row['evidence'] or '{}').get('reason','실행 기록에서 실패 이유를 확인하세요.'));return result
        source_layout=layout(w,owner,doc,source)
        post_css=source_layout['prepared'] and (source_layout['model_prepared'] or source_layout['prepared_at'] and source_layout['prepared_at']<=row['created'])
        if not post_css:
            result['reason']='CSS 전에 실행한 검증 기록입니다. CSS 확인을 마친 보고서로 독립검증을 실행하세요.';return result
        valid,applied=continuation(w,owner,doc,rev,source,row['target'],row['id'])
        if not valid:
            if not free_edit:result['reason']='현재 보고서의 최근 검증과 수정 기록이 연결되지 않습니다. 최근 검증 결과에서 남은 항목을 확인하세요.'
            return result
        accepted=decisions(w,owner,doc,rev,row['target'],row['id'])
        entries=issues(json.loads(row['payload']),w.original(owner,doc)['pages'])
        def resolved(item):
            if item['customer_confirmation'] or item['id'] in accepted:return True
            if item['kind']=='layout':return quality['prepared']
            if item['kind']=='program' and not item.get('text_integrity'):
                # A browser audit proves display only, not every program/mapping defect.
                if not (item.get('category') in ('css','image_visibility','rendering') or re.search(r'urs-(?:review-)?image:|숨김|display\s*:\s*none|(?:사진|그림|이미지).*(?:표시|렌더링|주소)',item['title']+' '+item['problem'],re.I)):return False
                if source==rev and not (quality['checked_at'] and quality['checked_at']>row['created']):return False
                return quality['prepared']
            patch=applied.get(item['id'],{})
            return item['id'] in accepted or bool(patch and (item['kind']=='error' or item.get('can_manual')))
        pending=[i['id'] for i in entries if not resolved(i)]
        reviewed=for_row(row)=='PASS' or bool(entries) and not pending
        result.update(pending=pending,complete=bool(reviewed and quality['prepared']),status='AI_PASS' if reviewed and source==rev and for_row(row)=='PASS' else 'EMPLOYEE_COMPLETE' if reviewed else 'NEEDS_REVIEW')
        # A recommendation only. No automatic paid call, no invented source-check evidence.
        critical=re.compile(r'\b[A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*\b|\d+(?:[.,]\d+)*|%|mm|kg|MPa|필수|의무|금지|이상|이하|반드시|않|조건|최소|최대',re.I)
        result['reverification_recommended']=any(critical.findall(p.get('before',''))!=critical.findall(p.get('after','')) for p in applied.values())
        result['reason']=('AI 검증 통과' if result['status']=='AI_PASS' else '직원 검토·수정 완료 · AI 재검증 전') if result['complete'] else '수정본의 배치 확인이 필요합니다. 독립검증 화면의 현재 배치 확인을 누르세요.' if reviewed else '남은 항목을 수정 저장하거나 수정 불필요로 저장하세요.'
        if not reviewed and any(i['id'] in pending and i['kind']=='program' and not i.get('text_integrity') for i in entries):result['reason']='프로그램 점검 항목을 확인하세요. 수정이 필요 없으면 해당 항목의 수정 불필요를 누르세요.'
        return result
    return result

def approval_valid(w,owner,doc,rev):
    with w.workflow.connect() as db:row=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND (kind='employee-approval' OR kind LIKE 'employee-approval:%') ORDER BY rowid DESC LIMIT 1",(doc,rev)).fetchone()
    if not row:return False
    record=json.loads(row['payload'])
    digest=hashlib.sha256(w.report_html(owner,doc,revision=rev)).hexdigest()
    reviewed=assessment(w,owner,doc,rev)
    if record.get('sha256')!=digest or not reviewed['complete'] or record.get('review_basis',{}).get('source')!=reviewed['source']:return False
    from urs.evaluation import fingerprint
    from urs.ai_settings import effective,signature
    if record.get('pipeline_fingerprint')!=fingerprint() or record.get('ai_settings_signature')!=signature(effective(w.workflow,document=doc)):return False
    with w.workflow.connect() as db:r=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(f'displayed:{doc}:{rev}',)).fetchone()
    return bool(r and r['state']=='finished' and r['status']=='PASS' and r['id']==record.get('analysis_attempt'))
