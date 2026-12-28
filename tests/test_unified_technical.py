"""Actual stage gate, lossless merged reading and append-only notes; no paid provider."""
import tempfile,unittest,hashlib,json,uuid
from pathlib import Path
from unittest.mock import patch
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.workspace import Workspace
from urs import targets,unified_technical as merged
from urs.review_state import check_layout
from urs.workflow import Blocked
class UnifiedTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.seed=tempfile.TemporaryDirectory();cls.seed_path=Path(cls.seed.name)/'seed.sqlite';w=Workspace(cls.seed_path);w.add_user('a','fixture-password-123');p=w.create_project('a','fixture');cls.doc=w.upload('a',p,'fixture.pdf',visual_pdf());w.save_report_settings('a',PROMPT);cls.raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1');w.processing.provider=ReportAI(cls.raw);w.run('a',cls.doc,'report');cls.original=w.report_html('a',cls.doc,revision=1);check_layout(w,'a',cls.doc,1,hashlib.sha256(cls.original).hexdigest())
 @classmethod
 def tearDownClass(cls):cls.seed.cleanup()
 def setUp(self):
  import sqlite3
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);path=Path(self.tmp.name)/'fixture.sqlite'
  with sqlite3.connect(self.seed_path) as source,sqlite3.connect(path) as destination:source.backup(destination)
  self.w=Workspace(path);self.provider=ReportAI(self.raw);self.w.processing.provider=self.provider;self.target=f'displayed:{self.doc}:1'
 def verify(self,questions=None):
  with patch.object(self.provider,'review_pdf',return_value={'status':'PASS','issues':[],'customer_questions':questions or []}):targets.run(self.w,'a',self.doc,self.target,'verify')
 def analyze(self,body=None):
  body=body or {'status':'PASS','issues':[],'sections':[{'title_ko':'내부 공차 검토','text':'고객에게 물을 필요 없이 치수 2.5 mm의 조립 공차를 내부에서 검토합니다.'}],'conflicts':[],'questions':[],'finding_ko':'SKU-FIXTURE의 인터페이스 조건을 검토해야 합니다.'}
  with patch.object(self.provider,'review_pdf',return_value=body):targets.run(self.w,'a',self.doc,self.target,'analyze')
 def q(self,**kw):return {'page':1,'question_ko':'적용 기준은 무엇인가요?','why_ko':'시험 조건이 검수 비용에 영향을 줍니다.',**kw}
 def request(self,data,**kw):return {'revision':data['revision'],'source':data['fingerprint'],'question_key':data['questions'][0]['key'],'state':'answered','note':'시험 조건표를 받았습니다. 아직 내부 검토 중입니다.','request_id':uuid.uuid4().hex,**kw}
 def test_bilingual_questions_are_paired_without_using_source_evidence_as_a_question(self):
  self.verify();self.analyze({'status':'PASS','issues':[],'sections':[],'conflicts':[],'questions':[self.q(question_en='Which criterion applies?',source_en='English source evidence, not a question.')]})
  data=merged.load(self.w,'a',self.doc);html=merged.fragment(data);self.assertIn('data-email-en="Which criterion applies?"',html);self.assertIn('English + 한국어 뜻 보기',html);self.assertIn('question_en',__import__('urs.technical_analysis',fromlist=['INSTRUCTION']).INSTRUCTION)
 def test_selected_english_translation_uses_text_only_then_reopens_from_cache(self):
  import os,io
  from urs.email_translation import execute
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);q=data['questions'][0];request={'revision':1,'source':data['question_fingerprint'],'question_keys':[q['key']]}
  with self.w.workflow.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
  output={'status':'completed','usage':{'input_tokens':100,'output_tokens':25},'output':[{'content':[{'type':'output_text','text':json.dumps({'questions':[{'key':q['key'],'question_en':'Which criterion applies?'}]})}]}]}
  with patch.dict(os.environ,env,clear=True),patch('urs.costing.count_input_tokens',return_value=100),patch('urllib.request.urlopen',return_value=io.BytesIO(json.dumps(output).encode())) as wire:
   quote=execute(self.w,'a',self.doc,request,count=True);wire.assert_not_called();self.assertEqual(quote['pdf_count'],0)
   result=execute(self.w,'a',self.doc,{**request,'quote_fingerprint':quote['fingerprint']});self.assertEqual(wire.call_count,1)
   parts=json.loads(wire.call_args.args[0].data)['input'][0]['content'];self.assertTrue(all(p['type']=='input_text' for p in parts));self.assertNotIn('<html',str(parts));self.assertIn(q['question'],str(parts));self.assertEqual(result['questions'][q['key']],'Which criterion applies?')
   reopened=merged.load(self.w,'a',self.doc);self.assertEqual(reopened['fingerprint'],data['fingerprint']);self.assertEqual(reopened['questions'][0]['email_en'],'Which criterion applies?');self.assertTrue(execute(self.w,'a',self.doc,request,count=True)['cached']);self.assertEqual(wire.call_count,1)
  self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.original)
  with self.w.workflow.connect() as db:
   self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM target_reviews')],before);cost=json.loads(db.execute('SELECT payload FROM ai_call_costs').fetchone()[0]);self.assertEqual(cost['settlement_state'],'settled');self.assertIsNotNone(cost['actual_cost_usd'])
  with self.assertRaises(Blocked):execute(self.w,'a',self.doc,{**request,'source':'stale'},count=True)
 def test_translation_rejects_missing_and_duplicate_keys_without_creating_cache(self):
  from urs.email_translation import execute
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);key=data['questions'][0]['key'];request={'revision':1,'source':data['question_fingerprint'],'question_keys':[key,key]}
  with self.assertRaises(ValueError):execute(self.w,'a',self.doc,request,count=True)
  with self.assertRaises(Blocked):execute(self.w,'a',self.doc,{**request,'question_keys':['not-a-question']},count=True)

 def test_partial_or_mismatched_translation_never_becomes_a_saved_email(self):
  from urs.email_translation import execute
  import os
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);key=data['questions'][0]['key'];request={'revision':1,'source':data['question_fingerprint'],'question_keys':[key],'quote_fingerprint':'quoted-fixture'}
  for result in ({'questions':[]},{'questions':[{'key':'wrong','question_en':'Wrong question?'}]},{'questions':[{'key':key,'question_en':'Which criterion applies?'},{'key':key,'question_en':'Duplicate?'}]}):
   with patch.dict(os.environ,{'URS_OPENAI_MODEL':'fixture-model'}),patch('urs.costing.quote',return_value={'status':'READY','fingerprint':'quoted-fixture'}),patch('urs.ai.OpenAI._pdf_request',return_value=result) as mock:
    with self.assertRaises(ValueError):execute(self.w,'a',self.doc,request)
    self.assertEqual(mock.call_count,1)
  with self.w.workflow.connect() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM artifacts WHERE kind LIKE 'email-translation:%'").fetchone()[0],0)
  self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.original)

 def test_before_independent_completion_next_stage_cannot_be_opened(self):
  with self.assertRaises(Blocked):merged.load(self.w,'a',self.doc)
 def test_preanalysis_is_explicit_and_does_not_call_ai(self):
  self.verify([self.q()]);calls=len(self.provider.calls)
  with patch('urllib.request.urlopen',side_effect=AssertionError('Paid calls forbidden')):data=merged.load(self.w,'a',self.doc);html=merged.fragment(data)
  self.assertFalse(data['completed']);self.assertIn('기술분석 전',html);self.assertEqual(len(self.provider.calls),calls);self.assertFalse(data['flow']['steps'][4]['can_enter']);empty=merged.fragment({**data,'questions':[]});self.assertNotIn('저장된 기술분석 결과',empty)
 def test_issues_without_questions_and_unknown_fields_are_preserved(self):
  self.verify();self.analyze();data=merged.load(self.w,'a',self.doc);html=merged.fragment(data);self.assertTrue(data['completed']);self.assertIn('2.5 mm',html);self.assertIn('SKU-FIXTURE',html);self.assertIn('고객 질문이 없습니다',html);self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.original)
 def test_same_words_with_different_conditions_are_not_merged(self):
  self.verify([self.q(requirement_ko='시험 A: 저속 운전'),self.q(requirement_ko='시험 B: 고속 운전')]);data=merged.load(self.w,'a',self.doc);self.assertEqual(len(data['questions']),2);self.assertNotEqual(*[q['key'] for q in data['questions']]);self.assertNotEqual(*[merged.email_text(q,data['questions']) for q in data['questions']])
 def test_differing_reasons_keep_their_source_and_exact_text(self):
  self.verify([self.q()]);self.analyze({'status':'PASS','issues':[],'sections':[],'conflicts':[],'questions':[self.q(why_ko='반대로 별도 운전 조건일 수 있어 같은 시험으로 단정하면 안 됩니다.')]});data=merged.load(self.w,'a',self.doc);q=data['questions'][0];self.assertEqual(len(q['records']),2);html=merged.fragment(data);self.assertIn('독립검증에서 기록한 사유',html);self.assertIn('기술분석에서 기록한 사유',html);self.assertIn('별도 운전 조건',html)
 def test_saved_answer_never_edits_report_verdict_or_advances_analysis(self):
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc)
  with self.w.workflow.connect() as db:before=[tuple(r) for r in db.execute('SELECT * FROM target_reviews')]
  request=self.request(data);saved=merged.save_note(self.w,'a',self.doc,request);self.assertEqual(merged.save_note(self.w,'a',self.doc,request),saved);self.assertEqual(len(merged.load(self.w,'a',self.doc)['questions'][0]['history']),1);self.assertFalse(merged.load(self.w,'a',self.doc)['flow']['steps'][4]['can_enter']);self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.original)
  with self.w.workflow.connect() as db:self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM target_reviews')],before)
 def test_history_is_append_only_and_stale_source_rejected(self):
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);merged.save_note(self.w,'a',self.doc,self.request(data));merged.save_note(self.w,'a',self.doc,self.request(data,state='internal_checked',note='담당자가 내부 적용 범위를 검토했습니다.'));self.assertEqual(len(merged.load(self.w,'a',self.doc)['questions'][0]['history']),2);self.analyze()
  with self.assertRaises(Blocked):merged.save_note(self.w,'a',self.doc,self.request(data))
  current=merged.load(self.w,'a',self.doc);self.assertIsNone(current['questions'][0]['note']);self.assertEqual(len(current['questions'][0]['older_notes']),2)
 def test_same_report_saved_analysis_survives_later_verification_without_fake_ai_pass(self):
  self.verify([self.q()]);self.analyze();self.assertTrue(merged.load(self.w,'a',self.doc)['flow']['steps'][4]['can_enter']);self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);self.assertTrue(data['completed']);self.assertTrue(data['flow']['steps'][4]['can_enter']);self.assertTrue(data['analysis_record']['reused']);self.assertFalse(data['analysis_record']['current_review']);self.assertIn('다시 실행하지 않고',data['analysis_record']['reason'])
 def test_busy_document_rejects_note_without_waiting_or_writing(self):
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc);lock=self.w._run_locks[self.doc];lock.acquire()
  try:
   with self.assertRaises(Blocked):merged.save_note(self.w,'a',self.doc,self.request(data))
  finally:lock.release()
  self.assertEqual(merged.load(self.w,'a',self.doc)['questions'][0]['history'],[])
 def test_empty_answer_cannot_be_saved_as_answered(self):
  self.verify([self.q()]);data=merged.load(self.w,'a',self.doc)
  with self.assertRaises(ValueError):merged.save_note(self.w,'a',self.doc,self.request(data,note=''))
