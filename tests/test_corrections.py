from stored_report_seed import clone_seed,store_seed
"""Temporary documents only; no paid calls, including correction preview/apply."""
import hashlib,html,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs import corrections
from urs.review_results import load,plan_changes
from urs.ai import AIError
from urs import targets
from urs.ai_settings import effective,signature
from urs.evaluation import fingerprint
from datetime import datetime,timezone

ENV={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
BEFORE='고객은 시험을 반드시 수행해야 합니다.'
AFTER='고객의 시험 수행을 권장합니다.'
ISSUES=[{'page':1,'severity':'오류','title_ko':'원문은 권장인데 번역은 의무로 바뀌었습니다','problem_ko':'권장 사항이 의무로 번역됐습니다.','why_ko':'불필요한 계약 의무가 생깁니다.','fix_ko':'권장 표현으로 고치세요.','before':BEFORE,'after':AFTER,'source_en':'The customer should perform the test.'},
 {'page':1,'severity':'확인 필요','reason':'치수 원본 확인 필요','before':'120 mm','after':'125 mm','needs_confirmation':True},
 {'page':1,'severity':'오류','category':'pagination','reason':'쪽수 차이만 있음'},
 {'page':1,'severity':'오류','reason':'제목 표현 확인','before':'모델 제목 & 원문','after':'모델 제목 & 원문 수정'}]
class CorrectionTests(unittest.TestCase):
 def setUp(self):
  self.enterContext(patch.dict(os.environ,ENV,clear=True));self.network=self.enterContext(patch('urllib.request.urlopen',side_effect=AssertionError('Paid API forbidden')))
  if clone_seed(self):return
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.w=Workspace(Path(self.tmp.name)/'fixture.sqlite');self.w.add_user('alice','fixture-password-123');self.w.add_user('bob','fixture-password-456');project=self.w.create_project('alice','Repair fixture');self.doc=self.w.upload('alice',project,'URS fixture.pdf',visual_pdf());self.w.save_report_settings('alice',PROMPT)
  self.raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>'+BEFORE+'</p></section>');self.provider=ReportAI(self.raw);self.w.processing.provider=self.provider;self.w.run('alice',self.doc,'report')
  with patch.object(self.provider,'report_html',side_effect=AIError('모의 새 생성 실패')):self.w.run('alice',self.doc,'report')
  from urs.review_state import check_layout
  check_layout(self.w,'alice',self.doc,1,hashlib.sha256(self.w.report_html('alice',self.doc,revision=1)).hexdigest())
  self.target=f'displayed:{self.doc}:1'
  config=effective(self.w.workflow,document=self.doc)
  with self.w.workflow.connect() as db:
   self.attempt=db.execute('INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,?,?,?,?,?,?)',(self.target,'verify','finished','FAIL',json.dumps({'status':'FAIL','issues':ISSUES}),json.dumps({'input_revision':1,'pipeline_fingerprint':fingerprint(),'ai_settings_signature':signature(config)}),datetime.now(timezone.utc).isoformat())).lastrowid
   db.execute('INSERT INTO artifacts VALUES(?,?,?,?)',(self.doc,1,'employee-answers',b'{"kept":"answer"}'))
   db.execute('INSERT INTO approvals VALUES(?,?,?)',(self.doc,1,'alice'))
  self.old=self.w.report_html('alice',self.doc,revision=1)
  store_seed(self)
 def proposed(self,changes=None):
  return corrections.preview(self.w,'alice',self.doc,self.target,self.attempt,changes or [{'issue_id':'0','before':BEFORE,'after':AFTER}])
 def test_result_distinguishes_errors_confirmation_layout_and_unknown_transport(self):
  d=load(self.w,'alice',self.doc,self.target,self.attempt);self.assertEqual((d['error_count'],d['review_count'],d['layout_count']),(2,1,1));self.assertIsNone(d['transport']);self.assertTrue(d['can_edit']);self.assertEqual(d['revision'],1)
 def test_preview_is_read_only_and_only_explicit_apply_creates_new_history(self):
  p=self.proposed();self.assertEqual(self.w.status('alice',self.doc)['revision'],2);self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  with self.w.workflow.connect() as db:before={t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in ('artifacts','results','events','approvals','documents','report_settings','ai_usage','target_reviews')}
  new=corrections.apply(self.w,'alice',self.doc,p['plan_id']);self.assertEqual(new['revision'],3);self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],3)
  final=self.w.report_html('alice',self.doc,revision=3);self.assertEqual(final,self.old.replace(BEFORE.encode(),AFTER.encode()));self.assertEqual(self.w.report_html('alice',self.doc,True,3),self.raw.encode())
  with self.w.workflow.connect() as db:
   for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table+' LIMIT ?',(len(rows),))],rows,table)
  self.network.assert_not_called()
 def test_confirmations_and_layout_items_cannot_be_applied(self):
  for ident,before,after in [('1','120 mm','125 mm'),('2',BEFORE,AFTER)]:
   with self.assertRaises(Blocked):self.proposed([{'issue_id':ident,'before':before,'after':after}])
 def test_applied_item_is_locked_but_remaining_items_can_continue(self):
  p=self.proposed();corrections.apply(self.w,'alice',self.doc,p['plan_id'])
  self.assertTrue(load(self.w,'alice',self.doc,self.target,self.attempt)['can_edit'])
  with self.assertRaises(Blocked):self.proposed()
  self.assertFalse(load(self.w,'alice',self.doc,self.target,self.attempt)['execution_report']['reviews']['analyze']['can_run'])
 def test_program_and_layout_can_be_explicitly_kept_without_changing_ai_verdict(self):
  from urs.review_state import assessment
  findings=[{'page':1,'issue_type':'program','title_ko':'원본 사진 영역 확인','problem_ko':'사진에 옆 표가 포함되어 있습니다.'},{'page':1,'issue_type':'layout','category':'pagination','title_ko':'표 배치 확인','problem_ko':'페이지 배치를 확인하세요.'}]
  with patch.object(self.provider,'review_pdf',return_value={'status':'FAIL','issues':findings}):targets.run(self.w,'alice',self.doc,self.target,'verify')
  with self.w.workflow.connect() as db:row=db.execute("SELECT id,payload,status FROM target_reviews WHERE target=? AND stage='verify' ORDER BY id DESC",(self.target,)).fetchone();attempt=row['id'];before=(row['payload'],row['status'])
  state=load(self.w,'alice',self.doc,self.target,attempt);original=self.w.report_html('alice',self.doc,revision=1)
  for item in state['issues']:corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':attempt,'issue_id':item['id'],'decision':'no_change','expected_revision':state['editable_revision'],'expected_sha256':state['editable_sha256']},direct_choice=True)
  self.assertTrue(assessment(self.w,'alice',self.doc,1)['complete']);self.assertEqual(assessment(self.w,'alice',self.doc,1)['status'],'EMPLOYEE_COMPLETE');self.assertEqual(self.w.report_html('alice',self.doc,revision=1),original)
  with self.w.workflow.connect() as db:r=db.execute('SELECT payload,status FROM target_reviews WHERE id=?',(attempt,)).fetchone();self.assertEqual((r['payload'],r['status']),before)
  corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':attempt,'issue_id':'0','decision':'reopen','expected_revision':state['editable_revision'],'expected_sha256':state['editable_sha256']},direct_choice=True)
  self.assertFalse(assessment(self.w,'alice',self.doc,1)['complete'])

 def test_apply_is_idempotent_and_preserves_old_approval(self):
  p=self.proposed();a=corrections.apply(self.w,'alice',self.doc,p['plan_id']);b=corrections.apply(self.w,'alice',self.doc,p['plan_id']);self.assertEqual(a['revision'],b['revision']);self.assertEqual(self.w.status('alice',self.doc)['revision'],3)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute('SELECT revision FROM approvals').fetchone()[0],1)
 def test_wrong_owner_cannot_read_preview_or_apply(self):
  p=self.proposed()
  with self.assertRaises(AccessDenied):load(self.w,'bob',self.doc,self.target,self.attempt)
  with self.assertRaises(AccessDenied):corrections.apply(self.w,'bob',self.doc,p['plan_id'])
 def test_entities_roundtrip_without_adding_markup_or_touching_css_images(self):
  after='모델 제목 & 원문 <수정>';p=self.proposed([{'issue_id':'3','before':'모델 제목 & 원문','after':after}]);corrections.apply(self.w,'alice',self.doc,p['plan_id'])
  final=self.w.report_html('alice',self.doc,revision=3).decode();self.assertEqual(final,self.old.decode().replace('모델 제목 &amp; 원문',html.escape(after,quote=False)))
 def test_attribute_css_and_ambiguous_text_are_not_replaceable(self):
  for text in ["font-family: serif",self.old.decode().split('data:image/png;base64,',1)[1].split('"')[0][:80]]:
   with self.assertRaises(Blocked):self.proposed([{'issue_id':'0','before':text,'after':'변경'}])
  with self.assertRaises(Blocked):plan_changes('<html><body><section data-urs-page="1"><p>반복</p><p>반복</p></section></body></html>',[{'id':'0','page':1,'can_propose':True}],[{'issue_id':'0','before':'반복','after':'수정'}])
 def test_chain_integrity_and_backup_restore(self):
  p=self.proposed();corrections.apply(self.w,'alice',self.doc,p['plan_id']);self.w.processing.checked_html(self.doc,3)
  from urs.backup import backup_database,restore_database
  path=Path(self.tmp.name);backup_database(self.w.path if hasattr(self.w,'path') else self.w.workflow.path,path/'backup.sqlite');restore_database(path/'backup.sqlite',path/'restored.sqlite');restored=Workspace(path/'restored.sqlite');self.assertEqual(restored.report_html('alice',self.doc,revision=3),self.w.report_html('alice',self.doc,revision=3))
  with self.w.workflow.connect() as db:db.execute("UPDATE artifacts SET payload=? WHERE document=? AND revision=3 AND kind='correction-patch'",(b'{}',self.doc))
  with self.assertRaises(Blocked):self.w.report_html('alice',self.doc,revision=3)
 def test_deletion_requires_explicit_choice_and_preview(self):
  with self.assertRaises(ValueError):self.proposed([{'issue_id':'0','before':BEFORE,'after':''}])
  p=self.proposed([{'issue_id':'0','before':BEFORE,'after':'','delete':True}]);corrections.apply(self.w,'alice',self.doc,p['plan_id']);self.assertNotIn(BEFORE.encode(),self.w.report_html('alice',self.doc,revision=3))

 def test_partial_corrections_do_not_unlock_analysis(self):
  from urs.flow import state,enter
  p=self.proposed();new=corrections.apply(self.w,'alice',self.doc,p['plan_id'])
  info=state(self.w,'alice',self.doc);self.assertEqual(info['revision'],new['revision']);self.assertTrue(info['steps'][1]['passed']);self.assertFalse(info['steps'][2]['passed']);self.assertFalse(info['steps'][3]['can_enter']);self.assertIn('남은 항목',info['steps'][2]['reason'])
  with self.assertRaises(Blocked):enter(self.w,'alice',self.doc,3,new['revision'])

 def test_multiple_applies_keep_source_review_and_accumulate_remaining_corrections(self):
  from urs.flow import state
  first=corrections.apply(self.w,'alice',self.doc,self.proposed()['plan_id'])
  p=self.proposed([{'issue_id':'3','before':'모델 제목 & 원문','after':'모델 제목 & 원문 수정'}]);self.assertEqual(p['revision'],first['revision'])
  second=corrections.apply(self.w,'alice',self.doc,p['plan_id'])
  self.assertEqual(set(load(self.w,'alice',self.doc,self.target,self.attempt)['applied_issue_ids']),{'0','3'})
  self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['can_enter'])
  change={'issue_id':'1','page':1,'before':'120 mm','after':'120 mm (원본 확인 필요)','confirmed':True,'basis':'원문 확인이 필요한 상태를 명확하게 표시합니다.'}
  third=corrections.apply(self.w,'alice',self.doc,self.proposed([change])['plan_id'])
  final=self.w.report_html('alice',self.doc,revision=third['revision']).decode();self.assertIn(AFTER,final);self.assertIn('모델 제목 &amp; 원문 수정',final);self.assertIn('120 mm (원본 확인 필요)',final)
  self.assertTrue(state(self.w,'alice',self.doc)['steps'][3]['can_enter']);self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  with self.w.workflow.connect() as db:self.assertEqual(json.loads(db.execute('SELECT payload FROM target_reviews WHERE id=?',(self.attempt,)).fetchone()[0])['status'],'FAIL')
 def test_manual_text_edit_needs_basis_and_does_not_clear_unrelated_findings(self):
  from urs.flow import state
  change={'issue_id':'manual:0','page':1,'before':'모델 제목 & 원문','after':'직원이 수정한 제목','confirmed':True,'basis':'원문 제목과 대조하여 작성한 수정입니다.'}
  without={**change,'basis':''}
  with self.assertRaises(Blocked):self.proposed([without])
  revision=corrections.apply(self.w,'alice',self.doc,self.proposed([change])['plan_id'])['revision']
  self.assertIn('직원이 수정한 제목',self.w.report_html('alice',self.doc,revision=revision).decode());self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['can_enter'])
  self.assertEqual(load(self.w,'alice',self.doc,self.target,self.attempt)['manual_index'],1)
 def test_new_generation_breaks_continuation_with_old_review(self):
  corrections.apply(self.w,'alice',self.doc,self.proposed()['plan_id']);self.w.run('alice',self.doc,'report')
  self.assertFalse(load(self.w,'alice',self.doc,self.target,self.attempt)['can_edit'])
  with self.assertRaises(Blocked):self.proposed([{'issue_id':'3','before':'모델 제목 & 원문','after':'수정'}])

