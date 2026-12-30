const flowBank=document.createDocumentFragment();
const flowControlTemplate=document.getElementById('review-controls');
if(flowControlTemplate){flowBank.append(flowControlTemplate.content);flowControlTemplate.remove();}
else for(const id of ['process-buttons','html-access','html-result','technical-details','review-results','check-results','analysis-panel','approval-panel']){const node=document.getElementById(id);if(node)flowBank.append(node);}
const flowOperations=new Map();
let flowRouteTicket=0,approvalDraftContext=null;
const flowScreens=new Map();
function mountUnifiedTechnical(panel,info){
 let host=$('technical-stage-report');if(!host){host=element('section');host.id='technical-stage-report';panel.insertBefore(host,$('analysis-archive'));}
 const doc=activeDoc.id,key=JSON.stringify([doc,info.revision,info.analysis,info.initial_review]);
 if(host.dataset.doc!==doc){host.replaceChildren();host.dataset.doc=doc;host.dataset.key='';host.dataset.dirty='';}
 if(host.dataset.key===key||host.dataset.loading===key)return;
 if(host.dataset.dirty&&host.querySelector('#unified-technical')){if(!host.querySelector('.technical-refresh-notice')){const note=element('aside','','technical-refresh-notice');note.append(element('p','새 자료가 저장됐습니다. 작성 중인 내용은 유지했습니다. 현재 화면은 이전 자료입니다. 새 결과를 불러오면 작성 중인 내용은 초기화됩니다.'));const reload=element('button','새 결과 불러오기');reload.type='button';reload.onclick=()=>{host.dataset.dirty='';host.dataset.key='';note.remove();mountUnifiedTechnical(panel,detail.flow);};note.append(reload);host.prepend(note);}return;}
 host.dataset.loading=key;const ticket=host.dataset.ticket=String(Date.now()+Math.random());if(!host.querySelector('#unified-technical'))host.textContent='통합 기술분석 보고서를 불러오는 중…';
 api(`/api/documents/${doc}/technical-report`).then(value=>{if(activeDoc?.id!==doc||host.dataset.ticket!==ticket)return;host.innerHTML=value.html;host.dataset.key=key;host.dataset.dirty='';host.oninput=()=>host.dataset.dirty='yes';host.onchange=()=>host.dataset.dirty='yes';window.URSTechnicalReport?.mount(host,doc);}).catch(error=>{if(host.dataset.ticket===ticket)host.textContent=error.message;}).finally(()=>{if(host.dataset.ticket===ticket)host.dataset.loading='';});
}
function mountFlow(){
 if(!activeDoc||!detail)return;
 if(!detail.flow)throw new Error('단계별 화면 API가 없는 이전 서버입니다. 서버 업데이트·재시작이 필요합니다.');
 const root=$('review');
 if(!$('flow-header')){
  const header=element('section','','flow-header');header.id='flow-header';const label=element('div');const count=element('p','','flow-kicker');count.id='flow-count';const title=element('h3');title.id='flow-title';label.append(count,title);const dots=element('div','','flow-dots');dots.id='flow-dots';dots.setAttribute('aria-label','작업 진행');header.append(label,dots);root.querySelector('.intro').after(header);
  let previous=header;for(let i=0;i<5;i++){const panel=element('section','','flow-panel');panel.id='flow-panel-'+i;panel.dataset.workflowPanel=i;panel.setAttribute('aria-labelledby','flow-title');flowBank.append(panel);previous=panel;}
  const nav=element('nav','','flow-nav');nav.id='flow-nav';nav.setAttribute('aria-label','단계 이동');const back=element('button','← 이전 단계');back.id='flow-back';back.type='button';const note=element('p','','flow-state');note.id='flow-state';note.setAttribute('role','status');const next=element('button','다음 단계 →','primary');next.id='flow-next';next.type='button';nav.append(back,note,next);root.append(nav);
  const historyLink=element('a','실행 기록 보기');historyLink.id='flow-history-link';historyLink.target='_blank';historyLink.rel='noopener';$('review-toolbar').append(historyLink);
  const archive=element('a');archive.id='saved-reviews-link';archive.target='_blank';archive.rel='noopener';$('review-toolbar').append(archive);
  const link=element('a');link.id='flow-report-link';link.target='_blank';link.rel='noopener';link.className='download primary';$('review-toolbar').prepend(link);
  const edit=element('button','문구 바꾸기');edit.id='edit-report-text';edit.type='button';const editState=element('p','','text-edit-state');editState.id='report-text-state';editState.setAttribute('role','status');$('review-toolbar').insertBefore(edit,$('flow-report-link').nextSibling);root.querySelector('.intro').append(editState);
 }
 const info=detail.flow;let index=flowScreens.get(activeDoc.id)??0;
 while(index>0&&!info.steps[index].can_enter)index--;flowScreens.set(activeDoc.id,index);
 for(let i=0;i<5;i++){const page=$('flow-panel-'+i);page.hidden=false;if(i!==index&&page.parentNode!==flowBank)flowBank.append(page);}
 if($('flow-panel-'+index).parentNode!==root)root.insertBefore($('flow-panel-'+index),$('flow-nav').nextSibling);root.dataset.currentStep=String(index+1);
 document.title=`${index+1}단계 · ${info.steps[index].title} | URS`;
 writeFlowLocation(index,'replace');
 $('saved-reviews-link').href=`/api/documents/${activeDoc.id}/saved-reviews.html`;$('saved-reviews-link').textContent=`저장된 검증 결과 · ${(detail.saved_reviews||[]).length}건`;
 $('flow-history-link').href=`/api/documents/${activeDoc.id}/verification.html`;
 $('flow-count').textContent=`${index+1} / ${info.steps.length} 단계`;$('flow-title').textContent=info.steps[index].title;
 $('flow-dots').replaceChildren();for(const step of info.steps){const dot=element('span','','flow-dot'+(step.passed?' done':'')+(step.index===index?' active':''));dot.setAttribute('aria-label',`${step.index+1}단계 ${step.passed?'완료':'미완료'}`);if(step.index===index)dot.setAttribute('aria-current','step');$('flow-dots').append(dot);}
 const panels=Array.from({length:5},(_,i)=>$('flow-panel-'+i));
 for(const id of ['html-access','html-result'])if($(id).parentNode!==panels[0])panels[0].append($(id));if($('layout-editor').parentNode!==panels[1])panels[1].append($('layout-editor'));
 const verifyBox=$('view-verification').parentElement;const verifyPanel=panels[2];if(verifyBox.parentNode!==verifyPanel&&verifyBox.parentNode?.id!=='review-result-archive')verifyPanel.append(verifyBox);$('view-analysis').textContent='분석 실행 기록 보기 (상세)';const analysisBox=$('view-analysis').parentElement;if(!$('analysis-archive')){const archive=element('details');archive.id='analysis-archive';archive.append(element('summary','분석 실행·저장 기록 (상세)'));panels[3].append(archive);}if(analysisBox.parentNode!==$('analysis-archive'))$('analysis-archive').append(analysisBox);if($('approval-panel').parentNode!==panels[4])panels[4].append($('approval-panel'));
 if(!$('review-css-repair')){
  const box=element('section','','review-css-repair');box.id='review-css-repair';box.style.cssText='border-top:1px solid #dce6ed;margin-top:20px;padding-top:16px';
  const toggle=element('button','독립검증에서 찾은 항목 선택');toggle.type='button';toggle.id='review-css-open';
  const form=element('div');form.id='review-css-form';form.hidden=true;form.style.cssText='max-width:720px;margin-top:16px';
  const findings=element('div');findings.id='review-css-records';const chooseAll=element('button','모두 선택');chooseAll.type='button';chooseAll.id='review-css-all';
  const runSelected=element('button','선택한 문제 수정 · 유료 API','primary');runSelected.id='review-css-selected-run';runSelected.type='button';runSelected.disabled=true;
  const selectionNote=element('p');selectionNote.id='review-selected-summary';selectionNote.setAttribute('role','status');const selectedLink=element('a','선택한 항목 확인·수정 (무료 새 탭)');selectedLink.id='review-selected-details';selectedLink.target='_blank';selectedLink.rel='noopener';selectedLink.className='download';selectedLink.style.cssText='margin-right:12px;margin-bottom:12px';selectedLink.hidden=true;
  const manual=element('details');manual.id='review-css-manual';manual.append(element('summary','화면 캡처로 추가 수정 (선택)'));
  const captureLabel=element('label','참고 화면 캡처 첨부');captureLabel.htmlFor='review-css-captures';const captureInput=element('input');captureInput.type='file';captureInput.multiple=true;captureInput.accept='image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp';captureInput.id='review-css-captures';captureInput.hidden=true;const chooseCapture=element('button','캡처 파일 선택');chooseCapture.type='button';chooseCapture.id='review-css-choose-capture';chooseCapture.onclick=()=>captureInput.click();const captureCount=element('span','0 / 3장');captureCount.id='review-css-capture-count';captureCount.style.marginLeft='12px';
  const previews=element('div');previews.id='review-css-capture-previews';const drop=element('div','캡처를 붙여넣기(Ctrl+V), 끌어 놓기 또는 파일 선택 · 최대 3장');drop.tabIndex=0;drop.id='review-css-capture-drop';drop.style.cssText='border:1px dashed #91abb8;padding:14px;margin:12px 0';
  const pagesLabel=element('p','고칠 원문 쪽 선택 (여러 쪽 선택 가능)');const capturePages=element('div');capturePages.id='review-css-capture-pages';capturePages.style.cssText='display:flex;flex-wrap:wrap;gap:12px;max-height:160px;overflow:auto;margin:12px 0';
  const noteLabel=element('label','추가 요청 (선택사항)');noteLabel.htmlFor='review-css-notes';const notes=element('textarea');notes.id='review-css-notes';notes.rows=3;notes.placeholder='추가로 원하는 사항이 있을 때만 적으세요.';
  const runManual=element('button','캡처 요청으로 CSS 수정 · 유료 API','primary');runManual.id='review-css-run';runManual.type='button';
  const hint=element('p','독립검증의 수정·점검 항목입니다. 원문 자체의 고객 확인 사항은 고객 질문 문서로 분리했습니다.');
  const state=element('p');state.id='review-css-state';state.setAttribute('role','status');const link=element('a','수정된 보고서 보기');link.id='review-css-result';link.target='_blank';link.rel='noopener';link.hidden=true;
  manual.append(captureLabel,captureInput,chooseCapture,captureCount,drop,previews,pagesLabel,capturePages,noteLabel,notes,element('p','이 캡처는 수정 참고용이며 보고서 사진으로 삽입하지 않습니다.','muted small'),runManual);form.append(findings,chooseAll,selectionNote,selectedLink,runSelected,hint,manual);box.append(toggle,form,state,link);verifyPanel.append(box);
  let targetContext=null,cssRunning=false,selectionKey='',referenceFiles=[];
  function resetCustom(){referenceFiles=[];captureInput.value='';previews.replaceChildren();captureCount.textContent='0 / 3장';notes.value='';manual.open=false;for(const n of capturePages.querySelectorAll('input'))n.checked=false;}
  box.resetCSSRequest=resetCustom;
  function drawCaptures(){captureCount.textContent=`${referenceFiles.length} / 3장`;previews.replaceChildren();for(const [index,file] of referenceFiles.entries()){const figure=element('div');figure.style.cssText='display:inline-flex;flex-direction:column;gap:8px;margin:10px';const image=element('img');image.src=file.data_url;image.alt=file.name;image.style.cssText='max-width:200px;max-height:140px;object-fit:contain';const remove=element('button','이 캡처 제거');remove.type='button';remove.disabled=cssRunning;remove.onclick=()=>{referenceFiles.splice(index,1);drawCaptures();};figure.append(image,element('span',file.name),remove);previews.append(figure);}}
  async function addCaptures(files){if(cssRunning)return;try{const picked=[...files];if(picked.length+referenceFiles.length>3)throw new Error('캡처는 최대 3장까지 첨부하세요.');if(picked.some(f=>f.size>5*1024*1024)||picked.reduce((n,f)=>n+f.size,0)+referenceFiles.reduce((n,f)=>n+f.bytes,0)>10*1024*1024)throw new Error('한 장 5MB·전체 10MB 이하로 첨부하세요.');const next=[];for(const file of picked){const mime=file.type||({'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp'})[file.name.split('.').pop().toLowerCase()];if(!['image/png','image/jpeg','image/webp'].includes(mime))throw new Error('PNG·JPG·WebP 캡처를 선택하세요.');const bytes=new Uint8Array(await file.arrayBuffer());let data='';for(let i=0;i<bytes.length;i+=8192)data+=String.fromCharCode(...bytes.subarray(i,i+8192));next.push({name:file.name,data_url:`data:${mime};base64,${btoa(data)}`,bytes:file.size});}referenceFiles.push(...next);drawCaptures();state.textContent=`참고 캡처 ${referenceFiles.length}장 첨부 · 아직 API를 호출하지 않았습니다.`;}catch(error){state.textContent=error.message;}finally{captureInput.value='';}}
  captureInput.onchange=()=>addCaptures(captureInput.files);drop.onpaste=event=>{const files=[...(event.clipboardData?.files||[])];if(files.length){event.preventDefault();addCaptures(files);}};drop.ondragover=event=>event.preventDefault();drop.ondrop=event=>{event.preventDefault();addCaptures(event.dataTransfer.files);};
  function selection(){return [...findings.querySelectorAll('input[type=checkbox]:checked')].map(n=>n.value);}
  function cssSelection(){return selection().filter(id=>targetContext?.review?.issues.some(i=>i.id===id&&i.css_eligible));}
  function updateSelection(){const ids=selection(),css=cssSelection(),items=(targetContext?.review?.issues||[]).filter(i=>ids.includes(i.id));runSelected.disabled=cssRunning||!css.length;chooseAll.disabled=cssRunning;runManual.disabled=cssRunning;toggle.disabled=cssRunning;for(const input of [...findings.querySelectorAll('input,select'),...capturePages.querySelectorAll('input')])input.disabled=cssRunning;notes.readOnly=cssRunning;captureInput.disabled=cssRunning;chooseCapture.disabled=cssRunning;for(const button of previews.querySelectorAll('button'))button.disabled=cssRunning;runSelected.textContent=css.length?`선택한 CSS 문제 ${css.length}개 수정 · 유료 API`:'선택한 CSS 문제 수정 · 유료 API';
   let needsPage=false;for(const row of findings.children){const input=row.querySelector('[data-css-issue]'),needed=!!row.querySelector('[data-css-page]')&&ids.includes(input?.value);row.classList.toggle('needs-page-row',needed);needsPage||=needed;}findings.classList.toggle('needs-page-selection',needsPage);
   selectionNote.textContent=ids.length?`선택 ${ids.length}개 · CSS ${css.length}개 · 문구 ${items.filter(i=>i.action?.kind==='text').length}개 · 프로그램 점검 ${items.filter(i=>i.action?.kind==='program').length}개`:'확인할 항목을 여러 개 체크할 수 있습니다.';selectedLink.hidden=!ids.length;
   if(ids.length&&targetContext?.review){const r=targetContext.review,url=new URL(`/api/documents/${activeDoc.id}/target-result.html`,location.origin);url.searchParams.set('target',r.target);url.searchParams.set('stage','verify');url.searchParams.set('attempt',r.attempt);url.searchParams.set('selected_issues',ids.join(','));url.searchParams.set('selected_source_sha',r.payload_sha256);url.hash='findings';selectedLink.href=url.pathname+url.search+url.hash;}
   for(const panel of findings.querySelectorAll('[data-review-details]'))panel.hidden=!ids.includes(panel.dataset.reviewDetails);if(selectionKey)try{sessionStorage.setItem(selectionKey,JSON.stringify(ids));}catch{}chooseAll.textContent=ids.length===findings.querySelectorAll('input[type=checkbox]').length?'선택 해제':'모두 선택';}
  chooseAll.onclick=()=>{const check=selection().length!==findings.querySelectorAll('input[type=checkbox]').length;for(const n of findings.querySelectorAll('input[type=checkbox]'))n.checked=check;updateSelection();};
  toggle.onclick=async()=>{
   form.hidden=!form.hidden;if(form.hidden)return;toggle.disabled=true;
   try{
    const docId=activeDoc.id;targetContext=await api(`/api/documents/${docId}/review-css-targets`);capturePages.replaceChildren();for(const number of [...new Set(targetContext.targets.map(t=>t.page))]){const label=element('label');const check=element('input');check.type='checkbox';check.value=number;check.dataset.capturePage=number;label.append(check,document.createTextNode(' '+number+'쪽'));capturePages.append(label);}
    findings.replaceChildren();const review=targetContext.review;const entries=review?.issues||[];
    findings.append(element('p',review?`독립검증 기록 · 보고서 버전 ${review.revision} → 수정 대상 버전 ${targetContext.revision}`:'현재 보고서에 연결된 독립검증 기록이 없습니다.'));
    selectionKey=review?'urs-css-selected:'+docId+':'+review.target+':'+review.attempt+':'+review.payload_sha256:'';let remembered=[];try{remembered=JSON.parse(sessionStorage.getItem(selectionKey)||'[]');if(!Array.isArray(remembered))remembered=[];}catch{}
    const params=new URL(location.href).searchParams;const preset=params.get('css_issues')?.split(',')||[];
    const matches=review&&params.get('css_review_target')===review.target&&Number(params.get('css_review_attempt'))===review.attempt&&params.get('css_review_sha')===review.payload_sha256;
    if(preset.length&&!matches)state.textContent='검증 기록이 변경됐습니다. 현재 목록에서 다시 선택하세요.';
    for(const item of entries){
     const row=element('section');row.style.cssText='padding:16px 0;border-bottom:1px solid #dce6ed;margin-bottom:12px';
     const check=element('input');check.type='checkbox';check.value=item.id;check.dataset.cssIssue=item.id;check.checked=(matches?preset:remembered).includes(item.id);check.onchange=updateSelection;
     const text=element('span',`${item.action?.label||'확인'} · ${item.pages.length?'원문 '+item.pages.join('·')+'쪽':'쪽수 기록 없음'} · ${item.title}`);const title=element('label');title.style.cssText='display:flex;align-items:flex-start;gap:12px;font-weight:650';check.style.cssText='width:18px;height:18px;flex:none;margin-top:5px';title.append(check,text);row.append(title);
     if(item.applied)row.append(element('p','수정 저장됨 · 보고서 버전 '+item.applied.applied_revision));else if(item.no_change)row.append(element('p','수정 불필요로 기록됨'));
     if(item.problem)row.append(element('p',item.problem));
     if(item.scope?.mode==='actual_image_regions')row.append(element('p','기록에 쪽수가 없어 현재 HTML의 '+item.scope.pages.join('·')+'쪽 사진·도면 영역에 한해 수정합니다.','muted small'));
     if(item.css_eligible&&!item.scope?.ready){const pageLabel=element('label','수정할 원문 쪽');const pageSelect=element('select');pageSelect.dataset.cssPage=item.id;pageSelect.append(element('option','쪽 선택'));pageSelect.firstChild.value='';for(const number of [...new Set(targetContext.targets.map(t=>t.page))]){const option=element('option','원문 '+number+'쪽');option.value=number;pageSelect.append(option);}pageLabel.append(pageSelect);row.append(element('p',item.scope?.reason||'수정할 쪽을 선택하세요.'),pageLabel);}
     const extra=element('div');extra.dataset.reviewDetails=item.id;extra.hidden=true;
     for(const [key,label] of [['question','고객에게 확인할 질문'],['before','검증 당시 문구'],['after','검증 결과의 수정안'],['why','판단 근거'],['how','권장 조치']])if(item[key]){extra.append(element('strong',label),element('p',item[key]));}
     if(item.action?.kind==='text')extra.append(element('p','문구는 선택한 항목 확인·수정 버튼에서 원문과 비교한 뒤 무료로 저장할 수 있습니다.'));
     if(item.action?.kind==='customer')extra.append(element('p','고객에게 확인할 내용입니다. CSS 수정으로 조건을 확정하지 않습니다.'));
     if(item.action?.kind==='program')extra.append(element('p','프로그램 점검 항목입니다. 선택 항목 보기에서 저장된 근거를 확인하세요.'));
     row.append(extra);
     findings.append(row);
    }
    if(!entries.length)findings.append(element('p','이 검증 기록에는 수정·점검할 항목이 없습니다. 고객 질문은 별도 문서에서 확인하세요.'));
    chooseAll.hidden=entries.length<2;runSelected.hidden=!entries.length;updateSelection();
    if(!preset.length||matches)state.textContent=entries.length?`저장 버전 ${targetContext.revision} · 고칠 문제를 체크하세요. 직접 설명을 다시 쓰지 않아도 됩니다.`:`저장 버전 ${targetContext.revision} · 수정·점검 항목이 없습니다. 고객 질문은 고객 질문 문서에서 확인하세요.`;
    const url=new URL(location.href);for(const key of ['css_issues','css_review_target','css_review_attempt','css_review_sha'])url.searchParams.delete(key);history.replaceState(history.state,'',url);
   }catch(error){state.textContent=error.message;form.hidden=true;}finally{toggle.disabled=false;}
  };
  async function execute(selected){
   try{
    if(!targetContext||targetContext.document!==activeDoc.id)throw new Error('현재 검증 목록을 다시 여세요.');
    let scope={sha256:targetContext.sha256};
    if(selected){
     const review=targetContext.review,ids=cssSelection(),pages={};if(!review||!ids.length)throw new Error('CSS로 수정할 항목을 체크하세요. 문구와 고객 확인은 선택 항목 확인·수정으로 열 수 있습니다.');
     for(const ident of ids){const item=review.issues.find(i=>i.id===ident);if(!item.scope?.ready){const value=findings.querySelector(`[data-css-page="${ident}"]`)?.value;if(!value)throw new Error('쪽수가 없는 항목의 수정할 쪽을 선택하세요.');pages[ident]=Number(value);}}
     scope.review_selection={target:review.target,attempt:review.attempt,payload_sha256:review.payload_sha256,issue_ids:ids,page_overrides:pages};
    }else{const pages=[...capturePages.querySelectorAll('input:checked')].map(n=>Number(n.value));if(!referenceFiles.length)throw new Error('추가 수정에 참고할 화면 캡처를 첨부하세요.');if(!pages.length)throw new Error('캡처 요청으로 고칠 원문 쪽을 체크하세요. 여러 쪽을 선택할 수 있습니다.');scope.custom_pages=pages;}
    if(!confirm((selected?`전체 선택 ${selection().length}개 중 CSS 문제 ${cssSelection().length}개`:'캡처로 요청한 영역')+'의 CSS만 수정합니다. 유료 API를 1회 호출하고 성공하면 새 버전으로 저장합니다. 진행할까요?'))return {cancelled:true};
    cssRunning=true;updateSelection();const docId=activeDoc.id,base=`/api/documents/${docId}`;const accepted=await api(base+'/review-css-edit',{revision:targetContext.revision,notes:selected?'':notes.value,scope,references:selected?[]:referenceFiles.map(({name,data_url})=>({name,data_url}))});state.textContent='선택한 검증 문제 CSS 수정 중 · 기존 보고서는 유지됩니다.';
    while(true){await new Promise(r=>setTimeout(r,1000));const response=await api(base+'/layout-edit');const job=accepted.attempt?response.history.find(j=>j.id===accepted.attempt):response;if(!job)throw new Error('접수한 수정 작업 상태를 확인할 수 없습니다. 자동 재호출하지 않습니다.');if(job.state==='failed')throw new Error(job.reason);if(job.state==='finished'){link.href=base+`/report.html?revision=${job.result_revision}`;link.hidden=false;state.textContent=`선택 부분 CSS 수정 완료 · 새 버전 ${job.result_revision}`;targetContext=null;form.hidden=true;resetCustom();if(activeDoc?.id===docId)await refreshReview();return {state:'completed',message:`선택 부분 CSS 수정 완료 · 새 버전 ${job.result_revision}`};}}
   }catch(error){state.textContent='선택 부분 CSS 수정 실패 · '+error.message;throw error;}finally{cssRunning=false;updateSelection();}
  }
  runSelected.onclick=()=>busy(runSelected,()=>execute(true));runManual.onclick=()=>busy(runManual,()=>execute(false));
 }
 if($('review-css-repair').dataset.document!==activeDoc.id){$('review-css-repair').dataset.document=activeDoc.id;$('review-css-form').hidden=true;$('review-css-state').textContent='';$('review-css-result').hidden=true;$('review-css-repair').resetCSSRequest();}
 if(index===2&&new URL(location.href).searchParams.get('repair')==='css'){const url=new URL(location.href);url.searchParams.delete('repair');history.replaceState(history.state,'',url);$('review-css-form').hidden=true;$('review-css-repair').dataset.inlineOpened='yes';queueMicrotask(()=>$('review-css-open').click());}
 $('review-results').hidden=true;$('advanced-targets').hidden=true;$('approval-panel').hidden=false;
 if($('process-buttons').parentNode!==panels[index])panels[index].prepend($('process-buttons'));
 for(const group of [...$('process-buttons').children])if(group.dataset.operation)flowOperations.set(group.dataset.operation,group);
 for(const [kind,group] of flowOperations){group.hidden=false;const belongs=kind==='report'&&index===0||kind==='verify'&&index===2||kind==='analyze'&&index===3;const host=belongs?$('process-buttons'):flowBank;if(group.parentNode!==host)host.append(group);
  if(!group.querySelector('.flow-cost')){const folded=element('details','','flow-cost');folded.append(element('summary','예상 비용·설정 상세'));for(const n of [...group.querySelectorAll('p.small')])if(n.textContent.startsWith('이번 1회')||n.textContent.startsWith('예상 비용'))folded.append(n);const estimate=[...group.querySelectorAll('button')].find(b=>b.textContent.includes('비용 확인'));if(estimate)folded.append(estimate);group.append(folded);}
 }
 // One post-CSS verification, including append-only employee corrections.
 if(index===2&&info.initial_review?.model_status){const r=info.initial_review;$('view-verification').disabled=false;$('view-verification').onclick=()=>window.open(`/api/documents/${activeDoc.id}/target-result.html?target=${encodeURIComponent(r.target)}&stage=verify&attempt=${r.attempt}`,'_blank','noopener');$('verification-result-note').textContent=`보고서 버전 ${r.revision}`;}
 if(index===2&&info.review_completion){
  const review=detail.current_review?.reviews.verify,older=(detail.saved_reviews||[]).filter(r=>r.stage==='verify'&&r.revision!==info.revision);
  const note=review?.running?'현재 보고서 버전 '+info.revision+' 독립검증 실행 중입니다.':review?.failure?'현재 보고서 버전 '+info.revision+' 독립검증 실패: '+review.failure:info.review_completion.reason;
  $('verification-result-note').textContent=note+(older.length?' · 이전 보고서 버전 '+[...new Set(older.map(r=>r.revision))].join(', ')+'의 검증 결과가 저장돼 있습니다. 상단 저장된 검증 결과에서 볼 수 있습니다.':'');
 }
 if(!$('review-journey')){const guide=element('section','','review-journey');guide.id='review-journey';const title=element('h3');title.id='review-journey-title';const text=element('p');text.id='review-journey-text';const action=element('button','','primary');action.type='button';action.id='review-primary-action';guide.append(title,text,action);verifyPanel.prepend(guide);}
 const complete=info.review_completion?.complete;const pending=info.review_completion?.pending?.length||0;const running=!!detail.current_review?.reviews.verify?.running;const failed=detail.current_review?.reviews.verify?.failure;const hasResult=!$('view-verification').disabled;const startVerify=[...$('process-buttons').querySelectorAll('button')].find(b=>b.textContent==='독립 검증 실행');
 $('review-journey').classList.toggle('complete',!!complete);
 $('review-journey-title').textContent=complete?'독립검증 검토가 끝났습니다':failed?'최근 독립검증에 실패했습니다':running?'독립검증 실행 중입니다':pending?`남은 확인 항목 ${pending}개`:'독립검증 결과를 확인하세요';
 $('review-journey-text').textContent=complete?'다음 화살표를 누르면 기술 쟁점·고객 질문·이메일을 함께 보는 기술분석 보고서로 이동합니다. 이동은 무료입니다.':failed?failed+' 이전 검증 기록은 보존된 열람용 자료입니다. 새 검증은 실행 버튼을 눌렀을 때만 유료로 진행합니다.':hasResult?'검증 결과에서 남은 항목을 확인하세요. 문구 항목은 ‘수정 저장’ 또는 ‘수정 불필요’로 처리합니다. '+info.review_completion.reason:running?'결과가 저장되면 이 화면의 버튼이 자동으로 바뀝니다.':info.review_completion.reason+' 독립검증 실행 버튼을 누른 뒤 결과를 확인하세요. 실행할 때만 API 비용이 발생합니다.';
 $('review-primary-action').textContent=complete?'검토한 항목 보기':running?'독립검증 실행 중…':failed&&hasResult?'이전 검증 기록 보기':hasResult?'검증 결과 열고 처리하기':'독립검증 시작 · 유료 API';
 $('review-primary-action').disabled=running||!complete&&!hasResult&&(!startVerify||startVerify.disabled);
 const availableReview=detail.current_review?.reviews.verify;const displayedReview=failed&&availableReview?.attempt?{target:detail.current_review?.id||`displayed:${activeDoc.id}:${info.revision}`,attempt:availableReview.attempt}:info.initial_review;
 const inlineCSS=new URL(location.href).searchParams.get('inline_css')==='1';
 if(inlineCSS){
  document.body.classList.add('inline-css-editor');$('review-css-repair').hidden=false;
  if(!$('review-css-repair').dataset.inlineOpened){$('review-css-repair').dataset.inlineOpened='yes';if(!new URL(location.href).searchParams.has('repair')&&$('review-css-form').hidden)queueMicrotask(()=>$('review-css-open').click());}
 }else{
  $('review-css-repair').hidden=true;
  $('review-primary-action').hidden=!hasResult;
  if(index===2&&hasResult){if(!$('review-run-options')){const advanced=element('details');advanced.id='review-run-options';advanced.append(element('summary','독립 재검증 (선택·유료)'));verifyPanel.append(advanced);}if($('process-buttons').parentElement!==$('review-run-options'))$('review-run-options').append($('process-buttons'));}
  if(!$('review-result-archive')){const archive=element('details');archive.id='review-result-archive';archive.append(element('summary','검증 기록·별도 창 (상세)'));verifyPanel.append(archive);}if(verifyBox.parentElement!==$('review-result-archive'))$('review-result-archive').append(verifyBox);
  if(!$('review-inline-result')){const frame=element('iframe');frame.id='review-inline-result';frame.title='독립검증 항목 확인·수정';frame.hidden=true;verifyPanel.append(frame);}
  const reviewFrame=$('review-inline-result'),binding=JSON.stringify([activeDoc.id,displayedReview?.target,displayedReview?.attempt]);if(reviewFrame.dataset.binding!==binding){reviewFrame.hidden=true;reviewFrame.removeAttribute('src');reviewFrame.style.height='';reviewFrame.dataset.binding=binding;}
  $('review-primary-action').textContent=complete?'검토한 항목 보기':running?'독립검증 실행 중…':failed&&hasResult?'이전 검증 기록 확인':hasResult?'검증 항목 확인·수정':'독립검증 시작 · 유료 API';
 }
 $('review-primary-action').onclick=()=>{if(!hasResult)return startVerify?.click();const source=displayedReview;if(!source)return;const frame=$('review-inline-result'),url=`/api/documents/${activeDoc.id}/target-result.html?target=${encodeURIComponent(source.target)}&stage=verify&attempt=${source.attempt}&embedded=1`;if(frame.getAttribute('src')!==url)frame.src=url;frame.hidden=false;frame.scrollIntoView({block:'start'});};
 const repairLink=$('review-css-open');if(inlineCSS)repairLink.hidden=true;
 if(inlineCSS&&!document.body.dataset.inlineResize){document.body.dataset.inlineResize='yes';new ResizeObserver(()=>parent.postMessage({type:'urs-inline-height',height:Math.ceil(document.body.getBoundingClientRect().height)},location.origin)).observe(document.body);}


 if(index===3)mountUnifiedTechnical(panels[3],info);
 $('edit-layout').disabled=$('edit-layout').disabled||!info.steps[1].can_enter;
 $('flow-next').textContent=index===3?(info.analysis?.reused?'저장된 분석 확인 후 다음 →':'검토 마치고 다음 →'):index===2?'다음: 기술분석 보고서 →':'다음 단계 →';
 $('flow-back').disabled=index===0;$('flow-next').disabled=index===4||!info.steps[index].passed||!info.steps[index+1].can_enter;
 $('flow-state').textContent=index===3&&info.steps[index].passed?(info.analysis?.reused?'기존 분석 확인됨 · 재실행 없이 이동 가능 · ':'분석 결과 저장됨 · ')+({PASS:'AI 판정 PASS',NEEDS_REVIEW:'확인 필요',FAIL:'오류 발견'}[info.analysis?.status]||'판정 확인'):(info.steps[index].passed?'완료':info.steps[index].reason);$('flow-state').classList.toggle('passed',info.steps[index].passed);
 $('flow-report-link').hidden=!info.revision;if(info.revision){$('flow-report-link').href=`/api/documents/${activeDoc.id}/report.html?revision=${info.revision}`;$('flow-report-link').textContent=`사진 포함 보고서 열기 · 버전 ${info.revision}`;}
 const editingDocument=activeDoc.id;
 if($('report-text-state').dataset.document!==editingDocument){$('report-text-state').textContent='';$('report-text-state').dataset.document=editingDocument;}
 $('edit-report-text').disabled=!info.revision;
 $('edit-report-text').onclick=()=>window.URSReportText?window.URSReportText.open({document:editingDocument,onSaved:async saved=>{
  if(activeDoc?.id!==editingDocument)return;const id=editingDocument;flowScreens.set(id,0);await refreshReview();if(activeDoc?.id!==id)return;
  const current=detail.current_report;$('report-preview').src=`/api/documents/${id}/report.html?revision=${current.revision}`;$('html-result').hidden=false;
  $('report-text-state').textContent=`저장 완료 · 새 버전 ${saved.revision}. 수정본은 바로 열람·다운로드할 수 있습니다. 검증·승인은 수정 전 이력으로 남습니다.`+(saved.layout_status&&saved.layout_status!=='PASS'?' 배치 확인이 필요합니다. 문구가 길어져 넘치는지 확인하세요.':'');
  message('문구 수정 저장 완료 · 새 버전 '+saved.revision+' · OpenAI 호출 없음');
 }}):message('문구 수정 화면을 불러오지 못했습니다. 서버를 업데이트·재시작하고 새로고침해 주세요.');
 const modified=detail.current_report?.metadata?.employee_edit_unverified||detail.current_report?.metadata?.generation_kind==='employee_free_edit';
 if(modified)$('report-text-state').textContent=detail.status.approved?'직원 문구 수정본 · 현재 버전 직원 승인 완료.':info.review_completion?.status==='AI_PASS'?'직원 문구 수정본 · 현재 버전 독립검증 통과.':info.review_completion?.complete?'직원 문구 수정본 · 직원 검토 완료 · AI 재검증 전.':'직원 문구 수정본 · 이전 검증·분석·승인은 수정 전 이력입니다. 열람·다운로드할 수 있습니다.';
 if(modified&&detail.current_layout?.status!=='PASS')$('report-text-state').textContent+=' 배치 확인이 필요합니다.';
 if(!modified)$('report-text-state').textContent='';
 const move=async step=>{const accepted=await api(`/api/documents/${activeDoc.id}/workflow-step`,{step,revision:info.revision});detail.flow=accepted;flowScreens.set(activeDoc.id,accepted.active);writeFlowLocation(accepted.active,'push');renderReview();$('flow-header').scrollIntoView({block:'start'});};
 const navigate=async target=>{root.inert=true;root.setAttribute('aria-busy','true');$('flow-back').disabled=true;$('flow-next').disabled=true;try{await move(target);}catch(error){message(error.message);}finally{mountFlow();root.inert=false;root.setAttribute('aria-busy','false');}};
 $('flow-back').onclick=()=>navigate(index-1);$('flow-next').onclick=()=>navigate(index+1);
}

