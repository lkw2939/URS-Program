(() => {
 const context=document.getElementById('analysis-context');if(!context)return;
 const data=JSON.parse(context.textContent),buttons=[...document.querySelectorAll('[data-analysis-next],#analysis-next')],reasons=[...document.querySelectorAll('[data-analysis-reason],#analysis-next-reason')],refreshes=[...document.querySelectorAll('[data-analysis-refresh]')];
 const base='/api/documents/'+encodeURIComponent(data.document);let ready=false,navigating=false;
 const explain=text=>reasons.forEach(n=>n.textContent=text);
 const disable=value=>buttons.forEach(b=>b.disabled=value);
 async function api(path,body){
  let csrf='';if(body!==undefined){const me=await fetch('/api/me').then(r=>r.json());csrf=me.csrf;}
  const response=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body===undefined?undefined:JSON.stringify(body)});
  let value;try{value=await response.json();}catch(error){throw new Error('로그인한 URS 웹에서 기술분석 결과를 다시 열어 주세요.');}
  if(!response.ok)throw new Error(value.error||'URS에 로그인한 뒤 상태를 다시 확인하세요.');return value;
 }
 async function check(){
  disable(true);ready=false;
  if(location.protocol==='file:'){explain('다운로드한 문서는 읽기 전용입니다. 다음 단계 이동은 로그인한 URS 웹에서 진행하세요.');return;}
  refreshes.forEach(b=>b.disabled=true);
  try{
   const detail=await api(base+'/detail'),flow=detail.flow,current=detail.current_review,latest=current?.reviews?.analyze;
   if(latest?.running){explain('기술분석 실행 중입니다. 결과 저장이 끝나면 다음 단계로 이동할 수 있습니다.');return;}
   if(latest?.failure){explain('최근 기술분석 실행 실패: '+latest.failure+' 저장된 이전 결과는 보존됩니다.');return;}
   if(!data.target||flow?.revision!==data.revision||current?.id!==data.target||latest?.attempt!==data.attempt||latest?.older_attempt||latest?.failure||latest?.running){
    explain('현재 보고서의 최신 기술분석 결과가 아닙니다. 기술분석 단계로 돌아가 현재 상태를 확인하세요.');return;
   }
   ready=!!flow.steps[4]?.can_enter;disable(!ready||navigating);
   explain(ready?'결과를 확인했다면 ‘검토 마치고 다음’을 누르세요. 확인 필요·오류 판정은 그대로 보존하며, 다음 화면 이동은 최종 승인이 아닙니다.':flow.steps.slice(0,4).find(s=>!s.passed)?.reason||'다음 단계의 실행 조건을 확인하세요.');
  }catch(error){explain(error.message);}finally{refreshes.forEach(b=>b.disabled=false);}
 }
 for(const button of buttons)button.onclick=async()=>{
  if(!ready||navigating)return;navigating=true;disable(true);
  try{
   await check();if(!ready)return;
   await api(base+'/workflow-step',{step:4,revision:data.revision});
   location.href='/?document='+encodeURIComponent(data.document)+'&step=5';
  }catch(error){ready=false;explain(error.message);}finally{navigating=false;disable(!ready);}
 };
 for(const refresh of refreshes)refresh.onclick=()=>check();
 window.addEventListener('beforeprint',()=>{for(const d of document.querySelectorAll('.technical-source:not(.technical-records)'))if(!d.open){d.dataset.printOpen='yes';d.open=true;}});
 window.addEventListener('afterprint',()=>{for(const d of document.querySelectorAll('.technical-source[data-print-open]')){d.open=false;delete d.dataset.printOpen;}});
 check();
})();
