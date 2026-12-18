"""Real result checkboxes -> new independent-review tab -> selected stored records -> mock CSS/save."""
import sys,tempfile,threading,hashlib,io,re,json,base64
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from pypdf import PdfReader,PdfWriter
from PIL import Image
from html_fixtures import ReportAI,RAW,PROMPT,visual_pdf
from urs.workspace import Workspace
from urs.web import make_app
from urs.review_state import check_layout
from urs import targets
ROOT=Path(__file__).resolve().parents[1]
def main():
 with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')):
  w=Workspace(Path(tmp)/'fixture.sqlite');w.add_user('a','fixture-password-123');project=w.create_project('a','검증 항목 선택 시험');w.save_report_settings('a',PROMPT)
  writer=PdfWriter();source=PdfReader(io.BytesIO(visual_pdf()))
  for _ in range(3):writer.add_page(source.pages[0])
  pdf=io.BytesIO();writer.write(pdf);doc=w.upload('a',project,'fixture.pdf',pdf.getvalue())
  base=RAW.replace('src=urs-image:9:8','src=urs-image:1:1');section=re.search(r'<section.*?</section>',base,re.S).group();raw=base.replace(section,''.join(section.replace('data-urs-page="1"',f'data-urs-page="{n}"').replace('urs-image:1:',f'urs-image:{n}:') for n in (1,2,3)));provider=ReportAI(raw);w.processing.provider=provider;w.run('a',doc,'report');old=w.report_html('a',doc,revision=1);check_layout(w,'a',doc,1,hashlib.sha256(old).hexdigest())
  records=[{'page':1,'issue_type':'layout','title_ko':'제목 아래 여백 확인','problem_ko':'제목과 본문 사이 간격이 좁습니다.','why_ko':'제목과 본문을 구분하기 어렵습니다.','fixture_marker':'SELECTED-ONE'}, {'page':2,'issue_type':'layout','title_ko':'표 위 여백 확인','problem_ko':'표와 위쪽 문단 사이 간격이 좁습니다.','fixture_marker':'SELECTED-TWO'}, {'page':3,'issue_type':'layout','title_ko':'선택하지 않은 그림 크기','problem_ko':'그림 크기를 확인해야 합니다.','fixture_marker':'UNCHECKED-THREE'}, {'page':1,'issue_type':'customer','question_ko':'고객에게 어느 조건을 확인할까요?'}, {'page':1,'issue_type':'translation','severity':'error','before':'120 mm','after':'125 mm','reason':'모의 번역 오류'}]
  with patch.object(provider,'review_pdf',return_value={'status':'FAIL','issues':records}):targets.run(w,'a',doc,f'displayed:{doc}:1','verify')
  attempt=targets.overview(w,'a',doc,f'displayed:{doc}:1')['reviews']['verify']['attempt']
  with w.workflow.connect() as db:review_before=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  calls=[]
  def refine(*args):
   calls.append(args);audit=args[5];scope=audit['scoped_css_repair']
   if audit.get('employee_capture_request'):
    assert 'selected_review_findings' not in audit;assert audit['employee_capture_request']['pages']==[1,3];refs=[i for i in args[6] if i.get('employee_reference')];assert len(refs)==2 and [i['sha256'] for i in refs]==reference_hashes;assert all(i['width']==160 and i['height']==90 for i in refs)
    first=next(s for s in scope['allowed_selectors'] if 'section:nth-of-type(1)' in s and 'h1:' in s);third=next(s for s in scope['allowed_selectors'] if 'section:nth-of-type(3)' in s and 'img:' in s)
    return args[4].replace('</style>',first+' { margin-bottom:24px; }\n'+third+' { width:90px; }</style>')
   assert [i['record'] for i in audit['selected_review_findings']]==records[:2];assert 'UNCHECKED-THREE' not in json.dumps(audit);assert [r['page'] for r in scope['roots']]==['1','2'];assert not any('section:nth-of-type(3)' in s for s in scope['allowed_selectors'])
   first=next(s for s in scope['allowed_selectors'] if 'section:nth-of-type(1)' in s and 'h1:' in s);second=next(s for s in scope['allowed_selectors'] if 'section:nth-of-type(2)' in s and 'table:' in s)
   return args[4].replace('</style>',first+' { margin-bottom:20px; }\n'+second+' { margin-top:15px; }</style>')
  provider.refine_report_html=refine;server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);context=browser.new_context(viewport={'width':1280,'height':1200});result=context.new_page();errors=[];result.on('pageerror',lambda e:errors.append(str(e)));root=f'http://127.0.0.1:{server.server_port}';result.goto(root);result.get_by_label('직원 ID').fill('a');result.get_by_label('비밀번호',exact=True).fill('fixture-password-123');result.get_by_role('button',name='로그인',exact=True).click();result.locator('#workspace').wait_for(state='visible');result.goto(root+f'/api/documents/{doc}/target-result.html?target=displayed:{doc}:1&stage=verify&attempt={attempt}');result.locator('[data-css-finding]').first.wait_for();assert result.locator('[data-css-finding]').count()==4;assert result.locator('#open-scoped-css').get_attribute('aria-disabled')=='true';url=result.url
    result.locator('#result-css-all').click();assert result.locator('[data-css-finding]:checked').count()==4;result.locator('#result-css-all').click();assert result.locator('[data-css-finding]:checked').count()==0;result.locator('[data-css-finding][value="0"]').check();result.locator('[data-css-finding][value="1"]').check();result.reload();result.wait_for_function("()=>document.querySelectorAll('[data-css-finding]:checked').length===2");result.evaluate("()=>window.dispatchEvent(new Event('focus'))");assert '2개' in result.locator('#open-scoped-css').inner_text();result.locator('#result-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-css-selected-results.png'))
    with context.expect_page() as opened:result.locator('#open-scoped-css').click()
    page=opened.value;page.on('pageerror',lambda e:errors.append(str(e)));page.wait_for_function("()=>document.querySelector('#review-css-records input[type=checkbox]:checked')");assert page.locator('#review').get_attribute('data-current-step')=='3';assert result.url==url;assert page.locator('[data-css-issue]:checked').count()==2;assert page.locator('[data-css-issue][value="2"]').is_checked() is False;assert page.locator('#review-css-notes').input_value()=='';assert not page.locator('#review-css-manual').evaluate('(e)=>e.open');assert len(calls)==0 and w.status('a',doc)['revision']==1
    page.locator('#review-css-open').click();page.locator('#review-css-open').click();page.wait_for_function("()=>document.querySelectorAll('[data-css-issue]:checked').length===2");page.locator('#review-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-css-selected-confirm.png'));page.on('dialog',lambda d:d.accept());page.locator('#review-css-selected-run').click();page.wait_for_function("()=>document.querySelector('#review-css-state').textContent.includes('새 버전 2')",timeout=90000);assert len(calls)==1 and len(provider.calls)==1;assert w.report_html('a',doc,revision=1)==old;new=w.report_html('a',doc,revision=2)
    from urs.css_only import unchanged_outside_styles
    assert unchanged_outside_styles(old.decode(),new.decode())
    with context.expect_page() as opened:page.locator('#review-css-result').click()
    report=opened.value;report.wait_for_load_state();assert report.locator('img').count()==9;assert report.locator('img').evaluate_all('(es)=>es.every(e=>e.complete&&e.naturalWidth&&e.getBoundingClientRect().width>0)');assert report.locator('[data-urs-page="1"] h1').evaluate('(e)=>getComputedStyle(e).marginBottom')=='20px';assert report.locator('[data-urs-page="2"] table').evaluate('(e)=>getComputedStyle(e).marginTop')=='15px';assert report.locator('[data-urs-page="3"] img').first.evaluate('(e)=>e.getBoundingClientRect().width')==100
    assert context.request.get(report.url+'&download=1').body()==new
    with w.workflow.connect() as db:assert [tuple(r) for r in db.execute('SELECT * FROM target_reviews')]==review_before
    # Personal requests use screenshot references and multiple page checkboxes, without text.
    captures=[];reference_hashes=[]
    for index,color in enumerate(('green','orange'),1):
     buffer=io.BytesIO();Image.new('RGB',(160,90),color).save(buffer,format='PNG');payload=buffer.getvalue();capture=Path(tmp)/f'employee-capture-{index}.png';capture.write_bytes(payload);captures.append(capture);reference_hashes.append(hashlib.sha256(payload).hexdigest())
    page.locator('#review-css-open').click();page.wait_for_function("()=>document.querySelector('#review-css-state').textContent.includes('저장 버전 2')");page.locator('#review-css-manual summary').click();page.locator('#review-css-captures').set_input_files(str(captures[0]));page.wait_for_function("()=>document.querySelectorAll('#review-css-capture-previews img').length===1");page.evaluate('''({data,name})=>{const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),transfer=new DataTransfer();transfer.items.add(new File([bytes],name,{type:'image/png'}));document.querySelector('#review-css-capture-drop').dispatchEvent(new ClipboardEvent('paste',{clipboardData:transfer,bubbles:true,cancelable:true}));}''',{'data':base64.b64encode(captures[1].read_bytes()).decode(),'name':captures[1].name});page.wait_for_function("()=>document.querySelectorAll('#review-css-capture-previews img').length===2&&[...document.querySelectorAll('#review-css-capture-previews img')].every(e=>e.complete&&e.naturalWidth>0)");page.locator('[data-capture-page="1"]').check();page.locator('[data-capture-page="3"]').check();assert page.locator('#review-css-notes').input_value()=='';assert len(calls)==1;page.locator('#review-css-manual').screenshot(path=str(ROOT/'docs/evidence/workflow-css-capture-request.png'))
    page.locator('#review-css-run').click();page.wait_for_function("()=>document.querySelector('#review-css-state').textContent.includes('새 버전 3')",timeout=90000);assert len(calls)==2;third=w.report_html('a',doc,revision=3);assert unchanged_outside_styles(new.decode(),third.decode());assert w.report_html('a',doc,revision=2)==new and w.report_html('a',doc,revision=1)==old
    with context.expect_page() as opened:page.locator('#review-css-result').click()
    custom=opened.value;custom.wait_for_load_state();assert custom.locator('img').count()==9;assert custom.locator('[data-urs-page="1"] h1').evaluate('(e)=>getComputedStyle(e).marginBottom')=='24px';assert custom.locator('[data-urs-page="2"] table').evaluate('(e)=>getComputedStyle(e).marginTop')=='15px';assert custom.locator('[data-urs-page="3"] img').first.evaluate('(e)=>e.getBoundingClientRect().width')==90
    with w.workflow.connect() as db:
     receipt=json.loads(db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=3 AND kind='layout-refinement'",(doc,)).fetchone()[0]);assert [i['sha256'] for i in receipt['employee_references']]==reference_hashes
     for i,capture in enumerate(captures,1):assert bytes(db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=3 AND kind=?",(doc,f'css-reference-{i}.png')).fetchone()[0])==capture.read_bytes()
     assert [tuple(r) for r in db.execute('SELECT * FROM target_reviews')]==review_before
    # Exact empty-CSS reproduction: text/customer findings must still appear in this panel.
    noncss=w.upload('a',project,'noncss-only.pdf',pdf.getvalue());w.run('a',noncss,'report');noncss_html=w.report_html('a',noncss,revision=1);check_layout(w,'a',noncss,1,hashlib.sha256(noncss_html).hexdigest());noncss_items=[{'page':1,'issue_type':'translation','severity':'error','title_ko':'치수 번역 확인','before':'120 mm','after':'125 mm','problem_ko':'원문과 번역의 치수가 다릅니다.','source_en':'Fixture source dimension: 125 mm.'},{'page':2,'issue_type':'customer','title_ko':'시험 조건 고객 확인','problem_ko':'원문에 시험 시간이 명확하지 않습니다.','question_ko':'시험 조건과 시간은 무엇인가요?'}]
    with patch.object(provider,'review_pdf',return_value={'status':'FAIL','issues':noncss_items}):targets.run(w,'a',noncss,f'displayed:{noncss}:1','verify')
    page.goto(root+f'/?document={noncss}&step=3&repair=css');page.wait_for_function("()=>document.querySelectorAll('[data-css-issue]').length===1");assert page.locator('#review-css-records').inner_text().find('CSS로 수정할 검증 항목이 없습니다')<0;assert page.locator('[data-css-issue][value="0"]').is_enabled();assert page.locator('[data-css-issue][value="1"]').count()==0
    page.locator('[data-css-issue][value="0"]').check();assert '선택 1개' in page.locator('#review-selected-summary').inner_text();assert 'CSS 0개' in page.locator('#review-selected-summary').inner_text();assert page.locator('#review-css-selected-run').is_disabled();assert page.locator('#review-selected-details').is_visible();assert '시험 조건과 시간은 무엇인가요?' not in page.locator('#review-css-records').inner_text();page.locator('#review-css-repair').screenshot(path=str(ROOT/'docs/evidence/workflow-review-all-records.png'))
    noncss_url=page.url
    with context.expect_page() as opened:page.locator('#review-selected-details').click()
    detail=opened.value;detail.locator('#selected-review-summary').wait_for();assert '시험 조건과 시간은 무엇인가요?' not in detail.locator('body').inner_text();assert detail.locator('.finding[data-issue="0"]').evaluate('(e)=>e.classList.contains("selected-review-item")');assert detail.locator('.finding[data-issue="0"] [data-save-item]').is_visible();assert page.url==noncss_url;assert len(calls)==2;assert w.status('a',noncss)['revision']==1;assert w.report_html('a',noncss,revision=1)==noncss_html;
    with context.expect_page() as opened:page.locator('#review-customer-questions').click()
    questions=opened.value;questions.wait_for_load_state();assert '시험 조건과 시간은 무엇인가요?' in questions.locator('body').inner_text();assert len(calls)==2;assert not errors,errors;browser.close()
   print('PASS: stored result checkboxes -> 2 checked original findings carried into new step3 tab -> no required writing/element selection -> one mock CSS call receives only those records -> new report open/download; unchecked page3, original report, original FAIL review and body/image bytes retained; multiselect survives reopen/reload; optional screenshot request with 2 original reference images and 2 selected pages -> one separate mock CSS request -> version3 with 9 original report images only; text corrections remain checkable when CSS count is zero; customer questions appear only in the separate question document; free selected-detail tab shows source/edit controls; no paid calls.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
