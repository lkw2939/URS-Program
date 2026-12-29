"""Real signed-in fixture UI, header alignment and administrator-only account creation."""
import sys,os,tempfile,threading,json,hashlib
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs import targets
from urs.account_admin import designate
from urs.review_state import check_layout
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1];TOOLS=Path('/workspace/work/urs-tools/branding');PASSWORD='fixture-password-only-123'
BODY={'status':'NEEDS_REVIEW','issues':[],'sections':[{'title_ko':'테스트 전용 · 인수 시험 조건','text':'요구 운전 시간과 처리 속도를 함께 확인해야 시험 기준을 판단할 수 있습니다.'}],'conflicts':[],'questions':[]}
def main():
 number=int(sys.argv[1]);assert number in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite');w.add_user('boss',PASSWORD);w.add_user('employee',PASSWORD);designate(w,'boss');project=w.create_project('boss','화면 정렬 모의 시험');doc=w.upload('boss',project,'모의 문서 Automated Packaging Line Technical Requirements and Specifications (Rev.A) — UI Test.pdf',visual_pdf());w.save_report_settings('boss',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('boss',doc,'report');original=w.report_html('boss',doc,revision=1);check_layout(w,'boss',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
  with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'boss',doc,target,'verify')
  with patch.object(provider,'review_pdf',return_value=BODY):targets.run(w,'boss',doc,target,'analyze')
  with w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ['artifacts','target_reviews','review_archive','ai_usage','report_settings']}
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
  dimensions=[];errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1600,'height':1080});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    def login(username):
     page.goto(base);page.get_by_label('직원 ID',exact=True).fill(username);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    def open_review():page.goto(base+f'/?document={doc}&step=4');page.locator('#unified-status').wait_for();page.wait_for_function("()=>document.querySelector('#review').getAttribute('aria-busy')==='false'")
    login('boss')
    if number==1:
     def old_file(route):
      name=route.request.url.split('?',1)[0].rsplit('/',1)[1] or 'index.html'
      if name in ('index.html','app.css','app.js'):route.fulfill(body=(TOOLS/('before-'+name)).read_bytes(),content_type={'index.html':'text/html','app.css':'text/css','app.js':'text/javascript'}[name])
      else:route.continue_()
     page.route('**/*',old_file);open_review();page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(ROOT/'docs/evidence/woodo-alignment-before.png'));page.unroute('**/*',old_file)
    open_review();assert page.locator('#review-title').inner_text().endswith('UI Test.pdf');assert '현재 직원용 보고서 · 버전 1'==page.locator('#review-version').inner_text();assert '버전' not in page.locator('#review-title').inner_text();assert page.locator('.brand-logo').evaluate('(e)=>e.complete&&e.naturalWidth===209&&e.naturalHeight===42');assert page.locator('#flow-report-link').is_visible();assert page.locator('#flow-report-link').get_attribute('href').endswith('report.html?revision=1');assert page.locator('#open-create-account').is_visible()
    for width in [1887,1600,1280,768,390,320]:
     page.set_viewport_size({'width':width,'height':1080 if width>=768 else 844});page.wait_for_timeout(80);page.evaluate('window.scrollTo(0,0)')
     result=page.evaluate('''()=>{const r=s=>{const b=document.querySelector(s).getBoundingClientRect();return {left:b.left,right:b.right,top:b.top,bottom:b.bottom,width:b.width}};return {body:document.documentElement.scrollWidth,view:innerWidth,header:r('.header-inner'),main:r('main'),card:r('#review'),title:r('#review-title'),toolbar:r('#review-toolbar'),close:r('#close-review'),nav:r('#flow-nav')}}''')
     assert result['body']<=width+1,result;assert abs(result['header']['left']-result['card']['left'])<1,result;assert abs(result['header']['right']-result['card']['right'])<1,result;assert result['toolbar']['top']>=result['title']['bottom'],result;assert result['close']['left']>=result['title']['right']-1 or result['close']['bottom']<=result['title']['top']+1,result
     dimensions.append({'width':width,**result})
     if width==1600:page.screenshot(path=str(ROOT/f'docs/evidence/woodo-alignment-desktop-pass{number}.png'))
     if width==390:page.screenshot(path=str(ROOT/f'docs/evidence/woodo-alignment-mobile-pass{number}.png'))
    page.set_viewport_size({'width':1280,'height':1000});page.locator('#open-create-account').click();page.locator('#new-account-id').fill('new-worker');page.locator('#new-account-password').fill(PASSWORD);page.locator('#new-account-confirm').fill(PASSWORD);page.get_by_role('button',name='계정 생성',exact=True).click();page.locator('#create-account-feedback').filter(has_text='계정 생성 완료').wait_for();assert page.locator('#new-account-password').input_value()=='';page.locator('#create-account-dialog').screenshot(path=str(ROOT/f'docs/evidence/woodo-account-location-pass{number}.png'));page.locator('#close-create-account').click()
    page.locator('#edit-report-text').click();page.locator('#report-text-editor').wait_for(state='visible');page.locator('#report-text-close').click();page.locator('#flow-report-link').evaluate('(e)=>e.target="_blank"')
    with page.expect_popup() as popup:page.locator('#flow-report-link').click()
    report=popup.value;report.wait_for_load_state();assert report.locator('img').first.evaluate('(e)=>e.complete&&e.naturalWidth>0');report.close();page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review').dataset.currentStep==='5'");page.locator('#flow-back').click();page.locator('#unified-status').wait_for();page.locator('#close-review').click();page.locator('#workspace').wait_for(state='visible')
    page.locator('#logout').click();page.locator('#login-panel').wait_for(state='visible');login('new-worker');assert page.locator('#open-create-account').is_hidden();me=context.request.get(base+'/api/me').json();assert not me['can_create_accounts'];assert context.request.post(base+'/api/admin/accounts',data={'username':'blocked','password':PASSWORD,'password_confirm':PASSWORD},headers={'X-CSRF-Token':me['csrf']}).status==403;assert context.request.get(base+f'/api/projects/{project}/documents').status==403;assert not errors,errors;browser.close()
   with w.workflow.connect() as db:
    for table,rows in before.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+table)]==rows,table
    assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0]==3
   assert not paid.called
   evidence={'pass':number,'result':'PASS','widths':dimensions,'real_browser_login_navigation_account_creation_and_new_user_isolation':True,'report_records_unchanged':True,'paid_calls':0,'production':'not deployed by this test'};(ROOT/f'docs/evidence/woodo-alignment-pass{number}.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n');print('PASS: aligned at six widths, official logo displayed, real report/view/edit/next/back links, administrator create + ordinary user denied, reports unchanged, no paid calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
