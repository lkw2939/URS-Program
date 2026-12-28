"""Login -> administrator-only create -> real new-user login and access checks."""
import sys,json,tempfile,threading
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs.account_admin import designate
ROOT=Path(__file__).resolve().parents[1]
PASSWORD='fixture-password-only-123'
def main():
 number=int(sys.argv[1]);assert number in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid calls forbidden')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite');w.add_user('boss',PASSWORD);w.add_user('employee',PASSWORD);project=w.create_project('boss','관리자 전용 모의 프로젝트')
  # Existing accounts are preserved; the sole administrator is assigned by the local operator.
  designate(w,'boss');w=Workspace(w.workflow.path)
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1250,'height':1000});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def login(name):
     page.goto(base);page.locator('#login-panel').wait_for(state='visible');page.get_by_label('직원 ID',exact=True).fill(name);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    def logout():page.locator('#logout').click();page.locator('#login-panel').wait_for(state='visible')
    def fill(name,confirmation=PASSWORD):
     page.locator('#new-account-id').fill(name);page.locator('#new-account-password').fill(PASSWORD);page.locator('#new-account-confirm').fill(confirmation)
    login('boss');page.locator('#open-create-account').wait_for(state='visible');page.locator('#open-create-account').click();fill('new-worker','not-the-same-password');page.locator('#create-account-form button').click();page.locator('#create-account-feedback').filter(has_text='일치하지').wait_for()
    fill('new-worker');page.locator('#create-account-form button').click();page.locator('#create-account-feedback').filter(has_text='계정 생성 완료').wait_for();assert page.locator('#new-account-password').input_value()=='';assert page.locator('#new-account-confirm').input_value()==''
    page.locator('#create-account-dialog').screenshot(path=str(ROOT/f'docs/evidence/account-admin-pass{number}.png'))
    fill('new-worker');page.locator('#create-account-form button').click();page.locator('#create-account-feedback').filter(has_text='이미 사용 중').wait_for()
    page.locator('#close-create-account').click();page.reload();page.locator('#open-create-account').wait_for(state='visible');page.locator('#open-create-account').click();assert page.locator('#new-account-password').input_value()=='';page.set_viewport_size({'width':390,'height':844});assert page.locator('#create-account-dialog').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1');page.locator('#close-create-account').click();page.set_viewport_size({'width':1250,'height':1000})
    me=context.request.get(base+'/api/me').json();body={'username':'should-not-exist','password':PASSWORD,'password_confirm':PASSWORD};headers={'X-CSRF-Token':me['csrf']}
    assert context.request.post(base+'/api/admin/accounts',data=body).status==403
    assert context.request.post(base+'/api/admin/accounts',data=body,headers={**headers,'Origin':'https://another-site.invalid'}).status==403
    assert context.request.post(base+'/api/admin/accounts',data={**body,'role':'admin'},headers=headers).status==400
    assert context.request.get(base+'/api/admin/accounts').status==405
    unauth=browser.new_context();assert unauth.request.post(base+'/api/admin/accounts',data=body).status==401;unauth.close()
    logout();login('new-worker');assert page.locator('#open-create-account').is_hidden();assert not context.request.get(base+'/api/me').json()['can_create_accounts'];assert context.request.get(base+'/api/projects').json()==[];assert context.request.get(base+f'/api/projects/{project}/documents').status==403
    worker=context.request.get(base+'/api/me').json();assert context.request.post(base+'/api/admin/accounts',data=body,headers={'X-CSRF-Token':worker['csrf']}).status==403
    assert context.request.post(base+'/api/admin/accounts',data={**body,'owner':'boss'},headers={'X-CSRF-Token':worker['csrf']}).status==403
    logout();login('employee');assert page.locator('#open-create-account').is_hidden();logout();login('boss');page.locator('#open-create-account').wait_for(state='visible');assert not errors,errors;browser.close()
   with w.workflow.connect() as db:
    assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0]==3;assert db.execute("SELECT username FROM account_admin WHERE singleton=1").fetchone()[0]=='boss';events=[dict(r) for r in db.execute('SELECT * FROM account_admin_events')];assert PASSWORD not in json.dumps(events);assert db.execute("SELECT COUNT(*) FROM account_admin_events WHERE action='created'").fetchone()[0]==1;assert db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0]==0
   assert not paid.called
   print(json.dumps({'pass':number,'result':'PASS','actual_browser_create_and_new_user_login':True,'admin_only_button_api_and_persistence':True,'duplicate_mismatch_csrf_origin_unauth_role_injection_blocked':True,'ordinary_employee_isolation':True,'password_fields_cleared_and_no_secret_in_audit':True,'mobile_dialog_fits':True,'real_paid_calls':0,'production':'UNVERIFIED'},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
