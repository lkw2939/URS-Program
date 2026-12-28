"""Two focused logged-in passes for the English button in both email screens.
Uses a persistent fixture-only DB outside the repository between passes. No paid
or external model calls, no operating reports, no broad suite repetition.
"""
import sys,json,threading,hashlib,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace
from urs.web import make_app
from urs import targets
from urs.review_state import check_layout
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]
FIRST={'page':1,'question_ko':'폭 120 mm는 외측 치수인가요?','question_en':'Is the 120 mm width an outside dimension?','why_ko':'부품 선정에 필요한 기준입니다.'}
SECOND={'page':1,'question_ko':'시험 2시간의 운전 조건은 무엇인가요?','why_ko':'인수 시험 준비에 필요한 조건입니다.'}
EN_SECOND='What operating conditions apply to the 2-hour test?'

def main():
 number=int(sys.argv[1]);path=Path(sys.argv[2]);assert number in (1,2)
 env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'mock-terra','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 calls=[]
 def english(task,pdf,filename,parts,json_response):
  assert number==1 and task=='customer_email_translate' and pdf is None
  items=json.loads(parts[1]['text']);assert len(items)==1 and items[0]['question_ko']==SECOND['question_ko'];calls.append(items)
  return {'questions':[{'key':items[0]['key'],'question_en':EN_SECOND}]}
 with patch.dict(os.environ,env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Real API forbidden')),patch('urs.costing.count_input_tokens',return_value=300),patch('urs.ai.OpenAI._pdf_request',side_effect=english):
  if number==1:
   assert not path.exists(),'Do not overwrite an existing test database'
   w=Workspace(path);w.add_user('fixture','fixture-password-123');project=w.create_project('fixture','이메일 도구 모의 시험');doc=w.upload('fixture',project,'fixture.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('fixture',doc,'report');original=w.report_html('fixture',doc,revision=1);check_layout(w,'fixture',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'fixture',doc,target,'verify')
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[],'sections':[],'conflicts':[],'questions':[FIRST,SECOND]}):targets.run(w,'fixture',doc,target,'analyze')
  else:
   assert path.exists();w=Workspace(path)
   with w.workflow.connect() as db:doc=db.execute('SELECT id FROM documents').fetchone()[0]
   original=w.report_html('fixture',doc,revision=1)
  with w.workflow.connect() as db:reviews=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1100});page=context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)));base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible')
    # Start in the exact separate customer-question screen shown by the user.
    page.goto(base+f'/api/documents/{doc}/customer-questions.html');page.locator('#email-language').select_option('en-ko');button=page.get_by_role('button',name='영문 질문으로 변환',exact=True);assert button.is_visible() and button.is_disabled()
    assert button.evaluate("e=>e.previousElementSibling.dataset.emailSelect==='none'")
    page.locator('[data-email-select="all"]').click();assert button.is_enabled();assert page.locator('#email-language').input_value()=='en-ko'
    assert abs(button.bounding_box()['y']-page.locator('[data-email-select="none"]').bounding_box()['y'])<2
    if number==1:
     cancel=lambda dialog:dialog.dismiss();page.on('dialog',cancel);button.click();page.locator('#email-feedback').filter(has_text='취소').wait_for();assert not calls;page.remove_listener('dialog',cancel)
    page.on('dialog',lambda dialog:dialog.accept());button.click();page.wait_for_function("()=>document.querySelector('#email-body').value.includes('2-hour test')");body=page.locator('#email-body').input_value()
    assert page.locator('#email-language').input_value()=='en-ko';assert FIRST['question_en']+'\n한국어: '+FIRST['question_ko'] in body;assert EN_SECOND+'\n한국어: '+SECOND['question_ko'] in body
    assert len(calls)==(1 if number==1 else 0);assert page.locator('#email-copy').is_enabled();assert button.is_visible()
    page.evaluate("navigator.clipboard.writeText=async text=>window.copiedEmail=text");page.locator('#email-copy').click();assert page.evaluate('window.copiedEmail')==body
    page.locator('#customer-email').screenshot(path=str(ROOT/f'docs/evidence/technical-readable-email-toolbar-pass{number}.png'))
    page.locator('[data-email-select="none"]').click();assert button.is_disabled();page.locator('[data-email-select="all"]').click();button.click();page.wait_for_function("()=>document.querySelector('#email-copy').disabled===false");assert len(calls)==(1 if number==1 else 0)
    # The normal stage-four integrated screen uses the identical top-row action.
    page.goto(base+f'/?document={doc}&step=4');page.locator('#unified-technical').wait_for();button=page.get_by_role('button',name='영문 질문으로 변환',exact=True);assert button.is_visible() and button.is_disabled();page.locator('[data-email-select="all"]').click();button.click();assert EN_SECOND in page.locator('#email-body').input_value();assert len(calls)==(1 if number==1 else 0)
    manual=page.locator('#email-body').input_value()+'\n직접 작성한 문장입니다.';page.locator('#email-body').fill(manual);button.click();assert page.locator('#email-body').input_value()==manual;assert page.locator('#email-rebuild').is_visible();page.locator('#email-rebuild').click();assert '직접 작성한' not in page.locator('#email-body').input_value();assert not errors,errors
    browser.close()
   assert w.report_html('fixture',doc,revision=1)==original
   with w.workflow.connect() as db:assert [tuple(r) for r in db.execute('SELECT * FROM target_reviews')]==reviews
   print(json.dumps({'pass':number,'result':'PASS','screens':['customer-questions','unified-technical'],'button_next_to_deselect':True,'english_then_korean':True,'cancel_without_call':number==1,'mock_translation_calls':len(calls),'real_paid_calls':0,'reports_and_reviews_unchanged':True,'cached_reopen':number==2},ensure_ascii=False))
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
