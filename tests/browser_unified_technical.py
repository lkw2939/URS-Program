"""Logged-in next arrow -> integrated stage 4 -> explicit mock analysis -> notes/email/approval."""
import sys,tempfile,threading,hashlib,json,copy
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.workspace import Workspace
from urs.web import make_app
from urs.review_state import check_layout
from urs import targets
ROOT=Path(__file__).resolve().parents[1]
QUESTION={'page':1,'title_ko':'시험 운전 조건 확인','question_ko':'인수 시험의 운전 조건은 무엇인가요?','why_ko':'적용 조건에 따라 검수 자재와 비용이 달라집니다.','report_quote_ko':'모델 제목 & 원문'}
BODY={'status':'NEEDS_REVIEW','issues':[],'sections':[{'title_ko':'내부 인터페이스 검토','finding_ko':'모델 UNIT-F의 2.5 mm 조립 공차는 내부 설계 담당자가 검토해야 합니다.'}],'conflicts':[],'questions':[{'page':1,'title_ko':'운전 모드 A 확인','question_ko':'적용 운전 속도를 알려주시겠습니까?','requirement_ko':'모드 A: 저속 운전','why_ko':'저속 시험의 합격 조건을 정해야 합니다.'},{'page':1,'title_ko':'운전 모드 B 확인','question_ko':'적용 운전 속도를 알려주시겠습니까?','requirement_ko':'모드 B: 고속 운전','why_ko':'고속 시험의 합격 조건을 정해야 합니다.'}],'report':{'sections':[{'title_ko':'시험 운전 조건이 불명확합니다','paragraphs_ko':['URS는 시험 운전을 요구하지만 운전 조건의 적용 범위가 명확하지 않습니다.',QUESTION['why_ko']],'pages':[1]}]}}
def main():
 env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'mock-terra','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')),patch('urs.costing.count_input_tokens',return_value=12000):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('a','fixture-password-123');project=w.create_project('a','통합 기술분석 시험');doc=w.upload('a',project,'모의 기술 검토.pdf',visual_pdf());w.save_report_settings('a',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('a',doc,'report');original=w.report_html('a',doc,revision=1);check_layout(w,'a',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
  finding={'page':1,'issue_type':'translation','severity':'error','title_ko':'수치 번역 확인','before':'120 mm','after':'125 mm','reason':'원문 수치와 번역을 확인해야 합니다.'}
  with patch.object(provider,'review_pdf',return_value={'status':'FAIL','issues':[finding],'customer_questions':[QUESTION]}):targets.run(w,'a',doc,target,'verify')
  calls=[]
  def analysis(*args,**kwargs):calls.append(args[0]);return copy.deepcopy(BODY)
  provider.review_pdf=analysis;server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1440,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}';page.goto(base);page.get_by_label('직원 ID').fill('a');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.goto(base+f'/?document={doc}&step=3');page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='3'");assert page.locator('#flow-next').is_disabled();assert page.locator('#unified-technical').count()==0;assert '남은 확인 항목 1개' in page.locator('#review-journey-title').inner_text();assert context.request.get(base+f'/api/documents/{doc}/technical-report').status==409
    page.locator('#review-journey').screenshot(path=str(ROOT/'docs/evidence/workflow-unified-review-pending.png'))
    page.locator('#review-primary-action').click()
    result=page.locator('#review-inline-result').element_handle().content_frame();result.locator('[data-no-change]').first.click();result.wait_for_function("()=>!document.querySelector('#next-stage').disabled");page.bring_to_front();page.wait_for_function("()=>!document.querySelector('#flow-next').disabled");assert not calls;assert '독립검증 검토가 끝났습니다' in page.locator('#review-journey-title').inner_text();page.locator('#review-journey').screenshot(path=str(ROOT/'docs/evidence/workflow-unified-review-done.png'))
    # Hold the real fragment request, navigate back, then deliver it while the
    # stage is detached. Returning must mount its own email controls correctly.
    pending=[];page.route('**/technical-report',lambda route:pending.append(route));page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='4'")
    for _ in range(20):
     if pending:break
     page.wait_for_timeout(100)
    assert pending;page.locator('#flow-back').click();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='3'");preview=context.request.get(base+f'/api/documents/{doc}/technical-report');assert preview.status==200;pending[0].fulfill(status=200,content_type='application/json',body=preview.text());page.unroute('**/technical-report');page.wait_for_function("()=>!!flowBank.querySelector('#unified-technical [data-email-question]')&&flowBank.querySelector('#technical-stage-report')?.dataset.loading===''")
    page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='4'");page.locator('#unified-status').wait_for();assert '기술분석 전' in page.locator('#unified-status').inner_text();assert QUESTION['question_ko'] in page.locator('#unified-technical').inner_text();assert page.locator('#flow-next').is_disabled();assert page.locator('.flow-panel').count()==1;assert page.locator('#view-verification').count()==0;assert not calls;page.screenshot(path=str(ROOT/'docs/evidence/workflow-unified-before-analysis.png'),full_page=True)
    page.get_by_role('button',name='기술 분석 실행',exact=True).click();page.locator('#confirm-review-run').click();page.wait_for_function("()=>document.querySelector('#message').dataset.state==='completed'");page.wait_for_function("()=>document.querySelector('#unified-status').textContent.includes('기술분석 완료')");assert calls==['technical_analysis'];assert '확인 필요' in page.locator('.unified-date').inner_text();assert page.locator('.unified-date').get_attribute('data-ai-verdict')=='NEEDS_REVIEW';assert 'UNIT-F' in page.locator('#unified-technical').inner_text();assert '2.5 mm' in page.locator('#unified-technical').inner_text();assert page.locator('.unified-question').count()==3;assert page.locator('[data-email-question]').count()==3;assert page.locator('#flow-next').is_enabled();assert page.locator('#review-journey').count()==0
    checks=page.locator('[data-email-question]');checks.nth(1).check();checks.nth(2).check();draft=page.locator('#email-body').input_value();assert '모드 A: 저속 운전' in draft and '모드 B: 고속 운전' in draft;assert '안녕하세요. 우도산기입니다.' in draft
    row=page.locator('.unified-question').first;row.locator('.question-note>summary').click();row.locator('[data-note-state]').select_option('answered');row.locator('[data-note-text]').fill('고객에게 시험 조건표를 받았습니다. 내부 검토는 진행 중입니다.');row.locator('[data-note-save]').click();row.locator('.question-note-state').filter(has_text='저장 완료').wait_for();assert w.report_html('a',doc,revision=1)==original
    page.locator('#email-body').fill(draft+'\n사용자가 직접 입력한 메일 문장입니다.');page.evaluate("window.dispatchEvent(new Event('focus'))");page.wait_for_timeout(600);assert '사용자가 직접 입력한' in page.locator('#email-body').input_value();assert len(calls)==1;page.locator('#flow-nav').evaluate("e=>e.style.visibility='hidden'");page.locator('#unified-technical').screenshot(path=str(ROOT/'docs/evidence/technical-readable-unified.png'));page.locator('#flow-nav').evaluate("e=>e.style.visibility=''")
    page.reload();page.locator('#unified-status').wait_for();assert '고객에게 시험 조건표를 받았습니다' in page.locator('.question-note-state').first.inner_text();assert len(calls)==1
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(ROOT/'docs/evidence/technical-readable-unified-mobile.png'),full_page=True);page.set_viewport_size({'width':1440,'height':1100})
    with context.expect_page() as opened:page.get_by_role('link',name='통합 보고서 새 탭으로 보기',exact=True).click()
    standalone=opened.value;standalone.locator('#unified-status').wait_for();assert 'UNIT-F' in standalone.locator('body').inner_text();assert standalone.locator('[data-email-question]').count()==3
    with context.expect_page() as opened:page.get_by_role('link',name='한국어 보고서의 질문 표시 보기 · 사진 포함',exact=True).click()
    marked=opened.value;marked.wait_for_function("()=>[...document.querySelectorAll('img')].every(e=>e.complete&&e.naturalWidth>0)");assert marked.locator('img').count()==3
    page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'");assert page.locator('#approve-document').is_disabled();assert len(calls)==1;assert w.report_html('a',doc,revision=1)==original
    with w.workflow.connect() as db:assert db.execute("SELECT status FROM target_reviews WHERE target=? AND stage='verify'",(target,)).fetchone()[0]=='FAIL';assert db.execute("SELECT COUNT(*) FROM artifacts WHERE document=? AND kind LIKE 'technical-question-note:%'",(doc,)).fetchone()[0]==1
    with patch.object(provider,'review_pdf',side_effect=RuntimeError('fixture review failure')):targets.run(w,'a',doc,target,'verify')
    page.goto(base+f'/?document={doc}&step=3');page.wait_for_function("()=>document.querySelector('#review-journey-title')?.textContent.includes('실패')");assert page.locator('#flow-next').is_disabled();assert '열람용 자료' in page.locator('#review-journey-text').inner_text();assert page.locator('#review-primary-action').inner_text()=='이전 검증 기록 확인';assert w.report_html('a',doc,revision=1)==original
    assert not errors,errors;browser.close()
   print('PASS: actual logged-in delayed-fragment/back/return navigation -> blocked next -> result/no-change -> refreshed clear completion/arrow -> stage-four integrated report only -> pre-analysis clearly labeled without API -> explicit one mock analysis -> internal/no-question findings and separate conditions preserved -> email multi-select -> note saved/reopened without report/verdict edits -> same-report onward navigation with approval still blocked. Zero real API calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