function readFlowLocation(){
 const url=new URL(location.href),css=url.pathname.match(/^\/documents\/([a-f0-9]{32})\/css\/?$/i);
 const id=css?.[1]||url.searchParams.get('document');const value=Number(url.searchParams.get('step')||1);
 return {id,step:css?1:Number.isInteger(value)&&value>=1&&value<=5?value-1:0};
}
function writeFlowLocation(index,method='replace'){
 if(!activeDoc)return;const url=new URL(location.href);
 url.pathname=index===1?'/documents/'+encodeURIComponent(activeDoc.id)+'/css':'/';
 if(index===1){url.searchParams.delete('document');url.searchParams.delete('step');}
 else{url.searchParams.set('document',activeDoc.id);url.searchParams.set('step',String(index+1));}
 if(method==='push'&&url.href===location.href)method='replace';history[method+'State']({document:activeDoc.id,step:index+1},'',url);
}

function closeFlowScreen(method=null){
 $('review').hidden=true;$('workspace').hidden=!csrf;activeDoc=null;$('report-preview').removeAttribute('src');
 for(let i=0;i<5;i++){const panel=$('flow-panel-'+i);if(panel)flowBank.append(panel);}
 document.title='URS AI REPORT SYSTEM';
 const url=new URL(location.href);url.pathname='/';url.searchParams.delete('document');url.searchParams.delete('step');
 if(method)history[method+'State']({},'',url);
}
async function restoreFlowLocation(){
 const ticket=++flowRouteTicket;const {id,step}=readFlowLocation();
 if(!id){if(activeDoc)closeFlowScreen();return;}
 if(!/^[a-f0-9]{32}$/i.test(id)){closeFlowScreen('replace');message('문서 주소를 확인하세요.');return;}
 try{
  if(activeDoc?.id===id){
   const accepted=await api(`/api/documents/${id}/workflow-step`,{step,revision:detail.flow.revision});if(ticket!==flowRouteTicket)return;
   detail.flow=accepted;flowScreens.set(id,accepted.active);renderReview();$('flow-header').scrollIntoView({block:'start'});
  }else{
   const found=await api(`/api/documents/${id}/detail`);if(ticket!==flowRouteTicket)return;
   if(!found.flow)throw new Error('현재 서버에 단계별 화면 API가 없습니다. 업데이트 후 서버를 재시작해 주세요.');
   await openReview({id,name:found.flow.document_name||'URS 보고서'},step,true);
  }
 }catch(error){
  if(ticket!==flowRouteTicket)return;
  if(!csrf){message(error.message);return;}
  if(activeDoc?.id===id){flowScreens.set(id,0);await refreshReview();writeFlowLocation(0,'replace');}else closeFlowScreen('replace');
  message(error.message);
 }
 if($('message').textContent==='문서의 다음 단계를 여는 중…')message('');
}
window.addEventListener('popstate',()=>{if(csrf)restoreFlowLocation().catch(error=>message(error.message));});

