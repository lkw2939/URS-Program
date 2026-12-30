"""Admin deletes/recreates a login; new member signs in without archived access."""
import sys,tempfile,threading,json
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.account_admin import designate,set_access
from urs.web import make_app
from urs import publications as pub
from publication_fixtures import upload_request,HTML
ROOT=Path(__file__).resolve().parents[1];OLD='old-fixture-password-123';NEW='new-fixture-password-456'
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as tmp,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as model:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','employee'):w.add_user(who,OLD)
  designate(w,'boss');set_access(w,'boss',{'username':'employee','role':'reviewer'});w.create_project('employee','과거 계정의 비공개 프로젝트')
  pending=pub.submit(w,'employee',upload_request('과거 비공개 제출'));old=pub.submit(w,'employee',upload_request('과거 승인 문서'));pub.decide(w,'boss',old['id'],{'decision':'approve','note':'','reviewed':True})
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(page,who,password):
     page.goto(base);page.get_by_label('직원 ID',exact=True).fill(who);page.get_by_label('비밀번호',exact=True).fill(password);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    admin_context=browser.new_context(viewport={'width':1280,'height':1050});admin=admin_context.new_page();admin.on('pageerror',lambda e:errors.append(str(e)));login(admin,'boss',OLD)
    member_context=browser.new_context(viewport={'width':1280,'height':1050});member=member_context.new_page();member.on('pageerror',lambda e:errors.append(str(e)));login(member,'employee',OLD)
    assert '과거 계정의 비공개 프로젝트' in member.locator('#project-list').inner_text()
    admin.locator('#open-create-account').click();row=admin.locator('.account-access-row').filter(has_text='employee');admin.once('dialog',lambda d:d.accept());row.get_by_role('button',name='계정 삭제').click();admin.locator('#account-access-state').filter(has_text='employee 계정 삭제 완료').wait_for();assert member_context.request.get(base+'/api/me').status==401
    assert '삭제한 ID도 다시 사용할 수 있습니다' in admin.locator('#create-account-dialog').inner_text()
    admin.locator('#new-account-id').fill('employee');admin.locator('#new-account-password').fill(NEW);admin.locator('#new-account-confirm').fill(NEW);admin.locator('#new-account-role').select_option('user');admin.get_by_role('button',name='계정 생성',exact=True).click();admin.locator('#create-account-feedback').filter(has_text='계정 생성 완료').wait_for();assert row.count()==1;assert row.locator('select').input_value()=='user'
    admin.locator('#create-account-dialog').screenshot(path=str(ROOT/f'docs/evidence/account-reuse-admin-pass{n}.png'))
    assert member_context.request.post(base+'/api/login',data={'username':'employee','password':OLD}).status==401
    login(member,'employee',NEW);assert member.locator('#username').inner_text()=='employee';assert '과거 계정의 비공개 프로젝트' not in member.locator('#project-list').inner_text();assert member.locator('#library-review-tab').is_hidden()
    member.locator('[data-library-tab=mine]').click();assert member.locator('#library-list .library-item').count()==0;assert member_context.request.get(base+'/api/library/submissions/'+pending['id']).status==403
    member.locator('#open-library-submit').click();member.locator('#library-submit-name').fill('새 계정 제출 문서');member.locator('#library-report-file').set_input_files({'name':'report.html','mimeType':'text/html','buffer':HTML});member.locator('#library-submit-save').click();member.locator('#library-review-body h3').filter(has_text='새 계정 제출 문서').wait_for();member.locator('#close-library-review').click();card=member.locator('#library-list .library-item');assert card.count()==1;assert '게시자 employee' in card.inner_text();assert 'urs-account-' not in member.locator('body').inner_text()
    member.locator('[data-library-tab=approved]').click();assert 'employee (삭제된 계정)' in member.locator('#library-list').inner_text()
    row.locator('select').select_option('reviewer');row.get_by_role('button',name='권한 저장').click();admin.locator('#account-access-state').filter(has_text='권한 저장 완료').wait_for();assert member_context.request.get(base+'/api/me').json()['can_confirm_submissions']
    member.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/account-reuse-member-pass{n}.png'))
    admin.once('dialog',lambda d:d.accept());row.get_by_role('button',name='계정 삭제').click();admin.locator('#account-access-state').filter(has_text='계정 삭제 완료').wait_for();assert member_context.request.get(base+'/api/me').status==401
    assert not errors,errors;browser.close()
   assert not model.called
   print(json.dumps({'pass':n,'result':'PASS','real_browser':['delete existing account','same ID recreate','new password login and old password/session rejected','same visible ID in header/admin/publisher','no archived private projects/submissions or inherited role','new submission appears in own list','old public authorship labelled deleted','explicit new role grant and second deletion'],'paid_calls':0},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
