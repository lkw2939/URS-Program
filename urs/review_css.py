"""Read saved findings, bind employee selection to its immutable review, never invent evidence."""
import json,re
from urs.workflow import Blocked
from urs.layout_refinement import sha


def eligible(item):
 if item.get('text_integrity') or item.get('customer_confirmation'):return False
 if item['kind']=='layout':return True
 text=' '.join(item.get(k,'') for k in ('category','title','problem','how'))
 return item['kind']=='program' and bool(re.search(r'css|layout|image_visibility|render|배치|여백|겹|잘림|숨김|글자|폰트|표시 크기|display\s*:',text,re.I))


def action(item):
 if eligible(item):return {'kind':'css','label':'CSS 수정'}
 if item.get('customer_confirmation'):return {'kind':'customer','label':'고객 질문 확인'}
 if item['kind'] in ('error','review') or item.get('text_integrity'):return {'kind':'text','label':'문구 확인·수정'}
 return {'kind':'program','label':'프로그램 점검'}


def review(workspace,owner,document,revision):
 from urs.review_state import assessment
 from urs.review_results import load
 source=assessment(workspace,owner,document,revision).get('source')
 if not source:return None
 try:data=load(workspace,owner,document,source['target'],source['attempt'])
 except Blocked:return None
 if not data['can_edit']:return None
 with workspace.workflow.connect() as db:
  row=db.execute("SELECT payload FROM target_reviews WHERE id=? AND target=? AND stage='verify' AND state='finished'",(source['attempt'],source['target'])).fetchone()
 if not row or not row['payload']:return None
 payload=row['payload'];body=json.loads(payload)
 return {'target':source['target'],'attempt':source['attempt'],'revision':source['revision'],'payload_sha256':sha(payload),'issues':[{**i,'css_eligible':eligible(i),'action':action(i),'record':body['issues'][int(i['id'])]} for i in data['issues'] if not i.get('customer_confirmation')]}


def scopes(html,item,page_override=None):
 from urs.scoped_css import Targets
 nodes=Targets(html).nodes;pages=item.get('pages') or ([item['page']] if item.get('page') else [])
 if page_override is not None:
  if pages:raise Blocked('검증 기록에 쪽수가 있는 항목의 범위를 임의로 바꿀 수 없습니다.')
  if type(page_override) is not int or page_override<1:raise Blocked('수정할 원문 쪽을 선택하세요.')
  pages=[page_override]
 mode='recorded_pages';image_nodes=[]
 if not pages:
  text=' '.join(item.get(k,'') for k in ('category','title','problem','how'))
  if re.search(r'image|사진|그림|도면|urs-(?:review-)?image|PDF.js',text,re.I):
   image_nodes=[n for n in nodes if n['tag']=='img' and n['page']];pages=sorted({int(n['page']) for n in image_nodes});mode='actual_image_regions'
  if not pages:return {'ready':False,'reason':'기록에 쪽수가 없습니다. 수정할 쪽을 선택하세요.','pages':[],'roots':[],'allowed_selectors':[]}
 roots=[];allowed=[]
 for page in sorted(set(pages)):
  matches=[n for n in nodes if n['page_root'] and n['page']==str(page)]
  if len(matches)!=1:raise Blocked(f'원문 {page}쪽의 HTML 구역을 하나로 확인할 수 없습니다.')
  root=matches[0];roots.append({'selector':root['selector'],'page':str(page)})
  for node in nodes:
   path=node['selector']
   if path!=root['selector'] and not path.startswith(root['selector']+' > '):continue
   if mode!='actual_image_regions' or any(i['selector']==path or i['selector'].startswith(path+' > ') or (node['tag']=='figcaption' and i['selector'].rsplit(' > ',1)[0]==path.rsplit(' > ',1)[0]) for i in image_nodes):allowed.append(path)
 return {'ready':True,'pages':sorted(set(pages)),'roots':roots,'allowed_selectors':sorted(set(allowed)),'mode':mode,'reason':''}


def context(workspace,owner,document,revision,html):
 current=review(workspace,owner,document,revision)
 if not current:return None
 out={k:v for k,v in current.items() if k!='issues'};out['issues']=[]
 for item in current['issues']:
  if not item['css_eligible']:
   out['issues'].append({k:v for k,v in item.items() if k!='record'}|{'scope':None});continue
  try:mapped=scopes(html,item)
  except Blocked as error:mapped={'ready':False,'reason':str(error),'pages':[]}
  out['issues'].append({k:v for k,v in item.items() if k!='record'}|{'scope':{k:mapped.get(k) for k in ('ready','pages','reason','mode')}})
 return out


def resolve(workspace,owner,document,revision,html,selection):
 if not isinstance(selection,dict):raise Blocked('검증 항목 선택을 확인하세요.')
 current=review(workspace,owner,document,revision)
 if not current or any(selection.get(k)!=current[k] for k in ('target','attempt','payload_sha256')):raise Blocked('검증 결과가 변경됐습니다. 현재 결과를 다시 열어 항목을 선택하세요.')
 ids=selection.get('issue_ids');overrides=selection.get('page_overrides',{})
 if not isinstance(ids,list) or not ids or len(ids)!=len(set(map(str,ids))) or not all(isinstance(i,str) for i in ids) or not isinstance(overrides,dict) or set(overrides)-set(ids):raise Blocked('수정할 검증 항목을 체크하세요.')
 entries={i['id']:i for i in current['issues'] if i['css_eligible']}
 if any(i not in entries for i in ids):raise Blocked('CSS로 수정할 수 없는 항목이거나 검증 결과에 없는 항목입니다.')
 roots=[];allowed=set();selected=[]
 for ident in ids:
  item=entries[ident];mapped=scopes(html,item,overrides.get(ident))
  if not mapped['ready']:raise Blocked(mapped['reason'])
  roots.extend(mapped['roots']);allowed.update(mapped['allowed_selectors']);selected.append({'issue_id':ident,'record':item['record'],'recorded_pages':item['pages'],'scope_pages':mapped['pages'],'scope_mode':mapped['mode']})
 roots=list({r['selector']:r for r in roots}.values())
 return {'selector':roots[0]['selector'],'page':roots[0]['page'],'roots':roots,'allowed_selectors':sorted(allowed),'review_selection':{**{k:current[k] for k in ('target','attempt','revision','payload_sha256')},'issue_ids':ids,'findings':selected}}
