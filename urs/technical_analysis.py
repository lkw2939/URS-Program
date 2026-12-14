"""Source-led technical review instructions and readable, non-mutating presentation."""
from html import escape
import json,re

INSTRUCTION='''Analyze equipment, processes, specification conflicts and customer questions using the original PDF and supplied report. Cite original page numbers. Do not edit or rewrite the HTML.
기술분석의 주된 대상은 원본 URS 자체입니다. 독립검증에서 이관한 질문은 추가 단서이며 분석 범위를 제한하지 않습니다. 이관 질문이 없어도 원본의 모든 쪽, 표, 치수, 사진·도면의 표기를 직접 검토하세요. 번역의 일치 여부를 다시 검사하는 것과 기술 요구사항의 타당성·명확성 검토를 구분하세요.
특히 다음을 검토하세요.
- 치수·공차·범위·최소/최대값·수량·단위와 표/도면의 대응: 서로 다른 쪽의 값이 충돌하는지, 길이/폭/높이와 방향, 내측/외측 치수, 제품·상자·팔레트·설비의 치수를 혼동하는지, 필요한 기준이나 공차가 빠졌는지 확인하세요.
- 처리량·사이클 시간·시험 시간·허용조건·운전 순서·설비 간 인터페이스·공급/통합 책임·안전/인수 기준: 동시에 만족할 수 있는지와 계약·설계·견적·검수 기준으로 충분히 명확한지 확인하세요.
- 모호한 표현, 주어·적용 대상·단위·측정 방법이 없는 요구, 선택 조건과 의무 조건의 구분, 고객에게 설계·견적 전에 반드시 물어봐야 하는 정보에 집중하세요.
수치가 흔하지 않다는 이유만으로 오류라고 단정하지 마세요. 서로 다른 제품·방향·운전 조건의 값을 무조건 충돌로 취급하지 마세요. 원문에 있는 근거와 분석자의 추정·추가 확인을 분리하세요. 직접 계산할 수 있는 관계를 제시할 때는 원문 값, 단위, 식, 가정을 적고 원문에 없는 값을 만들어 넣지 마세요. 판단 근거가 부족하면 '확인 필요'로 구분하세요.
설명은 기술 지식이 많지 않은 직원도 이해할 수 있는 자연스러운 한국어로 작성하세요. 제목은 실제 문제를 구체적으로 나타내고 본문에서 그대로 반복하지 마세요. 원문 요구와 의심되는 점을 근거로 설명하고, 그것이 설계·견적·검수에 왜 중요한지와 고객에게 어떤 답변·자료를 받아 무엇을 결정할지를 하나의 연결된 논리로 서술하세요. '확인이 필요하다', '문제가 생길 수 있다'만 반복하지 마세요. 실제 설계·부품 선정·공급 범위·비용·납기·성능·검수와의 관계를 근거가 있는 범위에서 구체적으로 설명하세요. 긴 설명은 주제별 짧은 문단으로 나누되 중요한 조건을 생략하지 마세요.
이미 설명할 근거가 없는 영향·원문 인용·결론을 만들어 채우지 마세요. 작은 글자나 불확실한 숫자는 추측하지 말고 확인할 위치를 적으세요. 고객 질문은 답변 가능한 구체적인 문장으로 작성하고 필요한 도면/치수표/시험조건 등의 답변 형태도 제시하세요. 중복 질문은 합치고 관련 원문 쪽을 모두 남기세요. 중요한 질문을 먼저 제시하세요. 고객이 답한 것처럼 쓰거나 보류 사항을 해결됐다고 간주하지 마세요. 독립검증 이관 사항과 이번 URS 자체 분석에서 발견한 사항의 출처를 origin_ko로 구분하세요.
반드시 직원이 처음부터 끝까지 읽을 수 있는 자세한 서술형 기술 검토 보고서를 report에 작성하세요. 체크리스트·문답 카드·필드별 짧은 답변·과도한 글머리표로 본문을 대신하지 마세요. '왜 중요한가요 / 실무 영향 / 필요한 답변'을 항목마다 반복하는 서식도 쓰지 마세요. 전체적인 판단과 배경에서 시작해 주요 기술 쟁점을 근거와 함께 깊이 있게 설명하고, 고객에게 확인할 질문과 그 답변이 필요한 이유를 본문 흐름 속에 포함한 뒤 종합 의견으로 마무리하세요. 원문 수치·단위·조건을 보존하고, 근거 없는 확신이나 성의 있어 보이기 위한 감정 표현·분량 채우기는 넣지 마세요. 문단 하나에는 한 논점을 충분히 설명하고, 논점이 바뀌면 빈 줄로 구분하세요. 소제목은 필요한 주제 전환에만 사용하며 장수·문단 수를 기계적으로 맞추지 마세요. questions에 기록한 구체적인 질문은 report 본문에서도 같은 문구로 다루세요. 아래 구조화 목록은 근거 추적용이며 본문을 대신하지 않습니다.
Return JSON {status:PASS|FAIL|NEEDS_REVIEW,report:{introduction_ko:"보고서의 배경과 전체 판단을 서술한 문단",sections:[{title_ko:"필요한 경우에만 쓰는 주제 소제목",paragraphs_ko:["근거와 실무적 의미를 연결한 충분한 길이의 문단","다음 논점을 설명하는 문단"],pages:[],evidence:[{page,source_en}]}],conclusion_ko:"고객 확인이 필요한 사항과 이후 판단을 연결한 종합 의견"},sections:[],conflicts:[],questions:[],issues:[]}. 각 항목의 기본 형식은 {page,pages,title_ko,requirement_ko,concern_ko,why_ko,impact_ko,question_ko,reason_ko,expected_answer_ko,decision_effect_ko,priority,origin_ko,source_en,evidence:[{page,source_en}]}입니다. 해당하지 않거나 근거가 없는 필드는 비워 두세요. sections는 주요 사양과 의미, conflicts는 원문 조건의 충돌/치수 이상/모호성, questions는 고객에게 물어볼 구체적인 질문과 실무적인 이유를 담습니다. issues에는 미해결 오류가 있으면 page,severity,reason을 포함하세요. PASS와 미해결 오류 issues를 동시에 반환하지 마세요. 확인되지 않은 사항을 PASS로 강제하지 마세요. 영어 원문은 source_en 또는 evidence에만 근거로 분리하고, 한국어 설명을 먼저 작성하세요. 기존 HTML·본문·수치·CSS·그림을 수정하지 마세요.'''

