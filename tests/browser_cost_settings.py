"""Real logged-in administrator restoration with absent server pricing; no model calls."""
import sys,tempfile,threading,os,json
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright,expect
from urs.workspace import Workspace
from urs.account_admin import designate,set_access
from urs.web import make_app
from urs import costing,cost_settings
from publication_fixtures import stored_fixture
ROOT=Path(__file__).resolve().parents[1];PASSWORD='fixture-password-only-123'
PRICING={'cap_usd':10,'input_rate':1,'output_rate':5,'cached_input_rate':None}
def main():
 n=int(sys.argv[1]);assert n in (1,2)
 with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model'},clear=True),patch('urs.costing.count_input_tokens',side_effect=AssertionError('No token-count API')) as counter,patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('No paid API')) as model:
  w=Workspace(Path(tmp)/'fixture.sqlite')
  for who in ('boss','author','reviewer'):w.add_user(who,PASSWORD)
  designate(w,'boss');set_access(w,'boss',{'username':'reviewer','role':'reviewer'});w.save_ai_settings('boss',{'model':'fixture-model','effort':None,'max_output_tokens':16000});doc=stored_fixture(w)
  with w.workflow.connect() as db:
   ident=db.execute("INSERT INTO ai_usage(document,task,model,reserved,state) VALUES(?,?,?,?,?)",(doc,'technical_analysis','fixture-model',.09,'completed')).lastrowid
   db.execute('INSERT INTO ai_call_costs VALUES(?,?)',(ident,json.dumps({'quote':{'model':'fixture-model','pricing':PRICING},'actual_cost_usd':.01,'settlement_state':'settled'})))
   before={table:[tuple(row) for row in db.execute('SELECT * FROM '+table)] for table in ('ai_usage','ai_call_costs','artifacts','events')}
  old=w.report_html('author',doc,revision=1)
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}';errors=[]
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    def login(who):
     context=browser.new_context(viewport={'width':1280,'height':1000});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.get_by_label('직원 ID',exact=True).fill(who);page.get_by_label('비밀번호',exact=True).fill(PASSWORD);page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');return context,page
    context,page=login('boss');page.locator('#workspace-settings > summary').click();expect(page.locator('#cost-settings-status')).to_contain_text('비용 설정 확인 필요');page.locator('#cost-use-history').click();expect(page.locator('#cost-settings-feedback')).to_contain_text('아직 적용되지 않았습니다');assert cost_settings.status(w,'boss')['status']=='MISSING';assert page.locator('#cost-cap').input_value()=='10'
    page.locator('#cost-settings').screenshot(path=str(ROOT/f'docs/evidence/cost-settings-before-pass{n}.png'))
    page.get_by_role('button',name='비용 설정 저장 (API 호출 없음)',exact=True).click();expect(page.locator('#cost-settings-feedback')).to_contain_text('저장 완료');expect(page.locator('#cost-settings-status')).to_contain_text('웹에 저장됨');assert costing.rates(w.workflow,'fixture-model')==PRICING
    page.reload();page.locator('#workspace-settings > summary').click();expect(page.locator('#cost-cap')).to_have_value('10');expect(page.locator('#cost-settings-status')).to_contain_text('웹에 저장됨')
    # An obsolete tab cannot silently replace a later administrator save.
    cost_settings.save(w,'boss',{'model':'fixture-model','pricing':{**PRICING,'cap_usd':9},'version':1});page.locator('#cost-cap').fill('8');page.get_by_role('button',name='비용 설정 저장 (API 호출 없음)',exact=True).click();expect(page.locator('#cost-settings-feedback')).to_contain_text('다른 창');assert costing.rates(w.workflow,'fixture-model')['cap_usd']==9
    page.reload();page.locator('#workspace-settings > summary').click();expect(page.locator('#cost-cap')).to_have_value('9');page.locator('#cost-settings').screenshot(path=str(ROOT/f'docs/evidence/cost-settings-after-pass{n}.png'))
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.locator('#cost-settings').screenshot(path=str(ROOT/f'docs/evidence/cost-settings-mobile-pass{n}.png'))
    for who in ('author','reviewer'):
     c,other=login(who);expect(other.locator('#workspace-settings')).to_be_hidden();assert c.request.get(base+'/api/settings/cost').status==403
     if who=='author':
      csrf=c.request.get(base+'/api/me').json()['csrf']
      with patch('urs.costing.count_input_tokens',return_value=300) as fixture_counter:
       response=c.request.post(base+'/api/documents/'+doc+'/cost-preview',data={'stage':'analyze'},headers={'X-CSRF-Token':csrf})
       assert response.status==200,response.text();quote=response.json();assert quote['pricing']=={**PRICING,'cap_usd':9};assert quote['status']=='READY';assert fixture_counter.call_count==1
     c.close()
    assert not errors,errors;assert counter.call_count==0 and model.call_count==0;browser.close()
   assert w.report_html('author',doc,revision=1)==old
   with w.workflow.connect() as db:
    for table,rows in before.items():assert rows==[tuple(row) for row in db.execute('SELECT * FROM '+table)],table
   print(json.dumps({'pass':n,'result':'PASS','scope':'no .env / no price env -> same-model history prefill inactive -> explicit admin save -> immediate active/persist/reload; stale-tab inline rejection; employee/reviewer API denied; mobile no overflow; reports/ledgers/events preserved','mock_input_token_calculations':1,'real_token_count_calls':counter.call_count,'real_paid_calls':0,'operating_PC':'UNVERIFIED'},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
