"""Explicit administrator-only model metadata check. No inference or customer data."""
import json,os,urllib.request,urllib.error
from urllib.parse import quote
from urs.account_admin import allowed
from urs.workspace import AccessDenied
from urs.ai_settings import effective

def check(workspace,actor):
 if not allowed(workspace,actor):raise AccessDenied('API 연결 확인은 관리자만 실행할 수 있습니다.')
 model=effective(workspace.workflow,owner=actor)['model']
 base={'model':model,'generation_tested':False,'paid_generation_calls':0}
 key=os.environ.get('URS_OPENAI_API_KEY') or os.environ.get('OPENAI_API_KEY')
 if not key:return {**base,'status':'MISSING_KEY','message':'현재 서버가 API 키를 읽지 못했습니다. 기존 .env 위치와 서버 재시작 반영을 확인해야 합니다.'}
 if not model:return {**base,'status':'MISSING_MODEL','message':'먼저 사용할 API 모델 ID를 저장하세요.'}
 request=urllib.request.Request('https://api.openai.com/v1/models/'+quote(model,safe=''),headers={'Authorization':'Bearer '+key},method='GET')
 try:
  with urllib.request.urlopen(request,timeout=15) as response:data=json.load(response)
  if not isinstance(data,dict) or data.get('id')!=model:raise ValueError()
  return {**base,'status':'CONNECTED','message':'API 인증·선택 모델 조회 성공. 보고서 생성·잔액·추론 설정 지원 여부는 검사하지 않았습니다.'}
 except urllib.error.HTTPError as error:
  status={401:('AUTH_REJECTED','API 인증이 거절됐습니다. 키의 유효성을 계정에서 확인해야 합니다.'),403:('PERMISSION_DENIED','선택 모델 조회 권한이 없습니다. 생성 가능 여부는 미확인입니다.'),404:('MODEL_UNAVAILABLE','선택 모델을 조회할 수 없습니다. 모델 ID와 접근 권한을 확인하세요.'),429:('RATE_LIMITED','API 요청 제한으로 연결 확인을 완료하지 못했습니다. 잔액 부족으로 단정하지 않습니다.')}
  state,message=status.get(error.code,('PROVIDER_ERROR','OpenAI 모델 조회 오류로 연결 확인을 완료하지 못했습니다.'))
  error.close();return {**base,'status':state,'message':message}
 except Exception:return {**base,'status':'UNCONFIRMED','message':'네트워크 또는 응답 오류로 API 연결을 확인하지 못했습니다. 자동 재시도하지 않습니다.'}
