"""Non-destructive, source-bound highlights for customer questions in Korean HTML copies."""
import re,json
from html import escape
from urs.review_results import TextRanges,decoded_map,locate_text

UNITS={'시간':r'(?:시간|hours?|hrs?)','hours':r'(?:시간|hours?|hrs?)','hour':r'(?:시간|hours?|hrs?)','hr':r'(?:시간|hours?|hrs?)','hrs':r'(?:시간|hours?|hrs?)','주':r'(?:주|weeks?)','week':r'(?:주|weeks?)','weeks':r'(?:주|weeks?)','인치':r'(?:인치|inch|inches)','inch':r'(?:인치|inch|inches)','inches':r'(?:인치|inch|inches)','개':r'개','%':r'%','mm':r'mm','cm':r'cm','m':r'm'}
STYLE='''<style id="urs-question-style">
.urs-q-mark{background:#fff264!important;color:inherit!important;padding:0!important;border:0!important;box-shadow:0 1px 0 #e0c600}
.urs-q-marker{position:absolute;display:inline-block;width:0;transform:translateY(-.4em);font:9px/1 Arial,sans-serif;color:#6b5c00!important;white-space:nowrap}
.urs-q-note{display:none;position:absolute;width:220px;box-sizing:border-box;padding:8px 10px;border:1px solid #dfd391;background:#fffde8;color:#3d4854;font:11px/1.5 Arial,sans-serif;z-index:5;border-radius:4px;overflow-wrap:anywhere}
.urs-q-note a{color:#5e5909;font-weight:bold}.urs-q-banner{font:13px/1.6 Arial,sans-serif;padding:10px 16px;background:#fffde8;color:#304452;border:1px solid #e5d58b;margin:12px}.urs-q-banner a{color:#285f80}.urs-q-note-title{display:none}
@media print{.urs-q-banner{display:none}.urs-q-note{display:block!important;position:static!important;left:auto!important;top:auto!important;width:auto;margin:8px 0;break-inside:avoid}.urs-q-note-title{display:block}.urs-q-mark{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
</style>'''
SCRIPT='''<script id="urs-question-positioner">(()=>{const data=JSON.parse(document.getElementById('urs-question-note-data').textContent);function place(){const rows=[];for(const entry of data){const note=document.getElementById(entry.note),mark=entry.anchor?document.getElementById(entry.anchor):null,page=mark?.closest('[data-urs-page],[data-page]')||document.querySelector('[data-urs-page="'+entry.page+'"],[data-page="'+entry.page+'"],#page-'+entry.page+',#page'+entry.page+',#p'+entry.page);if(!note||!page)continue;const r=page.getBoundingClientRect(),m=mark?.getBoundingClientRect();note.style.display='block';note.style.left=(r.right+scrollX+12)+'px';rows.push({note,top:(m?.top??r.top)+scrollY});}rows.sort((a,b)=>a.top-b.top);let bottom=0;for(const row of rows){const y=Math.max(row.top,bottom+8);row.note.style.top=y+'px';bottom=y+row.note.offsetHeight;}}addEventListener('load',place);addEventListener('resize',place);if(document.fonts)document.fonts.ready.then(place);if(window.ResizeObserver){const observer=new ResizeObserver(place);document.querySelectorAll('[data-urs-page],[data-page]').forEach(e=>observer.observe(e));}requestAnimationFrame(place);})();</script>'''


def anchors(q):
 text=' '.join([q['title'],q['question'],q.get('reason',''),q.get('source_en','')]+[r.get('source_en',r.get('quote','')) for r in q.get('evidence',[]) if isinstance(r,dict)])
 result=[];seen=set()
 for m in re.finditer(r'(?<![A-Za-z0-9_.])(\d+(?:\.\d+)*)\s*(mm|cm|m|hours?|hrs?|weeks?|inches|inch|시간|인치|주|개|%)(?![A-Za-z0-9])',text):
  value,unit=m.groups();key=(value,UNITS[unit])
  if key not in seen:seen.add(key);result.append((m.group().strip(),r'(?<![A-Za-z0-9_.])'+re.escape(value)+r'\s*'+UNITS[unit]+r'(?![A-Za-z0-9])'))
 for m in re.finditer(r'(?<![A-Za-z0-9])(?:PL[dDeE]|SAT|OEE|xxx|\d+\.\d+\.\d+)(?![A-Za-z0-9])',text,re.I):
  value=m.group();key=value.lower()
  if key not in seen:seen.add(key);result.append((value,r'(?<![A-Za-z0-9])'+re.escape(value)+r'(?![A-Za-z0-9])'))
 return result

def _chunks(spans):
 out=[]
 for start,end in spans:
  if out and start<=out[-1][1]:out[-1]=(out[-1][0],max(end,out[-1][1]))
  else:out.append((start,end))
 return out

