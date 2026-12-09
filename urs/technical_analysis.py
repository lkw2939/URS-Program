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
설명은 기술 지식이 많지 않은 직원도 이해할 수 있는 자연스러운 한국어로 작성하세요. 제목은 실제 문제를 구체적으로 나타내고 본문에서 그대로 반복하지 마세요. 항목마다 원문 요구 → 의심되는 점 → 왜 중요한지 → 고객에게 확인할 질문 → 어떤 답변/자료가 필요한지 → 답변에 따라 설계·견적·검수가 어떻게 달라지는지 순서로 설명하세요. '확인이 필요하다', '문제가 생길 수 있다'만 반복하지 마세요. 실제 설계·부품 선정·공급 범위·비용·납기·성능·검수와의 관계를 근거가 있는 범위에서 구체적으로 설명하세요. 긴 설명은 주제별 짧은 문단으로 나누되 중요한 조건을 생략하지 마세요.
이미 설명할 근거가 없는 영향·원문 인용·결론을 만들어 채우지 마세요. 작은 글자나 불확실한 숫자는 추측하지 말고 확인할 위치를 적으세요. 고객 질문은 답변 가능한 구체적인 문장으로 작성하고 필요한 도면/치수표/시험조건 등의 답변 형태도 제시하세요. 중복 질문은 합치고 관련 원문 쪽을 모두 남기세요. 중요한 질문을 먼저 제시하세요. 고객이 답한 것처럼 쓰거나 보류 사항을 해결됐다고 간주하지 마세요. 독립검증 이관 사항과 이번 URS 자체 분석에서 발견한 사항의 출처를 origin_ko로 구분하세요.
Return JSON {status:PASS|FAIL|NEEDS_REVIEW,sections:[],conflicts:[],questions:[],issues:[]}. 각 항목의 기본 형식은 {page,pages,title_ko,requirement_ko,concern_ko,why_ko,impact_ko,question_ko,reason_ko,expected_answer_ko,decision_effect_ko,priority,origin_ko,source_en,evidence:[{page,source_en}]}입니다. 해당하지 않거나 근거가 없는 필드는 비워 두세요. sections는 주요 사양과 의미, conflicts는 원문 조건의 충돌/치수 이상/모호성, questions는 고객에게 물어볼 구체적인 질문과 실무적인 이유를 담습니다. issues에는 미해결 오류가 있으면 page,severity,reason을 포함하세요. PASS와 미해결 오류 issues를 동시에 반환하지 마세요. 확인되지 않은 사항을 PASS로 강제하지 마세요. 영어 원문은 source_en 또는 evidence에만 근거로 분리하고, 한국어 설명을 먼저 작성하세요. 기존 HTML·본문·수치·CSS·그림을 수정하지 마세요.'''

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
.technical-source summary{cursor:pointer;color:#526e7e}.technical-source blockquote{margin:16px 0;padding:14px;background:#f4f7f9;white-space:pre-wrap;overflow-wrap:anywhere}
.analysis-nav{margin:32px 0 12px;padding:24px 0;border-top:1px solid #ccd7df;display:flex;flex-wrap:wrap;gap:20px;align-items:center}
.analysis-nav button{font:inherit;background:#176f79;color:#fff;border:0;border-radius:5px;padding:14px 22px;cursor:pointer}
.analysis-nav button:disabled{background:#dde5e9;color:#536b78;cursor:default}.analysis-nav p{flex-basis:100%;margin:0;line-height:1.8}
@media print{.analysis-nav,.analysis-screen-only{display:none!important}.technical-summary{background:#fff}.technical-item h3{break-after:avoid}.technical-source{break-inside:auto}}
'''

def present(value):return value is not None and value not in ('',[],{}) and (not isinstance(value,str) or bool(value.strip()))

