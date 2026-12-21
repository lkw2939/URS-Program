"""Five server-enforced screens: report, CSS, one review, analysis, approval."""
import json
from urs.workflow import Blocked
from urs.review_state import assessment,layout

TITLES=['보고서 확인','CSS 배치','독립검증·문구 수정','기술분석 보고서','직원 승인']

def state(workspace,owner,document):
    original=workspace.original(owner,document)
    selected=workspace.report_availability(owner,document)['selected']
    revision=selected['revision'] if selected else None
    checked=assessment(workspace,owner,document,revision) if selected else {'complete':False,'reason':'먼저 저장된 보고서가 필요합니다.','source':None}
    css=layout(workspace,owner,document,revision)['prepared'] if selected else False
    with workspace.workflow.connect() as db:
        analysis=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(f'displayed:{document}:{revision}',)).fetchone() if selected else None
    from urs.review_policy import analysis_matches
    with workspace.workflow.connect() as db:verification=db.execute('SELECT * FROM target_reviews WHERE id=?',(checked['source']['attempt'],)).fetchone() if checked.get('source') else None
    current_analysis=analysis_matches(analysis,verification)
    analyzed=bool(checked['complete'] and current_analysis)
    analysis_reason='현재 보고서의 기술분석을 실행하세요.'
    if analysis:
        if analysis['state']=='running':analysis_reason='기술분석 실행 중입니다. 결과가 저장될 때까지 기다리세요.'
        elif analysis['state']=='failed':analysis_reason='기술분석 실행 실패: '+json.loads(analysis['evidence']).get('reason','실패 기록을 확인하세요.')
        elif not current_analysis:analysis_reason='현재 독립검증 이후의 기술분석 결과가 필요합니다. 이전 결과는 이력에 보존됩니다.'
        elif analysis['status']!='PASS':analysis_reason='결과 확인 후 다음으로 이동할 수 있습니다. 미해결 사항과 AI 판정은 그대로 남습니다.'
    legacy=workspace.status(owner,document)
    done=[bool(selected),css,checked['complete'],analyzed,bool(legacy['approved'])]
    reasons=['먼저 HTML 보고서를 생성해 저장하세요.','현재 배치를 확인하고 이 배치로 진행을 누르세요. 필요하면 CSS·배치 다듬기를 실행하세요.',checked['reason'],analysis_reason,legacy.get('qualification',{}).get('blocked') or '최종 보고서 확인과 직원 승인이 필요합니다.']
    steps=[];reachable=True
    for i,title in enumerate(TITLES):
        steps.append({'index':i,'title':title,'passed':done[i],'can_enter':reachable,'reason':'' if done[i] else reasons[i]})
        reachable=reachable and done[i]
    return {'document_name':original['name'],'initial_review':checked['source'],'review_completion':checked,'revision':revision,'steps':steps,'frontier':next((s['index'] for s in steps if not s['passed']),4),'text_note':checked['reason'],'analysis':{'attempt':analysis['id'],'status':analysis['status'],'state':analysis['state']} if analysis else None}

def enter(workspace,owner,document,index,revision,record_advance=False):
    info=state(workspace,owner,document)
    if type(index) is not int or not 0<=index<len(TITLES):raise ValueError('단계를 확인하세요.')
    if revision!=info['revision']:raise Blocked('보고서가 변경됐습니다. 현재 보고서 상태를 다시 확인하세요.')
    if not info['steps'][index]['can_enter']:
        missing=next(s for s in info['steps'][:index] if not s['passed'])
        raise Blocked(str(missing['index']+1)+'단계를 먼저 완료하세요. '+missing['reason'])
    if record_advance and index==4:
        detail={'owner':owner,'attempt':info['analysis']['attempt'],'ai_status':info['analysis']['status'],'action':'직원 승인 화면으로 이동','approval_granted':False}
        with workspace.workflow.connect() as db:
            latest=db.execute("SELECT id,state FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(f'displayed:{document}:{revision}',)).fetchone()
            if not latest or latest['id']!=detail['attempt'] or latest['state']!='finished':raise Blocked('기술분석 결과가 바뀌었습니다. 현재 결과를 다시 확인하세요.')
            workspace.workflow._event(db,document,revision,'technical_review_advanced',detail)
    return {**info,'active':index}
