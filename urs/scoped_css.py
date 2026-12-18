"""Server-derived DOM scope and strict append-only CSS repair boundary."""
import re
import sys
from pathlib import Path
if __name__=='__main__':sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from html.parser import HTMLParser
from urs.css_only import STYLE,unchanged_outside_styles
from urs.layout_refinement import sha
from urs.workflow import Blocked

class Targets(HTMLParser):
 def __init__(self,text):
  super().__init__(convert_charrefs=True);self.stack=[];self.roots={};self.items=[];self.nodes=[];self.feed(text)
 def handle_starttag(self,tag,attrs):
  if not re.fullmatch(r'[a-z][a-z0-9-]*',tag):raise Blocked('이 HTML 요소는 안전한 부분 선택을 지원하지 않습니다.')
  attrs=dict(attrs);counts=self.stack[-1]['counts'] if self.stack else self.roots;counts[tag]=counts.get(tag,0)+1
  parent=self.stack[-1] if self.stack else None
  path=(parent['selector']+' > ' if parent else '')+f'{tag}:nth-of-type({counts[tag]})'
  page=attrs.get('data-urs-page') or (parent['page'] if parent else None)
  node={'selector':path,'page':page,'page_root':bool(attrs.get('data-urs-page')),'tag':tag,'counts':{},'text':attrs.get('alt',attrs.get('title',''))}
  self.nodes.append(node)
  if page and (attrs.get('data-urs-page') or tag in ('figure','img','table','p','h1','h2','h3','ul','ol')):
   self.items.append(node)
  if tag not in ('img','br','hr','input','meta','link','source','area','base','embed','wbr'):self.stack.append(node)
 def handle_endtag(self,tag):
  for i in range(len(self.stack)-1,-1,-1):
   if self.stack[i]['selector'].split(' > ')[-1].startswith(tag+':'):
    del self.stack[i:];break
 def handle_data(self,data):
  for node in self.stack:node['text']=(node['text']+data)[:120]

def choices(html):
 names={'section':'쪽 전체','article':'쪽 전체','div':'쪽 전체','figure':'그림과 설명','img':'그림','table':'표','p':'문단','h1':'제목','h2':'제목','h3':'제목','ul':'목록','ol':'목록'}
 return [{'id':sha(n['selector']),'selector':n['selector'],'page':n['page'],'label':f"원문 {n['page']}쪽 · {names.get(n['selector'].split(' > ')[-1].split(':')[0],'쪽 전체')} · "+' '.join(n['text'].split())[:65]} for n in Targets(html).items]

def context(workspace,owner,document):
 workspace.original(owner,document);selected=workspace.report_availability(owner,document)['selected']
 if not selected:raise Blocked('열 수 있는 저장 보고서가 없습니다.')
 from urs.saved_reports import read_final
 with workspace.workflow.connect() as db:html,_=read_final(db,document,selected['revision'])
 from urs.review_css import context as review_context
 findings=review_context(workspace,owner,document,selected['revision'],html.decode())
 return {'review':findings,'document':document,'revision':selected['revision'],'sha256':sha(html),'targets':choices(html.decode())}

def resolve(html,scope,workspace=None,owner=None,document=None,revision=None):
 if not isinstance(scope,dict) or scope.get('sha256')!=sha(html):raise Blocked('보고서가 변경됐습니다. 다시 열어 수정 대상을 선택하세요.')
 if 'custom_pages' in scope:
  pages=scope['custom_pages']
  if not isinstance(pages,list) or not pages or not all(type(p) is int and p>0 for p in pages) or len(pages)!=len(set(pages)):raise Blocked('캡처 요청으로 수정할 원문 쪽을 선택하세요. 여러 쪽을 선택할 수 있습니다.')
  from urs.review_css import scopes
  mapped=scopes(html.decode(),{'pages':pages})
  return {'selector':mapped['roots'][0]['selector'],'page':mapped['roots'][0]['page'],'roots':mapped['roots'],'allowed_selectors':mapped['allowed_selectors'],'employee_capture_request':True}
 if 'review_selection' in scope:
  from urs.review_css import resolve as resolve_review
  return resolve_review(workspace,owner,document,revision,html.decode(),scope['review_selection'])
 target=next((t for t in choices(html.decode()) if t['id']==scope.get('id')),None)
 if not target:raise Blocked('수정할 요소를 확인할 수 없습니다.')
 target['allowed_selectors']=[n['selector'] for n in Targets(html.decode()).nodes if n['selector']==target['selector'] or n['selector'].startswith(target['selector']+' > ')]
 return target

INSTRUCTION='''선택한 요소와 그 안쪽의 CSS 문제만 수정하세요. 전체 HTML을 반환하되 기존 바이트를 모두 유지하고 기존 <style> 하나의 마지막에 필요한 CSS 규칙만 덧붙이세요. 기존 CSS 수정·삭제, 선택 영역 밖의 선택자, @규칙, HTML·본문·그림 주소 변경은 금지합니다. 주어진 allowed_selectors 목록의 선택자만 정확히 사용하세요. 각 규칙은 선택자 하나만 사용하고 주석은 넣지 마세요. A4 크기와 사진 비율을 보존하고 내용 숨김·자르기 없이 요청한 문제만 해결하세요. 문제가 없는 부분을 새로 디자인하지 마세요.'''

