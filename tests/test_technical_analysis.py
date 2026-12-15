"""Technical source review and exact-context navigation, with zero real API calls."""
import base64,copy,io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from urs.ai import OpenAI,review_text
from urs.workspace import Workspace
from urs.technical_analysis import contents,navigation,validate_report
from urs.review_policy import analysis_body,decision

class TechnicalAnalysisTests(unittest.TestCase):
 def test_real_request_contains_source_pdf_and_source_led_depth_instructions(self):
  with tempfile.TemporaryDirectory() as tmp:
   w=Workspace(Path(tmp)/'fixture.sqlite');ai=OpenAI(w.workflow,'fixture-only')
   response={'status':'completed','usage':{'input_tokens':10,'output_tokens':10},'output':[{'content':[{'type':'output_text','text':json.dumps({'status':'PASS','issues':[],'questions':[],'sections':[],'conflicts':[]})}]}]}
   env={'URS_OPENAI_API_KEY':'MOCK-ONLY','URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
   html='<html><body><p>검토 사양 120 mm</p></body></html>'
   with patch.dict(os.environ,env,clear=True),patch('urs.costing.count_input_tokens',return_value=100),patch('urllib.request.urlopen',return_value=io.BytesIO(json.dumps(response).encode())) as wire:
    ai.review_pdf('technical_analysis',b'%PDF-source-fixture','fixture.pdf',html)
   request=json.loads(wire.call_args.args[0].data);parts=request['input'][0]['content']
   self.assertEqual(base64.b64decode(parts[0]['file_data'].split(',')[1]),b'%PDF-source-fixture')
   self.assertIn('이관 질문이 없어도 원본의 모든 쪽',parts[1]['text'])
   self.assertIn('내측/외측 치수',parts[1]['text']);self.assertIn('추정·추가 확인을 분리',parts[1]['text'])
   self.assertIn('expected_answer_ko',parts[1]['text']);self.assertIn('decision_effect_ko',parts[1]['text']);self.assertEqual(parts[2]['text'],html)
   self.assertEqual(request['max_output_tokens'],5000);self.assertIsNone(wire.call_args.kwargs['timeout'])
 def test_independent_verification_still_has_its_own_purpose(self):
  text=review_text('independent_verify');self.assertIn('Independently compare',text);self.assertNotIn('expected_answer_ko',text)
 def test_explanation_impact_question_and_evidence_are_in_reading_order(self):
  body={'questions':[{'page':1,'pages':[1,2],'title_ko':'상자의 내측·외측 치수 기준이 불명확합니다','requirement_ko':'상자 폭 120 mm','concern_ko':'내측인지 외측인지 명시하지 않았습니다.','why_ko':'그리퍼가 잡을 수 있는 폭을 결정하는 기준입니다.','impact_ko':'외측 치수보다 좁게 선정하면 상자를 잡지 못할 수 있습니다.','question_ko':'120 mm는 내측인가요, 외측인가요?','expected_answer_ko':'측정 위치와 공차가 표시된 상자 도면을 요청합니다.','decision_effect_ko':'확인한 외측 최대 폭으로 그리퍼 허용 범위를 정합니다.','source_en':'Box width: 120 mm','evidence':[{'page':2,'source_en':'Foam gripper SKU-5'}]}]}
  before=copy.deepcopy(body);html=contents(body,2,'a'*32)
  words=['상자 폭 120 mm','내측인지 외측인지','그리퍼가 잡을','외측 치수보다','120 mm는 내측','측정 위치와 공차','확인한 외측 최대','Box width: 120 mm']
  self.assertEqual([html.index(w) for w in words],sorted(html.index(w) for w in words));self.assertIn('원문 1 · 2쪽',__import__('re').sub('<[^>]+>','',html))
  self.assertIn('SKU-5',html);self.assertEqual(body,before);self.assertIn('original?inline=1#page=2',html)
 def test_old_results_do_not_invent_missing_explanations_or_empty_boxes(self):
  html=contents({'conflicts':[{'page':1,'text':'사양 120 mm','why_ko':'','impact_ko':'','source_en':'   '}],'questions':[]})
  self.assertIn('사양 120 mm',html);self.assertNotIn('왜 중요한가요?',html);self.assertNotIn('technical-source',html);self.assertNotIn('미기록</p>',html)
 def test_unexpected_details_and_unsafe_text_are_preserved_as_escaped_text(self):
  html=contents({'conflicts':[{'title_ko':'<script>bad</script>','text':'120 mm < 125 mm','extra_measurement':{'model':'SKU-5','range':'120–125 mm'}}]})
  self.assertNotIn('<script>',html);self.assertIn('&lt;script&gt;',html);self.assertIn('120 mm &lt; 125 mm',html);self.assertIn('SKU-5',html)
 def test_duplicate_handoff_question_gets_recorded_reason_without_rewriting_saved_model_output(self):
  findings=decision({'status':'NEEDS_REVIEW','issues':[{'page':1,'issue_type':'customer','question_ko':'치수의 기준은 무엇인가요?','reason':'원문에 측정 기준이 없습니다.'}]})['customer_findings']
  body={'questions':[{'question_ko':'치수의 기준은 무엇인가요?','reason_ko':''}]};before=copy.deepcopy(body)
  merged=analysis_body(body,findings);self.assertEqual(len(merged['questions']),1);self.assertEqual(merged['questions'][0]['reason_ko'],'원문에 측정 기준이 없습니다.');self.assertEqual(body,before)
 def test_nonempty_model_reason_is_not_replaced_by_handoff(self):
  findings=decision({'status':'NEEDS_REVIEW','issues':[{'page':1,'issue_type':'customer','question_ko':'기준은?','reason':'이관 근거'}]})['customer_findings']
  self.assertEqual(analysis_body({'questions':[{'question_ko':'기준은?','reason_ko':'이번 분석 근거'}]},findings)['questions'][0]['reason_ko'],'이번 분석 근거')
 def test_navigation_is_report_specific_and_safe_before_live_state_check(self):
  html=navigation('a'*32,3,'displayed:'+'a'*32+':3',5)
  self.assertIn('id="analysis-next" data-analysis-next disabled',html);self.assertIn('step=4',html);self.assertIn('"revision": 3',html);self.assertIn('"attempt": 5',html);self.assertIn('/analysis.js',html)

 def test_narrative_report_keeps_paragraphs_and_missing_questions_without_cards(self):
  body={'report':{'introduction_ko':'전체 검토의 배경입니다.','sections':[{'title_ko':'치수 기준과 선정의 관계','paragraphs_ko':['상자 폭 120 mm의 측정 기준을 확인합니다.','외측 공차가 그리퍼 선정 범위에 영향을 줍니다.'],'pages':[1],'evidence':[{'page':1,'source_en':'Width 120 mm'}]}],'conclusion_ko':'설계 전에 측정 기준을 합의해야 합니다.'},'questions':[{'question_ko':'시험 조건은 무엇인가요?','reason_ko':'검수 기준을 정하기 위해 필요합니다.'}],'issues':[]}
  before=copy.deepcopy(body);validate_report(body);html=contents(body,1,'a'*32)
  texts=['치수 기준과 선정','상자 폭 120 mm','외측 공차','시험 조건은 무엇인가요?']
  self.assertNotIn('전체 검토의 배경',html);self.assertNotIn('설계 전에 측정 기준',html)
  self.assertEqual([html.index(t) for t in texts],sorted(html.index(t) for t in texts));self.assertEqual(body,before)
  self.assertNotIn('technical-item',html);self.assertNotIn('왜 중요한가요?',html);self.assertIn('narrative-report',html)
 def test_new_empty_or_malformed_report_is_not_complete(self):
  from urs.workflow import Blocked
  for report in (None,{}, {'sections':[{'paragraphs_ko':[]}]},{'sections':[{'paragraphs_ko':[12]}]}):
   with self.subTest(report=report),self.assertRaises(Blocked):validate_report({'report':report})
  validate_report({'sections':[]}) # existing saved structured results are still readable
 def test_two_navigation_positions_use_one_context_and_preserve_guards(self):
  html=navigation('a'*32,3,'displayed:'+'a'*32+':3',5)+navigation('a'*32,3,bottom=True)
  self.assertEqual(html.count('id="analysis-context"'),1);self.assertEqual(html.count('data-analysis-next disabled'),2)
  self.assertIn('검토 마치고 다음',html);self.assertIn('상태 다시 확인',html)

 def test_email_collects_only_recorded_questions_and_merges_source_pages(self):
  from urs.analysis_email import questions
  body={'questions':[{'page':1,'question_ko':'치수 기준은 무엇인가요?'},{'pages':[2,900],'question_ko':'치수 기준은 무엇인가요?'}],'conflicts':[{'page':2,'question_ko':'시험 시간은 얼마인가요?'},{'reason':'이 내부 설명만으로 질문을 만들어서는 안 됩니다.'}],'sections':[]}
  before=copy.deepcopy(body);items=questions(body,2)
  self.assertEqual(items,[{'text':'치수 기준은 무엇인가요?','pages':[1,2]},{'text':'시험 시간은 얼마인가요?','pages':[2]}]);self.assertEqual(body,before)
 def test_email_template_escapes_existing_questions_and_has_fixed_company_greeting(self):
  from urs.analysis_email import composer
  html=composer({'questions':[{'page':1,'question_ko':'120 mm < 125 mm인가요? <script>bad</script>'}]},'상자 URS.pdf',1)
  self.assertIn('안녕하세요. 우도산기입니다.',html);self.assertIn('URS 검토 중 궁금한 점이 있어 연락드립니다.',html)
  self.assertIn('&lt;script&gt;bad&lt;/script&gt;',html);self.assertNotIn('<script>bad',html);self.assertIn('이메일 본문 복사',html);self.assertIn('id="email-copy" disabled',html)
 def test_empty_question_record_does_not_invent_email_content(self):
  from urs.analysis_email import composer
  html=composer({'questions':[{'why_ko':'고객에게 문의해야 합니다.'}],'issues':[]})
  self.assertIn('고객 질문이 없습니다',html);self.assertNotIn('id="email-body"',html)
 def test_email_legacy_question_alias_and_explicit_questions_in_other_groups(self):
  from urs.analysis_email import questions
  self.assertEqual(questions({'questions':['원문의 수량은 무엇인가요?'],'issues':[{'question':'검수 기준은 무엇인가요?','page':'2'}],'sections':[{'source_en':'Never invent a question from this source.'}]}),[{'text':'원문의 수량은 무엇인가요?','pages':[]},{'text':'검수 기준은 무엇인가요?','pages':[2]}])

 def test_saved_technical_report_shows_evidence_and_context_without_opening_details(self):
  body={'questions':[{'page':2,'title_ko':'검수 기준','question_ko':'시험 시간은 어느 조건인가요?','reason_ko':'검수 시간에 따라 시험 비용이 달라집니다.','source_en':'Test duration 4 hours.'}]}
  html=contents(body,3,'a'*32)
  self.assertIn('원문 2쪽',__import__('re').sub('<[^>]+>','',html));self.assertIn('Test duration 4 hours.',html);self.assertNotIn('<details',html)

 def test_multiline_narrative_reason_is_not_repeated_from_question_records(self):
  reason='첫 번째 판단 근거입니다.\n\n두 번째 실무 영향입니다.'
  html=contents({'report':{'sections':[{'paragraphs_ko':[reason,'어떤 기준인가요?']}]},'questions':[{'why_ko':reason,'question_ko':'어떤 기준인가요?'}]})
  visible=html.split('<details class="technical-source technical-records">')[0]
  self.assertEqual(visible.count('첫 번째 판단 근거입니다.'),1);self.assertEqual(visible.count('두 번째 실무 영향입니다.'),1)

 def test_unfamiliar_and_nested_model_fields_are_prose_not_hidden_records(self):
  body={'conflicts':[{'title_ko':'검토할 조건','summary_ko':'현장 조건과 설계 기준을 함께 확인해야 합니다.','details':[{'analysis_ko':'검수 범위가 달라지면 공급 비용이 달라집니다.'}],'pages':[2,3]},{'id':'C06','finding_ko':'제품 높이 12 mm와 설비 최소 높이 18 mm를 비교해야 합니다.','question_id':8}],'questions':[{'question_ko':'어느 구성을 사용할 계획인가요?','purpose_ko':'설비 선정 기준을 확정하기 위해 필요합니다.'}]}
  before=copy.deepcopy(body);html=contents(body,4,'a'*32)
  for text in ('현장 조건과 설계 기준','검수 범위가 달라지면','제품 높이 12 mm','선정 기준을 확정'):
   self.assertIn(text,html)
  for unwanted in ('<details','추가 근거 기록','finding_ko','question_id','C06','쪽 PDF'):self.assertNotIn(unwanted,html)
  self.assertEqual(body,before)
 def test_unknown_nested_numbers_models_and_english_evidence_are_not_lost(self):
  html=contents({'conflicts':[{'title_ko':'선정 조건','additional_data':{'model':'MODEL-X','허용 높이 mm':18,'observations':[{'finding_ko':'최소 조건을 확인합니다.','source_en':'Minimum height 18 mm'}]}}]})
  for text in ('MODEL-X','허용 높이 mm: 18','최소 조건을 확인','Minimum height 18 mm'):self.assertIn(text,html)
  self.assertNotIn('additional_data',html);self.assertNotIn('<details',html)
 def test_title_without_saved_prose_says_missing_without_fabrication(self):
  html=contents({'conflicts':[{'title_ko':'측정 기준','pages':[2]}]})
  self.assertIn('저장된 본문 설명이 없습니다.',html);self.assertNotIn('추가 근거 기록',html)

 def test_historical_nonstandard_background_is_not_shown_as_a_finding(self):
  html=contents({'report':{'sections':{'summary_ko':'기존 저장 형식의 종합 판단을 보존합니다.'}},'sections':[]})
  self.assertNotIn('기존 저장 형식의 종합 판단을 보존합니다.',html);self.assertNotIn('<details',html)

 def test_background_removed_numbered_findings_preserve_data_and_business_model_codes(self):
  body={'report':{'introduction_ko':'배경 인사말','sections':[{'title_ko':'검토 배경과 주요 사양','paragraphs_ko':['표시하지 않을 일반 개요']}]},'sections':[{'title_ko':'검토 배경과 주요 사양','text':'표시하지 않을 일반 개요'}],'conflicts':[{'finding_ko':'첫 번째 조건이 서로 다릅니다. 적용 범위를 확인해야 합니다.','related_conflicts':['C01'],'related_model':'C06'},{'finding_ko':'두 번째 조건이 불명확합니다.'},{'title_ko':'2.5 mm 높이 조건','finding_ko':'소수 치수는 그대로 보존합니다.'}],'questions':[{'question_ko':'어떤 기준을 적용하나요?'}]}
  before=copy.deepcopy(body);html=contents(body)
  self.assertNotIn('표시하지 않을 일반 개요',html);self.assertNotIn('검토 배경과 주요 사양',html)
  self.assertIn('technical-number">1.',html);self.assertIn('technical-number">2.',html)
  self.assertNotIn('C01',html);self.assertIn('C06',html);self.assertEqual(body,before)
  self.assertNotIn('배경 인사말',html);self.assertIn('3. 2.5 mm 높이 조건',__import__('re').sub('<[^>]+>','',html))
 def test_wire_instruction_focuses_detailed_numbered_issues_without_background(self):
  text=review_text('technical_analysis')
  for required in ('기술 쟁점과 고객에게 확인할 사항만','프로그램이 쟁점마다 1, 2, 3번','설계·부품 선정·견적·일정·검수','근거가 없는 수치·책임·영향을 만들어 넣지 마세요'):
   self.assertIn(required,text)

 def test_explicit_no_findings_response_can_be_saved_without_filler_background(self):
  body={'status':'PASS','report':{'introduction_ko':'','sections':[],'conclusion_ko':''},'sections':[],'conflicts':[],'questions':[],'issues':[]}
  validate_report(body);html=contents(body)
  self.assertIn('저장된 기술 쟁점이 없습니다.',html);self.assertNotIn('검토 배경',html)
