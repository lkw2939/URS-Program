"""Read saved analysis bytes before permitting navigation; never grant AI approval."""
import hashlib,json
from urs.review_policy import analysis_matches

def resolve(w,owner,document,revision,verification):
    original=w.original(owner,document)
    final=w.report_html(owner,document,revision=revision)
    sha=lambda b:hashlib.sha256(b).hexdigest()
    target=f'displayed:{document}:{revision}'
    with w.workflow.connect() as db:
        row=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(target,)).fetchone()
        source='target_reviews';key=f'target_reviews:{row["id"]}' if row else None
        if row is None:
            row=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(f'stored:{document}:{revision}',)).fetchone()
            key=f'target_reviews:{row["id"]}' if row else None
        if row is None:
            row=db.execute("SELECT * FROM review_attempts WHERE document=? AND revision=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(document,revision)).fetchone()
            source='review_attempts';key=f'review_attempts:{row["id"]}' if row else None
        if row is None:
            row=db.execute("SELECT * FROM review_archive WHERE document=? AND revision=? AND stage='analyze' AND source='legacy_artifact' ORDER BY rowid DESC LIMIT 1",(document,revision)).fetchone()
            if row:source='legacy_artifact';key=row['key']
        if row is None:return {'available':False,'record':None,'body':None,'reason':'현재 보고서의 기술분석을 실행하세요.'}
        row=dict(row);row.setdefault('state','finished');row.setdefault('id',row.get('attempt'));row.setdefault('target',None)
        record={'attempt':row['id'],'source':source,'key':key,'target':row['target'],'revision':revision,'created':row['created'],'state':row['state'],'status':row['status'],'reason':''}
        def reject(reason):
            record['reason']=reason
            return {'available':False,'record':record,'body':None,'reason':reason}
        if row['state']!='finished':return reject('기술분석 실행 중입니다. 결과 저장을 기다리세요.' if row['state']=='running' else '최근 기술분석이 실패했습니다. 실행 기록의 실패 이유를 확인하세요.')
        try:
            payload=row['payload'].decode() if isinstance(row['payload'],bytes) else row['payload']
            body=json.loads(payload);evidence=json.loads(row['evidence'] or '{}')
            if not isinstance(body,dict) or not isinstance(evidence,dict):raise ValueError()
            content=[k for k in body if k not in ('status','model','usage','created','schema_version','version','effort')]
            if not content or not any(body[k] not in (None,'',{},[]) for k in content) and not (body.get('status')=='PASS' and any(isinstance(body.get(k),list) for k in ('issues','questions','sections','conflicts'))):raise ValueError()
        except (ValueError,TypeError,UnicodeError):return reject('저장된 기술분석 본문이 없거나 읽을 수 없습니다. 완료 결과로 사용하지 않았습니다.')
        archived=db.execute('SELECT payload_sha256 FROM review_archive WHERE key=?',(key,)).fetchone()
        if archived and archived['payload_sha256']!=sha(payload.encode()):return reject('저장된 기술분석의 보존 해시가 일치하지 않습니다. 결과를 사용하지 않았습니다.')
        if evidence.get('input_pdf_sha256') and evidence['input_pdf_sha256']!=original['sha256']:return reject('기술분석에 사용한 원본 PDF가 현재 문서와 다릅니다.')
        raw=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=? AND kind='report.raw.html'",(document,revision)).fetchone()
        raw_input=row['target']==f'stored:{document}:{revision}' or evidence.get('input_html_kind')=='report.raw.html'
        expected=sha(bytes(raw['payload'])) if raw_input and raw else sha(final)
        if evidence.get('input_html_sha256') and evidence['input_html_sha256']!=expected:return reject('기술분석에 사용한 HTML과 현재 저장 보고서가 다릅니다. 다른 결과를 재사용하지 않았습니다.')
        try:strict=source=='target_reviews' and row['target']==target and analysis_matches(row,verification)
        except (TypeError,ValueError,AttributeError):return reject('기술분석의 검증 연결 기록을 읽을 수 없습니다. 결과를 사용하지 않았습니다.')
        record.update(payload_sha256=sha(payload.encode()),current_review=bool(strict),reused=not strict,input_confirmed=bool(evidence.get('input_html_sha256') and evidence.get('input_pdf_sha256')),input_label='Terra 원본 HTML' if raw_input else '직원용 최종 HTML' if evidence.get('input_html_sha256') else '같은 저장 버전의 결과 · 과거 전송 해시 미기록')
        reason='' if strict else '같은 보고서 버전의 저장된 분석을 확인했습니다. 다시 실행하지 않고 다음 단계로 이동할 수 있습니다. 최신 독립검증을 반영한 새 분석이나 승인으로 처리하지 않습니다.'
        record['reason']=reason
        return {'available':True,'record':record,'body':body,'reason':reason}
