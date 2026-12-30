"""Question provenance, correction separation and immutable Korean annotation copies."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
from urs.workspace import Workspace
from urs import targets,customer_questions,question_marks
from urs.review_state import check_layout
from urs.review_policy import customer_context,decision

class CustomerQuestionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.seed=tempfile.TemporaryDirectory();cls.seed_path=Path(cls.seed.name)/'seed.sqlite';w=Workspace(cls.seed_path);w.add_user('a','fixture-password-123');project=w.create_project('a','fixture');cls.doc=w.upload('a',project,'fixture.pdf',visual_pdf());w.save_report_settings('a',PROMPT)
  cls.raw=RAW.replace('src=urs-image:9:8','src=urs-image:1:1').replace('</section>','<p>시험은 <strong>6시간</strong>입니다.</p><p>폭은 48인치(1217 mm)입니다.</p></section>');w.processing.provider=ReportAI(cls.raw);w.run('a',cls.doc,'report');cls.html=w.report_html('a',cls.doc,revision=1);check_layout(w,'a',cls.doc,1,hashlib.sha256(cls.html).hexdigest())
 @classmethod
 def tearDownClass(cls):cls.seed.cleanup()
 def setUp(self):
  import sqlite3
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);path=Path(self.tmp.name)/'fixture.sqlite'
  with sqlite3.connect(self.seed_path) as source,sqlite3.connect(path) as destination:source.backup(destination)
  self.w=Workspace(path);self.provider=ReportAI(self.raw);self.w.processing.provider=self.provider;self.target=f'displayed:{self.doc}:1'
 def review(self,body):
  with patch.object(self.provider,'review_pdf',return_value=body):targets.run(self.w,'a',self.doc,self.target,'verify')
 def question(self,**extra):
  return {'page':1,'title_ko':'시험 시간 확인','question_ko':'시험 6시간은 어느 조건인가요?','why_ko':'시험 시간에 따라 검수 기준과 견적이 달라집니다.','report_quote_ko':'시험은 6시간입니다.',**extra}
 def test_separate_schema_does_not_block_or_make_negative_counts(self):
  body={'status':'NEEDS_REVIEW','issues':[],'customer_questions':[self.question()]};self.review(body);self.assertEqual(decision(body)['status'],'PASS')
  from urs.review_results import load,render
  with self.w.workflow.connect() as db:row=db.execute('SELECT * FROM target_reviews ORDER BY id DESC LIMIT 1').fetchone()
  data=load(self.w,'a',self.doc,self.target,row['id']);self.assertEqual(data['customer_count'],1);self.assertEqual(data['review_count'],1);html=render(self.w,'a',self.doc,self.target,row['id']).decode();self.assertNotIn('시험 6시간은 어느 조건인가요?',html);self.assertEqual(html.count('고칠 문구가 없습니다.'),1);self.assertEqual(json.loads(row['payload']),body)
 def test_latest_empty_review_supersedes_previous_questions(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question()]});self.assertEqual(len(customer_context(self.w,self.target)),1)
  self.review({'status':'PASS','issues':[]});self.assertEqual(customer_context(self.w,self.target),[]);self.assertEqual(customer_questions.collect(self.w,'a',self.doc)['questions'],[])
 def test_failed_new_attempt_does_not_resurrect_old_questions(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question()]})
  with patch.object(self.provider,'review_pdf',side_effect=RuntimeError('fixture failure')):
   try:targets.run(self.w,'a',self.doc,self.target,'verify')
   except RuntimeError:pass
  self.assertEqual(customer_context(self.w,self.target),[])
 def test_legacy_customer_removed_but_program_and_translation_remain(self):
  self.review({'status':'FAIL','issues':[{'issue_type':'customer',**self.question()},{'page':1,'issue_type':'program','title_ko':'그림 잘림','problem_ko':'그림에 다른 표의 일부가 들어 있습니다.'},{'page':1,'issue_type':'translation','before':'120 mm','after':'125 mm','severity':'error'}]})
  from urs.review_css import context
  visible=context(self.w,'a',self.doc,1,self.html.decode())['issues'];self.assertEqual({v['id'] for v in visible},{'1','2'});self.assertEqual(len(customer_questions.collect(self.w,'a',self.doc)['questions']),1)
 def test_exact_quote_spans_and_unique_numbers_preserve_original(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question(),self.question(title_ko='롤 폭 확인',question_ko='48인치와 1217 mm 중 어느 치수가 기준인가요?',report_quote_ko='')]})
  data=customer_questions.collect(self.w,'a',self.doc);marked,manifest=question_marks.build(data);self.assertEqual(manifest['locations']['Q1']['methods'],['exact_report_quote']);self.assertEqual(manifest['locations']['Q2']['matched_pages'],[1]);self.assertIn(b'<strong>',marked)
  from urs.images import ImageSlots
  self.assertEqual([s[2] for s in ImageSlots(marked.decode(),prefix='data:image/').slots],[s[2] for s in ImageSlots(self.html.decode(),prefix='data:image/').slots]);self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.html)
 def test_missing_or_ambiguous_location_not_guessed(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question(title_ko='도면 단위',question_ko='도면 단위가 무엇인가요?',report_quote_ko='없던 문장')]})
  data=customer_questions.collect(self.w,'a',self.doc);marked,m=question_marks.build(data);self.assertEqual(m['highlight_count'],0);self.assertEqual(m['locations']['Q1']['unlocated_pages'],[1]);self.assertIn('문장 위치는 확인하지 못했습니다',marked.decode())
  data['html']=self.html.decode().replace('시험은 <strong>6시간</strong>입니다.','6시간 및 6시간').encode();data['questions'][0].update(question='6시간은 어느 기준인가요?',title='시험 시간',report_quote_ko='')
  _,m=question_marks.build(data);self.assertEqual(m['highlight_count'],0);self.assertEqual(m['locations']['Q1']['ambiguous_pages'],[1])
 def test_new_review_keeps_same_report_analysis_with_explicit_old_context(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question()]})
  with patch.object(self.provider,'review_pdf',return_value={'status':'PASS','issues':[],'sections':[],'conflicts':[],'questions':[{'page':1,'question_ko':'이전 기술분석 질문인가요?','purpose_ko':'이전 기준입니다.','expected_answer_ko':'시험 조건표가 필요합니다.'}]}):targets.run(self.w,'a',self.doc,self.target,'analyze')
  collected=customer_questions.collect(self.w,'a',self.doc)['questions'];self.assertEqual(len(collected),2);self.assertEqual(collected[1]['reason'],'이전 기준입니다.');self.assertIn({'label':'필요한 답변·자료','text':'시험 조건표가 필요합니다.'},collected[1]['details'])
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question(question_ko='최신 시험 조건은 무엇인가요?')]});data=customer_questions.collect(self.w,'a',self.doc);self.assertEqual([q['question'] for q in data['questions']],['최신 시험 조건은 무엇인가요?','이전 기술분석 질문인가요?']);self.assertTrue(data['analysis_used']);self.assertTrue(data['analysis_record']['reused']);self.assertFalse(data['analysis_record']['current_review']);self.assertIn('최신 독립검증을 반영한 새 분석이나 승인으로 처리하지 않습니다.',data['analysis_record']['reason']);self.assertEqual(data['questions'][1]['origins'][0]['kind'],'analyze')
 def test_new_descendant_review_replaces_ancestor_questions(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question(question_ko='이전 버전의 질문인가요?')]})
  from urs import layout_edit
  self.provider.refine_report_html=lambda *args:args[4].replace('margin: 23px','margin: 25px')
  result=layout_edit.run(self.w,'a',self.doc,1,'모의 CSS 여백 수정');self.assertEqual(result['revision'],2);self.target=f'displayed:{self.doc}:2'
  self.assertEqual(customer_context(self.w,self.target)[0]['question'],'이전 버전의 질문인가요?')
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question(question_ko='최신 버전의 질문인가요?')]});self.assertEqual([q['question'] for q in customer_context(self.w,self.target)],['최신 버전의 질문인가요?']);self.assertEqual(self.w.report_html('a',self.doc,revision=1),self.html)
 def test_owner_access_and_fingerprint_are_bound(self):
  self.review({'status':'PASS','issues':[],'customer_questions':[self.question()]});one=customer_questions.collect(self.w,'a',self.doc);two=customer_questions.collect(self.w,'a',self.doc);self.assertEqual(one['question_fingerprint'],two['question_fingerprint'])
  self.w.add_user('b','fixture-password-123')
  with self.assertRaises(Exception):customer_questions.collect(self.w,'b',self.doc)

if __name__=='__main__':unittest.main()