FIELDS=[
 (('requirement_ko','requirement','specification'),'원문에서 요구하는 내용'),
 (('concern_ko','problem_ko','description','text','ko'),'확인할 내용'),
 (('why_ko','reason_ko','why','rationale','reason'),'왜 중요한가요?'),
 (('impact_ko','impact'),'설계·견적·검수에 미치는 영향'),
 (('question_ko','question'),'고객에게 물어볼 질문'),
 (('expected_answer_ko','required_information_ko'),'어떤 답변·자료가 필요한가요?'),
 (('decision_effect_ko','next_action_ko','fix_ko'),'답변을 받으면 무엇을 결정하나요?'),
 (('origin_ko','origin'),'발견 경로·확인 상태'),
 (('priority','severity'),'우선순위·구분'),
]
CSS='''
.technical-summary{padding:18px 22px;background:#edf5f8;border-left:4px solid #197785;margin:26px 0}
.technical-section-note{color:#496779;margin:0 0 20px;line-height:1.8}
.technical-item h3{font-size:20px;line-height:1.6;margin:8px 0 24px;color:#17496f}
.technical-page{margin:0 0 10px;font-size:14px;color:#526e7e}.technical-item a{color:#175a93}
.technical-source{padding-top:18px;border-top:1px solid #d6e2e9;margin-top:22px}
.technical-quote{font-size:14px;line-height:1.75;border-left:2px solid #cbdce5;padding-left:16px!important;white-space:pre-wrap}.technical-source summary{cursor:pointer;color:#526e7e}.technical-source blockquote{margin:16px 0;padding:14px;background:#f4f7f9;white-space:pre-wrap;overflow-wrap:anywhere}
.analysis-nav{margin:32px 0 12px;padding:24px 0;border-top:1px solid #ccd7df;display:flex;flex-wrap:wrap;gap:20px;align-items:center}
.analysis-nav button{font:inherit;background:#176f79;color:#fff;border:0;border-radius:5px;padding:14px 22px;cursor:pointer}
.analysis-nav button:disabled{background:#dde5e9;color:#536b78;cursor:default}.analysis-nav p{flex-basis:100%;margin:0;line-height:1.8}
.technical-narrative .technical-summary{background:none;border:0;padding:0;margin:28px 0 36px;font-size:14px;color:#607380}
.technical-narrative .readable-entry{border:0;border-radius:0;background:none;padding:0;margin:0 0 36px}
.technical-narrative .readable-text{font-size:17px;line-height:1.95;margin:0 0 28px;word-break:normal}
.technical-narrative h2{font-size:23px;line-height:1.6;margin:46px 0 22px}.technical-narrative h3{font-size:19px;line-height:1.7;margin:32px 0 18px}
.technical-narrative .technical-source{border:0;margin:14px 0 32px;padding:0}.technical-records{margin-top:40px}
.analysis-nav-top{position:static;background:#fff;border-top:0;border-bottom:1px solid #e1e8ed;padding:18px 0;margin:14px 0 32px}
.analysis-destination{display:flex;flex-direction:column;gap:8px}.analysis-destination span{font-size:13px;color:#657d89}
.analysis-nav-actions{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.analysis-nav .analysis-refresh{background:none;color:#456575;padding:4px;font-size:14px;text-decoration:underline}
.analysis-nav p:empty{display:none}.analysis-nav p{font-size:14px}.analysis-nav-bottom{margin-top:50px}
@media(max-width:680px){.analysis-nav-top{position:static}.analysis-nav-actions{gap:12px}.technical-narrative .readable-text{font-size:16px;line-height:1.95}.technical-narrative h2{font-size:21px}}
@media print{.technical-narrative .readable-text{font-size:11pt;line-height:1.85;margin-bottom:14pt}.technical-narrative .readable-entry{margin:0 0 18pt}h2,h3{break-after:avoid}.analysis-nav,.analysis-screen-only{display:none!important}.technical-summary{background:#fff}.technical-item h3{break-after:avoid}.technical-source{break-inside:auto}}
'''

