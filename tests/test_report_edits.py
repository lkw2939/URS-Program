from stored_report_seed import clone_seed,store_seed
"""Free edits without review records: exact text, preservation and no paid calls."""
import tempfile,unittest,json,hashlib,uuid,copy
from pathlib import Path
from unittest.mock import patch
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs.report_edits import context,find,save

class ReportEditsTests(unittest.TestCase):
 def setUp(self):
  self.network=self.enterContext(patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')))
  if clone_seed(self):return
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.w=Workspace(Path(self.tmp.name)/'fixture.sqlite');self.w.add_user('alice','fixture-password-123');self.w.add_user('bob','fixture-password-456');p=self.w.create_project('alice','Free edit fixture');self.doc=self.w.upload('alice',p,'fixture.pdf',visual_pdf());self.w.save_report_settings('alice',PROMPT)
  self.raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>첫 조건은 장비 점검입니다.</p><p>두 번째 조건도 장비 점검입니다.</p><p>고객은 <strong>반드시</strong> 시험합니다.</p><p>A &amp; B</p></section>');self.provider=ReportAI(self.raw);self.w.processing.provider=self.provider;self.w.run('alice',self.doc,'report');self.old=self.w.report_html('alice',self.doc,revision=1)
  store_seed(self)
 def body(self,before='장비 점검',after='설비 점검',**kw):
  c=context(self.w,'alice',self.doc);return dict(expected_revision=c['revision'],expected_sha256=c['sha256'],before=before,after=after,delete=False,request_id=uuid.uuid4().hex,**kw)
 def snapshot(self):
  with self.w.workflow.connect() as db:return {t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','documents','results','events','approvals','ai_usage','report_settings','target_reviews')}
 def test_find_is_read_only_and_lists_repeated_contexts_without_api(self):
  old=self.snapshot();r=find(self.w,'alice',self.doc,self.body());self.assertEqual(r['count'],2);self.assertIn('첫 조건',r['matches'][0]['context']);self.assertIn('두 번째',r['matches'][1]['context']);self.assertEqual(self.snapshot(),old);self.network.assert_not_called()
 def test_save_one_occurrence_without_verification_preserves_every_old_row(self):
  body=self.body(match_id='1:2');before=self.snapshot();calls=len(self.provider.calls);new=save(self.w,'alice',self.doc,body)
  final=self.w.report_html('alice',self.doc,revision=new['revision']);self.assertEqual(final,self.old.replace('두 번째 조건도 장비 점검'.encode(),'두 번째 조건도 설비 점검'.encode()));self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  self.assertEqual(len(self.provider.calls),calls);self.network.assert_not_called();self.assertEqual(new['api_calls'],0);self.assertFalse(new['approved'])
  with self.w.workflow.connect() as db:
   for t,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+t+' LIMIT ?',(len(rows),))],rows,t)
  self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],2)
 def test_explicit_all_changes_all_matches_and_is_idempotent(self):
  b=self.body(all_matches=True);new=save(self.w,'alice',self.doc,b);self.assertEqual(new['changed_locations'],2);self.assertEqual(self.w.report_html('alice',self.doc,revision=2),self.old.replace('장비 점검'.encode(),'설비 점검'.encode()))
  duplicate=save(self.w,'alice',self.doc,b);self.assertTrue(duplicate['already_saved']);self.assertEqual(self.w.status('alice',self.doc)['revision'],2)
  with self.assertRaises(Blocked):save(self.w,'alice',self.doc,{**b,'after':'다른 문구'})
 def test_blank_after_does_not_delete_but_explicit_deletion_does(self):
  b=self.body(after='',match_id='1:1')
  with self.assertRaises(ValueError):save(self.w,'alice',self.doc,b)
  self.assertEqual(self.w.status('alice',self.doc)['revision'],1);b['delete']=True;save(self.w,'alice',self.doc,b)
  self.assertEqual(self.w.report_html('alice',self.doc,revision=2),self.old.replace('첫 조건은 장비 점검'.encode(),'첫 조건은 '.encode()))
 def test_inline_emphasis_entities_and_html_insertion_remain_text_only(self):
  before='고객은 반드시 시험합니다.';after='고객의 시험을 권장합니다.';b=self.body(before,after,match_id='1:1');save(self.w,'alice',self.doc,b);text=self.w.report_html('alice',self.doc,revision=2).decode();self.assertIn('<strong>',text);self.assertIn('</strong>',text)
  b=self.body('A & B','<script>alert(1)</script> & C',match_id='1:1');save(self.w,'alice',self.doc,b);text=self.w.report_html('alice',self.doc,revision=3).decode();self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt; &amp; C',text);self.assertNotIn('<script>alert(1)</script>',text)
  self.assertEqual(text.count('data:image/'),self.old.decode().count('data:image/'));self.assertEqual(text.split('<style>')[1].split('</style>')[0],self.old.decode().split('<style>')[1].split('</style>')[0])
 def test_stale_owner_missing_location_and_missing_context_reject_without_save(self):
  b=self.body();stale=copy.deepcopy(b);save(self.w,'alice',self.doc,{**b,'match_id':'1:1'})
  with self.assertRaises(Blocked):save(self.w,'alice',self.doc,{**stale,'request_id':uuid.uuid4().hex,'match_id':'1:2'})
  with self.assertRaises(AccessDenied):find(self.w,'bob',self.doc,b)
  with self.assertRaises(AccessDenied):save(self.w,'bob',self.doc,b)
  with self.assertRaises(ValueError):save(self.w,'alice',self.doc,{'before':'A','after':'B','request_id':uuid.uuid4().hex})
  with self.assertRaises(Blocked):save(self.w,'alice',self.doc,self.body(match_id='999:1'))
  self.assertEqual(self.w.status('alice',self.doc)['revision'],2)
 def test_attributes_script_and_css_are_not_candidates(self):
  for word in ['font-family','data-urs-page','urs-image:9:8','const x=']:
   self.assertEqual(find(self.w,'alice',self.doc,self.body(word,'changed'))['count'],0,word)
 def test_prior_verification_analysis_and_approval_are_not_inherited(self):
  from urs.review_state import check_layout
  from urs import targets
  check_layout(self.w,'alice',self.doc,1,hashlib.sha256(self.old).hexdigest());target=f'displayed:{self.doc}:1';targets.run(self.w,'alice',self.doc,target,'verify');targets.run(self.w,'alice',self.doc,target,'analyze')
  # Synthetic employee approval only; do not qualify an actual model.
  with patch('urs.evaluation.require',return_value={'fixture_only':True}):
   self.w.approve_document('alice',self.doc,1,'모의 승인',['report.html']);self.assertTrue(self.w.status('alice',self.doc)['approved'])
   before=self.snapshot();save(self.w,'alice',self.doc,self.body(match_id='1:1'));self.assertFalse(self.w.status('alice',self.doc)['approved'])
  from urs.flow import state
  status=state(self.w,'alice',self.doc);self.assertFalse(status['steps'][2]['passed']);self.assertFalse(status['steps'][3]['passed']);self.assertIn('직원 문구 수정본',status['review_completion']['reason']);self.assertEqual(status['revision'],2)
  with self.w.workflow.connect() as db:
   for t,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+t+' LIMIT ?',(len(rows),))],rows,t)
 def test_layout_overflow_does_not_discard_employee_edit(self):
  with patch('urs.layout_audit.inspect',return_value={'status':'NEEDS_REVIEW','pages':[{'page':'1','issues':['페이지 내용 넘침']}],'images':[]}):r=save(self.w,'alice',self.doc,self.body(match_id='1:1'))
  self.assertEqual(r['layout_status'],'NEEDS_REVIEW');self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],2);self.assertTrue(self.w.report_availability('alice',self.doc)['selected']['pending_layout'])
  self.assertIn('설비 점검',self.w.report_html('alice',self.doc,revision=2).decode());self.network.assert_not_called()

