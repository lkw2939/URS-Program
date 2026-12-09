(() => {
 const context=document.getElementById('analysis-context');if(!context)return;
 const data=JSON.parse(context.textContent),button=document.getElementById('analysis-next'),reason=document.getElementById('analysis-next-reason');
 const base='/api/documents/'+encodeURIComponent(data.document);let ready=false;
 async function api(path,body){
  let csrf='';if(body!==undefined){const me=await fetch('/api/me').then(r=>r.json());csrf=me.csrf;}
  const response=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body===undefined?undefined:JSON.stringify(body)});
  const value=await response.json();if(!response.ok)throw new Error(value.error||'URS에 로그인한 뒤 상태를 다시 확인하세요.');return value;
 }
 async function check(){
  button.disabled=true;ready=false;
  if(location.protocol==='file:'){reason.textContent='다운로드한 문서는 읽기 전용입니다. 다음 단계 이동은 로그인한 URS 웹에서 진행하세요.';return;}
  try{
   const detail=await api(base+'/detail'),flow=detail.flow,current=detail.current_review;
   const latest=current?.reviews?.analyze;
   if(!data.target||flow?.revision!==data.revision||current?.id!==data.target||latest?.attempt!==data.attempt||latest?.older_attempt||latest?.failure||latest?.running){
    reason.textContent='현재 보고서의 최신 기술분석 결과가 아닙니다. 기술분석 단계로 돌아가 현재 상태를 확인하세요.';return;
   }
   const approval=flow.steps[4];ready=!!approval?.can_enter;button.disabled=!ready;
   reason.textContent=ready?'기술분석 완료 · 다음 단계에서 보고서를 확인하고 직원 승인을 진행하세요. 고객 확인 질문은 미답변 상태일 수 있습니다.':flow.steps.slice(0,4).find(s=>!s.passed)?.reason||'다음 단계의 실행 조건을 확인하세요.';
  }catch(error){reason.textContent=error.message;}
 }
 button.onclick=async()=>{
  if(!ready)return;button.disabled=true;
  try{
   // Re-check the exact report and latest attempt at click time. No model calls.
   await check();if(!ready)return;
   await api(base+'/workflow-step',{step:4,revision:data.revision});
   location.href='/?document='+encodeURIComponent(data.document)+'&step=5';
  }catch(error){ready=false;reason.textContent=error.message;button.disabled=true;}
 };
 window.addEventListener('beforeprint',()=>{for(const d of document.querySelectorAll('.technical-source'))if(!d.open){d.dataset.printOpen='yes';d.open=true;}});
 window.addEventListener('afterprint',()=>{for(const d of document.querySelectorAll('.technical-source[data-print-open]')){d.open=false;delete d.dataset.printOpen;}});
 check();
})();