def contents(body,page_count=None,document=None):
    """Render saved facts only. Do not generate missing explanations or edit payloads."""
    from urs.reviews import readable
    groups=[('questions','고객 질문과 필요한 이유','설계·견적·검수 전에 확인할 사항입니다.'),('conflicts','조건 충돌·치수·모호한 표현','원문 자체의 요구조건을 대조한 내용입니다.'),('sections','주요 사양 · 설비와 공정','주요 요구사항과 적용할 조건을 확인하세요.'),('issues','발견 사항 · 오류 및 확인 필요','아직 해결되지 않은 사항입니다.')]
    counts={k:len(body.get(k,[])) if isinstance(body.get(k),list) else 0 for k,_,_ in groups}
    result='<section class="technical-summary"><strong>고객 질문 '+str(counts['questions'])+'건 · 조건 충돌·모호성 '+str(counts['conflicts'])+'건</strong><p>질문과 필요한 이유를 읽고, 고객에게 확인할 답변·자료를 정리하세요. 질문이 기록됐다는 것이 고객 답변을 받았다는 뜻은 아닙니다.</p></section>'
    for key,title,note in groups:
        values=body.get(key,[])
        if not values:continue
        if not isinstance(values,list):values=[values]
        result+='<section class="technical-section"><h2>'+title+'</h2><p class="technical-section-note">'+note+'</p><ul class="readable-items">'
        for i,item in enumerate(values,1):
            if not isinstance(item,dict):result+='<li class="readable-entry technical-item">'+readable(item)+'</li>';continue
            used=set();shown=set();pages=[]
            def page(n):
                if isinstance(n,str) and n.isdigit():n=int(n)
                if type(n) is int and n>0 and (page_count is None or n<=page_count) and n not in pages:pages.append(n)
            page(item.get('page'))
            for n in item.get('pages',[]) if isinstance(item.get('pages'),list) else []:page(n)
            refs=item.get('evidence',[])
            for ref in refs if isinstance(refs,list) else []:
                if isinstance(ref,dict):page(ref.get('page'))
            page_text=' · '.join(str(n)+'쪽' for n in pages) or '쪽 미기록'
            title_value=item.get('title_ko') or item.get('title') or (item.get('question_ko') if key=='questions' else None) or '항목 '+str(i)
            if not isinstance(title_value,str):title_value='항목 '+str(i)
            used.update(k for k in ('title_ko','title') if k in item)
            result+='<li class="readable-entry technical-item"><p class="technical-page">원문 '+escape(page_text)+'</p><h3>'+escape(title_value)+'</h3><dl class="readable-fields">'
            for keys,label in FIELDS:
                for field in keys:
                    if not present(item.get(field)):continue
                    used.add(field);value=item[field];fingerprint=json.dumps(value,ensure_ascii=False,sort_keys=True)
                    if value==title_value or fingerprint in shown:continue
                    shown.add(fingerprint);result+='<div class="readable-field"><dt>'+label+'</dt><dd>'+readable(value)+'</dd></div>'
            result+='</dl>'
            # Keep all English evidence after the Korean explanation, never an empty box.
            sources={k:v for k,v in item.items() if k in ('source_en','question_en','english','en','evidence','source','original') and present(v)}
            if sources:
                result+='<details class="technical-source"><summary>영어 원문 근거 · 원문 '+escape(page_text)+'</summary>'
                if document and pages:
                    for n in pages:result+='<p><a target="_blank" rel="noopener" href="/api/documents/'+escape(document,quote=True)+'/original?inline=1#page='+str(n)+'">원문 '+str(n)+'쪽 PDF 보기</a></p>'
                result+=readable(sources)+'</details>'
            extra={k:v for k,v in item.items() if k not in used and k not in sources and k not in ('page','pages') and present(v)}
            if extra:result+='<details><summary>기타 분석 내용</summary>'+readable(extra)+'</details>'
            result+='</li>'
        result+='</ul></section>'
    return result

def navigation(document,revision,target=None,attempt=None):
    data=json.dumps({'document':document,'revision':revision,'target':target,'attempt':attempt},ensure_ascii=False).replace('<','\\u003c')
    return '<nav class="analysis-nav"><button type="button" id="analysis-next" disabled>다음: 직원 승인 →</button><a id="analysis-return" href="/?document='+escape(document,quote=True)+'&amp;step=4">기술분석 단계로 돌아가기</a><p id="analysis-next-reason" role="status">다음 단계 이동은 로그인한 URS 웹에서 가능합니다.</p></nav><script type="application/json" id="analysis-context">'+data+'</script><script defer src="/analysis.js?v=technical-depth-1"></script>'