def present(value):return value is not None and value not in ('',[],{}) and (not isinstance(value,str) or bool(value.strip()))

def validate_report(body):
    """Old structured results remain readable. A newly supplied report must have real body text."""
    from urs.workflow import Blocked
    if 'report' not in body:return
    report=body['report']
    if not isinstance(report,dict):raise Blocked('서술형 기술보고서 형식이 올바르지 않습니다.')
    for field in ('title_ko','introduction_ko','conclusion_ko'):
        if field in report and not isinstance(report[field],str):raise Blocked('기술보고서 문단 형식을 확인하세요.')
    sections=report.get('sections',[])
    if not isinstance(sections,list):raise Blocked('기술보고서 본문 구성이 올바르지 않습니다.')
    paragraphs=[]
    for section in sections:
        if not isinstance(section,dict) or not isinstance(section.get('title_ko',''),str) or not isinstance(section.get('paragraphs_ko'),list):raise Blocked('기술보고서 본문 문단 형식을 확인하세요.')
        if any(not isinstance(v,str) for v in section['paragraphs_ko']):raise Blocked('기술보고서 본문은 문장이어야 합니다.')
        paragraphs.extend(section['paragraphs_ko'])
    if not any(p.strip() for p in paragraphs):raise Blocked('기술보고서 본문이 비어 있어 완료로 저장할 수 없습니다.')


