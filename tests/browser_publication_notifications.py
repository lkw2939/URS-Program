"""Actual server/browser update badges; timer delay accelerated, no paid AI."""
import sys,tempfile,threading,json
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.account_admin import designate
from urs.web import make_app
from publication_fixtures import upload_request
from urs import publications as pub
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123'
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid API forbidden')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite')
  for name in ['boss','alice','bob']:w.add_user(name,PASSWORD)
  designate(w,'boss');one=pub.submit(w,'alice',upload_request('모의 새 공유 문서 1'));pub.decide(w,'boss',one['id'],{'decision':'approve','note':'','reviewed':True})
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(name):
     context=browser.new_context(viewport={'width':1440,'height':1050});context.add_init_script("window.fixturePollDelays=[];const actualTimeout=window.setTimeout;window.setTimeout=(fn,delay,...args)=>{if(delay===60000){window.fixturePollDelays.push(delay);return actualTimeout(fn,500,...args)}return actualTimeout(fn,delay,...args)};");page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(name);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.locator('#library-update-badge').filter(has_text='새 문서 1').wait_for();return context,page
    ac,alice=login('alice');bc,bob=login('bob');assert alice.locator('.library-new-tag').inner_text()=='NEW';alice.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-update-new-pass{n}.png'))
    alice.locator('#library-list .library-item summary').click()
    with alice.expect_popup() as pop:alice.locator('#library-list').get_by_role('link',name='번역 URS 열기',exact=True).click()
    photo=pop.value;photo.wait_for_load_state();assert photo.locator('img').is_visible();assert photo.locator('img').evaluate('(e)=>e.complete&&e.naturalWidth>0');photo.close();alice.locator('#library-update-badge').wait_for(state='hidden');assert alice.locator('.library-new-tag').count()==0;assert bob.locator('#library-update-badge').is_visible();alice.reload();alice.locator('#workspace').wait_for(state='visible');alice.locator('#library-list .library-item').wait_for();assert alice.locator('#library-update-badge').is_hidden()
    # A later approved post appears through automatic metadata refresh, without page reload.
    two=pub.submit(w,'alice',upload_request('모의 새 공유 문서 2'));pub.decide(w,'boss',two['id'],{'decision':'approve','note':'','reviewed':True});alice.locator('.library-item').filter(has_text='모의 새 공유 문서 2').wait_for(timeout=8000);alice.locator('#library-update-badge').filter(has_text='새 문서 1').wait_for();assert alice.evaluate('window.fixturePollDelays.includes(60000)')
    two_card=alice.locator('.library-item').filter(has_text='모의 새 공유 문서 2');two_card.locator('summary').click();two_card.get_by_role('button',name='제출 내역 보기').click();alice.locator('#library-review-body h3').filter(has_text='모의 새 공유 문서 2').wait_for();alice.locator('#library-update-badge').wait_for(state='hidden');alice.locator('#close-library-review').click()
    # Looking at the list does not mark the other user's posts seen.
    bob.locator('#library-update-badge').filter(has_text='새 문서 2').wait_for();bob.set_viewport_size({'width':390,'height':844});bob.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-update-mobile-pass{n}.png'));assert bob.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    calls=[];alice.on('request',lambda r:calls.append(r.url) if r.url==base+'/api/library' else None);alice.locator('#workspace').evaluate('(e)=>e.hidden=true');alice.wait_for_timeout(650);before=len(calls);alice.wait_for_timeout(1100);assert len(calls)==before;alice.locator('#workspace').evaluate('(e)=>e.hidden=false');alice.locator('#library-list .library-item').first.wait_for();alice.locator('#logout').click();alice.locator('#login-panel').wait_for(state='visible');alice.wait_for_timeout(650);before=len(calls);alice.wait_for_timeout(1100);assert len(calls)==before;assert alice.locator('#library-update-badge').is_hidden();assert not errors,errors;browser.close()
   assert pub.listing(w,'alice')['new_count']==0;assert pub.listing(w,'bob')['new_count']==2;assert not paid.called
   with w.workflow.connect() as db:assert db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0]==0
   print('PASS: new count/card NEW, real photo opening clears only own badge, reload persistence, later approval auto-refresh (60s timer accelerated), other-account independence, mobile fit, hidden/logout polling stops. No paid API.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
