import sys,os,json,io,tempfile,threading
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright,expect
from urs.workspace import Workspace
from urs.account_admin import designate
from urs.web import make_app
ROOT=Path(__file__).resolve().parents[1]
def main():
 n=int(sys.argv[1])
 with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'OPENAI_API_KEY':'fixture-only-secret'},clear=True),patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"id":"fixture-model"}')) as network:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','worker'):w.add_user(who,'fixture-password-123')
  designate(w,'boss');w.save_ai_settings('boss',{'model':'fixture-model','effort':None,'max_output_tokens':5000});project=w.create_project('worker','Old fixture project');w.create_project('boss','Admin project')
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(who):
     c=b.new_context(viewport={'width':1280,'height':1000});page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(who);page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');return c,page
    c,page=login('worker');page.get_by_role('button',name='Old fixture project',exact=True).click();page.get_by_role('button',name='Old fixture project 이름 변경',exact=True).click();form=page.locator('.project-rename-form');form.get_by_label('프로젝트 이름',exact=True).fill('Changed project');form.get_by_role('button',name='취소',exact=True).click();expect(page.locator('#project-title')).to_have_text('Old fixture project')
    page.get_by_role('button',name='Old fixture project 이름 변경',exact=True).click();form.get_by_label('프로젝트 이름',exact=True).fill('Changed project');form.get_by_role('button',name='저장',exact=True).click();expect(page.locator('#project-title')).to_have_text('Changed project');expect(page.get_by_role('button',name='Changed project',exact=True)).to_be_visible();page.reload();expect(page.get_by_role('button',name='Changed project',exact=True)).to_be_visible();page.get_by_role('button',name='Changed project',exact=True).click();page.locator('.layout').screenshot(path=str(ROOT/f'docs/evidence/project-rename-pass{n}.png'))
    csrf=c.request.get(base+'/api/me').json()['csrf'];assert c.request.post(base+'/api/settings/connection',data={},headers={'X-CSRF-Token':csrf}).status==403;assert network.call_count==0
    ac,admin=login('boss');admin.locator('#workspace-settings > summary').click();assert network.call_count==0;admin.locator('#check-api-connection').click();expect(admin.locator('#api-connection-result')).to_contain_text('조회 성공');assert network.call_count==1;admin.locator('#ai-settings').screenshot(path=str(ROOT/f'docs/evidence/api-connection-pass{n}.png'))
    csrf=ac.request.get(base+'/api/me').json()['csrf'];assert ac.request.post(base+'/api/projects/'+project+'/rename',data={'title':'not allowed','expected_title':'Changed project'},headers={'X-CSRF-Token':csrf}).status==403;assert ac.request.get(base+'/api/settings/connection').status==405;assert ac.request.post(base+'/api/settings/connection',data={},headers={'X-CSRF-Token':'bad'}).status==403;assert network.call_count==1
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert not errors,errors;b.close()
   print(json.dumps({'pass':n,'status':'PASS','scope':'owner rename/cancel/save/header/list/reload + cross-owner denied; admin explicit metadata check + no automatic network + csrf/method guard + mobile','mock_model_metadata_requests':1,'real_paid_calls':0,'operating_API':'UNVERIFIED'}))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
