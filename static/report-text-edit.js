(() => {
 const $=id=>document.getElementById(id);let state=null,ticket=0,timer=null,saving=false;
 const dialog=$('report-text-editor'),form=$('report-text-form');
 async function api(path,body){
  let csrf='';if(body!==undefined){const me=await fetch('/api/me').then(r=>r.json());csrf=me.csrf;}
  const response=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body===undefined?undefined:JSON.stringify(body)});
  const value=await response.json();if(!response.ok)throw new Error(value.error||'요청을 완료하지 못했습니다.');return value;
 }
 const base=()=>'/api/documents/'+encodeURIComponent(state.document);
 function values(){return {expected_revision:state.revision,expected_sha256:state.sha256,before:$('report-text-before').value,after:$('report-text-after').value,delete:$('report-text-delete').checked};}
 function update(){
  if(!state)return;const v=values(),chosen=$('report-text-match-list').querySelector('input:checked');
  $('report-text-preview').hidden=!v.before;$('report-text-preview-before').textContent=v.before;$('report-text-preview-after').textContent=v.delete?'이 문구만 삭제됩니다.':v.after||'바꿀 문구를 입력하세요.';
  const validAfter=v.delete?!v.after.trim():!!v.after.trim()&&v.after!==v.before;
  $('report-text-save').disabled=saving||!state.matches?.length||!validAfter||(!chosen&&!$('report-text-all').checked);
 }
 function clearMatches(){state.matches=[];$('report-text-match-list').replaceChildren();$('report-text-matches').hidden=true;$('report-text-all').checked=false;$('report-text-all-label').hidden=true;update();}
 async function search(){
  if(!state||saving)return;const mine=++ticket,v=values();clearMatches();$('report-text-error').textContent='';
  if(!v.before.trim()){$('report-text-search-state').textContent='';return;}
  $('report-text-search-state').textContent='보고서에서 문구를 찾는 중…';
  try{
   const result=await api(base()+'/text-edit-find',v);if(mine!==ticket||!dialog.open)return;
   state.matches=result.matches;
   for(const match of result.matches){
    const label=document.createElement('label'),radio=document.createElement('input'),text=document.createElement('span');radio.type='radio';radio.name='text-edit-location';radio.value=match.id;radio.checked=result.count===1;radio.onchange=()=>{state.requestId=null;$('report-text-all').checked=false;update();};text.textContent='원문 '+match.page+'쪽 · '+match.occurrence+'번째 · '+match.context;label.append(radio,text);$('report-text-match-list').append(label);
   }
   $('report-text-matches').hidden=result.count===0;$('report-text-all-label').hidden=result.count<2;
   $('report-text-search-state').textContent=result.count===0?'문구를 찾지 못했습니다. 서로 다른 문단·표 셀은 나누어 수정하고, 본문에서 현재 문구를 복사하세요.':result.count===1?'1곳을 찾았습니다. 수정 저장을 누르면 반영됩니다.':result.count+'곳을 찾았습니다. 바꿀 위치를 고르거나 모두 바꾸기를 선택하세요.';
   update();
  }catch(error){if(mine===ticket){$('report-text-error').textContent=error.message;$('report-text-search-state').textContent='';update();}}
 }
 $('report-text-before').oninput=()=>{ticket++;clearTimeout(timer);clearMatches();state.requestId=null;timer=setTimeout(search,250);update();};
 for(const id of ['report-text-after','report-text-delete'])$(id).addEventListener('input',()=>{state.requestId=null;$('report-text-error').textContent='';update();});
 $('report-text-all').onchange=()=>{state.requestId=null;update();};
 $('report-text-close').onclick=()=>{if(!saving){ticket++;clearTimeout(timer);dialog.close();}};
 dialog.addEventListener('cancel',event=>{if(saving)event.preventDefault();else{ticket++;clearTimeout(timer);}});
 form.onsubmit=async event=>{
  event.preventDefault();if(saving||$('report-text-save').disabled)return;
  const v=values(),chosen=$('report-text-match-list').querySelector('input:checked');state.requestId=state.requestId||crypto.randomUUID().replaceAll('-','');
  const body={...v,match_id:$('report-text-all').checked?null:chosen?.value,all_matches:$('report-text-all').checked,request_id:state.requestId};saving=true;
  for(const field of form.querySelectorAll('input,textarea,button'))field.disabled=true;$('report-text-close').disabled=true;$('report-text-error').textContent='저장 중…';
  let saved;
  try{saved=await api(base()+'/text-edit-save',body);}catch(error){$('report-text-error').textContent=error.message;}
  if(saved){
   try{await state.onSaved(saved);dialog.close();}
   catch(error){$('report-text-error').textContent='저장은 완료됐습니다. 화면을 새로고침해 수정본을 확인하세요.';}
  }
  saving=false;for(const field of form.querySelectorAll('input,textarea,button'))field.disabled=false;$('report-text-close').disabled=false;update();
 };
 window.URSReportText={open:async({document:doc,onSaved})=>{
  if(saving)return;const opened=++ticket;clearTimeout(timer);form.reset();for(const field of form.querySelectorAll('input,textarea,button'))field.disabled=true;$('report-text-error').textContent='';$('report-text-search-state').textContent='';$('report-text-version').textContent='현재 보고서 확인 중…';state={document:doc,onSaved,matches:[],revision:null,sha256:null,requestId:null};clearMatches();dialog.showModal();
  try{const context=await api(base()+'/text-edit-context');if(opened!==ticket||state.document!==doc||!dialog.open)return;Object.assign(state,context);for(const field of form.querySelectorAll('input,textarea,button'))field.disabled=false;update();$('report-text-version').textContent='수정 대상 · 저장 버전 '+state.revision;$('report-text-before').focus();}
  catch(error){$('report-text-error').textContent=error.message;}
 }};
})();
