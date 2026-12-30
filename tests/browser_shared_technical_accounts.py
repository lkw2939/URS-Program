"""Real shared report/email and admin deletion UI; all model responses are mocked."""
import sys,tempfile,threading,json,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright,expect
from urs.workspace import Workspace
from urs.account_admin import designate,set_access
from urs.web import make_app
from urs import publications as pub,shared_technical
from publication_fixtures import stored_fixture
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123';ENV={'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 def translate(stage,pdf,name,parts,json_response):
  assert stage=='customer_email_translate' and pdf is None and name is None
  return {'questions':[{'key':i['key'],'question_en':'What operating duration is required for the acceptance test?'} for i in json.loads(parts[-1]['text'])]}
 with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,ENV,clear=True),patch('urs.costing.count_input_tokens',return_value=300),patch('urs.ai.OpenAI._pdf_request',side_effect=translate) as model:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','author','reader','reviewer'):w.add_user(who,PASSWORD)
  designate(w,'boss');set_access(w,'boss',{'username':'reviewer','role':'reviewer'});doc=stored_fixture(w);candidate=pub.report_candidate(w,'author',doc)
  with patch('urs.shared_technical.matching',return_value=None):row=pub.submit(w,'author',{'mode':'stored','title':'SG4 연결 시험 · 모의 자료','request_id':'a'*32,'document':doc,'report_sha256':candidate['report_sha256']})
  pub.decide(w,'boss',row['id'],{'decision':'approve','note':'','reviewed':True})
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(who):
     c=browser.new_context(viewport={'width':1280,'height':1000});page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(who);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.locator('#library-list .library-item summary').click();return c,page
    ac,admin=login('boss');rc,reader=login('reader');assert reader.get_by_role('button',name='기술분석 결과 연결').count()==0
    admin.once('dialog',lambda d:d.accept())
    with admin.expect_popup() as linked:admin.get_by_role('button',name='기술분석 결과 연결',exact=True).click()
    linked.value.wait_for_url('**/technical-report.html');linked.value.close()
    reader.locator('#refresh-library').click();link=reader.locator('#library-list').get_by_role('link',name='기술분석 결과 보기',exact=True);link.wait_for()
    with reader.expect_popup() as popup:link.click()
    report=popup.value;report.on('pageerror',lambda e:errors.append(str(e)));report.wait_for_load_state();report.locator('#email-language').wait_for();assert report.locator('#email-language').input_value()=='en';assert report.locator('#technical-findings').inner_text().find('모의 운전 조건')>=0;assert report.locator('[data-note-save]').count()==0
    report.locator('[data-email-question]').check();assert report.locator('#email-copy').is_disabled()
    # Cost consent cancellation makes no call; explicit consent uses only the stub model once.
    report.once('dialog',lambda d:d.dismiss());report.locator('#email-translate').click();report.locator('#email-feedback').filter(has_text='취소').wait_for();assert model.call_count==0
    report.once('dialog',lambda d:d.accept());report.locator('#email-translate').click();report.locator('#email-copy').wait_for(state='visible');expect(report.locator('#email-copy')).to_be_enabled();assert model.call_count==1
    draft=report.locator('#email-body').input_value();assert 'WOODO ENTERPRISE CO., LTD.' in draft and 'What operating duration' in draft
    report.evaluate('navigator.clipboard.writeText=async text=>window.copied=text');report.locator('#email-copy').click();assert report.evaluate('window.copied')==draft
    report.locator('#email-language').select_option('en-ko');assert '한국어:' in report.locator('#email-body').input_value();report.locator('#email-language').select_option('ko');assert report.locator('#email-body').input_value().startswith('안녕하세요.')
    report.locator('#email-body').fill('A manually edited email draft.');report.locator('[data-email-select=none]').click();assert report.locator('#email-body').input_value()=='A manually edited email draft.'
    report.reload();report.locator('[data-email-question]').check();assert 'What operating duration' in report.locator('#email-body').input_value();report.locator('#email-translate').click();assert model.call_count==1
    report.locator('#unified-technical').screenshot(path=str(ROOT/f'docs/evidence/shared-technical-pass{n}.png'))
    assert rc.request.get(base+'/api/documents/'+doc+'/technical-report.html').status==403
    admin.locator('#open-create-account').click();admin.locator('#new-account-id').fill('temp-employee');admin.locator('#new-account-password').fill(PASSWORD);admin.locator('#new-account-confirm').fill(PASSWORD);admin.get_by_role('button',name='계정 생성',exact=True).click();admin.locator('#create-account-feedback').filter(has_text='계정 생성 완료').wait_for()
    account=admin.locator('.account-access-row').filter(has_text='temp-employee');account.get_by_role('button',name='계정 삭제').wait_for();admin.locator('#create-account-dialog').screenshot(path=str(ROOT/f'docs/evidence/account-delete-pass{n}.png'))
    admin.once('dialog',lambda d:d.dismiss());account.get_by_role('button',name='계정 삭제').click();assert account.count()==1
    admin.once('dialog',lambda d:d.accept());account.get_by_role('button',name='계정 삭제').click();admin.locator('#account-access-state').filter(has_text='temp-employee 계정 삭제 완료').wait_for();assert account.count()==0
    target=admin.locator('.account-access-row').filter(has_text='reader');admin.once('dialog',lambda d:d.accept());target.get_by_role('button',name='계정 삭제').click();admin.locator('#account-access-state').filter(has_text='reader 계정 삭제 완료').wait_for();assert rc.request.get(base+'/api/library/submissions/'+row['id']+'/technical-report.html').status==401
    assert admin.locator('.account-access-row').filter(has_text='boss').get_by_role('button',name='계정 삭제').count()==0
    assert not errors,errors;browser.close()
   print(json.dumps({'pass':n,'result':'PASS','scope':'legacy same-version link -> shared reader original renderer -> question selection/cost cancel/consented mock translation/cache/language/edit/copy; admin create/delete/cancel, session revoked, private source denied','mock_translation_calls':model.call_count,'real_paid_calls':0,'actual_operating_SG4':'UNVERIFIED'},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
