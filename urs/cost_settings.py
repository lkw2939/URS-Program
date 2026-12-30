"""Administrator-owned, model-bound pricing; historical candidates require explicit save.

Only four non-secret numeric fields are read from the process. No key/credential
inspection, token counting, inferred prices, report rewrites or paid calls.
"""
import json,math,os,time
from urs.costing import CostError

FIELDS={
 'cap_usd':('URS_AI_BUDGET_USD','1회 실행 한도'),
 'input_rate':('URS_AI_INPUT_USD_PER_MILLION','입력 단가'),
 'output_rate':('URS_AI_OUTPUT_USD_PER_MILLION','출력 단가'),
 'cached_input_rate':('URS_AI_CACHED_INPUT_USD_PER_MILLION','캐시 단가'),
}

def validate(pricing):
 if not isinstance(pricing,dict) or set(pricing)!=set(FIELDS):raise CostError('비용 한도·입력·출력·선택 캐시 단가를 확인하세요.')
 result={};issues=[]
 for name,(_,label) in FIELDS.items():
  raw=pricing[name]
  if name=='cached_input_rate' and (raw is None or raw==''):result[name]=None;continue
  try:
   if isinstance(raw,bool) or not isinstance(raw,(str,int,float)):raise ValueError()
   v=float(raw)
   if not math.isfinite(v) or (v<0 if name=='cached_input_rate' else v<=0):raise ValueError()
   result[name]=v
  except (ValueError,OverflowError):issues.append(label)
 if issues:raise CostError('비용 설정 확인 필요: '+', '.join(issues)+'. 관리자가 홈 → AI·프롬프트 설정 → 비용 설정에서 확인·저장하세요. 유료 호출하지 않았습니다.')
 return result

def environment_pricing():
 return validate({name:os.environ.get(key,'').strip() for name,(key,_) in FIELDS.items()})

def _owner(db):
 exists=db.execute("SELECT 1 FROM sqlite_master WHERE name='account_admin'").fetchone()
 row=db.execute('SELECT username FROM account_admin WHERE singleton=1').fetchone() if exists else None
 return row['username'] if row else None

def _stored(db,owner,model):
 exists=db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_pricing_settings'").fetchone()
 if not exists or owner is None:return None,0,False
 version=db.execute('SELECT COALESCE(MAX(version),0) FROM ai_pricing_settings WHERE owner=?',(owner,)).fetchone()[0]
 row=db.execute('SELECT * FROM ai_pricing_settings WHERE owner=? AND model=? ORDER BY version DESC LIMIT 1',(owner,model)).fetchone()
 return row,version,bool(version)

def _current_model(workflow):
 from urs.ai_settings import effective
 return effective(workflow)['model']

def selected(workflow,model=None):
 model=_current_model(workflow) if model is None else model
 with workflow.connect() as db:row,_,has_web=_stored(db,_owner(db),model)
 if row:return validate(json.loads(row['payload']))
 if has_web:raise CostError('현재 모델의 비용 설정이 없습니다. 관리자가 홈 → AI·프롬프트 설정 → 비용 설정을 저장하세요. 다른 모델 단가는 자동 적용하지 않습니다.')
 return environment_pricing()

def _candidate(db,model):
 if not model or not db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_call_costs'").fetchone():return None
 for row in db.execute('SELECT c.call_id,c.payload FROM ai_call_costs c JOIN ai_usage u ON u.id=c.call_id WHERE u.model=? ORDER BY c.call_id DESC',(model,)):
  try:
   quote=json.loads(row['payload']).get('quote',{})
   if quote.get('model')!=model:continue
   pricing=validate(quote.get('pricing'))
  except (ValueError,TypeError,AttributeError):continue
  return {'model':model,'pricing':pricing,'call_id':row['call_id'],'note':'같은 모델의 과거 요청 당시 설정입니다. 현재 공식 단가·계정 잔액 확인값이 아닙니다. 확인 후 저장해야 적용됩니다.'}
 return None

def status(workspace,actor):
 from urs.account_admin import allowed_db
 from urs.workspace import AccessDenied
 with workspace.workflow.connect() as db:
  if not allowed_db(db,actor):raise AccessDenied('비용 설정은 관리자만 조회·변경할 수 있습니다.')
 model=_current_model(workspace.workflow)
 with workspace.workflow.connect() as db:
  if not allowed_db(db,actor):raise AccessDenied('비용 설정 권한이 변경되었습니다.')
  row,version,_=_stored(db,actor,model);candidate=_candidate(db,model)
 try:
  pricing=selected(workspace.workflow,model);state='READY';issue=''
 except CostError as exc:pricing=None;state='MISSING';issue=str(exc)
 return {'model':model,'status':state,'pricing':pricing,'source':'web' if row else 'server_environment','version':version,'candidate':candidate,'issue':issue,'paid_calls':0}

def save(workspace,actor,body):
 from urs.account_admin import allowed_db
 from urs.ai_settings import validate as ai_validate,environment
 from urs.workspace import AccessDenied
 from urs.workflow import Blocked
 # Authorization precedes payload validation and is repeated inside the write.
 with workspace.workflow.connect() as db:
  if not allowed_db(db,actor):raise AccessDenied('비용 설정은 관리자만 변경할 수 있습니다.')
 if not isinstance(body,dict) or set(body)!={'model','pricing','version'} or type(body['version']) is not int:raise CostError('비용 설정 저장 자료를 확인하세요.')
 pricing=validate(body['pricing'])
 with workspace.workflow.connect() as db:
  if not allowed_db(db,actor):raise AccessDenied('비용 설정 권한이 변경되었습니다.')
  ai=db.execute('SELECT payload FROM ai_settings WHERE owner=? ORDER BY version DESC LIMIT 1',(actor,)).fetchone()
  current=(ai_validate(json.loads(ai['payload'])) if ai else environment())['model']
  if not current or body['model']!=current:raise Blocked('모델 설정이 바뀌었습니다. 화면을 새로 열어 해당 모델의 단가를 확인하세요.')
  row,version,_=_stored(db,actor,current)
  if body['version']!=version:raise Blocked('다른 창에서 비용 설정이 바뀌었습니다. 새로고침 후 확인하세요.')
  if row is None or validate(json.loads(row['payload']))!=pricing:
   db.execute('INSERT INTO ai_pricing_settings VALUES(?,?,?,?,?)',(actor,version+1,current,json.dumps(pricing),time.time()))
 return status(workspace,actor)
