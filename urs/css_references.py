"""Employee screenshots are private CSS reference inputs, never report illustrations."""
import base64,io,re,warnings
from PIL import Image
from urs.workflow import Blocked
from urs.layout_refinement import sha
MAX_COUNT=3
MAX_FILE=5*1024*1024
MAX_TOTAL=10*1024*1024
MAX_PIXELS=16_000_000
FORMATS={'PNG':('png','image/png'),'JPEG':('jpg','image/jpeg'),'WEBP':('webp','image/webp')}

def validate(items):
 if items is None:return []
 if not isinstance(items,list) or len(items)>MAX_COUNT:raise Blocked('참고 캡처는 최대 3장까지 첨부하세요.')
 result=[];total=0
 for index,item in enumerate(items,1):
  if not isinstance(item,dict) or not isinstance(item.get('data_url'),str) or not isinstance(item.get('name',''),str):raise Blocked('참고 캡처 형식을 확인하세요.')
  url=item['data_url']
  if len(url)>MAX_FILE*4//3+100:raise Blocked('참고 캡처는 한 장당 5MB 이하로 첨부하세요.')
  match=re.fullmatch(r'data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)',url)
  if not match:raise Blocked('PNG·JPG·WebP 화면 캡처만 첨부할 수 있습니다.')
  try:
   raw=base64.b64decode(match[2],validate=True)
   if not raw or len(raw)>MAX_FILE:raise ValueError()
   with warnings.catch_warnings():
    warnings.simplefilter('error',Image.DecompressionBombWarning)
    with Image.open(io.BytesIO(raw)) as picture:
     if picture.format not in FORMATS or picture.width*picture.height>MAX_PIXELS or getattr(picture,'n_frames',1)!=1:raise ValueError()
     extension,mime=FORMATS[picture.format]
     if mime!=match[1]:raise ValueError()
     width,height=picture.size;picture.verify()
    with Image.open(io.BytesIO(raw)) as picture:picture.load()
  except Exception:raise Blocked('참고 캡처를 읽을 수 없습니다. 1,600만 화소 이하의 정상 PNG·JPG·WebP 파일을 선택하세요.') from None
  total+=len(raw)
  if total>MAX_TOTAL:raise Blocked('참고 캡처 전체 용량은 10MB 이하로 첨부하세요.')
  name=re.sub(r'[\x00-\x1f\x7f]',' ',item.get('name','').replace('\\','/').rsplit('/',1)[-1]).strip()[:100] or f'참고 캡처 {index}'
  result.append({'name':name,'image_url':url,'sha256':sha(raw),'bytes':len(raw),'width':width,'height':height,'extension':extension,'employee_reference':True,'page':f'직원 참고 캡처 {index}'})
 return result

def receipt(items,pages):
 return [{k:item[k] for k in ('name','sha256','bytes','width','height','extension')}|{'scope_pages':pages,'role':'employee_css_reference_not_report_image'} for item in items]