function failureText(reason){return reason.includes('대기시간(90초)')?'이전 실행 실패 기록 (당시 90초 제한): '+reason+' 다음 실행부터는 무제한 대기 정책을 적용합니다.':'최근 실패: '+reason;}
let reportCost=null;
function costText(q){if(!q||q.status!=='READY')return '예상 비용 미확인 · '+(q?.reason||'먼저 무료 비용 계산을 누르세요.')+' 입력 토큰 계산만 하며 보고서를 생성하지 않습니다.';
return `이번 1회 (설정 단가 기준): 입력 ${q.input_tokens.toLocaleString()} 토큰 $${q.input_cost_usd.toFixed(6)} + 최대 출력 ${q.max_output_tokens.toLocaleString()} 토큰 $${q.max_output_cost_usd.toFixed(6)} = 예상 상한 $${q.estimated_max_usd.toFixed(6)} / 1회 실행 한도 $${q.cap_usd.toFixed(2)}${q.blocked?' · 한도 초과':''}. 문서 누적액과 OpenAI 잔액은 별개이며 계정 잔액은 자동 조회하지 않습니다. 캐시 할인 전 예상 상한이며 실제 사용액은 응답 사용량으로 정산합니다.`+(q.layout_refinement_max_calls?" "+q.refinement_cost_note:"");}
'use strict';
let csrf = '', selected = null;
const a4Selections=new Map();
let a4PollTimer=null;
const $ = id => document.getElementById(id)||flowBank.querySelector('#'+id);
const stageNames = {source:'원본 보관',report:'HTML 보고서',verify:'독립 검증',analyze:'기술 분석',approval:'직원 승인'};
function message(text,operation='',state='info') { const node=$('message');node.textContent=text;node.dataset.operation=operation;node.dataset.state=state; }
async function api(path, data) {
  const response = await fetch(path, {method:data === undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:data === undefined?undefined:JSON.stringify(data)});
  const result = await response.json();
  if (!response.ok) { if (response.status === 401 && path !== '/api/login') signedOut(); throw new Error(result.error || '요청에 실패했습니다.'); }
  return result;
}
function signedOut() {$('api-connection-result').textContent='연결 미확인';costSettings=null;fillCostFields(null);$('cost-settings-feedback').textContent='';window.URSShared?.signedOut();$('workspace-settings').hidden=true;$('open-create-account').hidden=true;$('create-account-dialog').close();$('create-account-form').reset();$('create-account-feedback').textContent='';clearTimeout(a4PollTimer);a4Selections.clear();csrf='';selected=null;activeDoc=null;detail=null;$('workspace').hidden=true;$('identity').hidden=true;$('login-panel').hidden=false;$('review').hidden=true;$('report-preview').removeAttribute('src');$('report-prompt').value='';$('ai-model').value='';$('ai-effort').value='';$('ai-output-tokens').value='5000';$('ai-settings-summary').textContent='';$('documents').replaceChildren();$('project-list').replaceChildren();$('project-body').hidden=true;}
function element(tag,text,cls) { const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node; }
async function signedIn(){
 const me=await api('/api/me');csrf=me.csrf;const session=csrf;$('workspace-settings').hidden=me.can_manage_settings!==true;$('open-create-account').hidden=me.can_create_accounts!==true;$('upload').querySelector('input[type=file]').accept='.pdf,.docx,.doc,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document';if(me.uploads){$('upload-help').textContent=me.uploads.word_available?'PDF · Word(.docx, .doc) · 최대 20MB. Word 원본은 보관하고 PDF로 변환해 처리합니다.':'PDF · Word(.docx, .doc) · 최대 20MB. Word 파일도 선택할 수 있습니다. Word 등록에는 서버의 LibreOffice 설치가 필요합니다.';}$('username').textContent=me.username;$('login-panel').hidden=true;$('workspace').hidden=!!readFlowLocation().id;$('identity').hidden=false;
 if(readFlowLocation().id)message('문서의 다음 단계를 여는 중…');
 const apply=fn=>value=>{if(csrf===session)fn(value);};
 const requests=[projects(session),window.URSShared?.signedIn(me)];if(me.can_manage_settings===true)requests.push(api('/api/settings/report-timeout').then(apply(renderReportTimeout)),api('/api/settings/ai').then(apply(renderAISettings)),api('/api/settings/cost').then(apply(renderCostSettings)),api('/api/settings/report').then(apply(value=>{$('report-prompt').value=value.prompt;$('prompt-version').textContent=value.version?`저장 버전 ${value.version}`:'저장 전';})));const settings=Promise.allSettled(requests).then(results=>{if(csrf===session&&results.some(r=>r.status==='rejected'))message('일부 설정을 불러오지 못했습니다. 문서 작업은 계속할 수 있습니다.');});
 // Document navigation needs the authenticated session, not workspace/settings hydration.
 if(!readFlowLocation().id)await settings;
}

