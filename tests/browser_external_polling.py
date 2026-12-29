"""Real login and update-notice/draft flow without virtualizing browser network clocks."""
import sys,json,tempfile,threading,time
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
ROOT=Path(__file__).resolve().parents[1]
def main():
 number=int(sys.argv[1]);assert number in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('No paid API')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite');w.add_user('fixture','fixture-password-123');__import__('urs.account_admin',fromlist=['designate']).designate(w,'fixture');server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';calls=[];state={'loaded_version':'fixture:v1','update_pending':False,'error':''}
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':950});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):calls.append(dict(state));r.fulfill(status=200,content_type='application/json',body=json.dumps(state))
    page.route('**/api/server-status',route);page.goto(base);page.wait_for_timeout(150);assert calls==[]
    page.get_by_label('직원 ID',exact=True).fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.wait_for_function("document.querySelector('#prompt-version').textContent.length>0")
    end=time.monotonic()+8
    while len(calls)<1 and time.monotonic()<end:time.sleep(.02)
    assert calls;page.locator('#workspace-settings').evaluate('(e)=>e.open=true');page.locator('#report-settings').evaluate('(e)=>e.open=true');page.locator('#report-prompt').fill('Unsaved fixture prompt survives update notices.')
    state['update_pending']=True;page.evaluate("window.testRealNow=Date.now;window.testOffset=31000;Date.now=()=>window.testRealNow()+window.testOffset;window.dispatchEvent(new Event('focus'))")
    page.locator('#server-update').filter(has_text='업데이트 대기 중').wait_for();state.update(update_pending=False,loaded_version='fixture:v2');page.locator('#server-update').filter(has_text='업데이트 적용 완료').wait_for(timeout=10000)
    assert page.locator('#report-prompt').input_value()=='Unsaved fixture prompt survives update notices.';page.locator('#server-update').screenshot(path=str(ROOT/f'docs/evidence/public-connection-notice-pass{number}.png'))
    page.locator('#logout').click();page.locator('#login-panel').wait_for(state='visible');before=len(calls);page.wait_for_timeout(150);assert len(calls)==before;assert not errors,errors;browser.close()
   with w.workflow.connect() as db:assert db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0]==0;assert db.execute('SELECT COUNT(*) FROM report_settings').fetchone()[0]==0
   assert not paid.called;print('PASS: real logged-in update notice, pending -> changed version, unsaved draft preserved, no anonymous/after-logout requests. No paid API.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