# Model output is not a fixed database schema. Keep every substantive field visible.
_METADATA={'id','ids','question_id','question_ids','issue_id','issue_ids','conflict_id','section_id','related_question_ids','related_issue_ids','evidence_id','evidence_ids','priority','severity','status','category','issue_type','origin','origin_ko','page','pages','page_number','page_numbers','source_page','source_pages','original_page','original_pages'}
_ENGLISH={'source_en','question_en','english','en','original_en','quote_en'}
_TITLES=('title_ko','title','heading_ko','heading','topic_ko','topic')

def prose_texts(value,top=True):
    """Read unfamiliar/nested model fields as prose, never as hidden raw-key boxes."""
    values=[]
    if isinstance(value,str):
        if value.strip():values.append(value.strip())
    elif isinstance(value,(list,tuple)):
        for item in value:values.extend(prose_texts(item,False))
    elif isinstance(value,dict):
        # Keep the established meaning -> reason -> question order for familiar fields.
        ordered=[k for aliases,_ in FIELDS[:7] for k in aliases if k in value]
        ordered+= [k for k in value if k not in ordered]
        for key in ordered:
            if key in _METADATA or key in _ENGLISH or (top and key in _TITLES):continue
            if key in ('source','original') and isinstance(value[key],str):continue
            child=value[key]
            if type(child) in (int,float):values.append(str(key).replace('_',' ')+': '+str(child))
            else:values.extend(prose_texts(child,False))
    elif type(value) in (int,float):values.append(str(value))
    return values


