"""Actual one-click word edits after final approval; no review dependency or API calls."""
import sys,io,tempfile,threading,hashlib,json,uuid
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from pypdf import PdfReader,PdfWriter
from urs.workspace import Workspace
from urs.web import make_app
from urs import targets,report_edits
from urs.review_state import check_layout
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]

def main():
 with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')),patch('urs.costing.count_input_tokens',side_effect=AssertionError('No API preflight on editing')),patch('urs.evaluation.require',return_value={'fixture_only':True}):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('fixture','fixture-password-123');project=w.create_project('fixture','최종 보고서 문구 수정 시험');pdf=io.BytesIO();writer=PdfWriter();writer.add_page(PdfReader(io.BytesIO(visual_pdf())).pages[0]);writer.add_blank_page(width=400,height=400);writer.write(pdf);doc=w.upload('fixture',project,'모의 최종 보고서.pdf',pdf.getvalue());w.save_report_settings('fixture',PROMPT)
  raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>첫 번째 장비 점검이 필요합니다.</p><p>A &amp; B</p></section>').replace('</body>','<section data-urs-page="2"><h2>두 번째 쪽</h2><p>두 번째 장비 점검도 필요합니다.</p></section></body>')
  provider=ReportAI(raw);w.processing.provider=provider;w.run('fixture',doc,'report');w.processing.put(doc,1,'employee-answers',{'fixture_answer':'기존 직원 답변 보존'});original=w.report_html('fixture',doc,revision=1);check_layout(w,'fixture',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1';targets.run(w,'fixture',doc,target,'verify');targets.run(w,'fixture',doc,target,'analyze');w.approve_document('fixture',doc,1,'모의 최종 승인',['report.html']);assert w.status('fixture',doc)['approved']
  with w.workflow.connect() as db:
   old_rows={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','results','target_reviews','events','documents','ai_usage','report_settings')}
  calls=list(provider.calls)
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with patch.object(provider,'report_html',side_effect=AssertionError('No generation')),patch.object(provider,'review_pdf',side_effect=AssertionError('No paid review')),sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.goto(base+f'/?document={doc}&step=5');page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'&&document.querySelector('#review').getAttribute('aria-busy')==='false'")
    assert page.locator('#edit-report-text').is_visible()
    def edit(before,after):
     page.locator('#edit-report-text').click();page.locator('#report-text-before').wait_for(state='visible');page.wait_for_function("()=>!document.querySelector('#report-text-before').disabled");page.locator('#report-text-before').fill(before);page.locator('#report-text-after').fill(after);page.wait_for_function("()=>document.querySelector('#report-text-match-list').children.length>0")
    def saved(revision):
     page.locator('#report-text-save').click();page.wait_for_function('(n)=>document.querySelector("#message").textContent.includes("새 버전 "+n)&&!document.querySelector("#report-text-editor").open',arg=revision,timeout=180000)
     page.wait_for_function("()=>document.querySelector('#review').dataset.currentStep==='1'")
     assert 'revision='+str(revision) in page.locator('#final-html').get_attribute('href')
    edit('첫 번째','첫 단계');page.wait_for_function("()=>!document.querySelector('#report-text-save').disabled");assert page.locator('#report-text-preview-before').inner_text()=='첫 번째' and page.locator('#report-text-preview-after').inner_text()=='첫 단계';assert w.status('fixture',doc)['revision']==1
    page.screenshot(path=str(ROOT/'docs/evidence/report-edit-form.png'),full_page=True);saved(2)
    frame=page.frame_locator('#report-preview');frame.get_by_text('첫 단계 장비 점검이 필요합니다.',exact=True).wait_for();assert not w.status('fixture',doc)['approved'];assert '검증·승인은 수정 전 이력' in page.locator('#report-text-state').inner_text()
    page.screenshot(path=str(ROOT/'docs/evidence/report-edit-saved.png'),full_page=True)
    edit('장비 점검','설비 점검');assert page.locator('#report-text-match-list input').count()==2;assert page.locator('#report-text-save').is_disabled();assert not page.locator('#report-text-all').is_checked();page.locator('#report-text-match-list input[value="2:1"]').check();saved(3)
    text=w.report_html('fixture',doc,revision=3).decode();assert '첫 단계 장비 점검' in text and '두 번째 설비 점검' in text
    edit('점검','확인');page.locator('#report-text-all').check();saved(4);text=w.report_html('fixture',doc,revision=4).decode();assert '장비 확인' in text and '설비 확인' in text and '점검' not in text
    edit('첫 단계','');assert page.locator('#report-text-save').is_disabled() and w.status('fixture',doc)['revision']==4;page.locator('#report-text-delete').check();saved(5);assert '첫 단계' not in w.report_html('fixture',doc,revision=5).decode()
    # Another saved version cannot be overwritten by this open draft.
    edit('설비 확인','배치 확인');page.wait_for_function("()=>!document.querySelector('#report-text-save').disabled");ctx=report_edits.context(w,'fixture',doc);report_edits.save(w,'fixture',doc,{'expected_revision':ctx['revision'],'expected_sha256':ctx['sha256'],'before':'A & B','after':'A 및 B','delete':False,'match_id':'1:1','all_matches':False,'request_id':uuid.uuid4().hex});page.locator('#report-text-save').click();page.wait_for_function("()=>document.querySelector('#report-text-error').textContent.includes('변경')");assert w.status('fixture',doc)['revision']==6;assert '배치 확인' not in w.report_html('fixture',doc,revision=6).decode();page.locator('#report-text-close').click();page.reload();page.wait_for_function("()=>document.querySelector('#review').getAttribute('aria-busy')==='false'")
    page.locator('#view-html').click();page.frame_locator('#report-preview').get_by_text('A 및 B',exact=True).wait_for();final=w.report_html('fixture',doc,revision=6)
    with page.expect_download() as download:page.locator('#final-html').focus();page.locator('#final-html').press('Enter')
    assert Path(download.value.path()).read_bytes()==final
    offline=browser.new_context(offline=True,java_script_enabled=False);local=offline.new_page();local.set_content(final.decode(),wait_until='load');assert local.locator('img').evaluate_all('(xs)=>xs.length===3&&xs.every(i=>i.complete&&i.naturalWidth>0&&getComputedStyle(i).display!=="none")');assert 'A 및 B' in local.locator('body').inner_text();offline.close()
    page.set_viewport_size({'width':390,'height':844});edit('설비 확인','설비 검사');assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(ROOT/'docs/evidence/report-edit-mobile.png'),full_page=True);page.locator('#report-text-close').click()
    page.set_viewport_size({'width':1280,'height':1000});edit('설비 확인','설비 확인 '*1000);page.wait_for_function("()=>!document.querySelector('#report-text-save').disabled");saved(7);assert '배치 확인' in page.locator('#report-text-state').inner_text();assert w.report_availability('fixture',doc)['selected']['revision']==7 and w.report_availability('fixture',doc)['selected']['pending_layout']
    assert w.report_html('fixture',doc,revision=1)==original and provider.calls==calls
    with w.workflow.connect() as db:
     for t,rows in old_rows.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+t+' LIMIT ?',(len(rows),))]==rows,t
     assert [tuple(r) for r in db.execute('SELECT * FROM ai_usage')]==old_rows['ai_usage']
    assert not errors,errors;browser.close();print('PASS: final-approved report -> visible word edit button -> two fields and automatic live preview -> one save -> new version and live report update/download; repeated words choose original page/context or explicit all; blank replacement never deletes, explicit deletion works; stale draft rejected; exact download and offline photos retained; mobile editor and long text saved with visible layout warning; all old reports/approvals/reviews/answers/usage unchanged. No model calls, no API preflight, no ledger reservation.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