class NoChangeDecisionTests(unittest.TestCase):
 setUp=CorrectionTests.setUp
 proposed=CorrectionTests.proposed
 def decide(self,issue='0',decision='no_change',**updates):
  state=load(self.w,'alice',self.doc,self.target,self.attempt)
  body={'target':self.target,'attempt':self.attempt,'issue_id':issue,'decision':decision,'reason':'원문과 현재 번역을 대조했으며 의무 표현이 일치합니다.','confirmed':True,'expected_revision':state['editable_revision'],'expected_sha256':state['editable_sha256']};body.update(updates)
  return corrections.decide(self.w,'alice',self.doc,body)
 def test_decision_preserves_report_model_verdict_and_survives_reload(self):
  with self.w.workflow.connect() as db:original=tuple(db.execute('SELECT * FROM target_reviews WHERE id=?',(self.attempt,)).fetchone());usage=[tuple(r) for r in db.execute('SELECT * FROM ai_usage')]
  self.decide();self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  state=load(Workspace(self.w.workflow.path),'alice',self.doc,self.target,self.attempt)
  self.assertEqual(state['no_change_issue_ids'],['0']);self.assertEqual(state['error_count'],1);self.assertEqual(state['status'],'FAIL')
  with self.w.workflow.connect() as db:self.assertEqual(tuple(db.execute('SELECT * FROM target_reviews WHERE id=?',(self.attempt,)).fetchone()),original);self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM ai_usage')],usage)
  self.network.assert_not_called()
 def test_stale_or_unconfirmed_decisions_are_blocked_but_layout_can_be_kept(self):
  for updates in ({'reason':''},{'reason':'짧음'},{'confirmed':False},{'expected_sha256':'wrong'},{'expected_revision':99}):
   with self.assertRaises((Blocked,ValueError)):self.decide(**updates)
  self.decide('2');self.assertIn('2',load(self.w,'alice',self.doc,self.target,self.attempt)['no_change_issue_ids'])
  state=load(self.w,'alice',self.doc,self.target,self.attempt)
  with self.assertRaises(AccessDenied):corrections.decide(self.w,'bob',self.doc,{'target':self.target,'attempt':self.attempt})
  self.assertEqual(state['no_change_count'],1)
  pending=self.proposed();self.decide()
  with self.assertRaises(Blocked):corrections.apply(self.w,'alice',self.doc,pending['plan_id'])
 def test_all_employee_decisions_unlock_css_but_never_forge_final_pass(self):
  from urs.flow import state
  for issue in ('0','1','3'):self.decide(issue)
  flow=state(self.w,'alice',self.doc);self.assertTrue(flow['steps'][1]['passed']);self.assertTrue(flow['steps'][2]['passed']);self.assertTrue(flow['steps'][3]['can_enter']);self.assertFalse(flow['steps'][4]['can_enter'])
  self.decide('1','reopen');data=load(self.w,'alice',self.doc,self.target,self.attempt);self.assertNotIn('1',data['no_change_issue_ids']);self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['can_enter'])
  with self.w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM artifacts WHERE kind LIKE ? ',('review-decision:%',)).fetchone()[0],4)
 def test_scope_survives_other_text_correction_but_not_new_report_or_attempt(self):
  self.decide('1');plan=self.proposed();corrections.apply(self.w,'alice',self.doc,plan['plan_id']);self.assertEqual(load(self.w,'alice',self.doc,self.target,self.attempt)['no_change_issue_ids'],['1'])
  with self.assertRaises(Blocked):self.proposed([{'issue_id':'1','before':'120 mm','after':'125 mm','confirmed':True,'basis':'원본 확인 근거'}])
  self.decide('3');from urs.flow import state;self.assertTrue(state(self.w,'alice',self.doc)['steps'][3]['can_enter']);self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['passed'])
  self.w.run('alice',self.doc,'report');self.assertEqual(load(self.w,'alice',self.doc,self.target,self.attempt)['no_change_issue_ids'],[])
  with self.assertRaises(Blocked):self.decide('3')

 def test_a_new_review_does_not_reuse_employee_decisions(self):
  self.decide()
  with self.w.workflow.connect() as db:
   newer=db.execute('INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,?,?,?,?,?,?)',(self.target,'verify','finished','FAIL',json.dumps({'status':'FAIL','issues':ISSUES}),'{}','2026-11-30T00:00:00+00:00')).lastrowid
  self.assertEqual(load(self.w,'alice',self.doc,self.target,newer)['no_change_count'],0)
  with self.assertRaises(Blocked):self.decide('3')

