"""Five server-enforced screens: report, CSS, one review, analysis, approval."""
from urs.workflow import Blocked
from urs.review_state import assessment,layout

TITLES=['보고서 확인','CSS 배치','독립검증·문구 수정','기술분석 보고서','직원 승인']

def state(workspace,owner,document):
    original=workspace.original(owner,document)
    selected=workspace.report_availability(owner,document)['selected']
    revision=selected['revision'] if selected else None
    checked=assessment(workspace,owner,document,revision) if selected else {'complete':False,'reason':'먼저 저장된 보고서가 필요합니다.','source':None}
    css=layout(workspace,owner,document,revision)['prepared'] if selected else False
    with workspace.workflow.connect() as db:verification=db.execute('SELECT * FROM target_reviews WHERE id=?',(checked['source']['attempt'],)).fetchone() if checked.get('source') else None
    from urs.analysis_availability import resolve
    available=resolve(workspace,owner,document,revision,verification) if selected else {'available':False,'record':None,'reason':'먼저 저장된 보고서가 필요합니다.'}
    analysis=available['record'];analyzed=bool(checked['complete'] and available['available'])
    analysis_reason=available['reason']
    legacy=workspace.status(owner,document)
    done=[bool(selected),css,checked['complete'],analyzed,bool(legacy['approved'])]
    reasons=['먼저 HTML 보고서를 생성해 저장하세요.','현재 배치를 확인하고 이 배치로 진행을 누르세요. 필요하면 CSS·배치 다듬기를 실행하세요.',checked['reason'],analysis_reason,legacy.get('qualification',{}).get('blocked') or '최종 보고서 확인과 직원 승인이 필요합니다.']
    steps=[];reachable=True
    for i,title in enumerate(TITLES):
        steps.append({'index':i,'title':title,'passed':done[i],'can_enter':reachable,'reason':'' if done[i] else reasons[i]})
        reachable=reachable and done[i]
    return {'document_name':original['name'],'initial_review':checked['source'],'review_completion':checked,'revision':revision,'steps':steps,'frontier':next((s['index'] for s in steps if not s['passed']),4),'text_note':checked['reason'],'analysis':analysis}

def enter(workspace,owner,document,index,revision,record_advance=False):
    info=state(workspace,owner,document)
    if type(index) is not int or not 0<=index<len(TITLES):raise ValueError('단계를 확인하세요.')
    if revision!=info['revision']:raise Blocked('보고서가 변경됐습니다. 현재 보고서 상태를 다시 확인하세요.')
    if not info['steps'][index]['can_enter']:
        missing=next(s for s in info['steps'][:index] if not s['passed'])
        raise Blocked(str(missing['index']+1)+'단계를 먼저 완료하세요. '+missing['reason'])
    if record_advance and index==4:
        detail={'owner':owner,'attempt':info['analysis']['attempt'],'ai_status':info['analysis']['status'],'action':'직원 승인 화면으로 이동','approval_granted':False,'source':info['analysis'].get('source'),'source_key':info['analysis'].get('key'),'payload_sha256':info['analysis'].get('payload_sha256'),'reused':info['analysis'].get('reused',False)}
        # Workflow.connect acquires BEGIN IMMEDIATE: never open it around state(),
        # which reads through its own connections. Serialize with other document jobs.
        with workspace._locks_guard:lock=workspace._run_locks.setdefault(document,__import__('threading').Lock())
        if not lock.acquire(False):raise Blocked('다른 문서 작업이 진행 중입니다. 완료 후 다음 단계로 이동하세요.')
        try:
            fresh=state(workspace,owner,document)
            if not fresh['steps'][4]['can_enter'] or fresh['analysis']!=info['analysis']:raise Blocked('기술분석 결과가 바뀌었습니다. 현재 결과를 다시 확인하세요.')
            with workspace.workflow.connect() as db:workspace.workflow._event(db,document,revision,'technical_review_advanced',detail)
        finally:lock.release()
    return {**info,'active':index}