async function projects(session=csrf) {
  const list=await api('/api/projects');if(csrf!==session)return;$('metric-projects').textContent=String(list.length);$('project-list').replaceChildren();
  if(!list.length)$('project-list').append(element('p','프로젝트가 없습니다. 새 프로젝트를 만들어 주세요.','muted small'));
  for(const project of list){
   if(selected?.id===project.id){selected={...project};$('project-title').textContent=project.title;}
   const row=element('div',null,'project-row');const button=element('button',project.title,'project'+(selected?.id===project.id?' active':''));button.type='button';button.onclick=()=>choose(project).catch(e=>message(e.message));
   const edit=element('button','이름 변경','project-rename');edit.type='button';edit.setAttribute('aria-label',project.title+' 이름 변경');
   const form=element('form',null,'project-rename-form');form.hidden=true;const label=element('label','프로젝트 이름');const input=element('input');input.required=true;input.maxLength=200;input.value=project.title;label.append(input);const save=element('button','저장','primary');save.type='submit';const cancel=element('button','취소');cancel.type='button';const feedback=element('p',null,'small');feedback.setAttribute('role','status');
   edit.onclick=()=>{form.hidden=false;input.focus();input.select();};cancel.onclick=()=>{form.hidden=true;input.value=project.title;feedback.textContent='';};
   form.onsubmit=async event=>{event.preventDefault();const currentSession=csrf;save.disabled=true;cancel.disabled=true;try{const result=await api('/api/projects/'+project.id+'/rename',{title:input.value,expected_title:project.title});if(csrf!==currentSession)return;await projects(currentSession);message('프로젝트 이름을 변경했습니다.');}catch(error){feedback.textContent=error.message;}finally{save.disabled=false;cancel.disabled=false;}};
   form.append(label,save,cancel,feedback);row.append(button,edit,form);$('project-list').append(row);
  }
}
async function choose(project) { selected=project;$('project-title').textContent=project.title;$('project-body').hidden=false;document.querySelector('.selection-hint').hidden=true;await projects();await documents(); }
async function documents() {
  const project=selected;const docs=await api(`/api/projects/${project.id}/documents`);if(selected?.id!==project.id)return;
  $('documents').replaceChildren();$('metric-documents').textContent=String(docs.length);$('metric-approved').textContent='0';let approvedCount=0;
  if(!docs.length)$('documents').append(element('p','등록된 원본이 없습니다.','muted'));
  for(const doc of docs){
    const status=await api(`/api/documents/${doc.id}/status`);if(selected?.id!==project.id)return;
    if(status.approved){approvedCount++;$('metric-approved').textContent=String(approvedCount);}const row=element('article','','document');row.append(element('h4',doc.source_name||doc.name),element('p',doc.source_format?`Word 원본 보관 · 변환 PDF ${doc.pages}페이지`:`${doc.pages}페이지 · 원본 보관`,'muted small'));
    const stages=element('div','','stages');
    stages.append(element('span',status.approved?'승인 완료':['current','previous'].includes(status.report_readability)?'보고서 검토 이어가기':'보고서 생성 대기','stage'+(status.approved?' pass':'')));
    const identity=element('details');identity.append(element('summary','원본 파일 정보'),element('p',(doc.source_format?'변환 PDF SHA-256 ':'SHA-256 ')+doc.sha256,'hash'));if(doc.source_format)identity.append(element('p','Word 원본 SHA-256 '+doc.source_sha256,'hash'));row.append(identity);
    row.append(stages,element('p',status.approved?'현재 리비전의 직원 승인이 완료됐습니다.':'미검증 항목을 확인하고 보고서 검토에서 다음 작업을 진행하세요.','muted small'));
    const link=element('a',doc.source_format?'Word 원본 내려받기':'원본 다운로드','download');link.href=`/api/documents/${doc.id}/${doc.source_format?'uploaded-source':'original'}`;link.download=doc.source_name||doc.name;row.append(link);if(doc.source_format){const pdfLink=element('a','변환 PDF 내려받기','download');pdfLink.href=`/api/documents/${doc.id}/original`;pdfLink.download=doc.name;row.append(pdfLink);}const review=element('button','보고서 검토');review.type='button';review.onclick=()=>openReview(doc).catch(e=>message(e.message));row.append(review);$('documents').append(row);
  }
}
async function submit(form, fn) { const button=form.querySelector('button[type="submit"]')||form.querySelector('button');button.disabled=true;message('');try{await fn();}catch(e){message(e.message);}finally{button.disabled=false;} }
$('login').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{const data=new FormData(e.target);await api('/api/login',{username:data.get('username'),password:data.get('password')});e.target.reset();await signedIn();if(csrf)await restoreFlowLocation();});};
$('open-create-account').onclick=()=>{$('create-account-feedback').textContent='';$('create-account-form').reset();$('create-account-dialog').showModal();$('new-account-id').focus();window.URSShared?.loadAccess();};
$('close-create-account').onclick=()=>$('create-account-dialog').close();
$('create-account-dialog').addEventListener('close',()=>{$('create-account-form').reset();$('create-account-feedback').textContent='';});
$('create-account-form').onsubmit=async e=>{
 e.preventDefault();const form=e.target,button=form.querySelector('button[type="submit"]'),feedback=$('create-account-feedback');
 if(button.disabled)return;feedback.textContent='';
 if($('new-account-password').value!==$('new-account-confirm').value){feedback.textContent='비밀번호 확인이 일치하지 않습니다.';$('new-account-confirm').focus();return;}
 const session=csrf,fields=Object.fromEntries(new FormData(form));button.disabled=true;button.textContent='계정 생성 중…';
 try{const saved=await api('/api/admin/accounts',fields);if(csrf!==session)return;form.reset();feedback.textContent=`‘${saved.username}’ 계정 생성 완료. 직원에게 ID와 설정한 비밀번호를 전달하세요.`;feedback.dataset.state='success';window.URSShared?.loadAccess();}
 catch(error){if(csrf!==session)return;feedback.textContent=error.message;feedback.dataset.state='error';}
 finally{button.disabled=false;button.textContent='계정 생성';}
};
$('new-project').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{const title=new FormData(e.target).get('title');const project=await api('/api/projects',{title});e.target.reset();await choose({id:project.id,title});});};
$('upload').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{const file=new FormData(e.target).get('pdf');if(!selected)throw new Error('프로젝트를 선택해 주세요.');if(!file||!file.size||file.size>20*1024*1024)throw new Error('최대 20MB의 PDF 또는 Word 파일을 선택해 주세요.');if(!/\.(pdf|docx|doc)$/i.test(file.name))throw new Error('PDF 또는 Word(.docx, .doc) 파일을 선택해 주세요.');message(/\.docx?$/i.test(file.name)?'Word를 PDF로 변환해 등록하는 중…':'원본 등록 중…');const project=selected.id;const bytes=new Uint8Array(await file.arrayBuffer());let text='';for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192));await api(`/api/projects/${project}/documents`,{name:file.name,content:btoa(text)});e.target.reset();await documents();message('원본 등록 및 무결성 확인을 완료했습니다.');});};
$('logout').onclick=()=>submit($('identity'),async()=>{await api('/api/logout',{});signedOut();message('로그아웃했습니다.');});


