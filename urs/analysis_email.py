"""Free customer email draft from recorded questions; no model or data mutations."""
from html import escape
import re

INTRO='안녕하세요. 우도산기입니다.\n\nURS 검토 중 궁금한 점이 있어 연락드립니다.\n아래 사항을 확인해 주시면 감사하겠습니다.'
INTRO_EN='Hello,\n\nThis is the team at WOODO ENTERPRISE CO., LTD.\n\nWe are reviewing your URS and would appreciate your clarification on the following questions.'
ENDING_EN='Thank you for your assistance.\n\nBest regards,\nWOODO ENTERPRISE CO., LTD.'

ENDING='확인 후 회신 부탁드립니다.\n감사합니다.\n우도산기 드림'


def questions(body,page_count=None):
    result=[];seen={}
    for group in ('questions','conflicts','sections','issues'):
        values=body.get(group,[])
        if not isinstance(values,list):continue
        for item in values:
            question=item if isinstance(item,str) and group=='questions' else (item.get('question_ko') or item.get('question')) if isinstance(item,dict) else None
            if not isinstance(question,str) or not question.strip():continue
            question=question.strip();key=re.sub(r'\s+','',question)
            pages=[]
            if isinstance(item,dict):
                candidates=[item.get('page')]
                if isinstance(item.get('pages'),list):candidates+=item['pages']
                if isinstance(item.get('evidence'),list):candidates+=[v.get('page') for v in item['evidence'] if isinstance(v,dict)]
                for value in candidates:
                    if isinstance(value,str) and value.isdigit():value=int(value)
                    if type(value) is int and value>0 and (page_count is None or value<=page_count) and value not in pages:pages.append(value)
            if key not in seen:
                seen[key]=len(result);result.append({'text':question,'pages':[]})
            record=result[seen[key]]
            if isinstance(item,dict) and isinstance(item.get('question_key'),str):record['key']=item['question_key']
            english=item.get('question_en') if isinstance(item,dict) else None
            if isinstance(english,str) and english.strip() and not record.get('english'):record['english']=english.strip()
            for page in pages:
                if page not in record['pages']:record['pages'].append(page)
    return result


def composer(body,name='URS',page_count=None,external_choices=False,translation_context=None,publication=None):
    items=questions(body,page_count)
    html='<section id="customer-email" class="customer-email analysis-screen-only" aria-labelledby="customer-email-title"><h2 id="customer-email-title">고객 문의 이메일</h2>'
    if not items:return html+'<p>저장된 기술분석 결과에 고객 질문이 없습니다.</p></section>'
    html+='<label for="email-language">이메일 언어</label><select id="email-language"><option value="en" selected>English · 고객 발송용</option><option value="en-ko">English + 한국어 뜻 보기</option><option value="ko">한국어</option></select>'
    attrs=''
    if publication:attrs=' data-publication="'+escape(publication,quote=True)+'" data-source="'+escape(translation_context['source'],quote=True)+'" data-revision="'+str(translation_context['revision'])+'"'
    elif translation_context:attrs=' data-document="'+escape(translation_context['document'],quote=True)+'" data-source="'+escape(translation_context['source'],quote=True)+'" data-revision="'+str(translation_context['revision'])+'"'
    html+='<p>보낼 질문을 선택한 뒤 이메일을 복사하세요. 초안은 직접 고칠 수 있습니다.</p><div class="email-options"><button type="button" data-email-select="all">전체 선택</button><button type="button" data-email-select="none">선택 해제</button><button type="button" id="email-translate" disabled'+attrs+'>영문 질문으로 변환</button><span id="email-selection-count" role="status">0개 선택</span></div><div class="email-questions">'
    for i,item in enumerate([] if external_choices else items):
        page='원문 '+'·'.join(str(p) for p in item['pages'])+'쪽' if item['pages'] else ''
        html+='<label class="email-question"><input type="checkbox" data-email-question data-email-key="'+escape(item.get('key',''),quote=True)+'" data-email-en="'+escape(item.get('english',''),quote=True)+'" data-email-page="'+escape(page,quote=True)+'" value="'+escape(item['text'],quote=True)+'"><span>'
        if page:html+='<small>'+escape(page)+'</small>'
        html+=escape(item['text'])+'</span></label>'
    subject='[URS clarification request] '+re.sub(r'\.pdf$','',name,flags=re.I)
    subject_ko='[URS 검토 문의] '+re.sub(r'\.pdf$','',name,flags=re.I)
    html+='</div><label for="email-subject">이메일 제목</label><input id="email-subject" data-subject-ko="'+escape(subject_ko,quote=True)+'" data-subject-en="'+escape('[URS clarification request] '+re.sub(r'\.pdf$','',name,flags=re.I),quote=True)+'" value="'+escape(subject,quote=True)+'"><label for="email-body">이메일 본문</label><textarea id="email-body" rows="15" data-email-intro-en="'+escape(INTRO_EN,quote=True)+'" data-email-ending-en="'+escape(ENDING_EN,quote=True)+'" data-email-intro="'+escape(INTRO,quote=True)+'" data-email-ending="'+escape(ENDING,quote=True)+'">'+escape(INTRO_EN+'\n\n'+ENDING_EN)+'</textarea>'
    html+='<div class="email-options"><button type="button" id="email-copy" disabled>이메일 본문 복사</button><button type="button" id="email-subject-copy">제목 복사</button><button type="button" id="email-rebuild" hidden>선택한 질문으로 초안 다시 만들기</button></div><p id="email-feedback" role="status" aria-live="polite">위에서 보낼 질문을 선택하세요.</p></section><script defer src="/analysis-email.js?v=english-first-4"></script>'
    return html


CSS='''
.customer-email{margin:50px 0 36px;padding-top:32px;border-top:1px solid #d6e2e9;scroll-margin-top:20px}
.customer-email h2{margin:0 0 22px;font-size:24px}.customer-email p{line-height:1.9;margin:16px 0 24px}
.customer-email label:not(.email-question){display:block;font-weight:600;margin:26px 0 12px}
.customer-email select,.customer-email input:not([type=checkbox]),.customer-email textarea{box-sizing:border-box;width:100%;font:inherit;line-height:1.9;border:1px solid #c3d3de;border-radius:6px;padding:14px 16px;color:#203e51;background:white}
.customer-email textarea{resize:vertical;min-height:340px}.email-options{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:20px 0}
.email-options button{font:inherit;padding:11px 18px;border:1px solid #bdd0de;border-radius:5px;background:white;color:#245773;cursor:pointer}
.email-options button:disabled{opacity:.5;cursor:default}#email-copy{background:#176f79;border-color:#176f79;color:white}
#email-translate[hidden]{display:none}.email-question-english{display:block;margin:10px 0;line-height:1.9}\n.email-options [hidden]{display:none}.email-question{display:flex;gap:14px;align-items:flex-start;cursor:pointer;padding:20px 0;border-bottom:1px solid #e8eef2;font-size:16px;line-height:1.9}
.email-question input{width:20px;height:20px;flex:none;margin-top:6px}.email-question span{white-space:pre-wrap;overflow-wrap:anywhere}.email-question small{display:block;font-size:13px;color:#627e8f;margin-bottom:6px}
#email-selection-count,#email-feedback{font-size:14px;color:#526e7e}@media(max-width:680px){.customer-email{scroll-margin-top:20px}.email-question{font-size:16px}}
@media print{.customer-email{display:none!important}}
'''