class DirectSaveTests(unittest.TestCase):
 setUp=CorrectionTests.setUp
 def request(self,change=None,**updates):
  state=load(self.w,'alice',self.doc,self.target,self.attempt)
  body={'target':self.target,'attempt':self.attempt,'expected_revision':state['editable_revision'],'expected_sha256':state['editable_sha256'],'change':change or {'issue_id':'0','page':1,'before':BEFORE,'after':AFTER}};body.update(updates);return body
 def test_one_action_saves_exact_text_without_fabricating_source_confirmation(self):
  body=self.request();saved=corrections.save(self.w,'alice',self.doc,body);self.assertEqual(saved['revision'],3)
  self.assertEqual(self.w.report_html('alice',self.doc,revision=3),self.old.replace(BEFORE.encode(),AFTER.encode()));self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  with self.w.workflow.connect() as db:
   receipt=json.loads(db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=3 AND kind='correction-patch'",(self.doc,)).fetchone()[0]);self.assertEqual(db.execute('SELECT status FROM target_reviews WHERE id=?',(self.attempt,)).fetchone()[0],'FAIL')
  patch=receipt['patches'][0];self.assertTrue(patch['employee_edit']);self.assertFalse(patch['confirmed']);self.assertFalse(patch['source_check_recorded']);self.assertEqual(patch['basis'],'')
  with self.assertRaises(Blocked):corrections.save(self.w,'alice',self.doc,body)
  self.network.assert_not_called()
 def test_uncertain_direct_edit_is_employee_input_not_a_new_ai_pass(self):
  saved=corrections.save(self.w,'alice',self.doc,self.request({'issue_id':'1','page':1,'before':'120 mm','after':'125 mm'}));self.assertEqual(saved['revision'],3)
  data=load(self.w,'alice',self.doc,self.target,self.attempt);self.assertIn('1',data['applied_issue_ids']);self.assertEqual(data['status'],'FAIL')
  from urs.flow import state
  self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['passed'])
  self.network.assert_not_called()
 def test_invalid_or_stale_direct_save_preserves_existing_report(self):
  for change in ({'issue_id':'0','page':1,'before':BEFORE,'after':''},{'issue_id':'0','page':1,'before':'not in report','after':'text'},{'issue_id':'0','page':1,'before':BEFORE,'after':BEFORE}):
   with self.assertRaises((Blocked,ValueError)):corrections.save(self.w,'alice',self.doc,self.request(change))
  with self.assertRaises(Blocked):corrections.save(self.w,'alice',self.doc,self.request(expected_sha256='wrong'))
  with self.assertRaises(AccessDenied):corrections.save(self.w,'bob',self.doc,self.request())
  self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],1);self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
 def test_one_click_keep_without_reason_records_employee_choice_only(self):
  body=self.request();body.update(issue_id='0',decision='no_change');corrections.decide(self.w,'alice',self.doc,body,direct_choice=True)
  data=load(self.w,'alice',self.doc,self.target,self.attempt);record=data['issues'][0]['no_change'];self.assertEqual(record['basis_kind'],'employee_choice');self.assertFalse(record['source_check_recorded']);self.assertEqual(data['error_count'],1);self.assertEqual(data['status'],'FAIL')
  self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old);self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],1)
  self.network.assert_not_called()

