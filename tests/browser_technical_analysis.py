"""Actual technical button -> saved readable result -> same-report employee approval.
Synthetic PDF/temp DB and fixture provider only; no real OpenAI calls or approvals.
"""
import sys,copy,json,tempfile,threading,hashlib,io
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from urs.workspace import Workspace
from urs.web import make_app
from urs import targets
from urs.review_state import check_layout
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]
QUESTION='120 mm와 125 mm는 같은 방향에서 측정한 외측 치수인가요?'
WHY='상자의 폭과 그리퍼가 잡을 수 있는 범위를 같은 기준으로 비교해야 합니다.\n\n서로 다른 방향이나 내측·외측 치수라면 숫자만 비교해서 충돌이라고 판단할 수 없습니다.'
IMPACT='같은 기준인데 상자 폭이 그리퍼 범위를 넘으면 잡기 실패와 설비 정지가 생길 수 있습니다. 그리퍼 교체 여부는 견적과 납기에도 영향을 줍니다.'
ANSWER='길이·폭·높이의 방향, 내측·외측 구분, 공차가 표시된 상자 도면과 그리퍼 허용 범위를 요청합니다.'
EFFECT='같은 방향의 외측 최대 치수를 확인한 뒤 그리퍼 범위와 비교하여 부품 선정과 시험 조건을 결정합니다.'
BODY={'status':'PASS','issues':[],
 'questions':[{'page':1,'title_ko':'상자와 그리퍼 치수의 기준을 확인해야 합니다','requirement_ko':'상자 폭 120 mm, 그리퍼 조건 125 mm','concern_ko':'어느 방향의 내측·외측 치수인지 명확하지 않습니다.','why_ko':WHY,'impact_ko':IMPACT,'question_ko':QUESTION,'expected_answer_ko':ANSWER,'decision_effect_ko':EFFECT,'origin_ko':'이번 URS 자체 기술분석에서 발견','source_en':'Carton width: 120 mm. Gripper: 125 mm.'}],
 'conflicts':[{'page':1,'title_ko':'서로 다른 치수 기준일 가능성이 있습니다','text':'두 수치가 같은 측정 기준인지 먼저 확인합니다.','reason':'적용 대상이 다른 수치를 임의로 오류라고 단정하면 불필요한 설계 변경이 생깁니다.'}],
 'sections':[{'page':1,'title_ko':'그리퍼 선정 기준','text':'치수, 공차와 제품 방향을 함께 비교해야 합니다. 모델 SKU-5는 원문 표기를 보존합니다.'}]}

BODY['report']={'introduction_ko':'이 보고서는 상자와 그리퍼의 치수 기준이 설계와 검수에 어떤 영향을 주는지 검토합니다. 모델 SKU-5의 실제 선정 가능 여부는 원문의 치수와 측정 조건을 함께 보아야 판단할 수 있습니다.', 'sections':[{'title_ko':'치수 기준을 먼저 합의해야 하는 이유','paragraphs_ko':[WHY,IMPACT,'이 쟁점은 모델 SKU-5의 선정 기준에 관한 것입니다.',QUESTION+' '+ANSWER,EFFECT],'pages':[1],'evidence':[{'page':1,'source_en':'Carton width: 120 mm. Gripper: 125 mm.'}]}], 'conclusion_ko':'따라서 수치 차이를 곧바로 설계 오류라고 단정하기보다 같은 측정 기준의 도면을 확보한 뒤 선정 범위와 시험 조건을 확정해야 합니다.'}

