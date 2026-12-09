"""Free report text editing. No AI, no report regeneration, append-only versions."""
import hashlib,json,re,threading
from datetime import datetime,timezone
from urs.workflow import Blocked
from urs.gates import Status
from urs.review_results import TextRanges,decoded_map,_text_groups,locate_text,plan_changes,replay

MAX_MATCHES=500

def sha(value):return hashlib.sha256(value if isinstance(value,bytes) else value.encode()).hexdigest()

def current(workspace,owner,document,expected_revision=None,expected_sha256=None):
    original=workspace.original(owner,document)
    if sha(original['original'])!=original['sha256']:raise Blocked('원본 PDF 무결성 검사에 실패했습니다.')
    selected=workspace.report_availability(owner,document)['selected']
    if not selected:raise Blocked('문구를 바꿀 저장 보고서가 없습니다.')
    revision=selected['revision'];payload=workspace.report_html(owner,document,revision=revision);digest=sha(payload)
    if expected_revision is not None and (type(expected_revision) is not int or expected_revision!=revision or expected_sha256!=digest):raise Blocked('보고서가 변경됐습니다. 문구 바꾸기를 다시 열어 현재 보고서를 확인하세요.')
    if selected['integrity']!='verified':raise Blocked('이 복구 보고서는 원본 보존 정보를 확인할 수 없어 문구를 수정할 수 없습니다. 기존 파일은 그대로 유지합니다.')
    return original,selected,payload,digest

def context(workspace,owner,document):
    _,selected,_,digest=current(workspace,owner,document)
    return {'revision':selected['revision'],'sha256':digest,'report_url':f"/api/documents/{document}/report.html?revision={selected['revision']}",'api_calls':0}

def expected(body):
    if type(body.get('expected_revision')) is not int or not isinstance(body.get('expected_sha256'),str) or not re.fullmatch(r'[a-f0-9]{64}',body['expected_sha256']):raise ValueError('현재 보고서 버전 정보를 확인하세요. 문구 바꾸기를 다시 열어 주세요.')

def inputs(body):
    before=body.get('before');after=body.get('after','');delete=body.get('delete',False)
    if not isinstance(before,str) or not before.strip() or len(before)>50000:raise ValueError('보고서에서 바꿀 현재 문구를 복사해 입력하세요.')
    if not isinstance(after,str) or len(after)>50000 or type(delete) is not bool:raise ValueError('바꿀 문구와 삭제 선택을 확인하세요.')
    if delete and after.strip():raise ValueError('이 문구만 삭제하려면 바꿀 문구를 비워 주세요.')
    return before,('' if delete else after),delete

def find_in(text,before,page_count):
    ranges=TextRanges(text).ranges;pages=sorted({n for _,_,n in ranges if type(n) is int and 1<=n<=page_count})
    if page_count==1 and 1 not in pages:pages=[1]
    result=[]
    for page in pages:
        matches=locate_text(text,before,page,page_count==1,ranges,collapse_space=True)
        groups=_text_groups(text,ranges,page,page_count==1)
        for occurrence,spans in enumerate(matches,1):
            if len(result)>=MAX_MATCHES:raise Blocked('같은 문구가 500곳보다 많습니다. 앞뒤 단어를 포함한 문구로 범위를 좁혀 주세요.')
            # Include enough plain context to distinguish repeats without exposing markup.
            context=''
            for nodes in groups:
                if nodes[0][0]<=spans[0][0] and nodes[-1][1]>=spans[-1][1]:
                    chunks=[];offset=0
                    for start,end in nodes:
                        value,mapping=decoded_map(text[start:end])
                        if start<=spans[0][0]<=end:
                            offset=sum(len(c) for c in chunks)+next((i for i,(a,b) in enumerate(mapping) if start+a==spans[0][0]),0)
                        chunks.append(value)
                    value=''.join(chunks);context=value[max(0,offset-50):min(len(value),offset+len(before)+70)];break
            result.append({'id':f'{page}:{occurrence}','page':page,'occurrence':occurrence,'context':context,'start':spans[0][0]})
    return result

def find(workspace,owner,document,body):
    expected(body);before,after,delete=inputs(body)
    original,selected,payload,digest=current(workspace,owner,document,body.get('expected_revision'),body.get('expected_sha256'))
    matches=find_in(payload.decode(),before,original['pages'])
    return {'revision':selected['revision'],'sha256':digest,'matches':[{k:v for k,v in m.items() if k!='start'} for m in matches],'count':len(matches),'before':before,'after':after,'delete':delete,'api_calls':0}

