(() => {
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
 async function api(url,body){let csrf='';if(body!==undefined){const me=await fetch('/api/me').then(r=>r.json());csrf=me.csrf;}const r=await fetch(url,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body===undefined?undefined:JSON.stringify(body)});const value=await r.json();if(!r.ok)throw new Error(value.error||'요청을 완료하지 못했습니다.');return value;}
 function consent(q,revision){
  return new Promise(resolve=>{const d=el('dialog');d.className='review-confirm';d.append(el('h2','이 보고서로 검증을 시작할까요?'),el('p','보고서 버전 '+revision+' · 이번 1회 예상 상한 $'+q.estimated_max_usd.toFixed(6)+' / 실행 한도 $'+q.cap_usd.toFixed(2)),el('p','실제 비용은 사용량에 따라 달라집니다.'));
   const start=el('button',q.blocked?'1회 실행 한도 초과':'이 보고서로 실행 시작');start.type='button';start.id='confirm-review-run';start.disabled=q.blocked;const cancel=el('button','취소');cancel.type='button';const done=value=>{d.close();d.remove();resolve(value);};start.onclick=()=>done(true);cancel.onclick=()=>done(false);d.addEventListener('cancel',e=>{e.preventDefault();done(false);});d.append(start,cancel);document.body.append(d);d.showModal();
  });
 }
 async function run({base,stage,revision,sha256,knownQuote,onProgress,onComplete}){
  onProgress?.('예상 비용 확인 중…');
  const q=await api(base+'/review-prepare',{stage,expected_revision:revision,expected_sha256:sha256});
  if(!knownQuote||knownQuote.status!=='READY'||knownQuote.fingerprint!==q.fingerprint||q.blocked){onProgress?.('실행 전 확인을 기다리고 있습니다. 아직 유료 API를 호출하지 않았습니다.');if(!await consent(q,q.revision)){onProgress?.('실행을 취소했습니다. 유료 API를 호출하지 않았습니다.');return {cancelled:true,stage,revision:q.revision};}}
  const accepted=await api(base+'/current-review-run',{stage,expected_revision:q.revision,expected_sha256:q.stored_html_sha256});
  onProgress?.('실행 중…');
  let state;do{await new Promise(r=>setTimeout(r,1000));state=await api(base+'/target-status?target='+encodeURIComponent(accepted.target));}while(state.reviews[stage].running);
  const result=state.reviews[stage];if(result.failure||result.older_attempt)throw new Error((result.failure||'최근 실행 결과를 저장하지 못했습니다.')+' 이전 결과는 보존했습니다.');if(!result.available)throw new Error(result.failure||'저장된 결과가 없습니다. 실패 기록을 확인하세요.');
  const completed={url:base+'/target-result.html?target='+encodeURIComponent(accepted.target)+'&stage='+stage+'&attempt='+result.attempt,state,stage};
  if('BroadcastChannel' in window){const c=new BroadcastChannel('urs-report-updates');c.postMessage({document:accepted.target.split(':')[1],sender:window.URSReviewNotificationSender});c.close();}
  onComplete?.(completed);return completed;
 }
 const workflowUrl=(document,step)=>step===2?'/documents/'+encodeURIComponent(document)+'/css':'/?document='+encodeURIComponent(document)+'&step='+step;
 window.URSReview={run,workflowUrl};
 const encoded=document.getElementById('review-data');if(!encoded)return;
 window.URSReviewNotificationSender=crypto.randomUUID();
 const embedded=new URL(location.href).searchParams.get('embedded')==='1';if(embedded)document.body.classList.add('embedded-review');
 let data=JSON.parse(encoded.textContent);const base='/api/documents/'+data.document;const $=id=>document.getElementById(id);
 const selectionParams=new URL(location.href).searchParams;const requestedIds=selectionParams.get('selected_issues')?.split(',')||[];const selectedSource=selectionParams.get('selected_source_sha');
 function showSelectedRecords(){
  if(!requestedIds.length)return;
  let panel=$('selected-review-summary');if(!panel){panel=el('section');panel.id='selected-review-summary';panel.className='notice';$('findings').prepend(panel);}
  if(selectedSource!==data.review_payload_sha256||requestedIds.some(id=>!data.issues.some(i=>i.id===id))){panel.textContent='선택한 검증 기록과 현재 결과가 다릅니다. 전체 기록을 확인하세요.';return;}
  if(panel.dataset.rendered===data.review_payload_sha256)return;panel.dataset.rendered=data.review_payload_sha256;panel.replaceChildren(el('h3','선택한 항목 '+requestedIds.length+'개'));
  for(const id of requestedIds){const issue=data.issues.find(i=>i.id===id);if(issue.customer_confirmation){const link=el('a','이 항목은 고객 질문 문서에서 확인하세요.');link.href=base+'/customer-questions.html';link.target='_blank';link.rel='noopener';panel.append(link);continue;}const article=document.querySelector('.finding[data-issue="'+id+'"]');
   if(article){article.classList.add('selected-review-item');const link=el('a',issue.title+' · 내용 확인·수정');link.href='#issue-'+id;const line=el('p');line.append(link);panel.append(line);}
   else{const box=el('section');box.className='selected-review-reference';box.append(el('h4',(issue.pages.length?'원문 '+issue.pages.join('·')+'쪽 · ':'')+issue.title));for(const key of ['problem','question','why','how'])if(issue[key])box.append(el('p',issue[key]));if(issue.source_en){const source=el('details');source.append(el('summary','영어 원문 근거'),el('p',issue.source_en));box.append(source);}if(issue.customer_confirmation)box.append(el('p','고객 확인 사항입니다. 기술분석에서 이어서 다루며 CSS로 조건을 바꾸지 않습니다.'));panel.append(box);}
  }
 }
 const message=text=>{$('correction-status').textContent=text;};
 function itemChange(n){return {issue_id:n.dataset.issue,before:n.querySelector('[data-before]').value,after:n.querySelector('[data-after]').value,delete:n.querySelector('[data-delete]').checked,page:Number(n.querySelector('[data-page]')?.value)||undefined,occurrence:n.querySelector('[data-occurrence]')?.value?Number(n.querySelector('[data-occurrence]').value):undefined};}

 function update(){
  showSelectedRecords();
  if(data.editable_revision===undefined)message('실행 중인 서버는 이전 수정 기능입니다. GitHub 업데이트 후 서버를 재시작해야 항목별 수정과 다음 단계 버튼이 적용됩니다.');
  const current=data.execution_report;const verify=current?.reviews.verify,analyze=current?.reviews.analyze;
  if($('report-version-context'))$('report-version-context').textContent='보고서 버전 '+data.revision+(current&&current.revision!==data.revision?' · 현재 버전 '+current.revision:'');
  const applied=new Set(data.applied_issue_ids||[]);
  for(const finding of document.querySelectorAll('.finding')){
   const done=applied.has(finding.dataset.issue),issue=data.issues.find(i=>i.id===finding.dataset.issue),skipped=issue?.no_change,readOnly=!data.can_edit||done||!!skipped;
   for(const input of finding.querySelectorAll('input,select,button'))input.disabled=readOnly;
   for(const input of finding.querySelectorAll('textarea'))input.readOnly=readOnly||input.hasAttribute('data-known-before');
   finding.classList.toggle('no-change-complete',!!skipped);
   if(!done&&!skipped&&finding.querySelector('.proposal'))finding.querySelector('.proposal').open=true;
   let note=finding.querySelector('.no-change-note'),reopen=finding.querySelector('[data-reopen]');
   if(skipped){if(!note){note=el('p');note.className='no-change-note';finding.querySelector('h3').after(note);}note.textContent='수정 불필요로 저장 · '+skipped.reason;if(!reopen){reopen=el('button','다시 검토');reopen.type='button';reopen.setAttribute('data-reopen','');note.after(reopen);}reopen.disabled=!data.can_edit;}
   else{note?.remove();reopen?.remove();}
   if(issue&&finding.querySelector('.finding-top'))finding.querySelector('.finding-top').textContent=(done?'처리 완료':skipped?'수정 불필요':({error:'번역 오류',review:'번역 확인 필요',program:'프로그램 문제',layout:'배치 확인'}[issue.kind]||''))+' · 원문 '+(issue.pages.map(n=>n+'쪽').join(' · ')||'쪽 미확인');
   if(done&&finding.querySelector('.proposal'))finding.querySelector('.proposal').open=false;
   if(finding.querySelector('.current-translation h4'))finding.querySelector('.current-translation h4').textContent=done?'수정 전 번역':'현재 번역';
   if(done&&finding.querySelector('.finding-top'))finding.querySelector('.finding-top').textContent=finding.querySelector('.finding-top').textContent.replace(/번역 오류|번역 확인 필요|프로그램 문제/,'처리 완료');
   if(issue?.css_applied_revision){let note=finding.querySelector('.css-complete-note');if(!note){note=el('p');note.className='css-complete-note';finding.querySelector('h3').after(note);}note.textContent='배치 수정 저장 완료 · 보고서 버전 '+issue.css_applied_revision;}
   if(done&&!finding.querySelector('.applied-note')){const note=el('p','저장 완료 · 현재 보고서에 반영했습니다.');note.className='applied-note';finding.querySelector('h3').after(note);}
  }
  if($('add-manual-correction'))$('add-manual-correction').disabled=!data.can_edit;
  if($('remaining-errors'))$('remaining-errors').textContent='번역 오류 '+data.error_count+'건';
  if($('remaining-reviews'))$('remaining-reviews').textContent='번역 확인 필요 '+(data.review_count-data.customer_count)+'건';
  if($('remaining-programs'))$('remaining-programs').textContent='프로그램 점검 '+data.program_count+'건';
  if($('applied-count'))$('applied-count').textContent='수정 '+(data.applied_count||0)+'건 · 수정 불필요 '+(data.no_change_count||0)+'건';
  $('reverify').disabled=!verify?.can_run;$('analyze-current').disabled=!analyze?.can_run||!data.flow?.steps[3].can_enter;
  $('analysis-wait').textContent=!data.flow?.steps[3].can_enter?'CSS 후 독립검증 항목 처리가 끝나면 실행할 수 있습니다.':analyze?.can_run?'기술분석을 실행할 수 있습니다.':analyze?.blocked_reason||'독립검증 항목 처리 후 실행할 수 있습니다.';
  if(current){$('corrected-report').hidden=false;$('corrected-report').href=base+'/report.html?revision='+current.revision;$('corrected-report').textContent=current.revision!==data.revision?'수정된 보고서 보기':'보고서 보기';}
  if(!data.current_matches){let note=$('historical-note');if(!note){note=el('p');note.id='historical-note';note.className='notice';document.querySelector('header').after(note);}note.textContent=data.can_edit?'AI 검증 대상: 버전 '+data.revision+' · 직원 검토 대상: 현재 버전 '+current.revision:'이전 검증 결과입니다.';}
  if(!data.current_matches&&$('verified-report'))$('verified-report').textContent='이전 보고서 보기 · 버전 '+data.revision;
  if($('review-completion'))$('review-completion').textContent=data.flow?.review_completion?.complete?data.flow.review_completion.reason+(data.flow.review_completion.reverification_recommended?' · 수치·단위·조건 변경은 재검증을 권합니다.':''):'';
  const cssLink=$('open-scoped-css'),checks=[...document.querySelectorAll('[data-css-finding]')];
  if(cssLink){
   const selectionKey='urs-css-selected:'+data.document+':'+data.target+':'+data.attempt+':'+data.review_payload_sha256;
   if(cssLink.dataset.selectionKey!==selectionKey){cssLink.dataset.selectionKey=selectionKey;try{const ids=JSON.parse(sessionStorage.getItem(selectionKey)||'[]');for(const check of checks)check.checked=ids.includes(check.value);}catch{}}
   for(const check of checks){const issue=data.issues.find(i=>i.id===check.value);check.disabled=!data.can_edit||!!issue?.no_change;check.onchange=update;}const selected=checks.filter(c=>c.checked&&!c.disabled).map(c=>c.value);
   try{sessionStorage.setItem(selectionKey,JSON.stringify(selected));}catch{}cssLink.disabled=!data.can_edit||!selected.length;const repairBox=$('result-css-repair'),last=checks.filter(c=>selected.includes(c.value)).at(-1)?.closest('.finding');if(last){if(cssLink.parentElement!==last)last.append(cssLink);}else if(cssLink.parentElement!==repairBox)repairBox.prepend(cssLink);cssLink.textContent=selected.length?'선택한 배치 문제 '+selected.length+'개 수정':'배치 문제를 선택하세요';
   if($('result-css-all'))$('result-css-all').onclick=()=>{const eligible=checks.filter(c=>!c.disabled),choose=!eligible.every(c=>c.checked);for(const c of eligible)c.checked=choose;update();};
   cssLink.onclick=()=>{const url=new URL('/?document='+encodeURIComponent(data.document)+'&step=3&repair=css&inline_css=1',location.origin);url.searchParams.set('css_issues',selected.join(','));url.searchParams.set('css_review_target',data.target);url.searchParams.set('css_review_attempt',String(data.attempt));url.searchParams.set('css_review_sha',data.review_payload_sha256);$('review-css-editor').src=url.pathname+url.search;$('review-inline-css').hidden=false;$('review-inline-css').scrollIntoView({block:'start'});};
  }
  $('open-custom-css').disabled=!data.can_edit;
  $('open-custom-css').onclick=()=>{$('review-css-editor').src='/?document='+encodeURIComponent(data.document)+'&step=3&repair=css&inline_css=1';$('review-inline-css').hidden=false;$('review-inline-css').scrollIntoView({block:'start'});};
  $('close-inline-css').onclick=()=>{$('review-inline-css').hidden=true;};
  $('review-check-layout').onclick=async()=>{const b=$('review-check-layout');b.disabled=true;try{const current=data.execution_report;const result=await api(base+'/layout-check',{revision:current.revision,expected_sha256:current.sha256});await refresh();message(result.accepted?'현재 배치 확인 완료 · 무료':'배치 확인이 필요한 부분이 남았습니다. 위 항목에서 수정 또는 수정 불필요를 선택하세요.');}catch(e){message(e.message);}finally{b.disabled=false;}};

  const steps=data.flow?.steps||[];let next=3;const titles={1:'현재 배치 확인 · 무료',3:'기술분석으로 이동 →'};
  const pending=data.issues.filter(i=>(data.flow?.review_completion?.pending||[]).includes(i.id)&&!i.customer_confirmation);
  const historical=!data.can_edit;
  const eligible=historical||!!steps[next]?.can_enter&&!pending.length;const reason=pending.length?'남은 '+pending.length+'개 항목을 수정하거나 수정 불필요로 저장하세요.':eligible?'독립검증 항목 처리가 끝났습니다. ‘기술분석으로 이동’ 화살표를 누르세요. 이동은 무료입니다.':steps.find((s,i)=>i<next&&!s.passed)?.reason||'남은 수정 항목과 실행 상태를 확인하세요.';
  if(!eligible&&!pending.length&&!historical)$('scoped-css-context').textContent='현재 배치 확인을 눌러 이 화면에서 확인하세요. '+reason;
  if($('work-title'))$('work-title').textContent=historical?'이전 검증 결과':pending.length?'남은 확인 '+pending.length+'개':eligible?(data.no_change_count?'검토를 마쳤습니다':'모두 고쳤습니다'):'확인이 필요합니다';
  if($('work-instruction'))$('work-instruction').textContent=historical?'현재 보고서 작업으로 돌아가 다음 단계를 확인하세요.':reason;
  for(const id of ['next-stage','next-stage-bottom'])if($(id)){const button=$(id);button.textContent=historical?'현재 보고서 작업으로 돌아가기 →':eligible?titles[next]:pending.length?'남은 '+pending.length+'개 처리 후 다음 →':'먼저 실행 상태를 확인하세요';button.disabled=!eligible;button.onclick=()=>{const destination=historical?((data.flow?.frontier??0)+1):next+1;const url=workflowUrl(data.document,destination);if(embedded)parent.location.href=url;else location.href=url;};}
  for(const id of ['next-stage-reason','next-stage-reason-bottom'])if($(id))$(id).textContent=!historical&&eligible&&next===1?'이동과 현재 배치 확인은 무료입니다. 실제 사진·표의 잘림이 남아 CSS·배치 다듬기를 실행할 때만 유료 API를 사용합니다.':historical||eligible||pending.length?'':reason;
  if($('next-action-summary'))$('next-action-summary').textContent='다음에 할 일 · '+(eligible?titles[next].replace(' →','')+' 버튼을 누르세요.':reason);
  if($('reverify'))$('reverify').textContent='독립 재검증 (선택·유료)';
  if($('analysis-wait')&&data.flow?.review_completion?.reverification_recommended)$('analysis-wait').textContent+=' 수치·단위·조건 변경은 재검증을 권합니다. 자동 실행하지 않습니다.';
  if(!data.current_matches&&$('verification-verdict'))$('verification-verdict').textContent='수정 전 보고서 버전 '+data.revision+'의 AI 판정: '+data.model_status+'. '+(data.flow?.review_completion?.reason||'직원 처리 상태를 확인하세요.');
 }
 let resultRefreshSequence=0,resultRefreshTimer;
 async function refresh(){const sequence=++resultRefreshSequence;const fresh=await api(base+'/review-result-data?target='+encodeURIComponent(data.target)+'&attempt='+data.attempt);if(sequence!==resultRefreshSequence)return;data=fresh;update();}
 function queueResultRefresh(){clearTimeout(resultRefreshTimer);resultRefreshTimer=setTimeout(()=>{if(!document.hidden&&!document.querySelector('.finding[inert],.review-confirm[open]'))refresh().catch(e=>message('현재 상태 확인 실패: '+e.message));},80);}
 if(location.protocol==='file:'){for(const b of document.querySelectorAll('button'))b.disabled=true;message('내려받은 HTML은 읽기 전용입니다. 수정·재검증은 로그인한 URS 웹 화면에서 진행하세요.');return;}
 window.addEventListener('pagehide',()=>clearTimeout(resultRefreshTimer));
 window.addEventListener('focus',queueResultRefresh);document.addEventListener('visibilitychange',()=>{if(!document.hidden)queueResultRefresh();});
 if('BroadcastChannel' in window){const changes=new BroadcastChannel('urs-report-updates');changes.onmessage=e=>{if(e.data?.document===data.document&&e.data.sender!==window.URSReviewNotificationSender)queueResultRefresh();};}
 function fitFields(){for(const field of document.querySelectorAll('textarea')){field.style.height='0px';field.style.height=Math.max(field.hasAttribute('data-before')?90:120,field.scrollHeight+2)+'px';const copy=field.parentElement.querySelector('.print-value');if(copy)copy.textContent=field.value;}for(const d of document.querySelectorAll('.proposal'))d.dataset.printValues=[...d.querySelectorAll('textarea')].some(f=>f.value.trim())?'yes':'no';}
 $('findings').addEventListener('input',fitFields);
 for(const details of document.querySelectorAll('.proposal'))details.addEventListener('toggle',fitFields);fitFields();
 window.addEventListener('beforeprint',()=>{for(const d of document.querySelectorAll('.source,.proposal,.finding-explanation'))if(!d.open&&(!d.classList.contains('proposal')||d.dataset.printValues==='yes')){d.dataset.printOpen='yes';d.open=true;}});
 window.addEventListener('afterprint',()=>{for(const d of document.querySelectorAll('[data-print-open]')){d.open=false;delete d.dataset.printOpen;}});
 const manualTemplate=document.querySelector('.finding.manual')?.cloneNode(true);let manualIndex=Number(manualTemplate?.dataset.issue.split(':')[1]||0)+1;
 if($('add-manual-correction'))$('add-manual-correction').onclick=()=>{
  if(!manualTemplate||!data.can_edit)return;const node=manualTemplate.cloneNode(true);node.dataset.issue='manual:'+manualIndex++;
  for(const field of node.querySelectorAll('textarea,input,button')){if(field.type==='checkbox')field.checked=false;else field.value='';field.disabled=false;field.readOnly=false;}
  node.classList.add('advanced-mode');node.querySelector('.proposal').open=true;node.querySelector('[data-save-item]').disabled=!data.can_edit;$('add-manual-correction').before(node);fitFields();node.scrollIntoView({block:'center'});
 };
 $('findings').addEventListener('click',async event=>{
  const button=event.target.closest('[data-save-item]');if(!button||button.disabled)return;
  const finding=button.closest('.finding'),status=finding.querySelector('[data-item-status]');
  const change=itemChange(finding);message('저장 중…');finding.inert=true;button.disabled=true;button.textContent='저장 중…';status.textContent='저장 중…';
  try{
   const saved=await api(base+'/correction-save',{target:data.target,attempt:data.attempt,change,expected_revision:data.editable_revision,expected_sha256:data.editable_sha256});
   await refresh();message('저장 완료 · 버전 '+saved.revision);status.textContent='저장 완료 · 보고서 버전 '+saved.revision;
   finding.querySelector('.applied-note')?.scrollIntoView({block:'center'});
   if('BroadcastChannel' in window){const channel=new BroadcastChannel('urs-report-updates');channel.postMessage({document:data.document,sender:window.URSReviewNotificationSender});channel.close();}
  }catch(error){message('저장 완료를 확인하지 못했습니다. 항목 아래 안내를 확인하세요.');status.textContent=error.message;if(error.message.includes('곳 찾았습니다')){const before=finding.querySelector('[data-before]');before.removeAttribute('data-known-before');before.readOnly=false;status.textContent='수정 위치를 하나로 정할 수 없습니다. 현재 문장을 더 길게 입력해 주세요.';}}
  finally{finding.inert=false;button.textContent='수정 저장';button.disabled=!data.can_edit||(data.applied_issue_ids||[]).includes(finding.dataset.issue)||(data.no_change_issue_ids||[]).includes(finding.dataset.issue);}
 });
 $('findings').addEventListener('click',event=>{if(!event.target.matches('[data-clean-invisible]'))return;const node=event.target.closest('.finding');const before=node.querySelector('[data-before]');const after=node.querySelector('[data-after]');after.value=before.value.replace(/[\u200B-\u200F\u202A-\u202E\u2060\uFEFF]/g,'');after.dispatchEvent(new Event('input',{bubbles:true}));});
 $('findings').addEventListener('click',async event=>{
  const button=event.target.closest('[data-no-change],[data-reopen]');if(!button||button.disabled)return;
  const finding=button.closest('.finding'),status=button.hasAttribute('data-reopen')?$('correction-status'):finding.querySelector('[data-decision-status]')||$('correction-status');button.disabled=true;status.textContent='저장 중…';
  try{const reopen=button.hasAttribute('data-reopen');const saved=await api(base+'/review-item-keep',{target:data.target,attempt:data.attempt,issue_id:finding.dataset.issue,decision:reopen?'reopen':'no_change',expected_revision:data.editable_revision,expected_sha256:data.editable_sha256});
   if(saved.flow&&saved.record){
    ++resultRefreshSequence;data.flow=saved.flow;const issue=data.issues.find(i=>i.id===finding.dataset.issue);issue.no_change=reopen?null:saved.record;
    data.no_change_issue_ids=data.issues.filter(i=>i.no_change).map(i=>i.id);data.no_change_count=data.no_change_issue_ids.length;
    const remaining=data.issues.filter(i=>!i.applied&&!i.no_change);data.error_count=remaining.filter(i=>i.kind==='error').length;data.review_count=data.customer_count+remaining.filter(i=>i.kind==='review'&&!i.customer_confirmation).length;data.program_count=remaining.filter(i=>i.kind==='program').length;update();
    if(embedded)parent.postMessage({type:'urs-review-saved',document:data.document,revision:saved.revision,target:data.target,attempt:data.attempt,flow:saved.flow},location.origin);
   }else await refresh();
   message(reopen?'다시 검토할 항목으로 돌아왔습니다.':'수정 불필요로 저장했습니다. 본문은 그대로입니다.');if('BroadcastChannel' in window){const c=new BroadcastChannel('urs-report-updates');c.postMessage({document:data.document,sender:window.URSReviewNotificationSender,saved_review:saved.flow?{type:'urs-review-saved',document:data.document,revision:saved.revision,target:data.target,attempt:data.attempt,flow:saved.flow}:undefined});c.close();}}
  catch(error){status.textContent=error.message;}finally{if(button.isConnected)button.disabled=!data.can_edit||button.hasAttribute('data-no-change')&&!!data.issues.find(i=>i.id===finding.dataset.issue)?.no_change;}
 });
 for(const [id,stage] of [['reverify','verify'],['analyze-current','analyze']])$(id).onclick=async()=>{
  const button=$(id),current=data.execution_report;if(!current)return;button.disabled=true;
  try{await run({base,stage,revision:current.revision,sha256:current.sha256,onProgress:t=>$('run-status').textContent=t,onComplete:r=>{const link=$('new-result');link.href=r.url;link.textContent=stage==='verify'?'새 독립검증 결과 보기':'새 기술분석 결과 보기';link.hidden=false;$('run-status').textContent='결과가 저장되었습니다. 새 결과 보기를 눌러 확인하세요.';}});await refresh();}
  catch(e){$('run-status').textContent=e.message;}finally{update();}
 };
 update();
})();

window.addEventListener('message',event=>{if(event.origin!==location.origin||event.data?.type!=='urs-inline-height')return;const frame=document.getElementById('review-css-editor');if(frame&&event.source===frame.contentWindow&&Number.isFinite(event.data.height))frame.style.height=Math.min(30000,Math.max(300,event.data.height+20))+'px';});
if(new URL(location.href).searchParams.get('embedded')==='1')new ResizeObserver(()=>parent.postMessage({type:'urs-inline-height',height:Math.ceil(document.body.getBoundingClientRect().height)},location.origin)).observe(document.body);