def validate(before,after,target):
 if not unchanged_outside_styles(before,after):raise Blocked('부분 CSS 수정 거절: HTML 본문 또는 구조가 변경됐습니다.')
 additions=[]
 for a,b in zip(STYLE.finditer(before),STYLE.finditer(after)):
  old,new=a.group(2),b.group(2)
  if old==new:continue
  if not new.startswith(old):raise Blocked('부분 CSS 수정 거절: 기존 CSS를 변경했습니다.')
  additions.append(new[len(old):].strip())
 if len(additions)!=1:raise Blocked('부분 CSS 수정 거절: 기존 style 하나에 수정 규칙만 추가해야 합니다.')
 rules=list(re.finditer(r'([^{}]+)\{([^{}]+)\}',additions[0],re.S));end=0
 allowed_selectors=set(target.get('allowed_selectors',[target['selector']]))
 allowed={'color','background-color','border','border-width','border-style','border-color','border-radius','font-family','font-weight','letter-spacing','word-spacing','white-space','overflow-wrap','word-break','display','visibility','opacity','width','height','min-width','min-height','max-width','max-height','margin','margin-top','margin-bottom','margin-left','margin-right','padding','padding-top','padding-bottom','padding-left','padding-right','font-size','line-height','gap','row-gap','column-gap','object-fit','text-align','vertical-align','box-sizing','overflow','overflow-x','overflow-y','position','top','bottom','left','right','align-items','justify-content','flex-direction','flex-wrap','grid-template-columns'}
 if not rules:raise Blocked('부분 CSS 수정 규칙이 없습니다.')
 for match in rules:
  if additions[0][end:match.start()].strip() or match[1].strip() not in allowed_selectors:raise Blocked('부분 CSS 수정 거절: 선택 범위 밖의 CSS가 포함됐습니다.')
  end=match.end()
  for declaration in match[2].split(';'):
   if not declaration.strip():continue
   if ':' not in declaration:raise Blocked('부분 CSS 선언을 확인할 수 없습니다.')
   key,value=map(str.strip,declaration.split(':',1))
   if key not in allowed or re.search(r'[/@<>\\]|url\s*\(|var\s*\(',value,re.I) or not value:raise Blocked('부분 CSS 수정 거절: 허용되지 않은 선언입니다.')
   if key=='position' and value.replace('!important','').strip() in ('fixed','absolute'):raise Blocked('부분 CSS 수정 거절: 페이지 밖 배치는 허용하지 않습니다.')
 if additions[0][end:].strip():raise Blocked('부분 CSS 수정 거절: 허용되지 않은 CSS 구문입니다.')
 return True


def verify_dom(before,after,target):
 """Resolve against the browser DOM, and reject effects on unselected pages."""
 import subprocess,sys,json
 from pathlib import Path
 process=subprocess.run([sys.executable,str(Path(__file__).resolve())],input=json.dumps({'before':before,'after':after,'roots':target.get('roots',[{'selector':target['selector'],'page':target['page']}])}).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=50)
 if process.returncode or process.stdout.strip()!=b'PASS':raise Blocked('부분 CSS 수정 거절: 선택 요소 또는 다른 쪽의 배치를 안전하게 확인하지 못했습니다.')

def worker():
 import json,sys,shutil
 from playwright.sync_api import sync_playwright
 data=json.load(sys.stdin)
 with sync_playwright() as p:
  executable=shutil.which('chromium') or shutil.which('chromium-browser')
  browser=p.chromium.launch(**({'executable_path':executable} if executable else {}),args=['--no-sandbox','--disable-dev-shm-usage'])
  context=browser.new_context(java_script_enabled=False,service_workers='block');context.route('**/*',lambda r:r.abort());page=context.new_page();snapshots=[]
  for name in ('before','after'):
   page.set_content(data[name],wait_until='load');page.wait_for_function('()=>[...document.images].every(i=>i.complete)');page.evaluate('()=>document.fonts.ready')
   snapshots.append(page.evaluate("""(scope)=>{for(const root of scope.roots){const matches=document.querySelectorAll(root.selector);if(matches.length!==1||matches[0].closest('[data-urs-page]')?.getAttribute('data-urs-page')!==root.page)throw new Error('scope');}const selected=new Set(scope.roots.map(r=>r.page));return [...document.querySelectorAll('[data-urs-page]')].filter(p=>!selected.has(p.getAttribute('data-urs-page'))).map(p=>[...p.querySelectorAll('*'),p].map(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return {width:r.width,height:r.height,css:[...s].map(k=>[k,s.getPropertyValue(k)])};}));}""",data))
  browser.close()
  if snapshots[0]!=snapshots[1]:raise ValueError('other pages changed')
  print('PASS')

if __name__=='__main__':
 import sys
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
 worker()
