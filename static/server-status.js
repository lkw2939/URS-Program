(() => {
 const notice=document.getElementById('server-update');if(!notice)return;
 let loaded;
 async function check(){
  if(document.hidden)return;
  try{
   const response=await fetch('/api/server-status');if(!response.ok)return;
   const state=await response.json();
   if(loaded===undefined)loaded=state.loaded_version;
   const text=state.error||(state.update_pending?'업데이트 대기 중 · 진행 중인 작업이 끝나면 서버가 자동 재시작됩니다.':state.loaded_version!==loaded?'업데이트 적용 완료 · 작성 중인 내용을 저장한 뒤 새로고침하세요.':'');
   notice.textContent=text;notice.hidden=!text;
  }catch(error){} // Brief restart gap: keep the current form and notice intact.
 }
 check();setInterval(check,5000);
})();
