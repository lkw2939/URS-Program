"""Real logged-in five-screen path, fixture transport only; one post-CSS review."""
import sys,io,json,tempfile,threading,hashlib
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]
BEFORE='고객은 시험을 반드시 수행해야 합니다.'
AFTER='고객의 시험 수행을 권장합니다.'
def main():
 env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'mock-terra','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 calls=[]
 def wire(req,**kw):
  body=json.loads(req.data)
  if req.full_url.endswith('/input_tokens'):answer={'input_tokens':12000}
  else:
   texts=[p['text'] for p in body['input'][0]['content'] if p['type']=='input_text'];html=next((t for t in texts if '<html' in t.lower() and '<body' in t.lower()),'')
   if 'Independently' in texts[0]:
    calls.append('verify');assert BEFORE in html
    value=json.dumps({'status':'FAIL','issues':[{'page':1,'severity':'오류','issue_type':'translation','category':'obligation','before':BEFORE,'after':AFTER,'reason':'권장 사항이 의무로 번역됐습니다.','source_en':'The customer should perform the test.'},{'page':1,'issue_type':'customer','severity':'확인 필요','question_ko':'시험 시간의 적용 기준은 무엇인가요?','reason':'원문 기준 확인 필요'}]},ensure_ascii=False)
   elif 'Analyze equipment' in texts[0]:
    calls.append('analyze');assert AFTER in html and BEFORE not in html
    assert any('시험 시간의 적용 기준은 무엇인가요?' in t for t in texts)
    value=json.dumps({'status':'PASS','issues':[],'sections':[{'page':1,'text':'모의 사양 분석 완료'}],'conflicts':[],'questions':[]},ensure_ascii=False)
   else:
    calls.append('css');assert BEFORE in html
    value=html.replace('margin: 23px','margin: 25px')
   answer={'status':'completed','usage':{'input_tokens':12000,'output_tokens':500},'output':[{'content':[{'type':'output_text','text':value}]}]}
  response=io.BytesIO(json.dumps(answer).encode());response.status=200;return response
 with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',env,clear=True),patch('urllib.request.urlopen',side_effect=wire):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('fixture','fixture-password-123');project=w.create_project('fixture','단계별 검토 시험');doc=w.upload('fixture',project,'모의 기술사양서.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT)
  raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>'+BEFORE+'</p></section>');w.processing.provider=ReportAI(raw);w.run('fixture',doc,'report');original=w.report_html('fixture',doc,revision=1);w.processing.provider=None
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1000});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.get_by_role('button',name='단계별 검토 시험',exact=True).click();page.get_by_role('button',name='보고서 검토',exact=True).click()
    def screen(index):
     page.wait_for_function('(i)=>document.querySelector("#review")?.dataset.currentStep===String(i+1)&&document.querySelector("#review").getAttribute("aria-busy")==="false"',arg=index)
     assert page.locator('.flow-panel').count()==1 and page.locator('.flow-panel:visible').count()==1
     assert ' / 5 단계' in page.locator('#flow-count').inner_text()
     assert (f'/documents/{doc}/css' in page.url if index==1 else f'step={index+1}' in page.url)
     if index!=0:assert page.locator('#html-access').count()==0
     if index!=1:assert page.locator('#layout-editor').count()==0
     if index!=4:assert page.locator('#approval-panel').count()==0
    def next_step(index):page.locator('#flow-next').click();screen(index)
    def run_review(name):
     if name=='독립 검증 실행' and page.locator('#review-run-options').count():page.locator('#review-run-options').evaluate('(e)=>e.open=true')
     page.get_by_role('button',name=name,exact=True).click();page.wait_for_function("()=>!!document.querySelector('#confirm-review-run')||['completed','failed'].includes(document.querySelector('#message').dataset.state)");
     assert page.locator('#message').get_attribute('data-state')!='failed',page.locator('#message').inner_text()
     if page.locator('#confirm-review-run').count():page.locator('#confirm-review-run').click()
     page.wait_for_function("()=>document.querySelector('#message').dataset.state==='completed'")
    screen(0);assert not calls
    guards=page.evaluate('''async ({doc,sha})=>{const me=await(await fetch('/api/me')).json();const send=async(action,body)=>(await fetch('/api/documents/'+doc+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf},body:JSON.stringify(body)})).status;return [await send('workflow-step',{step:3,revision:1}),await send('review-prepare',{stage:'verify',expected_revision:1,expected_sha256:sha}),await send('approve',{revision:1,note:'먼저 승인 불가',reviewed_outputs:['report.html']})]}''',{'doc':doc,'sha':hashlib.sha256(original).hexdigest()});assert guards==[409,409,409] and not calls
    page.screenshot(path=str(ROOT/'docs/evidence/workflow-report.png'),full_page=True)
    next_step(1);assert page.locator('#flow-next').is_disabled();assert page.locator('#confirm-layout').is_visible();old_detail=page.request.get(base+f'/api/documents/{doc}/detail').json()
    worker=context.new_page();worker.goto(base+f'/documents/{doc}/css');worker.locator('#edit-layout').click()
    worker.wait_for_function("()=>['completed','failed'].includes(document.querySelector('#message').dataset.state)",timeout=180000);assert worker.locator('#message').get_attribute('data-state')=='completed',worker.locator('#message').inner_text()
    assert worker.locator('#flow-next').is_enabled() and calls==['css']
    assert worker.locator('#message').get_attribute('data-operation')=='css'
    assert 'CSS 작업이 완료되었습니다.' in worker.locator('#message').inner_text()
    worker.locator('#message').screenshot(path=str(ROOT/'docs/evidence/workflow-css-complete-message.png'))
    page.wait_for_function("()=>!document.querySelector('#flow-next').disabled")
    assert '버전 2' in page.locator('#review-title').inner_text()
    with page.expect_response(lambda r: r.url.endswith('/'+doc+'/detail')) as focus_refresh:
     worker.close();page.bring_to_front();page.evaluate("()=>window.dispatchEvent(new Event('focus'))")
    # Deliver an older snapshot after a fresh response; it must not relock Next.
    held=[];requests=[]
    def reversed_detail(route):
     response=route.fetch();requests.append(route)
     if len(requests)==1:held.append((route,response))
     else:
      route.fulfill(response=response)
      if held:
       previous,previous_response=held.pop();previous.fulfill(response=previous_response,json=old_detail)
    page.route('**/api/documents/'+doc+'/detail',reversed_detail)
    page.evaluate('() => Promise.all([refreshReview(),refreshReview()])')
    page.unroute('**/api/documents/'+doc+'/detail',reversed_detail)
    assert len(requests)>=2
    assert '버전 2' in page.locator('#review-title').inner_text(),page.locator('#review-title').inner_text()
    assert page.locator('#flow-next').is_enabled()
    page.screenshot(path=str(ROOT/'docs/evidence/workflow-css.png'),full_page=True)
    # Direct CSS destination restores after reload and login, without selecting a file.
    fresh=browser.new_context();entry=fresh.new_page();entry.goto(base+f'/documents/{doc}/css');entry.get_by_label('직원 ID').fill('fixture');entry.get_by_label('비밀번호',exact=True).fill('fixture-password-123');entry.get_by_role('button',name='로그인',exact=True).click();entry.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='2'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert entry.locator('#layout-editor').is_visible();entry.reload();entry.locator('#layout-editor').wait_for();entry.screenshot(path=str(ROOT/'docs/evidence/workflow-css-direct.png'),full_page=True);fresh.close()
    next_step(2);assert page.locator('#flow-next').is_disabled()
    page.get_by_role('button',name='독립 검증 실행',exact=True).click();page.locator('#confirm-review-run').wait_for()
    page.get_by_role('button',name='취소',exact=True).click()
    page.wait_for_function("()=>document.querySelector('#message').dataset.state==='cancelled'")
    assert '유료 API를 호출하지 않았습니다' in page.locator('#message').inner_text()
    assert calls==['css'] and page.locator('#flow-next').is_disabled()
    assert '0건' in page.locator('#saved-reviews-link').inner_text()
    page.locator('#message').screenshot(path=str(ROOT/'docs/evidence/workflow-review-cancel-message.png'))
    run_review('독립 검증 실행');assert calls==['css','verify']
    assert '독립검증 결과가 저장되었습니다.' in page.locator('#message').inner_text()
    assert page.locator('#message').get_attribute('data-operation')=='verify'
    page.locator('#review-result-archive').evaluate('(e)=>e.open=true')
    with page.context.expect_page() as opened:page.get_by_role('button',name='독립검증 결과 보기',exact=True).click()
    result=opened.value;result.on('pageerror',lambda e:errors.append(str(e)));result.wait_for_load_state();result.locator('[data-issue="0"] [data-after]').fill(AFTER);result.locator('[data-issue="0"] [data-save-item]').click();result.wait_for_function("()=>document.querySelector('#correction-status').textContent.includes('버전 3')",timeout=180000)
    result.wait_for_function("()=>!document.querySelector('#next-stage').disabled");assert '기술분석으로 이동' in result.locator('#next-stage').inner_text();assert 'AI 재검증 전' in result.locator('#review-completion').inner_text();assert result.locator('#reverify').is_enabled();assert calls==['css','verify']
    result.screenshot(path=str(ROOT/'docs/evidence/workflow-corrected.png'),full_page=True)
    # Actual next button goes directly to analysis on the corrected report; no final-review screen.
    result.locator('#next-stage').click();result.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='4'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert result.locator('.flow-panel').count()==1;result.close()
    page.bring_to_front();page.wait_for_function("()=>!document.querySelector('#flow-next').disabled");screen(2);assert page.locator('#flow-next').is_enabled();next_step(3);run_review('기술 분석 실행');assert calls==['css','verify','analyze']
    page.locator('#analysis-archive').evaluate('(e)=>e.open=true')
    with page.context.expect_page() as opened:page.get_by_role('button',name='분석 실행 기록 보기 (상세)',exact=True).click()
    technical=opened.value;technical.wait_for_load_state();assert '시험 시간의 적용 기준은 무엇인가요?' not in technical.locator('.technical-narrative').inner_text()
    with context.expect_page() as opened:technical.locator('#customer-question-document').click()
    questions=opened.value;questions.wait_for_load_state();assert '시험 시간의 적용 기준은 무엇인가요?' in questions.locator('body').inner_text();questions.close();technical.close()
    next_step(4);page.locator('#approval-note').fill('직원 검토 메모 임시 저장');page.locator('#flow-back').click();screen(3);next_step(4);assert page.locator('#approval-note').input_value()=='직원 검토 메모 임시 저장'
    for index in (3,2,1,0):page.locator('#flow-back').click();screen(index)
    assert calls==['css','verify','analyze'];assert w.report_html('fixture',doc,revision=1)==original
    final=w.report_html('fixture',doc,revision=3);assert AFTER.encode() in final and BEFORE.encode() not in final
    with w.workflow.connect() as db:
     review=db.execute("SELECT status FROM target_reviews WHERE stage='verify'").fetchall();assert len(review)==1 and review[0][0]=='FAIL'
     evidence=json.loads(db.execute("SELECT evidence FROM target_reviews WHERE stage='analyze'").fetchone()[0]);assert evidence['review_basis']['status']=='EMPLOYEE_COMPLETE' and evidence['review_basis']['source']['revision']==2
    # Activate the same download link by keyboard after checking its saved version.
    # This exercises native link activation without relying on pointer coordinates.
    assert page.locator('#final-html').get_attribute('href').endswith('revision=3')
    assert page.locator('#final-html').get_attribute('download') == 'report.html'
    page.locator('#final-html').focus()
    with page.expect_download() as download:page.locator('#final-html').press('Enter')
    assert Path(download.value.path()).read_bytes()==final
    offline=browser.new_context(offline=True,java_script_enabled=False);local=offline.new_page();local.set_content(final.decode(),wait_until='load');assert local.locator('img').evaluate_all('(imgs)=>imgs.length===3&&imgs.every(i=>i.complete&&i.naturalWidth>0&&getComputedStyle(i).display!=="none")');box=local.locator('[data-urs-page]').bounding_box();assert abs(box['width']-210*96/25.4)<2 and abs(box['height']-297*96/25.4)<2
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(ROOT/'docs/evidence/workflow-mobile.png'),full_page=True)
    assert not errors,errors;page.goto('about:blank');browser.close()
    print('PASS: five unmodified login screens, CSS before one verify, typed correction saved v3, free browser audit, employee completion distinct from immutable AI FAIL, direct analysis on corrected HTML, customer handoff, optional paid recheck never called, guarded jumps, login/reload CSS restore, free back navigation, approval draft preserved, exact download/offline photos/A4. Three MOCK calls (CSS, verify, analysis), zero real API calls. Expert qualification approval remains enforced.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