let activeDoc=null,detail=null,refreshSequence=0,activeOperations=0,stateRefreshTimer=null;
window.URSReviewNotificationSender=crypto.randomUUID();
function broadcastReportUpdate(documentId){if(documentId&&'BroadcastChannel' in window){const c=new BroadcastChannel('urs-report-updates');c.postMessage({document:documentId,sender:window.URSReviewNotificationSender});c.close();}}
function queueStateRefresh(){clearTimeout(stateRefreshTimer);stateRefreshTimer=setTimeout(()=>{if(activeDoc&&!document.hidden&&!activeOperations&&!$('review').hidden)refreshReview().catch(e=>message('화면 상태를 갱신하지 못했습니다. '+e.message));},80);}
async function busy(button, fn){
 const operationDocument=activeDoc?.id;activeOperations++;
 const text=button.textContent;const operation=/CSS|배치/.test(text)?'css':button.closest('[data-operation]')?.dataset.operation||(/독립검증|독립 검증/.test(text)?'verify':/기술분석|기술 분석/.test(text)?'analyze':'other');
 const name={css:'CSS 작업',report:'보고서 생성',verify:'독립검증',analyze:'기술분석'}[operation]||text;
 const cost=/비용 확인/.test(text);const label=cost?name+' 비용 확인':name;
 button.disabled=true;message(label+' 중입니다.',operation,'running');
 try{const result=await fn();if(!cost&&!result?.cancelled)broadcastReportUpdate(operationDocument);if(result?.cancelled)message(name+' 실행을 취소했습니다. 유료 API를 호출하지 않았습니다.',operation,'cancelled');else message(result?.message||(cost?label+'이 완료되었습니다.':operation==='verify'||operation==='analyze'?name+' 결과가 저장되었습니다. 결과 보기를 눌러 확인하세요.':label+'이 완료되었습니다.'),operation,typeof result?.state==='string'?result.state:'completed');}
 catch(e){if(operationDocument&&activeDoc?.id===operationDocument)try{await refreshReview();}catch{}if(!cost)broadcastReportUpdate(operationDocument);message(label+' 실패: '+e.message,operation,'failed');}finally{activeOperations--;button.disabled=false;}
}
async function waitReport(){
 const doc=activeDoc;if(!doc)return;
 while(true){const task=await api(`/api/documents/${doc.id}/report-task`);if(task.state!=='running'){if(task.state==='failed')throw new Error(task.error);if(task.state==='none')throw new Error('서버에서 작업 상태를 확인할 수 없습니다. 기존 검증 기록을 확인하세요. 자동 재시도하지 않습니다.');break;}await new Promise(resolve=>setTimeout(resolve,1500));}
 if(activeDoc?.id===doc.id){await refreshReview();const latest=detail.status.results.find(r=>r.stage==='report'&&r.revision===detail.status.revision);if(latest&&latest.status!=='PASS')throw new Error(JSON.parse(latest.evidence).reason||'HTML 사진 표시/배치 확인이 필요합니다.');}
}
async function waitReview(stage){
 const doc=activeDoc;if(!doc)return;
 for(const button of $('process-buttons').querySelectorAll('button'))button.disabled=true;
 $('process-buttons').append(element('p',stageNames[stage]+' 실행 중입니다. 상태를 조회하고 있습니다.','muted small'));
 while(true){const task=await api(`/api/documents/${doc.id}/${stage}-task`);if(task.state!=='running'){if(activeDoc?.id===doc.id)await refreshReview();if(task.state==='failed')throw new Error(task.error);if(task.state==='none')throw new Error('작업 상태를 확인할 수 없습니다. 저장된 결과와 실패 기록을 확인하세요. 자동 재시도하지 않습니다.');break;}await new Promise(resolve=>setTimeout(resolve,1000));}
}
async function waitCurrentReview(stage,target){
 const doc=activeDoc;if(!doc)return;
 for(const button of $('process-buttons').querySelectorAll('button'))button.disabled=true;
 $('process-buttons').append(element('p',stageNames[stage]+' 실행 중입니다. 화면의 보고서를 검토합니다.','muted small'));
 while(true){await new Promise(resolve=>setTimeout(resolve,1000));const state=await api(`/api/documents/${doc.id}/target-status?target=${target}`);if(!state.reviews[stage].running)break;}
 if(activeDoc?.id===doc.id)await refreshReview();
}
async function openReview(doc,requestedStep=0,restoring=false){
 refreshSequence++;
 flowScreens.set(doc.id,0);if(!restoring){activeDoc=doc;writeFlowLocation(0,'push');}
 $('workspace').hidden=true;reportCost=null;activeDoc=doc;const panel=$('review');panel.hidden=false;panel.inert=true;panel.setAttribute('aria-busy','true');panel.scrollIntoView({behavior:'auto'});
 try{
  const fresh=await api(`/api/documents/${doc.id}/detail`);if(activeDoc?.id!==doc.id)return;
  if(!fresh.flow)throw new Error('현재 서버에 단계별 화면 API가 없습니다. 업데이트 후 서버를 재시작해 주세요.');
  let acceptedStep=0;
  if(requestedStep>0){try{const accepted=await api(`/api/documents/${doc.id}/workflow-step`,{step:requestedStep,revision:fresh.flow.revision});fresh.flow=accepted;acceptedStep=accepted.active;}catch(error){message(error.message);}}
  if(activeDoc?.id!==doc.id)return;detail=fresh;flowScreens.set(doc.id,acceptedStep);renderReview();$('flow-header').scrollIntoView({block:'start'});
 }catch(error){if(activeDoc?.id===doc.id){panel.hidden=true;$('workspace').hidden=false;$('report-preview').removeAttribute('src');}throw error;}
 finally{if(activeDoc?.id===doc.id){panel.inert=false;panel.setAttribute('aria-busy','false');}}
 if(activeDoc?.id!==doc.id)return;if(detail.report_task?.state==='running')await waitReport();for(const stage of ['verify','analyze'])if(detail.current_review?.reviews[stage]?.running)await waitCurrentReview(stage,detail.current_review.id);
}

