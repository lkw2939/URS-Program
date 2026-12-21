"""Login -> real local Word conversion -> mocked report -> visible photo/download."""
import hashlib
import json
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from word_fixtures import word_document
from html_fixtures import ReportAI, PROMPT
from urs.workspace import Workspace
from urs.web import make_app

ROOT = Path(__file__).resolve().parents[1]
RAW = '''<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>body{margin:0;background:#eef2f5;font-family:sans-serif}[data-urs-page]{width:210mm;height:297mm;box-sizing:border-box;padding:18mm;background:white;margin:0 auto;font-size:16px;line-height:1.8}img{width:120mm;height:auto}table{border-collapse:collapse}td{padding:8px;border:1px solid #ccc}</style></head><body><section data-urs-page="1"><h1>Word 등록 · 모의 보고서</h1><p>인수 시험: 2시간. 모델 ABC-7.</p><table><tr><td>너비</td><td>120 mm</td></tr><tr><td>수량</td><td>5개</td></tr></table><figure><img src="urs-image:1:1" alt="Word 원본의 빨간 사진"><figcaption>원본 사진 A</figcaption></figure></section></body></html>'''


def main():
    evidence = ROOT / 'docs/evidence'
    with tempfile.TemporaryDirectory() as folder, patch('urs.costing.count_input_tokens', return_value=12000), patch('urllib.request.urlopen', side_effect=AssertionError('No paid/network API allowed')), patch.dict('os.environ', {'URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}):
        w = Workspace(Path(folder) / 'synthetic.sqlite')
        password = 'synthetic-word-password-123'
        w.add_user('word-fixture', password)
        w.save_report_settings('word-fixture', PROMPT)
        w.save_ai_settings('word-fixture', {'model':'fixture-terra','effort':'low','max_output_tokens':16000})
        provider = ReportAI(RAW);w.processing.provider = provider
        server = make_app(w, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
                page = browser.new_page(viewport={'width':1440,'height':1080})
                errors=[];page.on('pageerror', lambda e: errors.append(str(e)))
                base = f'http://127.0.0.1:{server.server_port}'
                page.goto(base)
                page.get_by_label('직원 ID').fill('word-fixture')
                page.get_by_label('비밀번호', exact=True).fill(password)
                page.get_by_role('button', name='로그인', exact=True).click()
                page.locator('#workspace').wait_for(state='visible')
                page.get_by_label('새 프로젝트 이름').fill('Word 등록 시험 · 합성 자료')
                page.get_by_role('button', name='프로젝트 만들기', exact=True).click()
                assert '.docx' in page.get_by_label('고객 원본 PDF · Word', exact=True).get_attribute('accept')
                content = word_document()
                with page.expect_file_chooser() as chooser:
                    page.get_by_label('고객 원본 PDF · Word', exact=True).click()
                assert {'.pdf', '.docx', '.doc'} <= set(chooser.value.element.get_attribute('accept').split(','))
                chooser.value.set_files({'name':'시험 URS.docx','mimeType':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','buffer':content})
                page.get_by_role('button', name='원본 등록', exact=True).click()
                page.get_by_role('link', name='Word 원본 내려받기', exact=True).wait_for()
                assert provider.calls == []
                with page.expect_download() as download:
                    page.get_by_role('link', name='Word 원본 내려받기', exact=True).click()
                assert download.value.suggested_filename == '시험 URS.docx'
                assert Path(download.value.path()).read_bytes() == content
                page.screenshot(path=str(evidence / 'workflow-word-upload.png'), full_page=True)
                project = w.projects('word-fixture')[0]['id']
                doc = w.documents('word-fixture', project)[0]['id']
                pdf = w.original('word-fixture', doc)['original']
                r = page.request.get(f'{base}/api/documents/{doc}/original')
                assert r.status == 200 and r.body() == pdf and pdf.startswith(b'%PDF-')
                page.get_by_role('button', name='보고서 검토', exact=True).click()
                page.locator('#process-buttons .flow-cost summary').click()
                page.get_by_role('button', name='HTML 보고서 비용 확인 (무료)', exact=True).click()
                page.wait_for_function("() => ![...document.querySelectorAll('#process-buttons button')].find(b=>b.textContent==='보고서 생성').disabled")
                page.get_by_role('button', name='보고서 생성', exact=True).click()
                page.wait_for_function("()=>!document.querySelector('#view-html').disabled||document.querySelector('#message').dataset.state==='failed'",timeout=180000)
                assert page.locator('#view-html').is_enabled(),page.locator('#message').inner_text()
                page.get_by_role('button', name='최종 보고서 보기(사진 포함)', exact=True).click()
                frame = page.frame_locator('#report-preview')
                frame.locator('img').wait_for()
                frame.locator('img').evaluate('i=>i.decode()')
                assert frame.locator('img').evaluate("i=>{const r=i.getBoundingClientRect(),s=getComputedStyle(i);return i.naturalWidth>0&&r.width>0&&r.height>0&&s.display!=='none'&&s.visibility==='visible'}")
                assert frame.locator('img').evaluate("i=>{const c=document.createElement('canvas');c.width=c.height=1;const x=c.getContext('2d');x.drawImage(i,0,0,1,1);return [...x.getImageData(0,0,1,1).data].slice(0,3)}") == [255, 0, 0]
                assert frame.locator('input[type=file]').count() == 0
                page.screenshot(path=str(evidence / 'workflow-word-report.png'), full_page=True)
                call = provider.calls[0]
                assert len(provider.calls) == 1 and call[0] == 'report' and call[1] == pdf and call[2].endswith('.pdf') and call[3] == PROMPT
                report = w.report_html('word-fixture', doc)
                downloaded = page.request.get(f'{base}/api/documents/{doc}/report.html?download=1').body()
                assert downloaded == report
                final = Path(folder) / 'report.html';final.write_bytes(downloaded)
                offline = browser.new_context(offline=True, java_script_enabled=False)
                standalone = offline.new_page();standalone.set_content(final.read_text(), wait_until='load')
                standalone.locator('img').evaluate('i=>i.decode()')
                assert standalone.locator('img').evaluate('i=>i.complete&&i.naturalWidth>0&&i.getBoundingClientRect().height>0')
                with patch('urs.word_source.converter', return_value=None):
                    page.goto(base)
                    page.wait_for_function("() => document.querySelector('#upload-help').textContent.includes('LibreOffice')")
                    page.get_by_role('button', name='Word 등록 시험 · 합성 자료', exact=True).click()
                    with page.expect_file_chooser() as chooser:
                        page.get_by_label('고객 원본 PDF · Word', exact=True).click()
                    assert {'.pdf', '.docx', '.doc'} <= set(chooser.value.element.get_attribute('accept').split(','))
                    chooser.value.set_files({'name':'선택 가능한 Word.docx','mimeType':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','buffer':content})
                    assert page.get_by_label('고객 원본 PDF · Word', exact=True).evaluate('e=>e.files[0].name') == '선택 가능한 Word.docx'
                    with page.expect_response(lambda r: r.url.endswith('/documents') and r.request.method == 'POST') as rejected:
                        page.get_by_role('button', name='원본 등록', exact=True).click()
                    assert rejected.value.status == 400
                    page.wait_for_function("() => document.querySelector('#message').textContent.includes('서버에 Word 변환 도구가 없습니다')")
                    assert len(w.documents('word-fixture', project)) == 1
                    assert w.report_html('word-fixture', doc) == report and len(provider.calls) == 1
                    page.screenshot(path=str(evidence / 'workflow-word-picker-no-converter.png'), full_page=True)
                # Older /api/me responses must not narrow the chooser back to PDF.
                def legacy_capabilities(route):
                    response = route.fetch()
                    payload = response.json()
                    payload['uploads'] = {'word_available':True, 'extensions':['.pdf']}
                    route.fulfill(response=response, json=payload)
                page.route('**/api/me', legacy_capabilities)
                page.goto(base)
                page.get_by_role('button', name='Word 등록 시험 · 합성 자료', exact=True).click()
                with page.expect_file_chooser() as chooser:
                    page.get_by_label('고객 원본 PDF · Word', exact=True).click()
                assert {'.pdf', '.docx', '.doc'} <= set(chooser.value.element.get_attribute('accept').split(','))
                chooser.value.set_files({'name':'두번째 URS.DOCX','mimeType':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','buffer':content})
                page.get_by_role('button', name='원본 등록', exact=True).click()
                page.wait_for_function("() => document.querySelectorAll('#documents article.document').length === 2")
                assert len(w.documents('word-fixture', project)) == 2 and len(provider.calls) == 1
                assert w.report_html('word-fixture', doc) == report
                page.unroute('**/api/me', legacy_capabilities)
                assert not errors, errors
                (evidence / 'workflow-word-contract.json').write_text(json.dumps({'scope':'real local Word conversion; synthetic source; mocked Terra; no paid API','word_preserved':True,'converted_pdf_sent':True,'saved_prompt_preserved':True,'visible_photo_in_web_and_download':True,'native_chooser_word_filters_always_present':True,'word_selectable_without_converter':True,'missing_converter_failure_preserves_existing_report':True,'legacy_pdf_only_capability_does_not_hide_word':True,'word_sha256':hashlib.sha256(content).hexdigest(),'pdf_sha256':hashlib.sha256(pdf).hexdigest(),'report_sha256':hashlib.sha256(downloaded).hexdigest()}, indent=2)+'\n')
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join()
    print('PASS: logged-in Word upload, immutable Word download, converted PDF request, mock report, visible original photo in web and standalone HTML; Word chooser filters survive missing converter and legacy metadata; missing-tool error preserves existing report; no paid calls')


if __name__ == '__main__': main()