def save(workspace,owner,document,body):
    workspace.original(owner,document);expected(body);before,after,delete=inputs(body)
    if not after.strip() and not delete:raise ValueError('바꿀 문구를 입력하세요. 삭제하려면 이 문구만 삭제를 선택하세요.')
    if before==after:raise ValueError('현재 문구와 바꿀 문구가 같습니다.')
    ident=body.get('request_id','')
    if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{32}',ident):raise ValueError('저장 요청 번호를 확인하세요.')
    all_matches=body.get('all_matches',False)
    if type(all_matches) is not bool:raise ValueError('모두 바꾸기 선택을 확인하세요.')
    request_sha=sha(json.dumps({k:body.get(k) for k in ('expected_revision','expected_sha256','before','after','delete','match_id','all_matches')},sort_keys=True,ensure_ascii=False))
    with workspace._locks_guard:lock=workspace._run_locks.setdefault(document,threading.Lock())
    if not lock.acquire(False):raise Blocked('다른 작업이 실행 중입니다. 완료 후 저장하세요.')
    try:
        with workspace.workflow.connect() as db:
            old=db.execute("SELECT revision,payload FROM artifacts WHERE document=? AND kind='correction-patch' ORDER BY revision DESC",(document,)).fetchall()
        for row in old:
            receipt=json.loads(row['payload'])
            if receipt.get('edit_kind')=='free_text' and receipt.get('request_id')==ident:
                if receipt.get('owner')!=owner or receipt.get('request_sha256')!=request_sha:raise Blocked('같은 저장 요청 번호에 다른 수정 내용이 있습니다.')
                return {'revision':row['revision'],'report_url':f"/api/documents/{document}/report.html?revision={row['revision']}",'already_saved':True,'api_calls':0}
        original,selected,parent,parent_sha=current(workspace,owner,document,body.get('expected_revision'),body.get('expected_sha256'))
        parent_revision=selected['revision'];matches=find_in(parent.decode(),before,original['pages'])
        if not matches:raise Blocked('현재 보고서 본문에서 문구를 찾지 못했습니다. 쪽이 구분된 본문에서 현재 문구를 복사하세요.')
        chosen=matches if all_matches else [m for m in matches if m['id']==body.get('match_id')]
        if not chosen:raise Blocked('바꿀 위치를 선택하세요.')
        changes=[{'issue_id':'manual:'+str(i),'page':m['page'],'occurrence':m['occurrence'],'before':before,'after':after,'delete':delete,'collapse_space':True} for i,m in enumerate(chosen)]
        patches=[]
        for start in range(0,len(changes),100):patches.extend(plan_changes(parent.decode(),[],changes[start:start+100],single_page=original['pages']==1,page_count=original['pages'],employee_save=True))
        patches.sort(key=lambda p:p['start'])
        if any(a['end']>b['start'] for a,b in zip(patches,patches[1:])):raise Blocked('서로 겹치는 문구는 모두 바꿀 수 없습니다. 한 위치씩 선택해 주세요.')
        final=replay(parent.decode(),patches).encode()
        if final==parent:raise ValueError('실제로 바뀌는 문구가 없습니다. 바꿀 문구를 확인하세요.')
        with workspace.workflow.connect() as db:items={r['kind']:bytes(r['payload']) for r in db.execute('SELECT kind,payload FROM artifacts WHERE document=? AND revision=?',(document,parent_revision))}
        if any(k not in items for k in ('report.raw.html','report-images','image-bindings','report-metadata')):raise Blocked('원본 그림·보고서 보존 자료가 부족해 수정본을 저장할 수 없습니다.')
        metadata=json.loads(items['report-metadata']);quality={'status':'UNVERIFIED','reason':'기존 배치 확인 자료가 없습니다. 수정 내용은 저장했습니다.','pages':[]}
        if metadata.get('layout_contract'):
            from urs.layout_audit import inspect
            from urs.css_only import layout_policy
            quality=layout_policy(inspect(final.decode(),original['pages']))
        receipt={'edit_kind':'free_text','owner':owner,'request_id':ident,'request_sha256':request_sha,'parent_revision':parent_revision,'parent_sha256':parent_sha,'patches':patches,'source_target':None,'source_attempt':None,'created':datetime.now(timezone.utc).isoformat(),'api_calls':0,'all_matches':all_matches}
        receipt_bytes=json.dumps(receipt,ensure_ascii=False).encode()
        metadata.update(generation_kind='employee_free_edit',parent_revision=parent_revision,final_sha256=sha(final),correction_patch_sha256=sha(receipt_bytes),employee_edit_unverified=True)
        if metadata.get('layout_contract'):metadata['layout_status']=quality['status']
        new={k:items[k] for k in ('report.raw.html','report-images','image-bindings')}
        new.update({'report.html':final,'correction-patch':receipt_bytes,'report-metadata':json.dumps(metadata,ensure_ascii=False).encode(),'layout-audit':json.dumps(quality,ensure_ascii=False).encode()})
        with workspace.workflow.connect() as db:
            from urs.saved_reports import inspect_document
            job=workspace.workflow._job(db,document);now=inspect_document(db,document,job['revision'])['selected']
            if not now or now['revision']!=parent_revision:raise Blocked('현재 보고서가 변경됐습니다. 문구 바꾸기를 다시 열어 주세요.')
            revision=job['revision']+1;content=json.loads(job['content']);content['revision']=revision
            for kind,value in new.items():db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(document,revision,kind,value))
            db.execute('UPDATE jobs SET revision=?,content=? WHERE id=?',(revision,json.dumps(content),document))
            workspace.workflow._record(db,document,'source',revision,'integrity',Status.PASS,{'source_sha256':metadata['source_sha256'],'reason':'기존 원본 PDF 보존'},'original-preserved','1')
            workspace.workflow._record(db,document,'report',revision,'html-v1',Status.PASS,{'reason':'직원 문구 수정본 저장 · AI 재검증·승인 전','parent_revision':parent_revision,'final_sha256':metadata['final_sha256'],'only_selected_text_changed':True},'employee-free-edit','1')
            workspace.workflow._event(db,document,revision,'report_text_edited',{'parent_revision':parent_revision,'request_id':ident,'changed_locations':len(chosen),'api_calls':0})
        return {'revision':revision,'sha256':sha(final),'report_url':f'/api/documents/{document}/report.html?revision={revision}','changed_locations':len(chosen),'layout_status':quality['status'],'api_calls':0,'approved':False,'verification_status':'UNVERIFIED'}
    finally:lock.release()