def contents(body,page_count=None,document=None):
    """Flowing prose; never create new technical claims from old saved fields."""
    from urs.reviews import readable
    def norm(value):return re.sub(r'\s+','',str(value))
    def paragraphs(value):return readable(value) if present(value) else ''
    shown_quotes=set()
    def source(item):
        pages=[]
        def add(n):
            if isinstance(n,str) and n.isdigit():n=int(n)
            if type(n) is int and n>0 and (page_count is None or n<=page_count) and n not in pages:pages.append(n)
        add(item.get('page'))
        for n in item.get('pages',[]) if isinstance(item.get('pages'),list) else []:add(n)
        for ref in item.get('evidence',[]) if isinstance(item.get('evidence'),list) else []:
            if isinstance(ref,dict):add(ref.get('page'))
        result='<div class="technical-source">'
        if pages:
            links=[('<a target="_blank" rel="noopener" href="/api/documents/'+escape(document,quote=True)+'/original?inline=1#page='+str(n)+'">'+str(n)+'</a>') if document else str(n) for n in pages]
            result+='<p class="technical-page">원문 '+' · '.join(links)+'쪽</p>'
        quotes=[]
        def collect_quotes(value):
            if isinstance(value,dict):
                for key,child in value.items():
                    if key in _ENGLISH|{'source','original'} and isinstance(child,str) and present(child):quotes.append(child)
                    elif isinstance(child,(dict,list)):collect_quotes(child)
            elif isinstance(value,list):
                for child in value:collect_quotes(child)
        collect_quotes(item)
        if not quotes:return result.removeprefix('<div class="technical-source">') if pages else ''
        for quote in quotes:
            marker=(norm(quote),tuple(pages))
            if marker not in shown_quotes:
                shown_quotes.add(marker);result+='<blockquote class="technical-quote">'+escape(quote)+'</blockquote>'
        return result+'</div>' if pages or quotes else ''
    def old_items(values,covered=''):
        output=''
        for item in values:
            if not isinstance(item,dict):
                for text in prose_texts(item):
                    if norm(text) not in covered:output+=paragraphs(text)
                continue
            title=next((item[k] for k in _TITLES if isinstance(item.get(k),str) and item[k].strip()),'')
            seen={norm(title)};texts=[]
            for text in prose_texts(item):
                marker=norm(text)
                if marker in seen or (covered and marker in covered):continue
                seen.add(marker);texts.append(text)
            if not texts:
                if covered:continue
                texts=['저장된 본문 설명이 없습니다.']
            output+='<section class="technical-prose-section readable-entry">'
            if title:output+='<h3>'+escape(title)+'</h3>'
            for text in texts:output+=paragraphs(text)
            output+=source(item)+'</section>'
        return output
    groups=[('sections','검토 배경과 주요 사양'),('conflicts','기술적 쟁점 검토'),('questions','고객 확인이 필요한 사항'),('issues','미해결 사항')]
    report=body.get('report');report_sections=report.get('sections',[]) if isinstance(report,dict) and isinstance(report.get('sections'),list) else []
    has_report=bool(report_sections) and all(isinstance(s,dict) and isinstance(s.get('paragraphs_ko'),list) and all(isinstance(p,str) for p in s['paragraphs_ko']) for s in report_sections) and any(p.strip() for s in report_sections for p in s['paragraphs_ko'])
    result='<div class="technical-narrative"><p class="technical-summary">기술 검토 보고서 · 고객 질문 '+str(len(body.get('questions',[])))+'건 · 조건 충돌·모호성 '+str(len(body.get('conflicts',[])))+'건</p>'
    other={k:v for k,v in body.items() if k not in ('sections','conflicts','questions','issues') and k not in _METADATA and not (k=='report' and has_report)}
    if has_report:other.update({k:v for k,v in report.items() if k not in ('introduction_ko','conclusion_ko','sections')})
    for text in prose_texts(other,False):result+=paragraphs(text)
    if has_report:
        result+='<div class="narrative-report">'+paragraphs(report.get('introduction_ko'))
        for section in report['sections']:
            result+='<section class="technical-section">'
            if section.get('title_ko'):result+='<h2>'+escape(section['title_ko'])+'</h2>'
            for paragraph in section.get('paragraphs_ko',[]):result+=paragraphs(paragraph)
            result+=source(section)+'</section>'
        result+=paragraphs(report.get('conclusion_ko'))+'</div>'
        # Handoff questions must not disappear if a response omitted them from its narrative.
        report_text=norm(' '.join([report.get('introduction_ko',''),report.get('conclusion_ko','')]+[p for section in report.get('sections',[]) for p in section.get('paragraphs_ko',[])]))
        missing=[q for q in body.get('questions',[]) if not norm(q.get('question_ko',q.get('question','')) if isinstance(q,dict) else q) in report_text]
        if missing:result+='<section class="technical-section"><h2>추가로 확인할 사항</h2>'+old_items(missing)+'</section>'
        if body.get('issues'):result+='<section class="technical-section"><h2>미해결 사항</h2>'+old_items(body['issues'])+'</section>'
        records={k:body[k] for k,_ in groups if body.get(k)}
        for key,title in groups:
            if key=='issues':continue
            values=[item for item in records.get(key,[]) if not (key=='questions' and item in missing)]
            extra=old_items(values,report_text)
            if extra:result+='<section class="technical-section"><h2>'+title+'</h2>'+extra+'</section>'
    else:
        for key,title in groups:
            values=body.get(key,[])
            if values:result+='<section class="technical-section"><h2>'+title+'</h2>'+old_items(values if isinstance(values,list) else [values])+'</section>'
    return result+'</div>'


def navigation(document,revision,target=None,attempt=None,bottom=False):
    suffix='-bottom' if bottom else ''
    nav='<nav class="analysis-nav'+(' analysis-nav-bottom' if bottom else ' analysis-nav-top')+'" aria-label="다음 단계 이동"><div class="analysis-nav-actions"><button type="button" id="analysis-next'+suffix+'" data-analysis-next disabled>검토 마치고 다음 →</button><a href="#customer-email">고객 문의 이메일</a><a href="/?document='+escape(document,quote=True)+'&amp;step=4">기술분석 단계로 돌아가기</a><button type="button" class="analysis-refresh" data-analysis-refresh>상태 다시 확인</button></div><p id="analysis-next-reason'+suffix+'" data-analysis-reason role="status">로그인 상태를 확인 중입니다.</p></nav>'

    if bottom:return nav
    data=json.dumps({'document':document,'revision':revision,'target':target,'attempt':attempt},ensure_ascii=False).replace('<','\\u003c')
    return nav+'<script type="application/json" id="analysis-context">'+data+'</script><script defer src="/analysis.js?v=visible-prose-4"></script>'
