"""Two focused real-browser passes for compact library items; fixtures only."""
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
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123'
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as tmp,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as paid:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','author','reader','reviewer'):w.add_user(who,PASSWORD)
  designate(w,'boss');set_access(w,'boss',{'username':'reviewer','role':'reviewer'})
  ids=[]
  for title in ('포장 설비 URS · 모의 문서','자동 이송 라인 URS · 모의 문서','긴 제목의 고객 요구사항 검토 결과 · '+'가독성 확인용 긴 제목 '*6):
   req=upload_request(title);del req['analysis'];row=pub.submit(w,'author',req);pub.decide(w,'boss',row['id'],{'decision':'approve','note':'','reviewed':True});ids.append(row['id'])
  pending=pub.submit(w,'author',upload_request('확인 대기 모의 문서'))
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(who):
     context=browser.new_context(viewport={'width':1280,'height':1050});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(who);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.locator('#library-list .library-item').first.wait_for();return context,page
    context,page=login('reader');item=page.locator(f'[data-publication="{ids[0]}"]');other=page.locator(f'[data-publication="{ids[1]}"]')
    assert page.locator('#library-list .library-item[open]').count()==0
    assert item.locator('summary').is_visible();assert '게시자 author' in item.locator('summary').inner_text();assert '20' in item.locator('.library-summary-meta').inner_text();assert item.get_by_role('link',name='번역 URS 열기').is_hidden()
    page.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-folded-desktop-pass{n}.png'))
    count=pub.listing(w,'reader')['new_count'];item.locator('summary').click();assert item.get_by_role('link',name='번역 URS 열기').is_visible();assert other.get_by_role('link',name='번역 URS 열기').is_hidden();assert pub.listing(w,'reader')['new_count']==count
    # Poll/list refresh and badge redraw preserve independently expanded items.
    with page.expect_response(lambda r:r.url==base+'/api/library' and r.status==200):page.locator('#refresh-library').click()
    assert item.get_by_role('link',name='번역 URS 열기').is_visible();assert other.get_by_role('link',name='번역 URS 열기').is_hidden()
    with page.expect_popup() as popup:item.get_by_role('link',name='번역 URS 열기',exact=True).click()
    popup.value.wait_for_load_state();assert popup.value.locator('img').evaluate('(e)=>e.complete&&e.naturalWidth>0');popup.value.close();page.locator('#library-update-badge').filter(has_text='새 문서 2').wait_for();assert item.get_by_role('link',name='번역 URS 열기').is_visible()
    with page.expect_download() as download:item.get_by_role('link',name='내려받기',exact=True).click()
    assert Path(download.value.path()).read_bytes()==HTML
    item.locator('summary').focus();page.keyboard.press('Enter');item.get_by_role('link',name='번역 URS 열기').wait_for(state='hidden');page.keyboard.press('Space');item.get_by_role('link',name='번역 URS 열기').wait_for(state='visible')
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-folded-mobile-pass{n}.png'));assert page.locator('.library-remove:visible').count()==0
    # Pending submissions use the same accessible fold; admin/reviewer controls remain inside.
    rc,reviewer=login('reviewer');reviewer.locator('[data-library-tab=pending]').click();target=reviewer.locator(f'[data-publication="{pending["id"]}"]');target.locator('summary').click();target.get_by_role('button',name='문서 확인·컨펌').click();reviewer.locator('#library-decision-form').wait_for(state='visible');reviewer.locator('#close-library-review').click()
    reviewer.locator('[data-library-tab=approved]').click();old=reviewer.locator(f'[data-publication="{ids[1]}"]');assert old.locator('.library-remove').is_hidden();old.locator('summary').click();assert old.locator('.library-remove').is_visible();reviewer.once('dialog',lambda d:d.accept());old.locator('.library-remove').click();reviewer.locator('#library-state').filter(has_text='공유 문서 삭제 완료').wait_for();assert old.count()==0
    page.reload();page.locator('#workspace').wait_for(state='visible');page.locator('#library-list .library-item').first.wait_for();assert page.locator('#library-list .library-item[open]').count()==0
    assert not errors,errors;browser.close()
   assert not paid.called
   with w.workflow.connect() as db:assert db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0]==0
   print(json.dumps({'pass':n,'result':'PASS','real_browser':['default collapsed title/publisher/date','independent expansion','keyboard Enter/Space','refresh and read-badge redraw preserve open item','opening a fold does not mark document read','photo decoded and download exact','long-title mobile fit','ordinary staff no delete','pending confirmation and reviewer removal retained','reload defaults collapsed'],'paid_calls':0},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