class ReportEditMatchingTests(unittest.TestCase):
 def test_copying_rendered_sentence_can_match_indentation_entities_and_inline_emphasis(self):
  from urs.report_edits import find_in
  from urs.review_results import plan_changes,replay
  import re
  text='<html><body><section data-urs-page="1"><p>원문&nbsp;\n<strong>조건</strong>   확인</p></section></body></html>'
  self.assertEqual(len(find_in(text,'원문 조건 확인',1)),1)
  patches=plan_changes(text,[],[{'issue_id':'manual:0','page':1,'before':'원문 조건 확인','after':'원문 조건 검사','collapse_space':True}],single_page=True,page_count=1,employee_save=True)
  final=replay(text,patches);self.assertIn('검사',final);self.assertNotIn('확인',final);self.assertEqual(re.findall(r'<[^>]+>',text),re.findall(r'<[^>]+>',final))
 def test_matching_never_fuzzes_units_numbers_or_crosses_table_cells(self):
  from urs.report_edits import find_in
  text='<html><body><section data-urs-page="1"><p>120 mm</p><table><tr><td>고객</td><td>조건</td></tr></table></section></body></html>'
  for query in ['120mm','125 mm','고객 조건']:self.assertEqual(find_in(text,query,1),[],query)

class ReportEditRevalidationTests(unittest.TestCase):
 setUp=ReportEditsTests.setUp
 body=ReportEditsTests.body
 def test_explicit_new_review_and_approval_can_apply_to_the_edited_version(self):
  from urs.review_state import check_layout
  from urs import targets
  check_layout(self.w,'alice',self.doc,1,hashlib.sha256(self.old).hexdigest())
  save(self.w,'alice',self.doc,self.body(match_id='1:1'))
  target=f'displayed:{self.doc}:2'
  self.assertFalse(self.w.status('alice',self.doc)['approved'])
  # These are explicit fixture-only review executions, never triggered by save.
  targets.run(self.w,'alice',self.doc,target,'verify');targets.run(self.w,'alice',self.doc,target,'analyze')
  with patch('urs.evaluation.require',return_value={'fixture_only':True}):
   self.w.approve_document('alice',self.doc,2,'새 수정본 모의 승인',['report.html']);self.assertTrue(self.w.status('alice',self.doc)['approved'])
  self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old);self.network.assert_not_called()
