"""Anonymous document-pair fixtures. No real customer material or model calls."""
import base64,uuid,json,hashlib
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.review_state import check_layout
from urs.review_archive import capture_artifact
PHOTO='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j7L8AAAAASUVORK5CYII='
HTML=('<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>body{font:18px/1.8 sans-serif;padding:32px;color:#153b46}img{width:80px;height:80px}</style></head><body><h1>모의 번역 URS</h1><p>시험용 요구 수량은 5개입니다.</p><img alt="모의 원본 사진" src="data:image/png;base64,'+PHOTO+'"><script>window.fixtureUnsafeScript=true;</script></body></html>').encode()
ANALYSIS=b'<!doctype html><html><head><meta charset="utf-8"></head><body><h1>Fixture technical analysis</h1><p>Confirm the operating time before acceptance.</p></body></html>'
def upload_request(title='모의 게시 문서'):
 return {'mode':'upload','title':title,'request_id':str(uuid.uuid4()),'report':{'name':'report.html','content':base64.b64encode(HTML).decode()},'analysis':{'name':'analysis.html','content':base64.b64encode(ANALYSIS).decode()}}
def stored_fixture(w,owner='author'):
 project=w.create_project(owner,'모의 제출 프로젝트');doc=w.upload(owner,project,'모의 저장 문서.pdf',visual_pdf());w.save_report_settings('boss',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run(owner,doc,'report');report=w.report_html(owner,doc,revision=1);check_layout(w,owner,doc,1,hashlib.sha256(report).hexdigest())
 body={'status':'NEEDS_REVIEW','sections':[{'title_ko':'모의 운전 조건','text':'시험 시간과 처리 속도를 함께 확인해야 합격 여부를 판단할 수 있습니다.'}],'questions':[{'question_ko':'인수 시험의 운전 시간은 몇 시간인가요?','why_ko':'운전 시간에 따라 인수 시험 일정이 달라집니다.','pages':[1]}],'issues':[],'conflicts':[]}
 payload=json.dumps(body,ensure_ascii=False)
 with w.workflow.connect() as db:db.execute("INSERT INTO artifacts VALUES(?,1,'analysis',?)",(doc,payload.encode()));capture_artifact(db,doc,1,'analysis',payload)
 return doc
