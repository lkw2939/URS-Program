(() => {
 const notice=document.getElementById('server-update');if(!notice)return;
 const identity=document.getElementById('identity');
 const IDLE=300000,PENDING=5000,RECOVERY=30000;
 let loaded,timer,busy=false,expired=false,generation=0,last=0,lastDelay=IDLE;
 const active=()=>!document.hidden&&(!identity||!identity.hidden);
 function schedule(delay){clearTimeout(timer);if(active()&&!expired)timer=setTimeout(check,delay);}
 async function check(){
  clearTimeout(timer);if(!active()||expired)return;
  if(busy){schedule(1000);return;}
  busy=true;const session=generation;let next=IDLE;
  try{
   const response=await fetch('/api/server-status');
   if(session!==generation)return;
   if(response.status===401){expired=true;return;}
   if(!response.ok){next=RECOVERY;return;}
   const state=await response.json();if(session!==generation)return;
   if(loaded===undefined)loaded=state.loaded_version;
   const text=state.error||(state.update_pending?'업데이트 대기 중 · 진행 중인 작업이 끝나면 서버가 자동 재시작됩니다.':state.loaded_version!==loaded?'업데이트 적용 완료 · 작성 중인 내용을 저장한 뒤 새로고침하세요.':'');
   notice.textContent=text;notice.hidden=!text;
   next=state.update_pending?PENDING:state.error?RECOVERY:IDLE;
  }catch(error){next=RECOVERY;} // Preserve forms and the last notice during restart gaps.
  finally{busy=false;last=Date.now();lastDelay=next;schedule(session===generation?next:0);}
 }
 if(identity)new MutationObserver(()=>{generation++;expired=false;schedule(0);}).observe(identity,{attributes:true,attributeFilter:['hidden']});
 document.addEventListener('visibilitychange',()=>{if(!active())clearTimeout(timer);else if(Date.now()-last>=30000)schedule(0);else schedule(lastDelay);});
 window.addEventListener('focus',()=>{if(active()&&Date.now()-last>=30000)schedule(0);});
 schedule(0);
})();
