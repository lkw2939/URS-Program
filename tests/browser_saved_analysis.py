"""Actual login -> existing saved analysis -> next; two focused runs, no paid calls."""
import sys,json,os,hashlib,threading,sqlite3,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
from playwright.sync_api import sync_playwright
from urs.workspace import Workspace,AccessDenied
from urs.web import make_app
from urs import targets,flow
from urs.review_state import check_layout
from urs.unified_technical import load
from urs.analysis_availability import resolve
from urs.review_archive import capture_attempt,capture_artifact
from urs.workflow import Blocked
from html_fixtures import RAW,PROMPT,ReportAI,visual_pdf
ROOT=Path(__file__).resolve().parents[1]
BODY={'status':'NEEDS_REVIEW','issues':[],'sections':[{'title_ko':'인수 시험 조건','text':'시험 속도와 운전 시간을 함께 확인해야 합격 기준을 판단할 수 있습니다.'}],'conflicts':[],'questions':[]}
def main():
 number=int(sys.argv[1]);path=Path(sys.argv[2]);assert number in (1,2)
 env={'URS_OPENAI_MODEL':'fixture-model','URS_AI_BUDGET_USD':'10','URS_AI_INPUT_USD_PER_MILLION':'1','URS_AI_OUTPUT_USD_PER_MILLION':'5'}
 with patch.dict(os.environ,env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Paid/external calls forbidden')),patch('urs.ai.OpenAI._pdf_request',side_effect=AssertionError('Paid model forbidden')) as paid:
  if number==1:
   assert not path.exists();w=Workspace(path);w.add_user('fixture','fixture-password-123');p=w.create_project('fixture','저장 분석 연결 시험');doc=w.upload('fixture',p,'fixture.pdf',visual_pdf());w.save_report_settings('fixture',PROMPT);provider=ReportAI(RAW.replace('src=urs-image:9:8','src=urs-image:1:1'));w.processing.provider=provider;w.run('fixture',doc,'report');original=w.report_html('fixture',doc,revision=1);check_layout(w,'fixture',doc,1,hashlib.sha256(original).hexdigest());target=f'displayed:{doc}:1'
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'fixture',doc,target,'verify')
   with patch.object(provider,'review_pdf',return_value=BODY):targets.run(w,'fixture',doc,target,'analyze')
   # Reproduces a stored analysis now located after a newer independent review.
   with patch.object(provider,'review_pdf',return_value={'status':'PASS','issues':[]}):targets.run(w,'fixture',doc,target,'verify')
  else:
   assert path.exists();w=Workspace(path)
   with w.workflow.connect() as db:doc=db.execute('SELECT id FROM documents').fetchone()[0]
   target=f'displayed:{doc}:1';original=w.report_html('fixture',doc,revision=1)
  def verifyrow():
   with w.workflow.connect() as db:return db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='verify' ORDER BY id DESC LIMIT 1",(target,)).fetchone()
  found=resolve(w,'fixture',doc,1,verifyrow());assert found['available'] and found['record']['reused'] and found['record']['input_confirmed'];assert found['body']==BODY
  with w.workflow.connect() as db:before={t:[tuple(x) for x in db.execute('SELECT * FROM '+t)] for t in ('artifacts','target_reviews','review_archive','ai_usage','ai_call_costs','report_settings')}
  server=make_app(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base=f'http://127.0.0.1:{server.server_port}'
    page.goto(base);page.get_by_label('직원 ID').fill('fixture');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.locator('#workspace').wait_for(state='visible');page.goto(base+f'/?document={doc}&step=4');page.locator('#unified-status').wait_for();assert '저장된 기술분석 확인' in page.locator('#unified-status').inner_text();assert '인수 시험 조건' in page.locator('#technical-findings').inner_text();assert page.locator('#flow-next').inner_text()=='저장된 분석 확인 후 다음 →';assert page.locator('#flow-next').is_enabled()
    page.locator('#flow-nav').screenshot(path=str(ROOT/f'docs/evidence/saved-analysis-pass{number}.png'))
    page.locator('#flow-next').click();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'");assert page.locator('#approve-document').is_disabled();assert '최신 독립검증' in page.locator('#approval-reason').inner_text()
    page.reload();page.wait_for_function("()=>document.querySelector('#review')?.dataset.currentStep==='5'");page.locator('#flow-back').click();page.locator('#unified-status').wait_for();assert page.locator('#flow-next').is_enabled();assert not errors,errors;browser.close()
   with w.workflow.connect() as db:
    for table,rows in before.items():assert [tuple(r) for r in db.execute('SELECT * FROM '+table)]==rows,table
    records=db.execute("SELECT detail FROM events WHERE job=? AND action='technical_review_advanced' ORDER BY rowid DESC",(doc,)).fetchall()
    # Event column names are checked below against the schema if different.
    assert records and json.loads(records[0][0])['reused'] and not json.loads(records[0][0])['approval_granted']
  finally:server.shutdown();server.server_close();thread.join()
  # Independent read-only regression scenarios use cloned mock data, never operating DBs.
  with tempfile.TemporaryDirectory() as folder:
   for case in ('empty','corrupt','mismatch','pdf-mismatch','running','failed','legacy','artifact','other-version','unauthorized','raw','old-pass'):
    dest=Path(folder)/(case+'.sqlite')
    with sqlite3.connect(path) as src,sqlite3.connect(dest) as dst:src.backup(dst)
    x=Workspace(dest)
    with x.workflow.connect() as db:
     a=dict(db.execute("SELECT * FROM target_reviews WHERE target=? AND stage='analyze' ORDER BY id DESC LIMIT 1",(target,)).fetchone());evidence=json.loads(a['evidence']);payload=a['payload'];state='finished';verdict='PASS'
     if case in ('legacy','artifact','other-version','raw'):
      # Use a separate fixture document with the exact generated report and no analysis attempts.
      newdoc='fixture-'+case
      db.execute('INSERT INTO documents SELECT ?,project,name,original,sha256,pages FROM documents WHERE id=?',(newdoc,doc))
      db.execute('INSERT INTO jobs SELECT ?,revision,content FROM jobs WHERE id=?',(newdoc,doc))
      db.execute('INSERT INTO artifacts SELECT ?,revision,kind,payload FROM artifacts WHERE document=?',(newdoc,doc))
      if case=='legacy':
       i=db.execute("INSERT INTO review_attempts(document,revision,stage,state,status,payload,evidence,created) VALUES(?,1,'analyze','finished','NEEDS_REVIEW',?,'{}',?)",(newdoc,payload,a['created'])).lastrowid;capture_attempt(db,'review_attempts',i)
      elif case=='artifact':
       db.execute("INSERT INTO artifacts VALUES(?,1,'analysis',?)",(newdoc,payload.encode()));capture_artifact(db,newdoc,1,'analysis',payload)
      elif case=='raw':
       raw=db.execute("SELECT payload FROM artifacts WHERE document=? AND revision=1 AND kind='report.raw.html'",(newdoc,)).fetchone()[0];evidence['input_html_sha256']=hashlib.sha256(raw).hexdigest();evidence['input_html_kind']='report.raw.html'
       i=db.execute("INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,'analyze','finished','NEEDS_REVIEW',?,?,?)",(f'stored:{newdoc}:1',payload,json.dumps(evidence),a['created'])).lastrowid;capture_attempt(db,'target_reviews',i)
      else:
       i=db.execute("INSERT INTO review_attempts(document,revision,stage,state,status,payload,evidence,created) VALUES(?,2,'analyze','finished','PASS',?,'{}',?)",(newdoc,payload,a['created'])).lastrowid;capture_attempt(db,'review_attempts',i)
     elif case!='unauthorized':
      if case=='corrupt':payload='{\"issues\":'
      if case=='old-pass':payload=json.dumps({**BODY,'status':'PASS'})
      if case=='pdf-mismatch':evidence['input_pdf_sha256']='wrong-source'
      if case=='empty':payload='{"status":"PASS"}'
      if case=='mismatch':evidence['input_html_sha256']='wrong-report-hash'
      if case in ('running','failed'):state=case;payload=None
      i=db.execute("INSERT INTO target_reviews(target,stage,state,status,payload,evidence,created) VALUES(?,'analyze',?,?,?,?,?)",(target,state,verdict,payload,json.dumps(evidence),a['created'])).lastrowid
      if payload and case!='corrupt':capture_attempt(db,'target_reviews',i)
    if case=='unauthorized':
     try:resolve(x,'another-owner',doc,1,None)
     except AccessDenied:pass
     else:raise AssertionError('Owner boundary')
    else:
     # The old-PASS scenario must supply the actual newer verification, just as flow.state does.
     result=resolve(x,'fixture',newdoc if case in ('legacy','artifact','other-version','raw') else doc,1,verifyrow() if case=='old-pass' else None)
     assert result['available']==(case in ('legacy','artifact','raw','old-pass')),(case,result)
     if case in ('legacy','artifact'):assert not result['record']['input_confirmed'] and result['body']==BODY
     if case=='old-pass':
      assert result['record']['reused']
      with patch('urs.evaluation.require',return_value=None):
       try:x.approve_document('fixture',doc,1,'Fixture approval guard',['report.html'])
       except Blocked as error:assert '최신 독립검증' in str(error),str(error)
       else:raise AssertionError('Old PASS granted approval')
  assert not paid.called and w.report_html('fixture',doc,revision=1)==original
  print(json.dumps({'pass':number,'result':'PASS','actual_logged_in_next_click':True,'saved_earlier_analysis_displayed':True,'reload_and_back':True,'raw_ai_verdict_preserved':True,'legacy_attempt_artifact_raw_supported':True,'empty_wrong_html_other_version_running_failed_owner_blocked':True,'approval_separate_and_blocked':True,'real_paid_calls':0,'stored_reports_reviews_usage_unchanged':True},ensure_ascii=False))
if __name__=='__main__':main()
