"""Real logged-in report-only upload/approval/remove paths, no paid calls."""
import sys,tempfile,threading,json
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs.account_admin import designate,set_access
from urs import publications as pub
from publication_fixtures import HTML,upload_request
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123'
def main():
 n=int(sys.argv[1])
 with tempfile.TemporaryDirectory() as folder,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite')
  for name in ('boss','author','reader','reviewer'):w.add_user(name,PASSWORD)
  designate(w,'boss');set_access(w,'boss',{'username':'reviewer','role':'reviewer'})
  legacy=pub.submit(w,'author',upload_request('기존 모의 공유 문서'));pub.decide(w,'boss',legacy['id'],{'decision':'approve','note':'','reviewed':True})
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(user):
     c=browser.new_context(viewport={'width':1280,'height':1000});page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(user);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.locator('#library-list .library-item').wait_for();return c,page
    ac,author=login('author');bc,boss=login('boss');rc,reviewer=login('reviewer');cc,reader=login('reader')
    assert author.locator('.library-remove').count()==0 and reader.locator('.library-remove').count()==0
    assert boss.locator('.library-remove').count()==1 and reviewer.locator('.library-remove').count()==1
    assert reader.locator('#shared-library').get_by_role('link',name='기술분석 열기').count()==0
    author.locator('#open-library-submit').click();assert author.locator('#library-analysis-file').count()==0
    author.locator('#library-submit-name').fill('새 모의 URS 한 개');author.locator('#library-report-file').set_input_files({'name':'report.html','mimeType':'text/html','buffer':HTML});author.locator('#library-submit-save').click();author.locator('#library-review-body h3').filter(has_text='새 모의 URS 한 개').wait_for();author.locator('#close-library-review').click()
    reviewer.locator('[data-library-tab=pending]').click();reviewer.locator('#refresh-library').click();reviewer.locator('.library-item').filter(has_text='새 모의 URS 한 개').locator('summary').click();reviewer.locator('.library-item').filter(has_text='새 모의 URS 한 개').get_by_role('button',name='문서 확인·컨펌').click();reviewer.locator('#library-reviewed').check();reviewer.locator('#library-approve').click();reviewer.locator('#library-review-feedback').filter(has_text='게시 승인 완료').wait_for();reviewer.locator('#close-library-review').click();reviewer.locator('[data-library-tab=approved]').click()
    reader.locator('#refresh-library').click();card=reader.locator('.library-item').filter(has_text='새 모의 URS 한 개');card.wait_for();card.locator('summary').click()
    with reader.expect_popup() as popup:card.get_by_role('link',name='번역 URS 열기',exact=True).click()
    popup.value.wait_for_load_state();assert popup.value.locator('img').is_visible();assert popup.value.locator('img').evaluate('(e)=>e.complete&&e.naturalWidth>0');popup.value.close()
    reviewer.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-removal-pass{n}.png'))
    # Cancel must preserve the publication; accept updates the list immediately, without reload.
    target=reviewer.locator('.library-item').filter(has_text='새 모의 URS 한 개');target.locator('summary').click();reviewer.once('dialog',lambda d:d.dismiss());target.locator('.library-remove').click();assert target.count()==1
    reviewer.once('dialog',lambda d:d.accept());target.locator('.library-remove').click();reviewer.locator('#library-state').filter(has_text='공유 문서 삭제 완료').wait_for();assert target.count()==0
    identifier=next(r['id'] for r in pub.listing(w,'boss')['items'] if r['title']=='기존 모의 공유 문서');assert identifier==legacy['id']
    reader.locator('#refresh-library').click();card.wait_for(state='detached');reader.reload();reader.locator('#workspace').wait_for();reader.locator('#library-list .library-item').wait_for();assert reader.locator('.library-item').filter(has_text='새 모의 URS 한 개').count()==0
    # Stale authority is rejected server-side, even before the list is refreshed.
    set_access(w,'boss',{'username':'reviewer','role':'user'});reviewer.locator('#library-list .library-item summary').click();reviewer.once('dialog',lambda d:d.accept());reviewer.locator('.library-remove').click();reviewer.locator('#library-state').filter(has_text='관리자와 지정 관계자만').wait_for();assert pub.file(w,'reader',legacy['id'],'report')['payload']==HTML
    boss.locator('#refresh-library').click();boss.locator('#library-list .library-item summary').click();boss.once('dialog',lambda d:d.accept());boss.locator('.library-item').filter(has_text='기존 모의 공유 문서').locator('.library-remove').click();boss.locator('#library-state').filter(has_text='공유 문서 삭제 완료').wait_for()
    assert rc.request.get(base+'/api/library/submissions/'+legacy['id']+'/report').status==403
    assert not errors,errors;browser.close()
   assert not paid.called;assert not pub.listing(w,'reader')['items']
   print(json.dumps({'pass':n,'result':'PASS','real_browser':'single HTML upload, approval, decoded photo, no technical-analysis links/field, admin/reviewer deletion, cancel, immediate refresh, reload persistence, revoked permission rejected, old URLs blocked','paid_calls':0}))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
