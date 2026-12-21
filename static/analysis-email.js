window.URSAnalysisEmail={mount(root=document){
 const section=root.querySelector('#customer-email'),body=root.querySelector('#email-body');if(!section||!body||section.dataset.mounted)return;section.dataset.mounted='yes';
 const subject=root.querySelector('#email-subject'),choices=[...root.querySelectorAll('[data-email-question]')],copy=root.querySelector('#email-copy'),rebuild=root.querySelector('#email-rebuild'),count=root.querySelector('#email-selection-count'),feedback=root.querySelector('#email-feedback');
 let lastAuto=body.value,pending=false;
 const selected=()=>choices.filter(c=>c.checked);
 const say=text=>feedback.textContent=text;
 function make(){
  const questions=selected().map((c,i)=>(i+1)+'. '+(c.dataset.emailPage?'['+c.dataset.emailPage+'] ':'')+c.value);
  body.value=[body.dataset.emailIntro,...questions,body.dataset.emailEnding].join('\n\n');lastAuto=body.value;pending=false;rebuild.hidden=true;
  copy.disabled=!questions.length;say(questions.length?'초안이 준비됐습니다. 내용을 확인한 뒤 이메일 본문 복사를 누르세요.':'위에서 보낼 질문을 선택하세요.');
 }
 function changed(){
  count.textContent=selected().length+'개 선택';
  if(body.value!==lastAuto){pending=true;rebuild.hidden=false;copy.disabled=true;say('직접 고친 초안은 보존했습니다. 바뀐 질문을 넣으려면 ‘선택한 질문으로 초안 다시 만들기’를 누르세요.');}
  else make();
 }
 choices.forEach(c=>c.addEventListener('change',changed));
 section.querySelectorAll('[data-email-select]').forEach(button=>button.onclick=()=>{choices.forEach(c=>c.checked=button.dataset.emailSelect==='all');changed();});
 rebuild.onclick=make;
 body.oninput=()=>{copy.disabled=pending||!selected().length||!body.value.trim();if(!pending)say('초안을 직접 수정했습니다. 이메일 본문 복사를 누르면 현재 내용이 복사됩니다.');};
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