def main():
 env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'mock-terra','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Real API forbidden')),patch('urs.costing.count_input_tokens',return_value=12000):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('fixture','fixture-password-123');project=w.create_project('fixture','기술분석 이동 시험');doc=w.upload('fixture',project,'모의 URS 치수 검토.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT)
  provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('fixture',doc,'report');original=w.report_html('fixture',doc,revision=1)
  check_layout(w,'fixture',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
  with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[{'page':1,'issue_type':'customer','question_ko':'인수 시험 시간의 기준은 무엇인가요?','reason':'시험 시간의 적용 기준이 명확하지 않습니다.'}]}):targets.run(w,'fixture',doc,target,'verify')
  calls=[]
  def analysis(task,pdf,name,html,**kwargs):
   assert task=='technical_analysis' and html==original.decode() and pdf==w.original('fixture',doc)['original'];assert kwargs['customer_findings'][0]['question']=='인수 시험 시간의 기준은 무엇인가요?'
   calls.append(task);return copy.deepcopy(BODY)
  provider.review_pdf=analysis
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    update={'automatic_restart':True,'update_pending':True,'loaded_commit':'fixture','loaded_version':'fixture-old','error':''}
    page.route('**/api/server-status',lambda route:route.fulfill(json=update))
    page.locator('#new-project input').fill('작성 중인 프로젝트')
    page.wait_for_function("()=>document.querySelector('#server-update').textContent.includes('업데이트 대기 중')",timeout=12000)
    update.update(update_pending=False,loaded_version='fixture-new')
    page.wait_for_function("()=>document.querySelector('#server-update').textContent.includes('업데이트 적용 완료')",timeout=12000)
    assert page.locator('#new-project input').input_value()=='작성 중인 프로젝트'
    page.screenshot(path=str(ROOT/'docs/evidence/workflow-server-update.png'),full_page=True)

    page.goto(base+f'/?document={doc}&step=4');page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='4'&&document.querySelector('#review').getAttribute('aria-busy')==='false'")
    assert page.locator('#flow-next').inner_text()=='검토 마치고 다음 →' and page.locator('#flow-next').is_disabled();assert page.locator('.flow-panel').count()==1
    page.get_by_role('button',name='기술 분석 실행',exact=True).click();page.locator('#confirm-review-run').click();page.wait_for_function("()=>document.querySelector('#message').dataset.state==='completed'")
    assert calls==['technical_analysis'] and page.locator('#flow-next').is_enabled()
    page.locator('#analysis-archive').evaluate('(e)=>e.open=true')
    with context.expect_page() as opened:page.get_by_role('button',name='분석 실행 기록 보기 (상세)',exact=True).click()
    result=opened.value;result.on('pageerror',lambda e:errors.append(str(e)));result.wait_for_load_state();result.wait_for_function("()=>!document.querySelector('#analysis-next').disabled")
    for text in [QUESTION,IMPACT,ANSWER,EFFECT,'SKU-5']:assert text in result.locator('main').inner_text(),text
    assert result.locator('.technical-summary').count()==0
    assert '검토 배경과 주요 사양' not in result.locator('.technical-narrative').inner_text()
    assert result.locator('.technical-number').first.inner_text()=='1.'
    assert abs(result.locator('main').bounding_box()['width']-210*96/25.4)<2
    assert result.locator('.technical-section h2').all_text_contents()[0]=='기술 쟁점'
    assert result.locator('.technical-source').first.is_visible() and 'Carton width: 120 mm' in result.locator('.technical-source').first.inner_text()
    assert result.locator('.narrative-report .readable-text').count()>=6
    assert result.locator('[data-analysis-next]').count()==2 and result.locator('#analysis-next-bottom').is_enabled()
    assert result.locator('.narrative-report .technical-source').first.is_visible()
    # The customer draft uses existing questions, with no new provider calls or stored-result edits.
    analysis_result=result
    with context.expect_page() as opened:analysis_result.locator('#customer-question-document').click()
    result=opened.value;result.wait_for_load_state()
    context.grant_permissions(['clipboard-read','clipboard-write'],origin=base)
    result.locator('#email-language').select_option('ko');choices=result.locator('[data-email-question]');assert choices.count()==2
    choices=result.locator('[data-email-question]')
    assert result.locator('#email-copy').is_disabled()
    choices.nth(1).check();assert QUESTION in result.locator('#email-body').input_value()
    assert '인수 시험 시간의 기준은 무엇인가요?' not in result.locator('#email-body').input_value()
    result.locator('#email-copy').click();result.wait_for_function("()=>document.querySelector('#email-feedback').textContent.includes('복사했습니다')")
    clip=result.evaluate('navigator.clipboard.readText()');assert QUESTION in clip and '안녕하세요. 우도산기입니다.' in clip and not clip.startswith('제목:')
    result.locator('#email-subject-copy').click();result.wait_for_function("()=>document.querySelector('#email-feedback').textContent.includes('제목을 복사했습니다')")
    assert result.evaluate('navigator.clipboard.readText()')==result.locator('#email-subject').input_value()
    result.locator('#email-body').fill(result.locator('#email-body').input_value()+'\n담당자 확인 요청을 추가했습니다.')
    choices.nth(0).check();assert '담당자 확인 요청' in result.locator('#email-body').input_value() and result.locator('#email-copy').is_disabled()
    result.locator('#email-rebuild').click();assert '인수 시험 시간의 기준은 무엇인가요?' in result.locator('#email-body').input_value()
    assert result.locator('#email-selection-count').inner_text()=='2개 선택'
    result.locator('#email-body').fill(result.locator('#email-body').input_value()+'\n회신 가능 일정도 부탁드립니다.')
    result.locator('#email-copy').click();result.wait_for_function("()=>document.querySelector('#email-feedback').textContent.includes('복사했습니다')")
    assert '회신 가능 일정도' in result.evaluate('navigator.clipboard.readText()') and calls==['technical_analysis']
    result.locator('#customer-email').scroll_into_view_if_needed();result.locator('#customer-email').screenshot(path=str(ROOT/'docs/evidence/technical-readable-email.png'))
    result.locator('[data-email-select="none"]').click();assert result.locator('#email-copy').is_disabled()
    result.locator('#email-rebuild').click();assert QUESTION not in result.locator('#email-body').input_value()
    result.locator('[data-email-select="all"]').click();assert result.locator('#email-selection-count').inner_text()=='2개 선택'
    # Clipboard permission failure is visible, and a manual selection remains available.
    result.evaluate("window.savedClipboard=navigator.clipboard;Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('denied')}}});document.execCommand=()=>false")
    result.locator('#email-copy').click();result.wait_for_function("()=>document.querySelector('#email-feedback').textContent.includes('Ctrl+C')")
    assert result.locator('#email-body').evaluate('(e)=>e.selectionEnd-e.selectionStart')>0
    result.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:window.savedClipboard})")
    result.close();result=analysis_result
    result.evaluate('window.scrollTo(0,0)')
    result.screenshot(path=str(ROOT/'docs/evidence/technical-readable-detailed.png'),full_page=True)
    result.locator('.technical-narrative').screenshot(path=str(ROOT/'docs/evidence/technical-readable-report.png'))
    result.set_viewport_size({'width':390,'height':844});assert result.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1')
    result.screenshot(path=str(ROOT/'docs/evidence/technical-readable-mobile.png'),full_page=True)
    result.set_viewport_size({'width':1280,'height':1100})
    printed=PdfReader(io.BytesIO(result.pdf(prefer_css_page_size=True,print_background=True)));assert all(abs(float(n.mediabox.width)-595.276)<2 and abs(float(n.mediabox.height)-841.89)<2 for n in printed.pages)
    text=''.join(''.join(n.extract_text() for n in printed.pages).split());assert all(''.join(t.split()) in text for t in [QUESTION,IMPACT,ANSWER,EFFECT,'SKU-5'])
    with w.workflow.connect() as db:
     row=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(target,)).fetchone();attempt=row['id'];saved_payload=row['payload'];saved_evidence=row['evidence'];assert json.loads(saved_payload)==BODY
    result.locator('#analysis-next-bottom').click();result.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert f'document={doc}' in result.url and result.locator('.flow-panel').count()==1
    result.screenshot(path=str(ROOT/'docs/evidence/technical-readable-next.png'),full_page=True)
    assert result.locator('#approve-document').is_disabled(),'Real expert qualification is still required; do not approve fixtures'
    # Main-stage arrow reaches that same approval screen, with no model call.
    page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review').dataset.currentStep==='5'");assert calls==['technical_analysis']
    result_url=base+f'/api/documents/{doc}/target-result.html?target={target}&stage=analyze&attempt={attempt}'
    result.goto(result_url);result.wait_for_function("()=>!document.querySelector('#analysis-next').disabled")
    result.locator('[data-analysis-refresh]').first.click();result.wait_for_function("()=>!document.querySelector('#analysis-next').disabled")
    result.locator('#analysis-next').click();result.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'");assert calls==['technical_analysis']
    # An empty new narrative is a failed attempt, never a saved complete report; old JSON remains.
    with patch.object(provider,'review_pdf',return_value={**copy.deepcopy(BODY),'report':{'sections':[]}}):targets.run(w,'fixture',doc,target,'analyze')
    with w.workflow.connect() as db:
     old=db.execute('SELECT payload,evidence FROM target_reviews WHERE id=?',(attempt,)).fetchone();assert old['payload']==saved_payload and old['evidence']==saved_evidence
     failed=db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(target,)).fetchone();assert failed['state']=='failed' and '본문이 비어' in json.loads(failed['evidence'])['reason']
    # A new NEEDS_REVIEW result never inherits the old PASS or silently becomes PASS.
    pending={**copy.deepcopy(BODY),'status':'NEEDS_REVIEW','issues':[{'page':1,'severity':'확인 필요','reason':'그리퍼 허용 범위의 근거 확인 필요'}]}
    with patch.object(provider,'review_pdf',return_value=pending):targets.run(w,'fixture',doc,target,'analyze')
    latest=targets.overview(w,'fixture',doc,target)['reviews']['analyze']['attempt'];result.goto(base+f'/api/documents/{doc}/target-result.html?target={target}&stage=analyze&attempt={latest}');result.wait_for_function("()=>document.querySelector('#analysis-next-reason').textContent.includes('다음 단계')");assert result.locator('#analysis-next').is_enabled()
    result.screenshot(path=str(ROOT/'docs/evidence/technical-readable-blocked.png'),full_page=True)
    result.locator('#analysis-next').click();result.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'")
    assert result.locator('#approve-document').is_disabled() and 'PASS' in result.locator('#approval-reason').inner_text()
    with w.workflow.connect() as db:
     row=db.execute('SELECT status FROM target_reviews WHERE id=?',(latest,)).fetchone();assert row['status']=='NEEDS_REVIEW'
     event=db.execute("SELECT detail FROM events WHERE job=? AND action='technical_review_advanced' ORDER BY id DESC LIMIT 1",(doc,)).fetchone();assert json.loads(event['detail'])['ai_status']=='NEEDS_REVIEW'
    with patch.object(provider,'review_pdf',return_value={**copy.deepcopy(pending),'status':'FAIL'}):targets.run(w,'fixture',doc,target,'analyze')
    fail_attempt=targets.overview(w,'fixture',doc,target)['reviews']['analyze']['attempt']
    result.goto(base+f'/api/documents/{doc}/target-result.html?target={target}&stage=analyze&attempt={fail_attempt}');result.wait_for_function("()=>!document.querySelector('#analysis-next').disabled")
    result.locator('#analysis-next').click();result.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'")
    from urs.workflow import Blocked
    with patch('urs.evaluation.require',return_value={'blocked':None}):
     try:w.approve_document('fixture',doc,1,'fixture review only',['report.html'])
     except Blocked as error:assert '기술분석' in str(error)
     else:raise AssertionError('Advancing must not bypass final approval')
    result.goto(result_url);result.wait_for_function("()=>document.querySelector('#analysis-next-reason').textContent.includes('최신')");assert result.locator('#analysis-next').is_disabled()
    # Real response schemas may contain arbitrary prose keys absent from the original prompt.
    varied={'status':'NEEDS_REVIEW','report_unused':{'overview_ko':'현장 조건과 범위를 먼저 검토합니다.'},'sections':[{'title_ko':'설비 구성 및 공급 범위','summary_ko':'공급 범위를 확정해야 설비 견적을 산정할 수 있습니다.','details':[{'analysis_ko':'재사용 범위와 새 장비 공급 범위를 구분해야 합니다.'}],'pages':[1]}],'conflicts':[{'id':'C06','finding_ko':'제품 높이 12 mm와 설비 최소 높이 18 mm가 서로 다릅니다.','question_id':8,'page':1}],'questions':[{'question_ko':'어느 구성을 사용할 계획인가요?','purpose_ko':'선정 기준을 확정하기 위해 필요합니다.','page':1}],'issues':[]}
    with patch.object(provider,'review_pdf',return_value=varied):targets.run(w,'fixture',doc,target,'analyze')
    varied_attempt=targets.overview(w,'fixture',doc,target)['reviews']['analyze']['attempt']
    result.goto(base+f'/api/documents/{doc}/target-result.html?target={target}&stage=analyze&attempt={varied_attempt}');result.wait_for_function("()=>!document.querySelector('#analysis-next').disabled")
    visible=result.locator('.technical-narrative').inner_text()
    for text in ('제품 높이 12 mm',):assert text in visible,text
    for raw in ('finding_ko','question_id','C06','추가 근거 기록','쪽 PDF'):assert raw not in visible,raw
    assert result.locator('.technical-narrative details').count()==0
    assert '공급 범위를 확정해야' not in visible and '현장 조건과 범위' not in visible
    result.locator('.technical-narrative').screenshot(path=str(ROOT/'docs/evidence/technical-readable-variable-fields.png'))
    with w.workflow.connect() as db:assert json.loads(db.execute('SELECT payload FROM target_reviews WHERE id=?',(varied_attempt,)).fetchone()['payload'])==varied
    # Same report with newer analysis PASS: the old result still cannot navigate as latest.
    assert w.report_html('fixture',doc,revision=1)==original and w.status('fixture',doc)['revision']==1
    with w.workflow.connect() as db:
     old=db.execute('SELECT payload,evidence FROM target_reviews WHERE id=?',(attempt,)).fetchone();assert old['payload']==saved_payload and old['evidence']==saved_evidence
    assert not errors,errors;browser.close()
    print('PASS: actual login/technical button with fixture response; source-led dimension review and independent handoff shown together; connected Korean narrative with spacious paragraphs and folded source evidence; A4 print text complete; result next button and main arrow open approval for the same report without selecting a file or another API call; qualification preserved; NEEDS_REVIEW can advance without changing the verdict or granting approval; old/failed results remain blocked; customer question selection, editable fixed-greeting email, actual clipboard copy and permission-denied fallback; original HTML and prior JSON/evidence unchanged. Zero real API calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