def build(data):
 original=data['html'].decode();ranges=TextRanges(original).ranges;hits=[];locations={}
 for q in data['questions']:
  matched=[];missing=[];methods=set();ambiguous=[]
  for page in q['pages']:
   quote=q.get('report_quote_ko','');quotes=locate_text(original,quote,page,ranges=ranges,collapse_space=True) if quote else []
   spans=[]
   if len(quotes)==1:spans=quotes[0];methods.add('exact_report_quote')
   elif len(quotes)>1:ambiguous.append(page)
   else:
    for literal,pattern in anchors(q):
     candidates=[]
     for start,end,n in ranges:
      if n!=page:continue
      value,mapping=decoded_map(original[start:end])
      for m in re.finditer(pattern,value,re.I):candidates.append([(start+a,start+b) for a,b in mapping[m.start():m.end()]])
     if len(candidates)==1:spans+=candidates[0];methods.add('unique_literal_on_recorded_page')
     elif len(candidates)>1:ambiguous.append(page)
   if spans:
    matched.append(page)
    for start,end in _chunks(sorted(set(spans))):hits.append({'start':start,'end':end,'questions':{q['id']},'page':page})
   else:missing.append(page)
  locations[q['id']]={'matched_pages':matched,'unlocated_pages':missing,'methods':sorted(methods),'ambiguous_pages':sorted(set(ambiguous)),'page_unknown':not bool(q['pages'])}
 # Merge overlapping text ranges without moving any original markup or string.
 merged=[]
 for hit in sorted(hits,key=lambda h:(h['start'],h['end'])):
  if merged and hit['start']<merged[-1]['end']:
   merged[-1]['end']=max(merged[-1]['end'],hit['end']);merged[-1]['questions']|=hit['questions']
  else:merged.append(hit)
 anchors_by_page={};changes=[]
 for index,hit in enumerate(merged,1):
  ident='urs-customer-mark-'+str(index);ids=sorted(hit['questions'],key=lambda x:int(x[1:]));label='·'.join(ids)
  new_ids=[qid for qid in ids if (qid,hit['page']) not in anchors_by_page]
  for qid in ids:anchors_by_page.setdefault((qid,hit['page']),ident)
  marker=('<sup class="urs-q-marker" data-urs-question-owned="yes">'+'·'.join(new_ids)+'</sup>') if new_ids else ''
  replacement='<mark class="urs-q-mark" id="'+ident+'" data-question="'+escape(label,quote=True)+'">'+original[hit['start']:hit['end']]+'</mark>'+marker
  changes.append((hit['start'],hit['end'],replacement))
 marked=original
 for start,end,value in reversed(changes):marked=marked[:start]+value+marked[end:]
 notes=[];positions=[]
 for q in data['questions']:
  for page in q['pages']:
   ident='urs-customer-note-'+q['id']+'-'+str(page);anchor=anchors_by_page.get((q['id'],page));reason=q['reason'] or '질문 사유가 저장돼 있지 않습니다.'
   note='<aside class="urs-q-note" id="'+ident+'" data-urs-question-owned="yes"><a href="'+('#'+anchor if anchor else '#')+'">'+q['id']+'</a> · '+escape(reason)
   if anchor and locations[q['id']]['methods']==['unique_literal_on_recorded_page']:note+='<br><small>기록 수치·용어의 일치 표시입니다. 문맥을 확인하세요.</small>'
   if not anchor:note+='<br><small>해당 쪽의 문장 위치는 확인하지 못했습니다.</small>'
   note+='</aside>';notes.append(note);positions.append({'note':ident,'anchor':anchor,'page':page})
 count=sum(bool(v['matched_pages']) for v in locations.values());doc=escape(data['document'],quote=True)
 banner='<div class="urs-q-banner" data-urs-question-owned="yes">고객 확인 표시본 · 보고서 버전 '+str(data['revision'])+' · 문구 위치 확인 '+str(count)+'/'+str(len(data['questions']))+'개 · 질문·사유는 고객 질문 문서 탭에서 확인하세요. 저장 원본은 보존됩니다.</div>'
 head=list(re.finditer(r'</head\s*>',marked,re.I))
 if head:marked=marked[:head[-1].start()]+STYLE+'<meta name="urs-customer-source" content="'+data['question_fingerprint']+'">'+marked[head[-1].start():]
 else:marked=STYLE+marked
 body=re.search(r'<body\b[^>]*>',marked,re.I)
 if body:marked=marked[:body.end()]+banner+marked[body.end():]
 else:marked=banner+marked
 data_json=json.dumps(positions,ensure_ascii=False).replace('<','\\u003c')
 extra='<h2 class="urs-q-note-title" data-urs-question-owned="yes">고객 질문 사유 주석</h2>'+''.join(notes)+'<script type="application/json" id="urs-question-note-data">'+data_json+'</script>'+SCRIPT
 closing=list(re.finditer(r'</body\s*>',marked,re.I))
 if closing:marked=marked[:closing[-1].start()]+extra+marked[closing[-1].start():]
 else:marked+=extra
 return marked.encode(),{'report_sha256':data['html_sha256'],'revision':data['revision'],'locations':locations,'highlight_count':len(merged),'question_count':len(data['questions'])}
