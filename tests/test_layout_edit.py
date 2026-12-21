from stored_report_seed import clone_seed,store_seed
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from html_fixtures import ReportAI,RAW,PROMPT,visual_pdf
from urs.workspace import Workspace
from urs import layout_edit
from urs.workflow import Blocked
class LayoutEditTests(unittest.TestCase):
 def setUp(self):
  if clone_seed(self):return
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.w=Workspace(Path(self.tmp.name)/'t.sqlite');self.w.add_user('a','fixture-password-123');p=self.w.create_project('a','fixture');self.d=self.w.upload('a',p,'source.pdf',visual_pdf());self.w.save_report_settings('a',PROMPT);self.raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1');self.provider=ReportAI(self.raw);self.w.processing.provider=self.provider;self.w.run('a',self.d,'report');self.before=self.w.report_html('a',self.d,revision=1)
  store_seed(self)
 def test_layout_edit_saves_new_report_without_generation_or_overwriting(self):
  self.provider.refine_report_html=lambda *args:args[4].replace('margin: 23px','margin: 25px')
  result=layout_edit.run(self.w,'a',self.d,1,'여백을 다듬으세요.');self.assertEqual(result['revision'],2);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before);self.assertIn(b'margin: 25px',self.w.report_html('a',self.d,revision=2));self.assertEqual(len(self.provider.calls),1);self.assertEqual(layout_edit.latest(self.w,'a',self.d)['state'],'finished')
 def test_content_change_is_rejected_and_recorded(self):
  self.provider.refine_report_html=lambda *args:args[4].replace('120 mm','125 mm')
  with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'')
  self.assertEqual(self.w.status('a',self.d)['revision'],1);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before);self.assertEqual(layout_edit.latest(self.w,'a',self.d)['state'],'failed')
 def test_latest_unverified_report_is_editable_without_regeneration(self):
  self.provider.raw=self.raw.replace('width:210mm','width:260mm');self.w.run('a',self.d,'report');parent=self.w.report_html('a',self.d,revision=2);self.assertEqual(self.w.report_availability('a',self.d)['selected']['revision'],1)
  self.provider.refine_report_html=lambda *args:args[4].replace('width:260mm','width:210mm')
  result=layout_edit.run(self.w,'a',self.d,2,'배치만 수정');self.assertEqual(result['revision'],3);self.assertEqual(self.w.report_html('a',self.d,revision=2),parent);self.assertEqual(self.w.report_availability('a',self.d)['selected']['revision'],3);self.assertEqual(len(self.provider.calls),2)
 def test_page_number_uses_caption_size_without_false_body_warning(self):
  from urs.layout_audit import inspect
  html=self.before.decode().replace('</section>','<div class="page-number" style="font-size:12px">1 / 1</div></section>')
  self.assertEqual(inspect(html,1)['status'],'PASS')
 def test_server_restart_records_interrupted_job_without_retry(self):
  layout_edit.schema(self.w)
  with self.w.workflow.connect() as db:db.execute("INSERT INTO layout_edit_attempts(document,parent,state,created) VALUES(?,?,?,?)",(self.d,1,'queued','2026-11-19'))
  layout_edit.recover(self.w);self.assertEqual(layout_edit.latest(self.w,'a',self.d)['state'],'failed');self.assertIn('자동 유료 재시도하지 않았습니다',layout_edit.latest(self.w,'a',self.d)['reason']);self.assertEqual(len(self.provider.calls),1)
 def test_css_only_rejects_structure_or_attribute_changes(self):
  from urs.css_only import unchanged_outside_styles
  self.assertFalse(unchanged_outside_styles(self.raw,self.raw.replace('<h1>','<h1 class="new">')))
  self.assertFalse(unchanged_outside_styles(self.raw,self.raw.replace('src=urs-image:1:1','src="urs-image:1:1"')))
  self.assertFalse(unchanged_outside_styles(self.raw,self.raw+'\n'))
 def test_css_only_allows_existing_style_contents_only(self):
  from urs.css_only import unchanged_outside_styles
  self.assertTrue(unchanged_outside_styles(self.raw,self.raw.replace('margin: 23px','margin: 25px')))
  self.assertFalse(unchanged_outside_styles(self.raw,self.raw.replace('<style>','<style media="screen">')))
 def test_design_size_warnings_do_not_block_but_clipping_still_does(self):
  from urs.css_only import layout_policy
  a={'status':'NEEDS_REVIEW','issues':['A4 크기/넘침/읽기 크기/이미지 확인 필요'],'pages':[{'page':'1','issues':['작은 글자','모델 확인 필요: 이전 배치의 참고 메모']}],'narrow_pages':[]}
  self.assertEqual(layout_policy(a)['status'],'PASS');a['pages'][0]['issues'].append('영역에서 내용 잘림');self.assertEqual(layout_policy(a)['status'],'NEEDS_REVIEW')
 def test_css_request_does_not_send_translation_prompt_or_generation_contract(self):
  from urs.ai import OpenAI
  client=OpenAI(self.w.workflow,self.d)
  with patch.object(client,'_pdf_request',return_value=self.raw) as request:client.refine_report_html(b'pdf','source.pdf','TRANSLATION-PROMPT','IMAGE-GUIDE',self.raw,{'css_only':True},[])
  texts=[x.get('text','') for x in request.call_args.args[3]];self.assertNotIn('TRANSLATION-PROMPT',texts);self.assertIn('IMAGE-GUIDE',texts)
 def test_browser_failure_blocks_before_paid_call(self):
  with patch('urs.layout_audit.inspect',return_value={'status':'UNVERIFIED'}):
   with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'')
  self.assertIn('유료 호출',layout_edit.latest(self.w,'a',self.d)['reason'])

 def test_displayed_report_remains_css_target_after_newer_failed_layout(self):
  self.provider.raw=self.raw.replace('width:210mm','width:260mm');self.w.run('a',self.d,'report');failed=self.w.report_html('a',self.d,revision=2)
  self.assertEqual(self.w.report_availability('a',self.d)['selected']['revision'],1)
  self.provider.refine_report_html=lambda *args:args[4].replace('margin: 23px','margin: 25px')
  result=layout_edit.run(self.w,'a',self.d,1,'현재 보고서 배치 수정')
  self.assertEqual(result['revision'],3);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before);self.assertEqual(self.w.report_html('a',self.d,revision=2),failed);self.assertIn(b'margin: 25px',self.w.report_html('a',self.d,revision=3))

 def test_scoped_css_saves_only_selected_rule_as_new_version(self):
  from urs.scoped_css import context
  ctx=context(self.w,'a',self.d);target=next(t for t in ctx['targets'] if 'h1:' in t['selector'])
  def refine(*args):
   self.assertEqual(args[5]['scoped_css_repair']['id'],target['id'])
   return args[4].replace('</style>','\n'+target['selector']+' { margin-bottom: 20px; }</style>')
  self.provider.refine_report_html=refine
  result=layout_edit.run(self.w,'a',self.d,1,'제목 아래 간격',scope={'sha256':ctx['sha256'],'id':target['id']})
  self.assertEqual(result['revision'],2);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before)
  self.assertIn(target['selector'].encode(),self.w.report_html('a',self.d,revision=2))
 def test_scoped_css_rejects_other_selector_existing_css_and_body(self):
  from urs.scoped_css import context,validate
  ctx=context(self.w,'a',self.d);target=ctx['targets'][0]
  for response in [self.raw.replace('margin: 23px','margin: 25px'),self.raw.replace('</style>','body {margin:0}</style>'),self.raw.replace('120 mm','125 mm')]:
   with self.assertRaises(Blocked):validate(self.raw,response,target)
  self.provider.refine_report_html=lambda *a:a[4].replace('</style>','body { margin:0 }</style>')
  with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'이곳만',scope={'sha256':ctx['sha256'],'id':target['id']})
  self.assertEqual(self.w.status('a',self.d)['revision'],1);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before)
 def test_scoped_css_stale_hash_blocks_before_provider(self):
  from urs.scoped_css import context
  target=context(self.w,'a',self.d)['targets'][0]
  with patch.object(self.provider,'refine_report_html',create=True) as request:
   with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'이곳만',scope={'sha256':'stale','id':target['id']})
   request.assert_not_called()
 def test_scoped_css_instruction_replaces_whole_document_design_instruction(self):
  from urs.ai import OpenAI
  from urs.scoped_css import INSTRUCTION
  client=OpenAI(self.w.workflow,self.d)
  with patch.object(client,'_pdf_request',return_value=self.raw) as request:client.refine_report_html(b'pdf','source.pdf','TRANSLATION-PROMPT','IMAGE-GUIDE',self.raw,{'css_only':True,'scoped_css_repair':{'selector':'section:nth-of-type(1)'}},[])
  self.assertEqual(request.call_args.args[3][0]['text'],INSTRUCTION)

 def test_scoped_css_allows_selected_figure_children_but_rejects_siblings(self):
  from urs.scoped_css import context,resolve,validate
  ctx=context(self.w,'a',self.d);figure=next(t for t in ctx['targets'] if 'figure:' in t['selector'] and 'img:' not in t['selector'])
  target=resolve(self.before,{'sha256':ctx['sha256'],'id':figure['id']})
  child=next(s for s in target['allowed_selectors'] if 'img:' in s)
  addition=figure['selector']+' { display:block !important; }\n'+child+' { display:block !important; }'
  self.assertTrue(validate(self.raw,self.raw.replace('</style>',addition+'</style>'),target))
  sibling=next(t['selector'] for t in ctx['targets'] if 'h1:' in t['selector'])
  with self.assertRaises(Blocked):validate(self.raw,self.raw.replace('</style>',sibling+' {display:block}</style>'),target)

 def _saved_css_review(self,items=None):
  from urs.review_state import check_layout
  from urs.layout_refinement import sha
  from urs import targets
  self.css_records=items if items is not None else [
   {'page':1,'issue_type':'layout','title_ko':'제목 아래 간격이 좁습니다','problem_ko':'제목과 표 사이 간격이 좁습니다.','private_fixture_marker':'first-original'},
   {'page':1,'issue_type':'layout','title_ko':'표 여백이 좁습니다','problem_ko':'표의 위쪽 여백이 좁습니다.','private_fixture_marker':'second-original'},
   {'page':1,'issue_type':'translation','severity':'error','before':'120 mm','after':'125 mm','reason':'모의 번역 오류'},
   {'page':1,'issue_type':'customer','question_ko':'고객에게 조건을 확인할까요?'},
   {'page':1,'issue_type':'program','title_ko':'메일 주소의 숨은 문자','reason':'이메일에 숨은 문자가 있습니다.'}]
  check_layout(self.w,'a',self.d,1,sha(self.before))
  with patch.object(self.provider,'review_pdf',return_value={'status':'FAIL','issues':self.css_records}):targets.run(self.w,'a',self.d,f'displayed:{self.d}:1','verify')
  from urs.scoped_css import context
  return context(self.w,'a',self.d)
 def _selection(self,ctx,ids):
  review=ctx['review'];return {'sha256':ctx['sha256'],'review_selection':{k:review[k] for k in ('target','attempt','payload_sha256')}|{'issue_ids':ids}}
 def test_checked_review_findings_use_original_records_without_manual_writing(self):
  from urs.scoped_css import resolve
  ctx=self._saved_css_review();self.assertEqual({i['id'] for i in ctx['review']['issues']},{'0','1','2','4'});self.assertEqual([i['id'] for i in ctx['review']['issues'] if i['css_eligible']],['0','1'])
  scope=self._selection(ctx,['0','1']);target=resolve(self.before,scope,self.w,'a',self.d,1)
  self.assertEqual([i['record'] for i in target['review_selection']['findings']],self.css_records[:2])
  calls=[]
  def refine(*args):
   calls.append(args);selector=next(s for s in args[5]['scoped_css_repair']['allowed_selectors'] if 'h1:' in s)
   return args[4].replace('</style>',selector+' { margin-bottom:20px; }</style>')
  self.provider.refine_report_html=refine
  result=layout_edit.run(self.w,'a',self.d,1,'',scope=scope)
  self.assertEqual(result['revision'],2);self.assertEqual(len(calls),1);self.assertEqual([i['record'] for i in calls[0][5]['selected_review_findings']],self.css_records[:2]);self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute('SELECT status FROM target_reviews ORDER BY id LIMIT 1').fetchone()[0],'FAIL')
 def test_checked_findings_reject_empty_duplicate_non_css_and_forged_hash(self):
  from urs.scoped_css import resolve
  ctx=self._saved_css_review()
  for ids in ([],['0','0'],['2'],['3'],['4'],['fake']):
   with self.assertRaises(Blocked):resolve(self.before,self._selection(ctx,ids),self.w,'a',self.d,1)
  scope=self._selection(ctx,['0']);scope['review_selection']['payload_sha256']='forged'
  with self.assertRaises(Blocked):resolve(self.before,scope,self.w,'a',self.d,1)
 def test_new_review_invalidates_checked_old_records_before_any_css_api(self):
  ctx=self._saved_css_review();scope=self._selection(ctx,['0'])
  from urs import targets
  with patch.object(self.provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(self.w,'a',self.d,f'displayed:{self.d}:1','verify')
  with patch.object(self.provider,'refine_report_html',create=True) as call:
   with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'',scope=scope)
   call.assert_not_called()
  self.assertEqual(self.w.status('a',self.d)['revision'],1)
 def test_unknown_page_requires_selection_without_inventing_source_reference(self):
  from urs.scoped_css import resolve
  ctx=self._saved_css_review([{'issue_type':'layout','title_ko':'여백 확인 필요','problem_ko':'구역 간격을 조정해야 합니다.'}]);self.assertFalse(ctx['review']['issues'][0]['scope']['ready']);scope=self._selection(ctx,['0'])
  with self.assertRaises(Blocked):resolve(self.before,scope,self.w,'a',self.d,1)
  scope['review_selection']['page_overrides']={'0':1};target=resolve(self.before,scope,self.w,'a',self.d,1);entry=target['review_selection']['findings'][0];self.assertEqual(entry['recorded_pages'],[]);self.assertEqual(entry['scope_pages'],[1])
 def test_unknown_image_css_scope_uses_actual_image_regions_not_body_translation(self):
  from urs.scoped_css import resolve
  ctx=self._saved_css_review([{'issue_type':'program','category':'image_visibility','title_ko':'그림의 숨김 CSS','problem_ko':'모든 그림에 숨김 CSS가 있습니다.'}]);scope=self._selection(ctx,['0']);target=resolve(self.before,scope,self.w,'a',self.d,1)
  entry=target['review_selection']['findings'][0];self.assertEqual(entry['recorded_pages'],[]);self.assertEqual(entry['scope_mode'],'actual_image_regions');self.assertTrue(any('img:' in s for s in target['allowed_selectors']));self.assertFalse(any('h1:' in s for s in target['allowed_selectors']))

 def test_capture_css_requires_reference_before_any_paid_call(self):
  from urs.layout_refinement import sha
  with patch.object(self.provider,'refine_report_html',create=True) as call:
   with self.assertRaises(Blocked):layout_edit.run(self.w,'a',self.d,1,'',scope={'sha256':sha(self.before),'custom_pages':[1]})
   call.assert_not_called()
 def test_capture_css_saves_reference_privately_without_inserting_report_image(self):
  import io,base64
  from PIL import Image
  from urs.layout_refinement import sha
  buffer=io.BytesIO();Image.new('RGB',(160,90),'green').save(buffer,format='PNG');raw=buffer.getvalue();url='data:image/png;base64,'+base64.b64encode(raw).decode();calls=[]
  def refine(*args):
   calls.append(args);self.assertNotIn('selected_review_findings',args[5]);self.assertEqual(args[5]['employee_capture_request']['pages'],[1]);self.assertEqual(args[6][-1]['image_url'],url)
   selector=next(s for s in args[5]['scoped_css_repair']['allowed_selectors'] if 'h1:' in s);return args[4].replace('</style>',selector+' { margin-bottom:20px; }</style>')
  self.provider.refine_report_html=refine;result=layout_edit.run(self.w,'a',self.d,1,'',scope={'sha256':sha(self.before),'custom_pages':[1]},references=[{'name':'capture.png','data_url':url}])
  self.assertEqual(result['revision'],2);self.assertEqual(len(calls),1);final=self.w.report_html('a',self.d,revision=2);self.assertNotIn(url.encode(),final);self.assertEqual(final.count(b'data:image/'),self.before.count(b'data:image/'));self.assertEqual(self.w.report_html('a',self.d,revision=1),self.before)
  with self.w.workflow.connect() as db:self.assertEqual(bytes(db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=2 AND kind='css-reference-1.png'",(self.d,)).fetchone()[0]),raw)
 def test_capture_request_uses_image_parts_with_employee_reference_label(self):
  import io,base64
  from PIL import Image
  from urs.css_references import validate
  from urs.ai import OpenAI
  buffer=io.BytesIO();Image.new('RGB',(16,16),'green').save(buffer,format='PNG');url='data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode();reference=validate([{'name':'capture.png','data_url':url}])[0];client=OpenAI(self.w.workflow,self.d)
  with patch.object(client,'_pdf_request',return_value=self.raw) as call:client.refine_report_html(b'pdf','source.pdf','PROMPT','GUIDE',self.raw,{'css_only':True,'scoped_css_repair':{'selector':'x'}},[reference])
  parts=call.call_args.args[3];self.assertEqual(parts[-1],{'type':'input_image','image_url':url,'detail':'auto'});self.assertIn('직원이 첨부한',parts[-2]['text']);self.assertIn('삽입하지 마세요',parts[-2]['text'])

 def test_non_css_review_records_remain_visible_with_checkable_actions(self):
  records=[{'page':1,'issue_type':'translation','severity':'error','before':'120 mm','after':'125 mm','reason':'수치를 확인해야 합니다.'},{'page':1,'issue_type':'customer','title_ko':'시험 조건 고객 확인','question_ko':'시험 조건은 무엇인가요?'}]
  ctx=self._saved_css_review(records);self.assertEqual(len(ctx['review']['issues']),1);self.assertEqual({i['action']['kind'] for i in ctx['review']['issues']},{'text'});self.assertTrue(all(not i['css_eligible'] and i['scope'] is None for i in ctx['review']['issues']))
 def test_all_record_list_still_blocks_non_css_findings_from_css_provider(self):
  from urs.scoped_css import resolve
  ctx=self._saved_css_review();self.assertEqual(len(ctx['review']['issues']),4)
  for ident in ('2','3','4'):
   with self.assertRaises(Blocked):resolve(self.before,self._selection(ctx,[ident]),self.w,'a',self.d,1)
 def test_genuinely_empty_review_has_zero_records_without_fabricated_entries(self):
  ctx=self._saved_css_review([]);self.assertIsNotNone(ctx['review']);self.assertEqual(ctx['review']['issues'],[])

class CSSReferenceTests(unittest.TestCase):
 def reference(self,mime='image/png',image_format='PNG'):
  import io,base64
  from PIL import Image
  output=io.BytesIO();Image.new('RGB',(16,12),'green').save(output,format=image_format)
  return {'name':'capture.png','data_url':'data:'+mime+';base64,'+base64.b64encode(output.getvalue()).decode()},output.getvalue()
 def test_actual_image_bytes_are_validated_without_resizing(self):
  from urs.css_references import validate
  from urs.layout_refinement import sha
  item,raw=self.reference();entry=validate([item])[0];self.assertEqual(entry['image_url'],item['data_url']);self.assertEqual(entry['sha256'],sha(raw));self.assertEqual((entry['width'],entry['height']),(16,12));self.assertTrue(entry['employee_reference'])
 def test_invalid_capture_count_format_mime_and_corruption_are_rejected(self):
  from urs.css_references import validate
  item,_=self.reference();wrong,_=self.reference(mime='image/jpeg')
  for values in ([item]*4,[wrong],[{'name':'x.svg','data_url':'data:image/svg+xml;base64,AAAA'}],[{'name':'x.png','data_url':'data:image/png;base64,AAAA'}],{'not':'list'}):
   with self.assertRaises(Blocked):validate(values)