async function refreshReview(){const doc=activeDoc;if(!doc)return;const sequence=++refreshSequence,operationsAtRequest=activeOperations;const fresh=await api(`/api/documents/${doc.id}/detail`);if(activeDoc?.id!==doc.id||activeOperations>0&&operationsAtRequest===0)return;const displayed=detail?.current_report?.revision||0,incoming=fresh.current_report?.revision||0;if(sequence!==refreshSequence&&incoming<=displayed)return;if(incoming<displayed&&!fresh.reports?.invalid?.some(r=>r.revision===displayed))return;if(!fresh.flow)throw new Error('현재 서버에 단계별 화면 API가 없습니다. 업데이트 후 서버를 재시작해 주세요.');detail=fresh;renderReview();if(selected)await documents();}
function renderReview(){
 renderTargets();
 const state=detail.status;const current=detail.current_report;const currentReview=detail.current_review;const base=`/api/documents/${activeDoc.id}`;
 $('review-title').textContent=activeDoc.name;
 $('review-version').textContent=current?`현재 직원용 보고서 · 버전 ${current.revision}`:'저장 보고서 없음';
 $('current-report-context').textContent=current?`화면과 독립검증의 공통 대상: 직원용 report.html · 보고서 버전 ${current.revision} · 최근 생성 시도 ${state.revision}와 별도`:'정상 저장된 보고서가 없습니다. 최근 생성 결과를 확인하세요.';
 $('current-layout-status').textContent=detail.current_layout?.status==='PASS'?`사진 삽입 후 브라우저 A4 크기·넘침·표시 검사 통과 · 사진/도면 ${detail.current_layout.visible_image_count??detail.current_layout.image_count}개 표시 확인`:current?'기존 저장 보고서를 유지합니다. A4 배치/사진 표시는 확인 필요합니다. 새 보고서를 자동 생성하지 않습니다.':'';
 if(detail.current_layout?.design_warnings?.length)$('current-layout-status').textContent+=' · 글자 크기/축소 참고 경고 '+detail.current_layout.design_warnings.length+'건 (자동 차단하지 않음)';
 if(detail.latest_layout&&detail.latest_layout.status!=='PASS'){const pages=[...(detail.latest_layout.pages||[]),...(detail.latest_layout.narrow_pages||[]).map(p=>({...p,page:p.page+' (좁은 화면)'}))].filter(p=>p.issues.length).map(p=>`원문 ${p.page}쪽: ${p.issues.join(', ')}`).join(' · ');$('current-layout-status').textContent+=' 최근 생성의 배치 확인 필요: '+(pages||detail.latest_layout.reason||(detail.latest_layout.issues||[]).join(', '));}
 if(detail.current_layout?.status==='PASS'&&detail.current_layout.image_display_method!=='chromium-js-on-off-offline-v2')$('current-layout-status').textContent='기존 A4 배치 검사 기록입니다. 새 사진 표시 검사는 아직 하지 않았습니다. 저장된 파일은 그대로 유지합니다.';
 $('generation-contract').textContent=(detail.layout_refinement_version?'실행 중인 서버: '+detail.layout_refinement_version+' · 최초 이미지 크기 안내 → 사진 연결 → 실제 화면 검사 → 필요 시 Terra 다듬기 최대 1회. 프로그램 자동 분할 없음.':'실행 중인 서버의 Terra 배치 다듬기 지원은 미확인입니다. 서버 업데이트·재시작 상태를 확인하세요.')+'\n'+(detail.generation_contract||'');
 $('record-html').href=base+'/verification.html';$('record-json').href=base+'/verification.json';
 const displayPassed=s=>s.id==='report'?!!current&&detail.current_layout?.status==='PASS':s.id==='verify'||s.id==='analyze'?currentReview?.reviews[s.id]?.status==='PASS':s.passed;
 $('checklist-summary').textContent=`완료 ${state.stages.filter(displayPassed).length} / ${state.stages.length} · ${state.approved?'승인 완료':'승인 전'}`;
 for(const group of flowOperations.values())group.remove();flowOperations.clear();
 $('checklist-steps').replaceChildren();$('process-buttons').replaceChildren();$('check-results').replaceChildren();
 for(const [index,stage] of state.stages.entries()){
  $('checklist-steps').append(element('li',`${stageNames[stage.id]} · ${stage.id==='report'?(current?(detail.current_layout?.status==='PASS'?'저장·A4 확인 완료':'저장됨 · A4 확인 필요'):'정상 저장 보고서 없음'):displayPassed(stage)?'완료':'확인 전'}`));
  if(stage.id==='source'||stage.id==='approval')continue;
  const group=element('section',null,'execution-cost');group.dataset.operation=stage.id;group.append(element('h4',stageNames[stage.id]));const controls=element('div',null,'actions');group.append(controls);$('process-buttons').append(group);
  const button=element('button',stage.id==='report'?(current?'새 보고서 생성':'보고서 생성'):stage.id==='verify'&&detail.flow.review_completion.complete?'독립 재검증 (선택·유료)':stageNames[stage.id]+' 실행');
  const reviewInfo=stage.id==='report'?null:currentReview?.reviews[stage.id]||{can_run:false,blocked_reason:'검증할 정상 저장 보고서가 없습니다. 생성 실패/배치 확인 이력을 확인하세요.'};
  const q=stage.id==='report'?reportCost:reviewInfo?.budget_preview;
  const runState=element('p','','muted small');group.append(runState);
  button.disabled=(reviewInfo?!reviewInfo.can_run:state.stages.slice(0,index).some(s=>!s.passed)||detail.report_task?.state==='running')||(stage.id==='report'&&(!q||q.status!=='READY'||q.blocked));
  const estimate=element('button',`${stageNames[stage.id]} 비용 확인 (무료)`);estimate.type='button';estimate.disabled=stage.id!=='report'&&!current;
  estimate.onclick=()=>busy(estimate,async()=>{const result=await api(base+'/cost-preview',{stage:stage.id});if(stage.id==='report')reportCost=result;await refreshReview();});controls.append(estimate);
  button.onclick=()=>busy(button,async()=>{if(stage.id==='report'){await api(base+'/run',{stage:'report',background:true});await waitReport();}else{const outcome=await window.URSReview.run({base,stage:stage.id,revision:current.revision,sha256:currentReview.sha256,knownQuote:q,onProgress:text=>{message(text,stage.id,'running');runState.textContent=text;},onComplete:()=>{}});await refreshReview();return outcome;}});controls.append(button);
  group.append(element('p',costText(q),'muted small'));
  if(reviewInfo){if(reviewInfo.running||reviewInfo.blocked_reason)group.append(element('p',reviewInfo.running?'실행 중입니다.':reviewInfo.blocked_reason,'muted small'));if(reviewInfo.failure)group.append(element('p',failureText(reviewInfo.failure),'result'));}

 }
 for(const result of state.results){const evidence=JSON.parse(result.evidence);const box=element('div',`${result.stage==='report'&&current&&state.revision!==current.revision?'최근 생성 시도 (현재 보고서 유지)':stageNames[result.stage]} · ${result.stage==='report'&&result.status==='PASS'&&detail.reports?.state!=='current'?'저장 성공 · A4 배치/문서 끝 확인 필요':result.status} · ${evidence.reason||''}`,'result');if(evidence.api_diagnostics)box.append(element('pre',JSON.stringify(evidence.api_diagnostics,null,2)));for(const issue of evidence.issues||[])box.append(element('p',typeof issue==='string'?issue:JSON.stringify(issue)));$('check-results').append(box);}
 for(const stage of ['verify','analyze']){const info=currentReview?.reviews[stage];if(info&&info.status!=='UNVERIFIED')$('check-results').append(element('div',`${stageNames[stage]} · ${info.status} · 화면의 현재 보고서 ${current.revision} 검토 결과${info.failure?' · '+info.failure:''}`,'result'));}
 if(state.qualification?.blocked)$('check-results').append(element('p','최종 승인 조건: '+state.qualification.blocked,'muted small'));
 const reports=detail.reports;const saved=reports?.selected;const ready=!!saved;
 $('html-result').hidden=true;$('approval-panel').hidden=!current||current.revision!==state.revision;
 const draftContext=activeDoc.id+':'+(current?.revision||'none');if(approvalDraftContext!==draftContext){$('reviewed-html').checked=false;$('approval-note').value='';approvalDraftContext=draftContext;}
 $('view-html').disabled=!ready;
 const history=$('generation-history');history.replaceChildren();
 const attempts=[...(detail.report_diagnostics||[])].reverse();const older=element('details');older.append(element('summary','이전 생성 이력'));for(const [index,attempt] of attempts.entries())(index?older:history).append(element('p',`생성 이력 · 대상 버전 ${attempt.revision} · ${attempt.started_at?new Date(attempt.started_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' (한국시간)':'시각 미기록'} · ${attempt.task==='report_layout_refine'?'배치 다듬기':'새 보고서 생성'} · API ${attempt.response_status||attempt.outcome} · ${attempt.elapsed_seconds??'?'}초 · 출력 한도 ${attempt.max_output_tokens}`));
 if(attempts.length>1)history.append(older);
 const latestStored=reports?.stored_revisions?.[0];
 if(latestStored&&(!ready||latestStored!==saved.revision)){
  history.append(element('p',`새 생성 버전 ${latestStored}은 검사 미완료/확인 필요입니다. 아래 기존 보고서는 새 생성 결과가 아닙니다. ${detail.latest_layout?.reason||''}`));
  const candidate=element('a',`새 생성 버전 ${latestStored} HTML 보기·다운로드 (검사 미완료)`,'download');candidate.href=base+`/report.html?revision=${latestStored}`;candidate.target='_blank';candidate.rel='noopener';history.append(candidate);
 }
 $('view-html').textContent=reports?.state==='previous'?`이전 보고서 보기 · 버전 ${saved.revision} (새 결과 아님)`:'최종 보고서 보기(사진 포함)';
 $('html-availability').textContent=!ready?(reports?.stored_revisions?.length?'저장된 HTML은 있으나 사진 표시·배치·문서 완전성 확인이 필요합니다':'아직 열 수 있는 완성 HTML이 없습니다'):`현재 직원용 보고서 · 버전 ${saved.revision}${reports.state==='previous'?' · 새 생성 실패/미완료로 기존 보고서 유지':''}`;
 const viewInfo=detail.staff_report||(ready?{filename:'report.html',revision:saved.revision,sha256:currentReview?.sha256||saved.metadata?.final_sha256||'미기록',report_url:base+`/report.html?revision=${saved.revision}`} :null);
 $('report-file-identity').textContent=viewInfo?`열람 파일: ${viewInfo.filename} · 저장 버전 ${viewInfo.revision} · 파일 지문 ${viewInfo.sha256.slice(0,12)}…`:'열 수 있는 직원용 최종 보고서가 없습니다.';
 $('report-download-identity').textContent=viewInfo?`${viewInfo.report_url} · SHA-256 ${viewInfo.sha256}`:'';
 $('report-preview-identity').textContent=viewInfo?`위 기본 버튼과 다운로드는 동일한 report.html · 저장 버전 ${viewInfo.revision}을 엽니다.`:'';
 $('report-photo-facts').textContent=viewInfo?.picture_facts?viewInfo.picture_facts.message+(viewInfo.picture_facts.pdf_selection_controls?' PDF 재선택 입력칸도 남아 있습니다.':''):ready?'저장 보고서는 있습니다. 현재 서버에서 새 사진 진단 정보를 제공하지 않아 표시 상태는 미확인입니다. 서버 업데이트·재시작 후 확인하세요.':'';
 renderVerificationGuide(viewInfo?.verification,ready);
 const editHistory=$('layout-edit-history');editHistory.replaceChildren();for(const entry of detail.layout_edit?.history||[]){const row=element('p',`${new Date(entry.created).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})} · 원본 버전 ${entry.parent}${entry.result_revision?' → 새 버전 '+entry.result_revision:''} · ${entry.reason||entry.state}`);if(entry.result_revision){const link=element('a',' 결과 보기');link.href=base+`/report.html?revision=${entry.result_revision}`;link.target='_blank';row.append(link);}editHistory.append(row);}
 const editedLink=$('layout-edited-report');editedLink.hidden=!detail.layout_edit?.result_revision;if(detail.layout_edit?.result_revision)editedLink.href=base+`/report.html?revision=${detail.layout_edit.result_revision}`;
 const editRevision=reports?.selected?.revision;if(['running','queued'].includes(detail.layout_edit?.state)){const loadingDoc=activeDoc.id;setTimeout(()=>{if(activeDoc?.id===loadingDoc)refreshReview().catch(e=>message(e.message));},2000);}$('edit-layout').disabled=!detail.layout_edit||!editRevision||['running','queued'].includes(detail.layout_edit?.state);$('layout-edit-state').textContent=!detail.layout_edit?'현재 실행 중인 서버에 CSS 다듬기 기능이 적용되지 않았습니다. 업데이트·재시작을 확인하세요.':['running','queued'].includes(detail.layout_edit?.state)?'CSS·배치 다듬기 실행 중 · 기존 보고서는 유지됩니다.':detail.layout_edit?.state==='failed'?detail.layout_edit.reason:detail.layout_edit?.state==='finished'?`최근 배치 수정: 버전 ${detail.layout_edit.parent} → ${detail.layout_edit.result_revision} · 완료. 현재 대상 ${editRevision}.`:editRevision?`다듬기 대상: 저장 버전 ${editRevision}. 성공하면 새 버전으로 저장합니다.`:'먼저 HTML 보고서를 생성하세요.';
 $('confirm-layout').disabled=!editRevision||!detail.flow.steps[1].can_enter;
 $('confirm-layout').onclick=()=>busy($('confirm-layout'),async()=>{const result=await api(base+'/layout-check',{revision:editRevision,expected_sha256:detail.current_review.sha256});await refreshReview();$('layout-edit-state').textContent=result.accepted?'배치 확인 완료 · 다음 단계에서 독립검증을 실행하세요.':'배치 확인 필요 · '+(result.audit.pages||[]).filter(p=>p.issues?.length).map(p=>'원문 '+p.page+'쪽: '+p.issues.join(', ')).join(' / ')+' · CSS·배치 다듬기로 수정하세요.';return {state:result.accepted?'completed':'needs-review',message:result.accepted?'CSS 배치 확인이 완료되었습니다. 다음 단계에서 독립검증을 실행하세요.':'CSS 배치에 확인할 항목이 남아 있습니다. 아래 배치 안내를 확인하세요.'};});
 $('edit-layout').onclick=()=>busy($('edit-layout'),async()=>{const docId=activeDoc.id;await api(base+'/layout-edit',{revision:editRevision,notes:$('layout-notes').value});$('layout-edit-state').textContent='CSS·배치 다듬기 접수 · 기존 보고서를 유지하며 실행 중입니다.';while(true){await new Promise(r=>setTimeout(r,1000));const job=await api(base+'/layout-edit');if(job.state==='failed'){$('layout-edit-state').textContent=job.reason;throw new Error(job.reason);}if(job.state==='finished'){if(activeDoc?.id===docId){await refreshReview();$('layout-edit-state').textContent=`배치 수정 완료 · 새 버전 ${job.result_revision}. 아래 CSS 수정 결과 보기에서 확인하세요. 다음 단계에서 독립검증을 한 번 실행합니다.`;}return;}}throw new Error('작업 상태를 다시 확인하세요. 자동 재호출하지 않습니다.');});
 const storedRevision=reports?.stored_revisions?.[0];$('stored-review').hidden=!storedRevision;
 if(storedRevision){$('stored-review').href=base+`/stored-review.zip?revision=${storedRevision}`;$('stored-review').textContent=`진단용 저장 HTML·응답 기록 (.zip) · 저장 이력 ${storedRevision} · 직원용 보고서 아님`;}else $('stored-review').removeAttribute('href');
 $('html-failure').textContent=[reports?.current_failure?`현재 생성 실패: ${reports.current_failure.reason}`:'',...(reports?.invalid||[]).map(x=>`리비전 ${x.revision}: ${x.reason}`)].filter(Boolean).join(' · ');
 if(!ready)$('report-preview').removeAttribute('src');
 $('final-html').hidden=!ready;$('final-html').removeAttribute('href');$('raw-html').removeAttribute('href');
 $('view-html').onclick=null;
 if(ready){
  const view=base+`/report.html?revision=${saved.revision}`;
  if(reports.state==='previous'&&$('report-preview').getAttribute('src')!==view)$('report-preview').removeAttribute('src');
  const show=()=>{$('html-result').hidden=false;if($('report-preview').getAttribute('src')!==view)$('report-preview').src=view;};
  $('view-html').onclick=()=>{show();$('html-result').scrollIntoView({behavior:'auto',block:'start'});};
  show();
  $('final-html').textContent=reports.state==='previous'?`이전 보고서 다운로드 · 버전 ${saved.revision} (새 결과 아님)`:'직원용 최종 보고서 다운로드 (.html)';
  $('final-html').href=view;$('raw-html').hidden=!saved.raw_available;
  if(saved.raw_available)$('raw-html').textContent=saved.metadata?.generation_kind==='model_layout_edit'?'배치 수정에 보낸 HTML (이미지 연결 전 .html)':saved.metadata?.generation_kind==='employee_free_edit'?'문구 수정 전 보존 HTML (이미지 연결 전 .html)':saved.metadata?.generation_kind==='employee_selected_correction'?'Terra 최초 응답 원문 (직원 수정 전·이미지 연결 전 .html)':(saved.metadata?.layout_refinement_accepted?'Terra 최초 응답 원문 (배치 다듬기 전 .html)':'Terra 응답 원문 다운로드 (이미지 연결 전 .html)');
  if(saved.raw_available)$('raw-html').href=base+`/report.raw.html?revision=${saved.revision}`;
  const meta=saved.metadata||{};
  const bindings=reports.state==='current'?detail['image-bindings']:null;
  $('image-summary').textContent=`${reports.state==='previous'?'이전 보고서':'현재 보고서'} · 리비전 ${saved.revision} · 생성 설정: ${meta.model||'미기록'} / ${meta.reasoning_effort||'기본 또는 미기록 effort'} / ${meta.max_output_tokens?meta.max_output_tokens+' 토큰':'출력 한도 미기록'} · ${saved.integrity==='verified'?'원본/최종본 무결성 확인':'복구 파일 · 무결성 메타데이터 미기록'}${meta.layout_refinement_version?(meta.layout_refinement_accepted?' · Terra 배치 다듬기 1회 채택 · 프로그램은 이미지 주소만 연결':' · Terra 최초 배치 사용 · 프로그램은 이미지 주소만 연결'):(meta.image_presentation_version?' · 이전 사진 표시 정리 적용':'')}`;
  $('missing-images').replaceChildren();for(const slot of bindings?.unresolved||[])$('missing-images').append(element('li',`미연결: ${slot.uri} · HTML 위치 ${slot.offset}`));
 }
 for(const [stage,buttonId,noteId,endpoint] of [['verify','view-verification','verification-result-note','review-verification.html'],['analyze','view-analysis','analysis-result-note','review-analysis.html']]){
  const info=currentReview?.reviews[stage];const button=$(buttonId);button.disabled=!info?.available;button.onclick=null;
  $(noteId).textContent=info?.available?`${info.previous||info.older_attempt||info.superseded?'이전 결과 · ':''}보고서 버전 ${current?.revision}`:'저장된 결과가 없습니다.';
  if(info?.available){button.onclick=()=>window.open(base+`/target-result.html?target=${currentReview.id}&stage=${stage}&attempt=${info.attempt}`,'_blank','noopener');}
 }
 mountFlow();
 $('analysis-panel').hidden=true;
 const reusedAnalysis=!!detail.flow.analysis?.reused;
 const analysisPending=detail.flow.analysis?.status!=='PASS';
 $('approval-reason').textContent=reusedAnalysis?'저장된 이전 분석을 확인해 여기까지 이동했습니다. 최종 승인은 최신 독립검증에 연결된 기술분석 PASS가 필요합니다. 기존 판정과 기록은 그대로 보존됩니다.':analysisPending?'기술분석 판정이 PASS가 아니므로 최종 승인은 잠겨 있습니다. 보고서 확인은 가능하며, 기술분석 PASS와 별도 승인 조건을 충족해야 승인할 수 있습니다.':state.qualification?.blocked||'최종 HTML을 확인하고 검토 근거를 남겨 승인하세요.';
 $('approve-document').disabled=state.approved||!detail.flow.steps[4].can_enter||analysisPending||reusedAnalysis||!!state.qualification?.blocked;
}
function renderVerificationGuide(info,available=false){
 $('verification-start-rule').textContent=info?(info.can_execute?'실행 선행 조건: 저장 보고서 확인됨. 실행 직전에 무료 비용 계산·API 설정·1회 한도를 확인하며, 이 과정에서 차단될 수 있습니다.':'실행 불가: '+info.execution_blocked_reason):available?'저장 보고서는 있으나 현재 서버에서 새 실행/PASS 진단 정보를 제공하지 않았습니다. 최신 서버로 재시작 후 확인하세요.':'실행하려면 정상적으로 열 수 있는 저장 보고서가 있어야 합니다.';
 $('verification-pass-rule').textContent=info?info.pass_rule:'PASS는 해당 보고서의 검토 완료 응답이 PASS이고 발견 항목이 없어야 합니다.';
 const box=$('verification-current-blockers');box.replaceChildren();if(!info)return;
 if(info.latest_attempt_state==='failed')box.append(element('p','최근 실행 실패: '+(info.latest_attempt_reason||'실패 이유 미기록')+' · 이전 결과가 있으면 별도로 보존합니다.'));
 box.append(element('p',info.saved_result_status?`${info.previous_attempt_result?'이전 저장 결과':'현재 적용 판정'}: ${info.saved_result_status} · 버전 ${detail.current_report.revision}`:'현재 보고서의 저장된 독립검증 결과가 없습니다. 실행 가능과 PASS는 별개입니다.'));
 for(const issue of info.findings){const kind={error:'번역 오류',review:'번역 확인 필요',program:'프로그램 점검',layout:'표시 차이'}[issue.kind];const text=element('p',`${kind} · ${issue.pages.length?issue.pages.join('·')+'쪽':'쪽 미기록'} · ${issue.problem||issue.title}`);if(issue.question)text.append(element('span',' · 질문: '+issue.question));box.append(text);}
 if(info.customer_handoff_count)box.append(element('p',`고객 확인 ${info.customer_handoff_count}건은 기술분석으로 이관했습니다. 고객 답변 대기는 독립검증 PASS를 막지 않습니다.`,'notice'));
 if(info.findings.some(i=>i.kind==='program'))box.append(element('p','프로그램 점검은 개발/운영 담당자가 직원용 report.html과 실제 전송 사본을 대조해야 합니다. 번역 문구 수정칸에서 고치지 않습니다.','notice'));
}
function renderAISettings(config){
 $('ai-model').value=config.model;$('ai-effort').value=config.effort||'';$('ai-output-tokens').value=String(config.max_output_tokens);
 $('ai-settings-summary').textContent=`${config.source==='web'?'저장 버전 '+config.version:'서버 기본값'} · 모델 ${config.model||'미설정'} · effort ${config.effort||'API 기본값'} · 출력 ${Number(config.max_output_tokens).toLocaleString()} 토큰${config.configuration_error?' · 설정 확인: '+config.configuration_error:''}`;
}
let costSettings=null;
const costFields={cap_usd:'cost-cap',input_rate:'cost-input',output_rate:'cost-output',cached_input_rate:'cost-cache'};
function fillCostFields(pricing){for(const [key,id] of Object.entries(costFields))$(id).value=pricing?.[key]??'';}
function renderCostSettings(value){
 costSettings=value;fillCostFields(value.pricing);$('cost-settings-feedback').textContent='';
 $('cost-settings-status').textContent=value.status==='READY'?`적용 중 · 모델 ${value.model} · ${value.source==='web'?'웹에 저장됨':'기존 서버 환경설정'}`:`비용 설정 확인 필요 · 모델 ${value.model||'미설정'} · `+value.issue;
 $('cost-history-note').textContent=value.candidate?value.candidate.note:'이 모델의 이전 단가 기록이 없습니다. 확인한 단가만 입력해 주세요. API 키는 입력하지 않습니다.';
 $('cost-use-history').hidden=!value.candidate;$('save-cost-settings').querySelector('[type=submit]').disabled=!value.model;
}
$('cost-use-history').onclick=()=>{if(!costSettings?.candidate)return;fillCostFields(costSettings.candidate.pricing);$('cost-settings-feedback').textContent='이전 금액을 불러왔습니다. 아직 적용되지 않았습니다. 금액을 확인한 뒤 비용 설정 저장을 누르세요.';};
$('save-cost-settings').onsubmit=event=>{event.preventDefault();submit(event.target,async()=>{
 if(!costSettings)throw new Error('비용 설정을 다시 불러와 주세요.');
 const pricing={};for(const [key,id] of Object.entries(costFields)){const text=$(id).value.trim();pricing[key]=key==='cached_input_rate'&&!text?null:Number(text);}
 let value;try{value=await api('/api/settings/cost',{model:costSettings.model,version:costSettings.version,pricing});}catch(error){$('cost-settings-feedback').textContent=error.message;throw error;}renderCostSettings(value);
 $('cost-settings-feedback').textContent='저장 완료 · 모든 직원의 다음 비용 계산부터 적용됩니다. 유료 API를 호출하지 않았습니다.';
 if(activeDoc)await refreshReview();
});};
for(const preset of document.querySelectorAll('[data-output-tokens]'))preset.onclick=()=>{$('ai-output-tokens').value=preset.dataset.outputTokens;};
$('save-ai-settings').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{
 const config=await api('/api/settings/ai',{model:$('ai-model').value,effort:$('ai-effort').value,max_output_tokens:Number($('ai-output-tokens').value)});
 renderAISettings(config);$('api-connection-result').textContent='모델 설정 변경 · 연결을 다시 확인하세요.';renderCostSettings(await api('/api/settings/cost'));message('AI 설정을 저장했습니다. 다음 호출부터 적용됩니다.');
});};
$('save-report-prompt').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{const settings=await api('/api/settings/report',{prompt:$('report-prompt').value});$('prompt-version').textContent=`저장 버전 ${settings.version}`;message('보고서 프롬프트 원문을 저장했습니다. 기존 보고서는 변경하지 않았습니다.');});};
$('go-home').onclick=event=>{
 if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||!csrf)return;
 event.preventDefault();++flowRouteTicket;closeFlowScreen('push');window.scrollTo(0,0);
};
$('close-review').onclick=()=>closeFlowScreen('push');
$('approve-document').onclick=()=>busy($('approve-document'),async()=>{if(!$('reviewed-html').checked)throw new Error('최종 HTML 검토를 확인해 주세요.');await api(`/api/documents/${activeDoc.id}/approve`,{revision:detail.status.revision,note:$('approval-note').value,reviewed_outputs:['report.html']});await refreshReview();});
(async()=>{try{await signedIn();if(csrf)await restoreFlowLocation();}catch(e){signedOut();if(!e.message.includes('로그인'))message(e.message);}})();

