"""Horizontal equal-height actions; visible failure and automatic historical result popup."""
import sys,tempfile,threading,json,os,uuid
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.account_admin import designate
from urs import publications as pub
from urs.web import make_app
from urs.report_edits import save
from publication_fixtures import stored_fixture
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123';ENV={'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,ENV,clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('No paid calls')) as model:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','author','reader'):w.add_user(who,PASSWORD)
  designate(w,'boss');doc=stored_fixture(w)
  def submit(title):
   c=pub.report_candidate(w,'author',doc)
   with patch('urs.shared_technical.matching',return_value=None):r=pub.submit(w,'author',{'mode':'stored','title':title,'request_id':uuid.uuid4().hex,'document':doc,'report_sha256':c['report_sha256']})
   pub.decide(w,'boss',r['id'],{'decision':'approve','note':'','reviewed':True});return r['id']
  old_id=submit('SG4 연결 시험 · 저장 버전 1');old=w.report_html('author',doc,revision=1)
  save(w,'author',doc,{'expected_revision':1,'expected_sha256':pub.sha(old),'before':'120 mm','after':'125 mm','delete':False,'all_matches':True,'request_id':uuid.uuid4().hex});empty_id=submit('기술분석 없는 저장 버전 2')
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill('boss');page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    item=page.locator(f'[data-publication="{old_id}"]');bad=page.locator(f'[data-publication="{empty_id}"]');item.locator('summary').click();bad.locator('summary').click()
    def geometry(card):
     boxes=card.locator('.library-toolbar a,.library-toolbar button').evaluate_all('(nodes)=>nodes.map(e=>({h:e.getBoundingClientRect().height,y:e.getBoundingClientRect().y}))');assert boxes and all(abs(b['h']-44)<1 for b in boxes),boxes;assert max(b['y'] for b in boxes)-min(b['y'] for b in boxes)<1,boxes
    geometry(item);geometry(bad)
    page.once('dialog',lambda d:d.accept())
    with page.expect_popup() as fail:bad.get_by_role('button',name='기술분석 결과 연결',exact=True).click()
    bad.locator('.library-item-feedback.error').filter(has_text='버전 2').wait_for();assert fail.value.is_closed();assert not pub.get(w,'reader',empty_id)['has_technical']
    page.locator('#refresh-library').click();bad.locator('.library-item-feedback.error').filter(has_text='버전 2').wait_for()
    page.once('dialog',lambda d:d.accept())
    with page.expect_popup() as popup:item.get_by_role('button',name='기술분석 결과 연결',exact=True).click()
    report=popup.value;report.on('pageerror',lambda e:errors.append(str(e)));report.wait_for_url('**/technical-report.html');report.locator('#email-language').wait_for();assert report.locator('#unified-technical').get_attribute('data-revision')=='1'
    report.locator('#email-language').select_option('ko');report.locator('[data-email-question]').check();report.evaluate('navigator.clipboard.writeText=async text=>window.copied=text');report.locator('#email-copy').click();assert report.evaluate('window.copied')==report.locator('#email-body').input_value();report.close()
    item.get_by_role('link',name='기술분석 결과 보기',exact=True).wait_for();geometry(item);page.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/library-toolbar-pass{n}.png'))
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');assert all(abs(h-44)<1 for h in item.locator('.library-toolbar a,.library-toolbar button').evaluate_all('(ns)=>ns.map(e=>e.getBoundingClientRect().height)'));assert w.report_availability('author',doc)['selected']['revision']==2;assert w.report_html('author',doc,revision=1)==old;assert not errors,errors;browser.close()
   assert not model.called;print(json.dumps({'pass':n,'result':'PASS','scope':'desktop same-row 44px actions, mobile wrap, actual missing-result error below clicked item persists, failed blank tab closes, historical exact-version link automatically opens existing renderer and email copy; no current selection or old HTML changes','paid_calls':0,'actual_operating_SG4':'UNVERIFIED'},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