class SinglePostCssReviewTests(unittest.TestCase):
 setUp=CorrectionTests.setUp
 def complete(self):
  from urs.review_results import load
  for issue in ('0','1','3'):
   d=load(self.w,'alice',self.doc,self.target,self.attempt)
   corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'issue_id':issue,'decision':'no_change','expected_revision':d['editable_revision'],'expected_sha256':d['editable_sha256']},direct_choice=True)
 def test_employee_completion_allows_analysis_without_changing_ai_fail(self):
  self.complete()
  from urs.flow import state
  info=state(self.w,'alice',self.doc);self.assertTrue(info['steps'][3]['can_enter']);self.assertEqual(info['review_completion']['status'],'EMPLOYEE_COMPLETE')
  self.assertEqual(targets.overview(self.w,'alice',self.doc,self.target)['reviews']['verify']['status'],'FAIL')
  before=self.w.report_html('alice',self.doc,revision=1)
  targets.run(self.w,'alice',self.doc,self.target,'analyze')
  self.assertEqual(self.provider.calls[-1][3],before.decode())
  with self.w.workflow.connect() as db:
   self.assertEqual(db.execute("SELECT COUNT(*) FROM target_reviews WHERE stage='verify'").fetchone()[0],1)
   evidence=json.loads(db.execute("SELECT evidence FROM target_reviews WHERE stage='analyze'").fetchone()[0]);self.assertEqual(evidence['review_basis']['status'],'EMPLOYEE_COMPLETE')
 def test_saved_correction_free_layout_failure_can_be_checked_without_paid_reverification(self):
  self.complete()
  # Reopen the first item, then save genuine text through the one-action API.
  d=load(self.w,'alice',self.doc,self.target,self.attempt)
  corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'issue_id':'0','decision':'reopen','expected_revision':d['editable_revision'],'expected_sha256':d['editable_sha256']},direct_choice=True)
  with patch('urs.layout_audit.inspect',return_value={'status':'NEEDS_REVIEW','pages':[{'issues':['페이지 내용 넘침']}],'images':[]}):
   saved=corrections.save(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'expected_revision':1,'expected_sha256':d['editable_sha256'],'change':{'issue_id':'0','before':BEFORE,'after':AFTER,'page':1}})
  from urs.flow import state
  self.assertEqual(self.w.report_availability('alice',self.doc)['selected']['revision'],saved['revision'])
  self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['can_enter'])
  from urs.review_state import check_layout
  corrected=self.w.report_html('alice',self.doc,revision=saved['revision'])
  result=check_layout(self.w,'alice',self.doc,saved['revision'],hashlib.sha256(corrected).hexdigest());self.assertTrue(result['accepted'])
  current=state(self.w,'alice',self.doc);self.assertTrue(current['steps'][3]['can_enter']);self.assertTrue(current['review_completion']['reverification_recommended'])
  self.assertEqual(self.w.report_html('alice',self.doc,revision=1),self.old)
  self.network.assert_not_called()
 def test_css_only_repair_preserves_review_context_and_employee_decisions(self):
  self.complete()
  from urs.layout_edit import run
  self.provider.refine_report_html=lambda *args:args[4].replace('margin: 23px','margin: 25px')
  run(self.w,'alice',self.doc,1,'시험 배치 수정')
  from urs.flow import state
  info=state(self.w,'alice',self.doc);self.assertTrue(info['steps'][3]['can_enter']);self.assertEqual(info['review_completion']['source']['revision'],1)
  self.assertEqual(set(load(self.w,'alice',self.doc,self.target,self.attempt)['no_change_issue_ids']),{'0','1','3'})
 def test_failed_new_review_does_not_reuse_completed_employee_result(self):
  self.complete()
  with self.w.workflow.connect() as db:db.execute('INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,?,?,?,?,?,?)',(self.target,'verify','failed','FAIL',None,'{}','later'))
  from urs.flow import state
  self.assertFalse(state(self.w,'alice',self.doc)['steps'][3]['can_enter'])

 def test_employee_approval_preserves_ai_fail_and_is_bound_to_current_review(self):
  self.complete()
  d=load(self.w,'alice',self.doc,self.target,self.attempt)
  corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'issue_id':'0','decision':'reopen','expected_revision':1,'expected_sha256':d['editable_sha256']},direct_choice=True)
  saved=corrections.save(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'expected_revision':1,'expected_sha256':d['editable_sha256'],'change':{'issue_id':'0','before':BEFORE,'after':AFTER,'page':1}})
  target=f"displayed:{self.doc}:{saved['revision']}"
  targets.run(self.w,'alice',self.doc,target,'analyze')
  # Synthetic qualification only; never qualify a real model or customer report.
  with patch('urs.evaluation.require',return_value={'fixture_only':True}):
   approved=self.w.approve_document('alice',self.doc,saved['revision'],'직원이 수정본을 확인했습니다.',['report.html']);self.assertTrue(approved['approved'])
   self.assertTrue(self.w.verification_record('alice',self.doc)['record']['snapshot']['approved'])
   with self.w.workflow.connect() as db:self.assertEqual(db.execute("SELECT status FROM target_reviews WHERE id=?",(self.attempt,)).fetchone()[0],'FAIL')
   with self.w.workflow.connect() as db:db.execute('INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,?,?,?,?,?,?)',(target,'verify','failed','FAIL',None,'{}','later'))
   self.assertFalse(self.w.status('alice',self.doc)['approved'])

 def test_new_review_on_corrected_version_locks_the_old_result_editor(self):
  self.complete()
  d=load(self.w,'alice',self.doc,self.target,self.attempt)
  corrections.decide(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'issue_id':'0','decision':'reopen','expected_revision':1,'expected_sha256':d['editable_sha256']},direct_choice=True)
  saved=corrections.save(self.w,'alice',self.doc,{'target':self.target,'attempt':self.attempt,'expected_revision':1,'expected_sha256':d['editable_sha256'],'change':{'issue_id':'0','before':BEFORE,'after':AFTER,'page':1}})
  current=f"displayed:{self.doc}:{saved['revision']}"
  with patch.object(self.provider,'review_pdf',return_value={'status':'FAIL','issues':[{'page':1,'severity':'오류','issue_type':'translation','before':AFTER,'after':'새 검증의 권장 수정문','reason':'다시 확인할 번역 오류'}]}):targets.run(self.w,'alice',self.doc,current,'verify')
  self.assertFalse(load(self.w,'alice',self.doc,self.target,self.attempt)['can_edit'])
  from urs.flow import state
  info=state(self.w,'alice',self.doc);self.assertEqual(info['review_completion']['source']['target'],current);self.assertFalse(info['steps'][3]['can_enter'])