function renderReportTimeout(config){
 if(config.unlimited!==true||config.timeout_seconds!==null){$('timeout-summary').textContent='현재 연결된 서버에서 무제한 대기 적용이 확인되지 않았습니다.';$('timeout-description').textContent='서버를 최신 버전으로 다시 시작한 뒤 새로고침해 주세요.';return;}
 $('timeout-summary').textContent='무제한 · HTML 보고서 생성·독립검증·기술분석·무료 비용 계산 전체 적용'+(config.legacy_timeout_seconds!==null?` · 이전 ${config.legacy_timeout_seconds}초 설정은 대기 한도로 사용하지 않습니다.`:'');
 $('timeout-description').textContent='완료 응답까지 기다리며 웹은 진행 상태를 계속 조회합니다. 연결/제공자 오류는 기록하고 자동 유료 재시도는 하지 않습니다.';
}


function renderTargets(){
 if(!activeDoc)return;
 $('usage-preview').hidden=true;$('usage-preview').replaceChildren();
 const oldParent=$('a4-parent').value;$('a4-parent').replaceChildren();
 for(const revision of detail.reports?.stored_revisions||[]){const option=element('option',`저장 보고서 리비전 ${revision}`);option.value=String(revision);$('a4-parent').append(option);}if([...$('a4-parent').options].some(o=>o.value===oldParent))$('a4-parent').value=oldParent;
 const select=$('a4-target-select');select.replaceChildren(element('option','검증 대상 선택'));select.firstChild.value='';
 for(const revision of detail.reports?.stored_revisions||[]){const option=element('option',`URS 저장 보고서 리비전 ${revision} · Terra 원본 HTML`);option.value=`stored:${activeDoc.id}:${revision}`;select.append(option);}
 for(const target of detail.targets||[]){const option=element('option',`A4 수정본 · ${target.name} · 부모 리비전 ${target.parent_revision}`);option.value=target.id;select.append(option);}
 select.value=a4Selections.get(activeDoc.id)||'';
 $('a4-target-controls').hidden=!select.value;
 $('a4-target-info').textContent=select.value?'선택한 A4 대상의 저장 상태를 확인 중입니다.':'검증할 저장 리비전 또는 A4 파일을 선택하세요. 아래 기존 실행 버튼과 별개이며 작업 리비전을 바꾸지 않습니다.';
 if(select.value)loadTarget().catch(e=>message(e.message));
}
async function loadTarget(){
 clearTimeout(a4PollTimer);
 const doc=activeDoc,target=$('a4-target-select').value;if(!doc||!target){$('a4-target-controls').hidden=true;return null;}
 const base=`/api/documents/${doc.id}`;const info=await api(base+'/target-status?target='+target);
 const targetLabel=info.kind==='stored_revision'?`리비전 ${info.parent_revision}`:'A4';
 if(activeDoc?.id!==doc.id||$('a4-target-select').value!==target)return null;
 $('a4-target-controls').hidden=false;$('a4-target-info').textContent=`선택된 입력: ${info.name} · ${(info.bytes/1024/1024).toFixed(2)} MB · 부모 리비전 ${info.parent_revision} · 현재 작업 리비전 ${detail.status.revision}와 별도 · HTML SHA-256 ${info.sha256}`;
 $('a4-target-download').href=base+'/target.html?target='+target;
 $('a4-target-actions').replaceChildren();$('a4-target-results').replaceChildren();const notes=[];
 for(const [stage,label] of [['verify','독립검증'],['analyze','기술분석']]){
  const state=info.reviews[stage];const button=element('button',`${targetLabel} ${label} 실행`);button.type='button';button.disabled=!state.can_run||state.budget_preview?.status!=='READY'||state.budget_preview?.blocked;
  const estimate=element('button',`${targetLabel} ${label} 비용 확인 (무료)`);estimate.type='button';estimate.onclick=()=>busy(estimate,async()=>{await api(base+'/target-cost-preview',{target,stage});await loadTarget();});$('a4-target-actions').append(estimate);
  button.onclick=()=>busy(button,async()=>{await api(base+'/target-run',{target,stage});$('a4-target-state').textContent=`${targetLabel} ${label} 실행 중입니다.`;let latest=await loadTarget();while(latest?.reviews[stage].running){await new Promise(r=>setTimeout(r,1000));latest=await loadTarget();}if(latest?.reviews[stage].failure)throw new Error(latest.reviews[stage].failure);return latest?.reviews[stage].available?{message:`${targetLabel} ${label} 결과가 저장되었습니다. 결과 보기에서 확인하세요.`}:{state:'running',message:`${targetLabel} ${label} 요청이 접수됐습니다. 저장 상태를 확인하세요.`};});$('a4-target-actions').append(button);
  if(state.budget_preview)notes.push(costText(state.budget_preview));
  if(state.blocked_reason)notes.push(label+': '+state.blocked_reason);if(state.failure)notes.push(label+': '+failureText(state.failure));
  const view=element('button',`${targetLabel} ${label} 결과 보기`);view.type='button';view.disabled=!state.available;
  if(state.available)view.onclick=()=>window.open(base+`/target-result.html?target=${target}&stage=${stage}&attempt=${state.attempt}`,'_blank','noopener');$('a4-target-results').append(view);
  if(state.older_attempt)notes.push(label+': 이전 실행 결과를 보존하고 있습니다. 최신 실행과 구분해 확인하세요.');
 }
 if(info.document_end?.trailing_code_fence_only)notes.unshift('문서 끝 점검: </html>은 있으며 그 뒤의 코드블록 표시 때문에 기존 열람 검사가 차단됐습니다. 본문 누락 여부는 독립검증으로 확인해야 합니다. 파일은 보정하지 않았습니다.');
 const statusNames={PASS:'통과',FAIL:'실패/오류',NEEDS_REVIEW:'확인 필요',UNVERIFIED:'미실행·미확인'};
 $('a4-target-state').textContent=notes.join(' · ')||`${targetLabel} 독립검증: ${statusNames[info.reviews.verify.status]} · 기술분석: ${statusNames[info.reviews.analyze.status]} · 현재 작업 리비전의 HTML을 대체하지 않습니다.`;
 if(Object.values(info.reviews).some(state=>state.running))a4PollTimer=setTimeout(()=>loadTarget().catch(e=>message(e.message)),1000);
 return info;
}
$('a4-target-select').onchange=()=>{if(!activeDoc)return;a4Selections.set(activeDoc.id,$('a4-target-select').value);if($('a4-target-select').value)loadTarget().catch(e=>message(e.message));else{ $('a4-target-controls').hidden=true;$('a4-target-info').textContent='A4 선택을 해제했습니다. 기존 프로그램의 현재 리비전은 변경하지 않았습니다.';}};
$('register-a4-target').onsubmit=e=>{e.preventDefault();submit(e.target,async()=>{
 if(!activeDoc)throw new Error('문서를 선택하세요.');const file=$('a4-file').files[0];const parent=Number($('a4-parent').value);
 if(!file||file.size>12*1024*1024||!parent)throw new Error('기존 부모 리비전과 12MB 이하 HTML을 선택하세요.');
 const doc=activeDoc.id,bytes=new Uint8Array(await file.arrayBuffer());let content='';for(let i=0;i<bytes.length;i+=8192)content+=String.fromCharCode(...bytes.subarray(i,i+8192));
 const registered=await api(`/api/documents/${doc}/review-targets`,{parent_revision:parent,name:file.name,content:btoa(content)});a4Selections.set(doc,registered.id);
 if(activeDoc?.id===doc){await refreshReview();await loadTarget();}message('A4 파일을 별도 검증 대상으로 등록했습니다. 기존 리비전·보고서·예산을 변경하지 않았으며 API 호출도 하지 않았습니다.');
});};

