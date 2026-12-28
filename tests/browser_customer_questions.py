"""Actual authenticated correction/question links and downloadable Korean annotated HTML; mocks only."""
import sys,tempfile,threading,hashlib,re,json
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
def main():
 with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('a','fixture-password-123');project=w.create_project('a','고객 질문 표시 시험');doc=w.upload('a',project,'모의 URS 보고서.pdf',visual_pdf());w.save_report_settings('a',PROMPT)
  raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>시험은 <strong>6시간</strong>입니다.</p><p>폭은 48인치(1217 mm)입니다.</p></section>');provider=ReportAI(raw);w.processing.provider=provider;w.run('a',doc,'report');old=w.report_html('a',doc,revision=1);sha=hashlib.sha256(old).hexdigest();check_layout(w,'a',doc,1,sha);target=f'displayed:{doc}:1'
  def review(body):
   with patch.object(provider,'review_pdf',return_value=body):targets.run(w,'a',doc,target,'verify')
  review({'status':'PASS','issues':[{'issue_type':'customer','page':1,'question_ko':'이전 질문은 남아 있나요?'}]})
  questions=[{'page':1,'title_ko':'인수 시험 시간','question_ko':'시험 6시간은 어떤 운전 조건인가요?','why_ko':'검수 기준과 견적을 같은 시험 조건으로 정해야 합니다.','report_quote_ko':'시험은 6시간입니다.'},{'page':1,'title_ko':'롤 폭 치수','question_ko':'48인치와 1217 mm 중 어느 치수가 기준인가요?','why_ko':'롤 폭에 따라 설비의 유효 작업 폭이 달라집니다.'},{'page':1,'title_ko':'도면 단위','question_ko':'이 도면의 치수 단위는 무엇인가요?','why_ko':'단위가 없으면 부품 크기를 정할 수 없습니다.'}]
  review({'status':'FAIL','issues':[{'page':1,'issue_type':'program','title_ko':'사진 잘림 확인','problem_ko':'사진에 옆 표 일부가 들어 있습니다.'}],'customer_questions':questions});attempt=targets.overview(w,'a',doc,target)['reviews']['verify']['attempt']
  with w.workflow.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1360,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}';page.goto(base);page.get_by_label('직원 ID').fill('a');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    page.goto(base+f'/api/documents/{doc}/target-result.html?target={target}&stage=verify&attempt={attempt}');assert page.locator('[data-css-finding]').count()==1;assert '사진 잘림 확인' in page.locator('body').inner_text();assert '시험 6시간은 어떤 운전 조건인가요?' not in page.locator('body').inner_text();assert '확인 필요 -' not in page.locator('body').inner_text()
    assert page.get_by_role('link',name='고객 질문 문서 보기',exact=True).count()==0
    question=context.new_page();question.goto(base+f'/api/documents/{doc}/customer-questions.html');question.wait_for_load_state();body=question.locator('body').inner_text();assert '이전 질문은 남아 있나요?' not in body;assert '사진 잘림 확인' not in body;assert question.locator('.question').count()==3;assert question.locator('[data-email-question]').count()==3;question.locator('#email-language').select_option('ko');question.locator('[data-email-question]').nth(0).check();assert questions[0]['question_ko'] in question.locator('#email-body').input_value();assert '안녕하세요. 우도산기입니다.' in question.locator('#email-body').input_value();question.screenshot(path=str(ROOT/'docs/evidence/review-customer-questions.png'),full_page=True)
    with context.expect_page() as opened:question.get_by_role('link',name='고객 확인 표시 보고서 보기 · 사진 포함',exact=True).click()
    marked=opened.value;marked.on('pageerror',lambda e:errors.append(str(e)));marked.wait_for_load_state();marked.wait_for_function("()=>[...document.querySelectorAll('img')].every(e=>e.complete&&e.naturalWidth>0)");marked.wait_for_function("()=>[...document.querySelectorAll('.urs-q-note')].every(e=>getComputedStyle(e).display==='block')")
    assert marked.locator('img').count()==3;assert marked.locator('img').evaluate_all('(es)=>es.every(e=>e.getBoundingClientRect().width>0&&e.getBoundingClientRect().height>0)');assert marked.locator('mark').count()>=3;assert marked.locator('mark').first.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(255, 242, 100)';paper=marked.locator('[data-urs-page]').bounding_box();assert abs(paper['width']-210*96/25.4)<1 and abs(paper['height']-297*96/25.4)<1
    notes=marked.locator('.urs-q-note').evaluate_all('(es)=>es.map(e=>({x:e.getBoundingClientRect().x,y:e.getBoundingClientRect().y,b:e.getBoundingClientRect().bottom,font:getComputedStyle(e).fontSize}))');assert all(n['x']>paper['x']+paper['width'] and n['font']=='11px' for n in notes);ordered=sorted(notes,key=lambda n:n['y']);assert all(ordered[n]['y']>=ordered[n-1]['b'] for n in range(1,len(ordered)));assert '문장 위치는 확인하지 못했습니다' in marked.locator('.urs-q-note').last.inner_text()
    clean=marked.locator('body').evaluate('''e=>{const copy=e.cloneNode(true);copy.querySelectorAll('[data-urs-question-owned],#urs-question-positioner,#urs-question-note-data').forEach(n=>n.remove());return copy.textContent}''');original=context.new_page();original.goto(base+f'/api/documents/{doc}/report.html?revision=1');assert original.locator('body').text_content()==clean;assert marked.locator('img').evaluate_all('(es)=>es.map(e=>e.getAttribute("src"))')==original.locator('img').evaluate_all('(es)=>es.map(e=>e.getAttribute("src"))');marked.screenshot(path=str(ROOT/'docs/evidence/review-customer-marked-report.png'),full_page=True)
    with question.expect_download() as downloaded:question.get_by_role('link',name='표시본 HTML 내려받기').click()
    path=Path(tmp)/'customer-report.html';downloaded.value.save_as(path);assert path.read_bytes()!=old;offline=browser.new_page();offline.set_content(path.read_text());offline.wait_for_function("()=>[...document.querySelectorAll('img')].every(e=>e.complete&&e.naturalWidth>0)");assert offline.locator('mark').count()>=3;assert offline.locator('img').count()==3
    pinned=marked.url;assert marked.locator('.urs-q-banner a').count()==0;assert w.report_html('a',doc,revision=1)==old;assert w.status('a',doc)['revision']==1
    with w.workflow.connect() as db:assert [tuple(r) for r in db.execute('SELECT * FROM target_reviews')]==before
    review({'status':'PASS','issues':[]});assert context.request.get(pinned).status==409;question.reload();assert question.locator('.question').count()==0;assert not errors,errors;browser.close()
   print('PASS: authenticated correction list excludes customer questions; latest-source separate document, selectable fixed-greeting email, Korean exact/unique highlights and small reasons; ambiguous locations explicit; original A4 dimensions/body/image src/history unchanged; 3 photos visible online and from downloaded HTML bytes without PDF picker (file URL blocked by browser policy); stale annotation links blocked. Zero real API calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
