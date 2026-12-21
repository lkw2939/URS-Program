"""Actual logged-in stage3 -> scoped mocked CSS API -> append-only report/download."""
import sys,tempfile,hashlib,threading,io,base64
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from html_fixtures import ReportAI,RAW,PROMPT,visual_pdf
from urs.workspace import Workspace
from urs.web import make_app
from urs.review_state import check_layout
ROOT=Path(__file__).resolve().parents[1]
def main():
 with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('a','fixture-password-123');project=w.create_project('a','부분 CSS 시험');doc=w.upload('a',project,'fixture.pdf',visual_pdf());w.save_report_settings('a',PROMPT)
  provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('a',doc,'report');old=w.report_html('a',doc,revision=1);check_layout(w,'a',doc,1,hashlib.sha256(old).hexdigest());calls=[]
  from urs import targets
  targets.run(w,'a',doc,f'displayed:{doc}:1','verify')
  attempt=targets.overview(w,'a',doc,f'displayed:{doc}:1')['reviews']['verify']['attempt']
  with w.workflow.connect() as db:review_before=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  from PIL import Image
  buffer=io.BytesIO();Image.new('RGB',(160,90),'green').save(buffer,format='PNG');reference=buffer.getvalue();reference_path=Path(tmp)/'employee-capture.png';reference_path.write_bytes(reference)
  def refine(*a):
   calls.append(a);scope=a[5]['scoped_css_repair'];assert scope['employee_capture_request'];assert any(s.get('employee_reference') and s['sha256']==hashlib.sha256(reference).hexdigest() for s in a[6]);selector=next(s for s in scope['allowed_selectors'] if 'h1:' in s);return a[4].replace('</style>','\n'+selector+' { margin-bottom: 20px; }</style>')
  provider.refine_report_html=refine;server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(f'http://127.0.0.1:{server.server_port}');page.get_by_label('직원 ID').fill('a');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');result=page;result.goto(f'http://127.0.0.1:{server.server_port}/api/documents/{doc}/target-result.html?target=displayed:{doc}:1&stage=verify&attempt={attempt}');result.locator('#open-scoped-css').wait_for();result_url=result.url;assert result.locator('#open-scoped-css').get_attribute('target')=='_blank';result.locator('#result-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-scoped-css-result-entry.png'))
    with context.expect_page() as opened:result.locator('#open-scoped-css').click()
    page=opened.value;page.on('pageerror',lambda e:errors.append(str(e)));page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='3'&&document.querySelector('#review').getAttribute('aria-busy')==='false'")
    assert result.url==result_url and result.locator('#open-scoped-css').is_visible();assert page.locator('#review-css-form').is_visible();assert len(calls)==0 and w.status('a',doc)['revision']==1
    assert not page.locator('#review-css-manual').evaluate('(e)=>e.open');page.locator('#review-css-manual summary').click();page.locator('#review-css-captures').set_input_files(str(reference_path));page.locator('#review-css-capture-previews img').wait_for();page.wait_for_function("()=>[...document.querySelectorAll('#review-css-capture-previews img')].every(e=>e.complete&&e.naturalWidth>0)");page.locator('[data-capture-page="1"]').check();page.locator('#review-css-notes').fill('제목 아래 간격만 20px로 조정');page.locator('#review-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-scoped-css-form.png'));page.on('dialog',lambda d:d.accept());page.locator('#review-css-run').click();page.wait_for_function("()=>document.querySelector('#review-css-state').textContent.includes('새 버전 2')||document.querySelector('#review-css-state').textContent.includes('실패')",timeout=180000);assert '새 버전 2' in page.locator('#review-css-state').inner_text(),page.locator('#review-css-state').inner_text()
    assert page.locator('#review').get_attribute('data-current-step')=='3';assert len(calls)==1;assert '제목 아래 간격만 20px로 조정' in calls[0][5]['employee_layout_request'];assert w.report_html('a',doc,revision=1)==old;new=w.report_html('a',doc,revision=2);assert b'margin-bottom: 20px' in new;assert len(provider.calls)==2
    with w.workflow.connect() as db:assert [tuple(r) for r in db.execute('SELECT * FROM target_reviews')]==review_before
    from urs.flow import state
    assert state(w,'a',doc)['steps'][2]['passed']
    with context.expect_page() as opened:page.locator('#review-css-result').click()
    report=opened.value;report.wait_for_load_state();assert report.locator('h1').evaluate('(e)=>getComputedStyle(e).marginBottom')=='20px';assert report.locator('img').evaluate_all('(es)=>es.every(e=>e.complete&&e.naturalWidth&&e.getBoundingClientRect().width>0)');assert abs(report.locator('[data-urs-page]').evaluate('(e)=>e.getBoundingClientRect().height')-297*96/25.4)<2
    response=context.request.get(report.url+'&download=1');assert response.body()==new
    report.screenshot(path=str(ROOT/'docs/evidence/workflow-scoped-css-report.png'));report.close();page.locator('#review-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-scoped-css-control.png'));assert not errors,errors
    # A whole-document response is rejected by the same real HTTP/button path.
    provider.refine_report_html=lambda *a:a[4].replace('margin: 23px','margin: 35px');page.locator('#review-css-open').click();page.wait_for_function("()=>document.querySelector('#review-css-state').textContent.includes('저장 버전 2')");page.locator('#review-css-manual summary').click();page.locator('#review-css-captures').set_input_files(str(reference_path));page.locator('#review-css-capture-previews img').wait_for();page.wait_for_function("()=>[...document.querySelectorAll('#review-css-capture-previews img')].every(e=>e.complete&&e.naturalWidth>0)");page.locator('[data-capture-page="1"]').check();page.locator('#review-css-notes').fill('이 쪽만 수정');page.locator('#review-css-run').click();page.wait_for_function("()=>document.querySelector('#message').dataset.state==='failed'",timeout=180000);assert '기존 CSS' in page.locator('#message').inner_text();assert '수정 실패' in page.locator('#review-css-state').inner_text();assert w.status('a',doc)['revision']==2;assert w.report_html('a',doc,revision=2)==new
    # A genuinely later generation makes this result historical, with CSS next.
    w.run('a',doc,'report');result.reload();result.wait_for_function("()=>document.querySelector('#work-title').textContent==='이전 검증 결과'");assert result.locator('#next-stage').is_enabled();historical_url=result.url
    with context.expect_page() as opened:result.locator('#next-stage').click()
    css=opened.value;css.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='2'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert result.url==historical_url and result.locator('#work-title').is_visible();assert result.locator('#open-scoped-css').get_attribute('aria-disabled')=='true';css.close();assert w.report_html('a',doc,revision=1)==old;browser.close()
   print('PASS: logged-in stage3 selected-element CSS -> one mock refinement -> new version -> visible photos/A4/open/download exact bytes; original retained; out-of-scope HTTP response rejected; result-page dedicated CSS link opens stage3 form in a new tab without navigating the result; historical CSS navigation also opens a separate tab; fixture-only later-generation scenario; no paid calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