$('show-usage-preview').onclick=()=>busy($('show-usage-preview'),async()=>{
 if(!activeDoc)return;const doc=activeDoc.id;const info=await api(`/api/documents/${doc}/usage-preview`);if(activeDoc?.id!==doc)return;
 const box=$('usage-preview');box.hidden=false;box.replaceChildren(element('p',`1회 실행 한도 $${info.per_execution_cap_usd.toFixed(2)} · 문서 요청 ${info.request_count}/${info.request_count_limit} · 누적 사용량 정산액 $${info.settled_usage_cost_usd.toFixed(6)} · 미정산 ${info.unresolved_count}건 (실지출 아님)`));
 const table=element('table');const head=element('tr');for(const label of ['호출','상태','기존 예상액','입력/출력 토큰','사용량 정산액','정산 상태'])head.append(element('th',label));table.append(head);
 const labels={settled:'정산 완료',pending:'진행 중',usage_unknown:'사용량 미확인',legacy_rates_unknown:'과거 단가 미확인',cached_rate_unknown:'캐시 단가 미확인',service_tier_rate_unknown:'서비스 계층 단가 미확인',usage_invalid:'사용량 확인 필요'};
 for(const c of info.calls){const row=element('tr');for(const v of [c.call_id,c.state,'$'+c.original_estimate_usd.toFixed(6),`${c.usage.input_tokens??'미확인'} / ${c.usage.output_tokens??'미확인'}`,c.actual_cost_usd===null?'미확인':'$'+c.actual_cost_usd.toFixed(6),labels[c.settlement_state]||c.settlement_state])row.append(element('td',String(v)));table.append(row);}
 box.append(table,element('p',info.note,'muted small'));

});

function applySavedReview(saved){
 if(saved?.type!=='urs-review-saved'||activeDoc?.id!==saved.document||detail?.flow?.revision!==saved.revision||saved.flow?.revision!==saved.revision)return;
 const source=detail.flow.initial_review;if(source?.target!==saved.target||source?.attempt!==saved.attempt)return;
 // Use the server gate in the save response, including across separate tabs.
 // A later detail request still refreshes costs/history without blocking next.
 ++refreshSequence;detail.flow=saved.flow;mountFlow();
}
if('BroadcastChannel' in window){const updates=new BroadcastChannel('urs-report-updates');updates.onmessage=e=>{if(activeDoc?.id===e.data?.document&&e.data.sender!==window.URSReviewNotificationSender){applySavedReview(e.data.saved_review);queueStateRefresh();}};}
window.addEventListener('message',event=>{
 const frame=document.getElementById('review-inline-result');
 if(event.origin!==location.origin||event.source!==frame?.contentWindow)return;
 applySavedReview(event.data);if(event.data?.type==='urs-review-saved')queueStateRefresh();
});

window.addEventListener('focus',queueStateRefresh);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)queueStateRefresh();});
window.addEventListener('pagehide',()=>clearTimeout(stateRefreshTimer));

window.addEventListener('message',event=>{if(event.origin!==location.origin||event.data?.type!=='urs-inline-height')return;const frame=document.getElementById('review-inline-result');if(frame&&event.source===frame.contentWindow&&Number.isFinite(event.data.height))frame.style.height=Math.min(60000,Math.max(350,event.data.height+20))+'px';});

$('check-api-connection').onclick=async()=>{const button=$('check-api-connection'),session=csrf;button.disabled=true;$('api-connection-result').textContent='현재 서버에서 API 연결 확인 중…';try{const result=await api('/api/settings/connection',{});if(csrf===session)$('api-connection-result').textContent=result.message+' · 모델 '+(result.model||'미설정');}catch(error){if(csrf===session)$('api-connection-result').textContent=error.message;}finally{button.disabled=false;}};
