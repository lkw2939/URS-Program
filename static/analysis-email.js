window.URSAnalysisEmail={mount(root=document){
 const section=root.querySelector('#customer-email'),body=root.querySelector('#email-body');if(!section||!body||section.dataset.mounted)return;section.dataset.mounted='yes';
 const subject=root.querySelector('#email-subject'),choices=[...root.querySelectorAll('[data-email-question]')],copy=root.querySelector('#email-copy'),rebuild=root.querySelector('#email-rebuild'),count=root.querySelector('#email-selection-count'),feedback=root.querySelector('#email-feedback');
 const language=section.querySelector('#email-language'),translate=section.querySelector('#email-translate');
 let lastAuto=body.value,pending=false,translating=false,lastSubject=subject.value;
 const koreanSubject=subject.dataset.subjectKo||subject.value;
 const missing=()=>selected().filter(c=>!c.dataset.emailEn?.trim());
 const bilingual=()=>language?.value==='en-ko';
 const usesEnglish=()=>language?.value!=='ko';
 const placeholder='[English translation needed]';
 function pageLabel(choice){const label=choice.dataset.emailPage||'';if(!usesEnglish()||!label)return label;const match=label.match(/^원문\s+([0-9]+(?:·[0-9]+)*)쪽$/);return match?(match[1].includes('·')?'Source pp. ':'Source p. ')+match[1].replaceAll('·',', '):/[가-힣]/.test(label)?'Source page not recorded':label;}
 function controls(){const absent=usesEnglish()?missing():[];if(translate){translate.hidden=false;translate.disabled=translating||!selected().length;translate.textContent=translating?'영문 질문 변환 중…':'영문 질문으로 변환';translate.title=missing().length?'저장된 영문은 무료. 없는 질문만 비용 확인·동의 후 번역합니다.':'저장된 영문 질문을 무료로 불러옵니다.';}return absent;}


 const selected=()=>choices.filter(c=>c.checked);
 const say=text=>feedback.textContent=text;
 function make(){
  const absent=controls();
  const questions=selected().map((c,i)=>(i+1)+'. '+(pageLabel(c)?'['+pageLabel(c)+'] ':'')+(usesEnglish()?(c.dataset.emailEn||placeholder)+(bilingual()?'\n한국어: '+c.value:''):c.value));
  body.value=[usesEnglish()?body.dataset.emailIntroEn:body.dataset.emailIntro,...questions,usesEnglish()?body.dataset.emailEndingEn:body.dataset.emailEnding].join('\n\n');lastAuto=body.value;pending=false;rebuild.hidden=true;
  copy.disabled=!questions.length||!!absent.length;say(absent.length?'선택한 질문 '+absent.length+'개의 영문이 없습니다. 영문 만들기를 누르거나 본문의 표시 문구를 직접 영문 질문으로 바꿔 주세요.':questions.length?'초안이 준비됐습니다. 내용을 확인한 뒤 이메일 본문 복사를 누르세요.':'위에서 보낼 질문을 선택하세요.');
 }
 function changed(){
  count.textContent=selected().length+'개 선택';controls();
  if(subject.value===lastSubject){subject.value=usesEnglish()?subject.dataset.subjectEn:koreanSubject;lastSubject=subject.value;}
  if(body.value!==lastAuto){pending=true;rebuild.hidden=false;copy.disabled=true;say('직접 고친 초안은 보존했습니다. 바뀐 질문을 넣으려면 ‘선택한 질문으로 초안 다시 만들기’를 누르세요.');}
  else make();
 }
 if(language)language.onchange=changed;
 choices.forEach(c=>c.addEventListener('change',changed));
 section.querySelectorAll('[data-email-select]').forEach(button=>button.onclick=()=>{choices.forEach(c=>c.checked=button.dataset.emailSelect==='all');changed();});
 rebuild.onclick=make;
 body.oninput=()=>{copy.disabled=pending||!selected().length||!body.value.trim()||usesEnglish()&&!!missing().length&&body.value.includes(placeholder);if(!pending)say('초안을 직접 수정했습니다. 이메일 본문 복사를 누르면 현재 내용이 복사됩니다.');};
 if(translate)translate.onclick=async()=>{
  if(translating||!selected().length)return;
  if(!usesEnglish())language.value='en';changed();
  if(!missing().length)return;
  if(!translate.dataset.document&&!translate.dataset.publication){say('이 과거 결과에는 영문 질문이 없습니다. 현재 기술분석 화면에서 영문을 만들거나 초안을 직접 작성해 주세요.');return;}
  translating=true;controls();say('선택한 질문의 비용을 확인하는 중…');
  const keys=selected().map(c=>c.dataset.emailKey),request={revision:Number(translate.dataset.revision),source:translate.dataset.source,question_keys:keys};
  async function post(action,value){const meResponse=await fetch('/api/me');const me=await meResponse.json();if(!meResponse.ok)throw new Error(me.error||'로그인 상태를 확인하세요.');const response=await fetch((translate.dataset.publication?'/api/library/submissions/'+translate.dataset.publication:'/api/documents/'+translate.dataset.document)+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf},body:JSON.stringify(value)});const result=await response.json();if(!response.ok)throw new Error(result.error||'영문 질문을 만들지 못했습니다.');return result;}
  try{
   const quote=await post('email-english-quote',request);let result=quote;
   if(!quote.cached){if(quote.status!=='READY'||quote.blocked)throw new Error('이번 영문 질문 예상액이 실행 한도를 넘거나 비용을 확인하지 못했습니다. 유료 호출하지 않았습니다.');
    if(!window.confirm('선택 질문 '+quote.question_count+'개만 영문으로 만듭니다. 예상 상한 $'+quote.estimated_max_usd.toFixed(6)+' / 실행 한도 $'+quote.cap_usd.toFixed(2)+'. 유료 API 1회에 동의하시나요? 보고서·검증은 다시 실행하지 않습니다.')){say('영문 만들기를 취소했습니다. 유료 API를 호출하지 않았습니다.');return;}
    say('영문 질문 작성 중… 보고서와 한국어 질문은 그대로입니다.');result=await post('email-english',{...request,quote_fingerprint:quote.fingerprint});
   }
   for(const choice of choices)if(result.questions[choice.dataset.emailKey])choice.dataset.emailEn=result.questions[choice.dataset.emailKey];changed();
  }catch(error){say(error.message+' 자동 재시도하지 않습니다.');}finally{translating=false;controls();}
 };
 async function copyText(text,field,success){
  try{
   if(!navigator.clipboard?.writeText)throw new Error('Clipboard unavailable');
   await navigator.clipboard.writeText(text);say(success);
  }catch(error){
   // Clipboard denial: fall back to browser copy, then leave the real field selected.
   const temporary=document.createElement('textarea');temporary.value=text;temporary.style.cssText='position:fixed;left:-9999px';document.body.append(temporary);temporary.select();let ok=false;
   try{ok=document.execCommand('copy');}catch(ignore){}finally{temporary.remove();}
   if(ok)say(success);
   else{field.focus();field.select();say('자동 복사가 차단됐습니다. 선택된 내용을 Ctrl+C(맥: ⌘C)로 복사하세요.');}
  }
 }
 copy.onclick=()=>{if(!copy.disabled)copyText(body.value,body,'이메일 본문을 복사했습니다. 메일 작성창 본문에 붙여넣으세요.');};
 root.querySelector('#email-subject-copy').onclick=()=>copyText(subject.value,subject,'이메일 제목을 복사했습니다. 메일 제목 칸에 붙여넣으세요.');
}};
window.URSAnalysisEmail.mount();