class UnifiedTextTests(unittest.TestCase):
 def test_short_shared_phrase_is_not_treated_as_the_full_reason(self):
  origin={'kind':'verify','attempt':1};q={'id':'Q1','key':'k','title':'다른 부품 확인','question':'이 부품의 적용 기준은 무엇인가요?','reason':'조건 확인','details':[],'pages':[1],'source_en':'','evidence':[],'origins':[origin],'records':[{'origin':origin,'reason':'조건 확인','details':[]}],'note':None,'history':[],'older_notes':[]}
  data={'document':'fixture','name':'fixture.pdf','revision':1,'fingerprint':'x','question_fingerprint':'q','completed':True,'analysis_record':{'status':'NEEDS_REVIEW','created':'2026-12-21T01:00:00+00:00'},'analysis_body':{'status':'NEEDS_REVIEW','issues':[],'conflicts':[],'sections':[],'report':{'sections':[{'title_ko':'별도 설비 검토','paragraphs_ko':['별도 설비의 조건 확인은 다른 운전 환경에 대한 검토입니다.']}] }},'questions':[q]}
  data['analysis_body']['questions']=[{'question_ko':'별도 조건은 무엇인가요?','finding_ko':'부품 UNIT-Z의 3.5 mm 인터페이스 기준이 명확하지 않습니다.'}];html=merged.fragment(data);self.assertIn('독립검증에서 기록한 사유',html);self.assertIn('조건 확인',html);self.assertIn('UNIT-Z의 3.5 mm',html)
if __name__=='__main__':unittest.main()
