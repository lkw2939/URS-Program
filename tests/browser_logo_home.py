"""Authenticated logo navigation uses the workspace, without a login/reset/API generation."""
import sys,os,tempfile,threading,json,hashlib
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs.review_state import check_layout
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]
def main():
 number=int(sys.argv[1]);assert number in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as paid:
  w=Workspace(Path(folder)/'test.sqlite');w.add_user('fixture','fixture-password-only-123');__import__('urs.account_admin',fromlist=['designate']).designate(w,'fixture');project=w.create_project('fixture','홈 이동 시험 프로젝트');doc=w.upload('fixture',project,'홈 이동 모의 문서.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT);w.processing.provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.run('fixture',doc,'report');report=w.report_html('fixture',doc,revision=1);check_layout(w,'fixture',doc,1,hashlib.sha256(report).hexdigest())
  with w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ['users','artifacts','report_settings','ai_usage']}
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[];requests=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':950});page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append((r.method,r.url)))
    page.goto(base);page.get_by_label('직원 ID',exact=True).fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-only-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');session=page.request.get(base+'/api/me').json()['csrf']
    for step in [1,2]:
     page.goto(base+f'/?document={doc}&step={step}');page.wait_for_function(f"()=>document.querySelector('#review').dataset.currentStep==='{step}'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");page.evaluate('window.fixtureNoReload=12345')
     home=page.get_by_role('link',name='프로젝트 작업실 홈으로');assert home.is_visible();assert home.locator('img').evaluate('(e)=>e.complete&&e.naturalWidth===209');start=len(requests)
     if step==1:home.click()
     else:home.focus();page.keyboard.press('Enter')
     page.locator('#workspace').wait_for(state='visible');assert page.locator('#review').is_hidden();assert page.locator('#login-panel').is_hidden();assert page.locator('#identity').is_visible();assert page.url==base+'/';assert page.evaluate('window.fixtureNoReload')==12345;assert page.request.get(base+'/api/me').json()['csrf']==session;assert not any(method=='POST' for method,url in requests[start:]);assert page.locator('#project-list').get_by_text('홈 이동 시험 프로젝트').is_visible()
     if step==2:
      page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(ROOT/f'docs/evidence/logo-home-pass{number}.png'));assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.set_viewport_size({'width':1280,'height':950})
     page.go_back();page.wait_for_function(f"()=>document.querySelector('#review').dataset.currentStep==='{step}'&&document.querySelector('#review').getAttribute('aria-busy')==='false'");home.click();page.locator('#workspace').wait_for(state='visible');page.reload();page.locator('#workspace').wait_for(state='visible');assert page.locator('#login-panel').is_hidden()
    page.locator('#workspace-settings').evaluate('(e)=>e.open=true');page.locator('#report-settings').evaluate('(e)=>e.open=true');page.locator('#report-prompt').fill('Unsaved fixture prompt stays untouched.');page.get_by_role('link',name='프로젝트 작업실 홈으로').click();assert page.locator('#report-prompt').input_value()=='Unsaved fixture prompt stays untouched.';assert not errors,errors;browser.close()
   with w.workflow.connect() as db:
    for table,rows in before.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+table)]==rows,table
   assert not paid.called;print('PASS: report and CSS screens -> logo mouse/keyboard -> project workspace; no logout/reload/POST, back/reload session valid, unsaved prompt and stored report unchanged, mobile fits, no paid API.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
