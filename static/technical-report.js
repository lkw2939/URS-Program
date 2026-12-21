window.URSTechnicalReport={mount(root=document,documentId){
 const report=root.querySelector('#unified-technical');if(!report||report.dataset.mounted)return;report.dataset.mounted='yes';window.URSAnalysisEmail?.mount(root);
 const doc=documentId||location.pathname.split('/')[3];
 for(const row of report.querySelectorAll('[data-question-key]')){const save=row.querySelector('[data-note-save]');save.onclick=async()=>{
  const feedback=row.querySelector('.question-note-state');save.disabled=true;feedback.textContent='메모 저장 중…';
  try{const me=await fetch('/api/me').then(r=>r.json());const response=await fetch('/api/documents/'+doc+'/technical-question-note',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf},body:JSON.stringify({revision:Number(report.dataset.revision),source:report.dataset.source,question_key:row.dataset.questionKey,state:row.querySelector('[data-note-state]').value,note:row.querySelector('[data-note-text]').value,request_id:crypto.randomUUID()})});const value=await response.json();if(!response.ok)throw new Error(value.error||'저장하지 못했습니다.');feedback.textContent='저장 완료 · '+({waiting:'답변 대기',answered:'답변 기록됨',internal_checked:'내부 검토 기록됨'}[value.state])+' · '+value.note;
  }catch(error){feedback.textContent=error.message;}finally{save.disabled=false;}
 };}
}};
window.URSTechnicalReport.mount();
