"""Two focused browser passes: English email default, optional Korean, no billing."""
import sys,json,os,hashlib,threading,re
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs import targets
from urs.review_state import check_layout
from urs.unified_technical import load
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from browser_email_toolbar import FIRST,SECOND,EN_SECOND
ROOT=Path(__file__).resolve().parents[1]
THIRD={'page':1,'question_ko':'시험 자료를 언제 제출하나요?','why_ko':'제출 일정을 확인해야 합니다.'}

def main():
 number=int(sys.argv[1]);path=Path(sys.argv[2]);assert number in (1,2)
 env={'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 with patch.dict(os.environ,env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('External API forbidden')),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid model forbidden')) as paid,patch('urs.costing.count_input_tokens',side_effect=AssertionError('No token calls on view/selection')):
  if number==1:
   assert not path.exists();w=Workspace(path);w.add_user('fixture','fixture-password-123');p=w.create_project('fixture','영문 기본 이메일 시험');doc=w.upload('fixture',p,'fixture.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('fixture',doc,'report');original=w.report_html('fixture',doc,revision=1);check_layout(w,'fixture',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'fixture',doc,target,'verify')
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[],'sections':[],'conflicts':[],'questions':[FIRST,SECOND,THIRD]}):targets.run(w,'fixture',doc,target,'analyze')
   data=load(w,'fixture',doc)
   with w.workflow.connect() as db:
    for kind,record in [('fixture-valid',{'source':data['question_fingerprint'],'questions':{data['questions'][1]['key']:EN_SECOND}}),('fixture-stale',{'source':'stale-source','questions':{data['questions'][2]['key']:'This historical question must not be used.'}})]:db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(doc,1,'email-translation:'+kind,json.dumps(record).encode()))
  else:
   assert path.exists();w=Workspace(path)
   with w.workflow.connect() as db:doc=db.execute('SELECT id FROM documents').fetchone()[0]
   original=w.report_html('fixture',doc,revision=1)
  with w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('target_reviews','report_settings','ai_usage','ai_call_costs','artifacts')}
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID',exact=True).fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    page.on('dialog',lambda d:d.dismiss())
    for index,url in enumerate([base+f'/api/documents/{doc}/customer-questions.html',base+f'/?document={doc}&step=4']):
     page.goto(url);page.locator('#email-language').wait_for();assert page.locator('#email-language').input_value()=='en';assert page.locator('#email-subject').input_value().startswith('[URS clarification request]');assert page.locator('#email-body').input_value().startswith('Hello,')
     choices=page.locator('[data-email-question]');choices.nth(0).check();choices.nth(1).check();draft=page.locator('#email-body').input_value();assert draft.startswith('Hello,\n\nThis is the team at WOODO ENTERPRISE CO., LTD.');assert draft.endswith('Best regards,\nWOODO ENTERPRISE CO., LTD.');assert 'Best regards,' in draft and EN_SECOND in draft and FIRST['question_en'] in draft;assert '한국어:' not in draft and '원문' not in draft;assert not re.search('[가-힣]',draft);assert '[Source p. 1]' in draft;assert page.locator('#email-copy').is_enabled()
     page.evaluate('navigator.clipboard.writeText=async text=>window.copied=text');page.locator('#email-copy').click();assert page.evaluate('window.copied')==draft
     if index==0:page.locator('#customer-email').screenshot(path=str(ROOT/f'docs/evidence/technical-readable-english-email-pass{number}.png'))
     page.locator('#email-language').select_option('en-ko');assert '한국어: '+FIRST['question_ko'] in page.locator('#email-body').input_value();page.locator('#email-language').select_option('ko');assert page.locator('#email-body').input_value().startswith('안녕하세요.');assert page.locator('#email-subject').input_value().startswith('[URS 검토 문의]');page.locator('#email-language').select_option('en');assert page.locator('#email-body').input_value()==draft
     # Do not insert Korean or a stale cache as if it were an English question.
     page.locator('[data-email-select="none"]').click();choices.nth(2).check();assert '[English translation needed]' in page.locator('#email-body').input_value();assert THIRD['question_ko'] not in page.locator('#email-body').input_value();assert 'historical question' not in page.locator('#email-body').input_value();assert page.locator('#email-copy').is_disabled()
     # Paid generation still needs consent. Cancelling does not bill or switch mode.
     with patch('urs.costing.count_input_tokens',return_value=300):
      page.locator('#email-translate').click();page.locator('#email-feedback').filter(has_text='취소').wait_for()
     assert page.locator('#email-language').input_value()=='en';assert not paid.called
     page.locator('[data-email-select="none"]').click();choices.nth(0).check();custom=page.locator('#email-body').input_value()+'\nCustom English sentence.';page.locator('#email-body').fill(custom);page.locator('#email-subject').fill('Custom subject');page.locator('#email-language').select_option('en-ko');assert page.locator('#email-body').input_value()==custom;assert page.locator('#email-subject').input_value()=='Custom subject';assert page.locator('#email-rebuild').is_visible()
    assert not errors,errors;browser.close()
   assert w.report_html('fixture',doc,revision=1)==original
   with w.workflow.connect() as db:
    for t,rows in before.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+t)]==rows,t
   print(json.dumps({'pass':number,'result':'PASS','default':'English','greeting_questions_closing':'English; official WOODO ENTERPRISE CO., LTD. introduction and signature','korean_optional':True,'source_page_labels':'English','cached_questions_preloaded':True,'missing_and_stale_english_not_copied':True,'manual_edits_preserved':True,'paid_calls':0,'reports_reviews_cache_unchanged':True,'screens':['customer-questions','unified-technical']},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
