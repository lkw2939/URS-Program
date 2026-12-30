"""Real UI: private submission -> delegated confirmation -> shared read/download, no paid calls."""
import sys,os,json,tempfile,threading,hashlib
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs.account_admin import designate
from publication_fixtures import HTML,ANALYSIS,stored_fixture
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123'
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'},clear=True),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid calls forbidden')) as paid:
  w=Workspace(Path(folder)/'fixture.sqlite')
  for name in ['boss','author','reader']:w.add_user(name,PASSWORD)
  designate(w,'boss');doc=stored_fixture(w)
  with w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ['artifacts','results','report_settings','ai_usage']}
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(name):
     context=browser.new_context(viewport={'width':1440,'height':1050});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(name);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.locator('#library-state').filter(has_text='문서를 불러오는 중').wait_for(state='hidden');return context,page
    admin_context,admin=login('boss');assert admin.locator('#workspace-settings').is_visible();admin.locator('#open-create-account').click();admin.locator('#new-account-id').fill('reviewer');admin.locator('#new-account-password').fill(PASSWORD);admin.locator('#new-account-confirm').fill(PASSWORD);admin.locator('#new-account-role').select_option('reviewer');admin.get_by_role('button',name='계정 생성',exact=True).click();admin.locator('#create-account-feedback').filter(has_text='계정 생성 완료').wait_for();admin.locator('.account-access-row').filter(has_text='reviewer').wait_for();admin.locator('#create-account-dialog').screenshot(path=str(ROOT/f'docs/evidence/publication-account-pass{n}.png'));admin.locator('#close-create-account').click()
    author_context,author=login('author');review_context,reviewer=login('reviewer');reader_context,reader=login('reader')
    for context,page in [(author_context,author),(review_context,reviewer),(reader_context,reader)]:
     assert page.locator('#workspace-settings').is_hidden();assert page.locator('#open-create-account').is_hidden();assert '관계자' not in page.locator('body').inner_text();assert context.request.get(base+'/api/settings/report').status==403;assert context.request.get(base+'/api/settings/ai').status==403;assert context.request.get(base+'/api/admin/account-access').status==403;assert 'role' not in context.request.get(base+'/api/me').json()
    def submit_upload(title):
     author.locator('#open-library-submit').click();author.locator('#library-submit-name').fill(title);author.locator('#library-report-file').set_input_files({'name':'report.html','mimeType':'text/html','buffer':HTML});author.locator('#library-submit-save').click();author.locator('#library-review-body h3').filter(has_text=title).wait_for();assert author.locator('#library-decision-form').is_hidden();return author_context.request.get(base+'/api/library').json()['items'][0]['id']
    identifier=submit_upload('모의 포장라인 · 게시 확인 요청');assert reader_context.request.get(base+'/api/library/submissions/'+identifier+'/report').status==403;assert reader_context.request.get(base+'/api/library').json()['items']==[]
    author.locator('#close-library-review').click();reviewer.locator('#refresh-library').click();reviewer.locator('#library-review-tab').click();card=reviewer.locator('.library-item').filter(has_text='모의 포장라인 · 게시 확인 요청');card.locator('summary').click();card.get_by_role('button',name='문서 확인·컨펌',exact=True).click();reviewer.locator('#library-decision-form').wait_for(state='visible')
    for name in ['번역 URS 열기']:
     with reviewer.expect_popup() as popup:reviewer.locator('#library-review-body').get_by_role('link',name=name,exact=True).click()
     page=popup.value;page.wait_for_load_state();assert page.request.get(page.url).status==200
     if name.startswith('번역'):
      assert page.locator('img').evaluate('(e)=>e.complete&&e.naturalWidth>0');assert page.evaluate('typeof window.fixtureUnsafeScript')=='undefined'
     page.close()
    reviewer.locator('#library-review-dialog').screenshot(path=str(ROOT/f'docs/evidence/publication-review-pass{n}.png'))
    reviewer.locator('#library-reviewed').check();reviewer.locator('#library-approve').click();reviewer.locator('#library-review-feedback').filter(has_text='게시 승인 완료').wait_for();assert reviewer.locator('#library-decision-form').is_hidden();reviewer.locator('#close-library-review').click();assert reviewer.locator('#library-list .library-item').count()==0
    reader.locator('#refresh-library').click();approved=reader.locator('.library-item').filter(has_text='모의 포장라인 · 게시 확인 요청');approved.wait_for();approved.locator('summary').click();assert approved.get_by_text('게시 승인',exact=True).is_visible()
    with reader.expect_download() as download:approved.get_by_role('link',name='내려받기',exact=True).first.click()
    saved=Path(download.value.path()).read_bytes();assert saved==HTML
    reader.locator('#shared-library').screenshot(path=str(ROOT/f'docs/evidence/publication-library-pass{n}.png'));reader.set_viewport_size({'width':390,'height':844});reader.screenshot(path=str(ROOT/f'docs/evidence/publication-mobile-pass{n}.png'));assert reader.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    # Existing same-version analysis may be submitted while workflow approval is incomplete.
    author.locator('#open-library-submit').click();author.locator('#library-submit-name').fill('모의 저장 결과 · 단계 완료 전');author.locator('#library-submit-mode').select_option('stored');author.locator('#library-source-document').select_option(doc);author.locator('#library-candidate-state').filter(has_text='번역 URS가 저장돼 있습니다').wait_for();author.locator('#library-submit-save').click();author.locator('#library-review-body h3').filter(has_text='모의 저장 결과 · 단계 완료 전').wait_for();author.locator('#close-library-review').click();assert not w.status('author',doc)['approved']
    # Reject a submitted pair and show the author's reason, without publishing it.
    second=submit_upload('모의 수정 요청 문서');author.locator('#close-library-review').click();reviewer.locator('#refresh-library').click();reviewer.locator('.library-item').filter(has_text='모의 수정 요청 문서').locator('summary').click();reviewer.locator('.library-item').filter(has_text='모의 수정 요청 문서').get_by_role('button',name='문서 확인·컨펌').click();reviewer.locator('#library-reviewed').check();reviewer.locator('#library-decision-note').fill('사진 설명을 확인해 주세요.');reviewer.locator('#library-reject').click();reviewer.locator('#library-review-feedback').filter(has_text='수정 요청 저장 완료').wait_for();reviewer.locator('#close-library-review').click();author.locator('#refresh-library').click();author.locator('[data-library-tab=mine]').click();author.locator('.library-item').filter(has_text='모의 수정 요청 문서').locator('summary').click();author.locator('.library-item').filter(has_text='모의 수정 요청 문서').get_by_text('사진 설명을 확인해 주세요.',exact=True).wait_for();assert reader_context.request.get(base+'/api/library/submissions/'+second).status==403
    # Revoking a capability takes effect at the next server request, without re-login.
    admin.locator('#open-create-account').click();role=admin.locator('.account-access-row').filter(has_text='reviewer');role.locator('select').select_option('user');role.get_by_role('button',name='권한 저장').click();admin.locator('#account-access-state').filter(has_text='권한 저장 완료').wait_for();me=review_context.request.get(base+'/api/me').json();assert not me['can_confirm_submissions'];assert review_context.request.post(base+'/api/library/submissions/'+identifier+'/decision',data={'decision':'approve','note':'','reviewed':True},headers={'X-CSRF-Token':me['csrf']}).status==403;reviewer.locator('#refresh-library').click();reviewer.locator('#library-review-tab').wait_for(state='hidden');assert not errors,errors;browser.close()
   with w.workflow.connect() as db:
    for table,rows in before.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+table)]==rows,table
    assert db.execute("SELECT COUNT(*) FROM publications WHERE state='approved'").fetchone()[0]==1
   assert not paid.called;print('PASS: actual account-role UI, settings hidden/403, private upload -> delegated confirmation -> shared visible/download/photo, script isolation, stored unfinished workflow submission, rejection feedback, immediate revocation. Existing report/verdict/prompt/usage unchanged. No paid API.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
