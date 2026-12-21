"""A short action queue, approved suggested edits, explicit finish state and readable analysis."""
import sys,io,json,tempfile,threading
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from urs.workspace import Workspace
from urs import targets
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from browser_saved_reviews import start,stop,BEFORE,AFTER
ROOT=Path(__file__).resolve().parents[1]

def main():
 with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('fixture','fixture-password-123');project=w.create_project('fixture','간단 수정 시험');w.save_report_settings('fixture',PROMPT)
  base_raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1')
  finding={'page':1,'severity':'오류','issue_type':'translation','title_ko':'권장 사항을 의무로 번역했습니다.','before':BEFORE,'after':AFTER,'reason':'원문은 권장 사항입니다. 의무 조건으로 견적하지 않도록 수정합니다.','source_en':'The customer should perform the test.'}
  def fixture(name,extra,items):
   doc=w.upload('fixture',project,name,visual_pdf());provider=ReportAI(base_raw.replace('</section>',extra+'</section>'));w.processing.provider=provider;w.run('fixture',doc,'report');target=f'displayed:{doc}:1'
   with patch.object(provider,'review_pdf',return_value={'status':'FAIL','issues':items}):targets.run(w,'fixture',doc,target,'verify')
   return doc,target,targets.overview(w,'fixture',doc,target)['reviews']['verify']['attempt']
  doc,target,attempt=fixture('모의 간단 수정.pdf','<p>'+BEFORE+'</p>',[finding,{'page':1,'issue_type':'customer','severity':'확인 필요','reason':'원문의 시험 시간 확인 필요','question_ko':'4시간과 2시간 중 어느 시험 기준을 적용하나요?'}]);original=w.report_html('fixture',doc,revision=1)
  duplicate,duplicate_target,duplicate_attempt=fixture('모의 반복 문구.pdf','<p>'+BEFORE+'</p><p>'+BEFORE+'</p>',[finding])
  unknown,unknown_target,unknown_attempt=fixture('모의 수정안 없음.pdf','<p>'+BEFORE+'</p>',[{**finding,'after':''}])
  unchanged,unchanged_target,unchanged_attempt=fixture('모의 수정 불필요.pdf','<p>'+AFTER+'</p>',[{**finding,'before':AFTER,'after':BEFORE,'reason':'현재 번역을 다시 확인하라는 모델 지적입니다.'}]);unchanged_html=w.report_html('fixture',unchanged,revision=1)
  # A display finding can be resolved by a free browser check, without new CSS/model calls.
  program=w.upload('fixture',project,'모의 사진 표시 확인.pdf',visual_pdf());program_provider=ReportAI(base_raw);w.processing.provider=program_provider;w.run('fixture',program,'report')
  from urs.review_state import check_layout
  html=w.report_html('fixture',program);check_layout(w,'fixture',program,1,__import__('hashlib').sha256(html).hexdigest())
  program_target=f'displayed:{program}:1'
  with patch.object(program_provider,'review_pdf',return_value={'status':'FAIL','issues':[{'page':1,'issue_type':'program','category':'image_visibility','reason':'사진 숨김 표시를 확인해야 합니다.'}]}):targets.run(w,'fixture',program,program_target,'verify')
  program_attempt=targets.overview(w,'fixture',program,program_target)['reviews']['verify']['attempt']
  server,thread,base=start(w)
  try:
   with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=b.new_context(viewport={'width':1280,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    def open_result(d,t,a):page.goto(base+f'/api/documents/{d}/target-result.html?target={t}&stage=verify&attempt={a}');page.locator('#work-title').wait_for()

    open_result(program,program_target,program_attempt)
    assert 'CSS로 이동' in page.locator('#next-stage').inner_text()
    assert '무료' in page.locator('#next-stage-reason').inner_text()
    with w.workflow.connect() as db:before_usage=[tuple(r) for r in db.execute('SELECT * FROM ai_usage')]
    css=context.new_page();css.goto(base+f'/documents/{program}/css')
    css.locator('#confirm-layout').click();css.wait_for_function("()=>document.querySelector('#message').dataset.state==='completed'",timeout=180000)
    page.bring_to_front();page.evaluate("()=>window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("()=>document.querySelector('#next-stage').textContent.includes('기술분석으로 이동')")
    assert page.locator('#next-stage').is_enabled() and len(program_provider.calls)==1
    with w.workflow.connect() as db:
     assert before_usage==[tuple(r) for r in db.execute('SELECT * FROM ai_usage')]
     assert db.execute('SELECT status FROM target_reviews WHERE id=?',(program_attempt,)).fetchone()[0]=='FAIL'
    css.close()
    open_result(doc,target,attempt);assert '남은 확인 1개'==page.locator('#work-title').inner_text();assert page.locator('#next-stage').is_disabled()
    card=page.locator('[data-issue="0"]');assert card.locator('[data-before]').input_value()==BEFORE and card.locator('[data-after]').input_value()==AFTER
    assert card.locator('[data-before]').is_visible() and card.locator('[data-after]').is_visible();assert card.locator('[data-save-item]').is_visible() and card.locator('[data-save-item]').is_enabled();assert not card.locator('.finding-explanation').evaluate('(e)=>e.open');assert not page.locator('.review-records').evaluate('(e)=>e.open');assert page.locator('#bulk-corrections,[data-select]').count()==0;assert '여러 항목을 함께 저장할 때 선택' not in page.locator('body').text_content()
    assert page.locator('#new-result').is_hidden()
    assert '실제 전송' not in page.locator('body').inner_text() and 'SHA-256' not in page.locator('body').inner_text()
    paragraph=card.locator('[data-before]');assert paragraph.evaluate('(e)=>parseFloat(getComputedStyle(e).lineHeight)')>=30;assert paragraph.evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)')>=16
    assert card.locator('textarea').first.is_visible();assert page.locator('[data-select],#bulk-corrections').count()==0;assert card.locator('.proposal').evaluate('(e)=>e.open');card.evaluate('(e)=>e.classList.remove("advanced-mode")')
    page.screenshot(path=str(ROOT/'docs/evidence/simple-review-before.png'),full_page=True)
    with w.workflow.connect() as db:old=tuple(db.execute('SELECT * FROM target_reviews WHERE id=?',(attempt,)).fetchone())
    assert w.report_html('fixture',doc,revision=1)==original;card.locator('[data-save-item]').click();page.wait_for_function("()=>document.querySelector('#work-title').textContent.includes('모두 고쳤습니다')",timeout=180000)
    assert page.locator('#next-stage').is_enabled();assert 'CSS로 이동' in page.locator('#next-stage').inner_text();assert '무료' in page.locator('#next-stage').inner_text();assert '유료 API' in page.locator('#next-stage-reason').inner_text();assert page.locator('.finish-rule').count()==0
    assert AFTER.encode() in w.report_html('fixture',doc,revision=2) and BEFORE.encode() not in w.report_html('fixture',doc,revision=2);assert w.report_html('fixture',doc,revision=1)==original
    with w.workflow.connect() as db:assert tuple(db.execute('SELECT * FROM target_reviews WHERE id=?',(attempt,)).fetchone())==old
    page.screenshot(path=str(ROOT/'docs/evidence/simple-review-done.png'),full_page=True);result_url=page.url
    with page.context.expect_page() as css_opened:page.locator('#next-stage').click()
    css_tab=css_opened.value;css_tab.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='2'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert '버전 2' in css_tab.locator('#layout-edit-state').inner_text();assert page.url==result_url and page.locator('#work-title').is_visible();css_tab.close()
    # Duplicate locations and missing proposals must never be silently guessed or marked done.
    open_result(duplicate,duplicate_target,duplicate_attempt);page.locator('[data-issue="0"] [data-save-item]').click();page.wait_for_function("()=>document.querySelector('[data-item-status]').textContent.includes('수정 위치')");assert w.status('fixture',duplicate)['revision']==1 and page.locator('#next-stage').is_disabled()
    open_result(unknown,unknown_target,unknown_attempt);assert page.locator('[data-use-recommendation]').count()==0;assert page.locator('[data-issue="0"] [data-after]').is_visible() and page.locator('[data-issue="0"] [data-after]').input_value()=='';assert page.locator('#next-stage').is_disabled()
    # Employee no-change decisions do not alter the report or forge AI PASS.
    open_result(unchanged,unchanged_target,unchanged_attempt);row=page.locator('[data-issue="0"]');assert row.locator('[data-before]').is_visible();assert row.locator('[data-save-item]').is_visible() and row.locator('[data-save-item]').is_enabled();row.screenshot(path=str(ROOT/'docs/evidence/review-open-editor.png'))
    row.locator('[data-no-change]').click();page.wait_for_function("()=>document.querySelector('#work-title').textContent==='검토를 마쳤습니다'");assert page.locator('#next-stage').is_enabled();assert row.locator('.no-change-note').is_visible();assert row.locator('[data-before]').is_hidden();assert row.locator('[data-reopen]').is_enabled()
    page.reload();page.locator('.no-change-note').wait_for();assert page.locator('#next-stage').is_enabled();row=page.locator('[data-issue="0"]');row.screenshot(path=str(ROOT/'docs/evidence/review-no-change.png'));row.locator('[data-reopen]').click();page.wait_for_function("()=>document.querySelector('#work-title').textContent==='남은 확인 1개'");assert row.locator('[data-before]').is_visible() and page.locator('#next-stage').is_disabled()
    row.locator('[data-no-change]').click();page.wait_for_function("()=>!document.querySelector('#next-stage').disabled");assert w.report_html('fixture',unchanged,revision=1)==unchanged_html
    with w.workflow.connect() as db:assert db.execute('SELECT status FROM target_reviews WHERE id=?',(unchanged_attempt,)).fetchone()[0]=='FAIL';assert db.execute('SELECT COUNT(*) FROM artifacts WHERE document=? AND kind LIKE ?',(unchanged,'review-decision:%')).fetchone()[0]==3
    result_url=page.url
    with context.expect_page() as css_opened:page.locator('#next-stage').click()
    css_tab=css_opened.value;css_tab.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='2'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");assert '버전 1' in css_tab.locator('#layout-edit-state').inner_text();assert page.url==result_url;css_tab.close()
    # Analysis formatting uses stored mocked data, without rewriting it or invoking a provider.
    report=w.report_html('fixture',doc,revision=2).decode();analysis={'status':'PASS','issues':[],'sections':[{'title_ko':'주요 사양','text':'첫 문단: 치수 120 mm를 유지합니다.\n\n두 번째 문단: 모델 SKU-5를 사용합니다.'}],'conflicts':[{'page':1,'text':'시운전 조건은 4시간, 실제 인수 시험은 2시간입니다.','reason':'적용 기준을 고객에게 확인해야 합니다.'}],'questions':[{'question_ko':'어느 시험 시간을 적용하나요?','reason_ko':'견적과 인수 조건을 확정하기 위해 필요합니다.'}]}
    from urs.review_state import check_layout
    check_layout(w,'fixture',doc,2,__import__('hashlib').sha256(report.encode()).hexdigest())
    with patch.object(w.processing.provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'fixture',doc,f'displayed:{doc}:2','verify')
    with patch.object(w.processing.provider,'review_pdf',return_value=analysis):targets.run(w,'fixture',doc,f'displayed:{doc}:2','analyze')
    a=targets.overview(w,'fixture',doc,f'displayed:{doc}:2')['reviews']['analyze']['attempt'];page.goto(base+f'/api/documents/{doc}/target-result.html?target=displayed:{doc}:2&stage=analyze&attempt={a}')
    assert page.locator('.readable-entry').count()>=1;assert page.locator('.readable-text').first.evaluate('(e)=>parseFloat(getComputedStyle(e).lineHeight)')>=28;assert page.locator('.readable-entry').first.evaluate('(e)=>parseFloat(getComputedStyle(e).marginBottom)')>=20
    text=page.locator('body').inner_text();assert all(v in text for v in ['4시간','2시간','적용 기준을 고객에게']);page.screenshot(path=str(ROOT/'docs/evidence/technical-readable.png'),full_page=True)
    pdf=PdfReader(io.BytesIO(page.pdf(prefer_css_page_size=True,print_background=True)));assert all(abs(float(p.mediabox.width)-595.276)<2 and abs(float(p.mediabox.height)-841.89)<2 for p in pdf.pages);printed=''.join(''.join(p.extract_text() for p in pdf.pages).split());assert all(''.join(v.split()) in printed for v in ['4시간','2시간','적용 기준을 고객에게'])
    with w.workflow.connect() as db:assert json.loads(db.execute('SELECT payload FROM target_reviews WHERE id=?',(a,)).fetchone()[0])==analysis
    w.processing.provider=ReportAI(base_raw.replace('</section>','<p>'+AFTER+'</p></section>'));w.run('fixture',doc,'report');open_result(doc,target,attempt);assert '이전 검증 결과' in page.locator('#work-title').inner_text();assert page.locator('[data-use-recommendation]').count()==0;assert '현재 보고서 작업으로' in page.locator('#next-stage').inner_text()
    assert w.report_html('fixture',doc,revision=2).decode()==report and not errors,errors;b.close();print('PASS: short action queue shows only one required edit; editing fields and save/keep buttons visible by default; one save click applies the entered text to version2, preserves version1 and original FAIL, and unlocks CSS for that exact version. Duplicate locations and missing proposals stay blocked. Customer questions do not block correction completion. Technical analysis has separate paragraphs/cards, readable line/section gaps, preserved numbers/model codes and complete A4 print text. No real API calls.')
  finally:stop(server,thread)
if __name__=='__main__':main()
