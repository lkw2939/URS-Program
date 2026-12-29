/* Deterministic request-budget checks; real browser UI is checked separately. */
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('static/server-status.js','utf8');
let now=0,id=0,count=0,observer;const timers=new Map(),events={},windowEvents={};
const identity={hidden:true},notice={hidden:true,textContent:''};
let state={loaded_version:'fixture:v1',update_pending:false,error:''},status=200;
const document={hidden:false,getElementById:k=>k==='server-update'?notice:k==='identity'?identity:null,addEventListener:(k,fn)=>events[k]=fn};
vm.runInNewContext(source,{document,window:{addEventListener:(k,fn)=>windowEvents[k]=fn},Date:{now:()=>now},MutationObserver:class{constructor(fn){observer=fn;}observe(){}},setTimeout:(fn,ms)=>{timers.set(++id,{at:now+ms,fn});return id;},clearTimeout:k=>timers.delete(k),fetch:async()=>{count++;return {ok:status===200,status,json:async()=>({...state})};}});
async function advance(ms){const end=now+ms;let steps=0;for(;;){const next=[...timers].sort((a,b)=>a[1].at-b[1].at)[0];if(!next||next[1].at>end)break;if(++steps>5000)throw Error('Unbounded polling');now=next[1].at;timers.delete(next[0]);await next[1].fn();}now=end;}
(async()=>{
 await advance(3600000);assert.equal(count,0);
 identity.hidden=false;observer();await advance(0);const start=count;await advance(3600000);assert(count-start<=13&&count-start>=10);
 state.update_pending=true;await advance(31000);windowEvents.focus();await advance(0);assert(notice.textContent.includes('업데이트 대기 중'));
 document.hidden=true;events.visibilitychange();const hidden=count;await advance(1000);assert.equal(count,hidden);
 document.hidden=false;events.visibilitychange();state={...state,update_pending:false,loaded_version:'fixture:v2'};await advance(5001);assert(notice.textContent.includes('업데이트 적용 완료'));
 document.hidden=true;events.visibilitychange();const before=count;await advance(3600000);assert.equal(count,before);
 document.hidden=false;events.visibilitychange();await advance(0);assert(count>before);
 status=503;await advance(300000);const gap=count;status=200;await advance(30001);assert(count>gap);
 status=401;await advance(300000);const expired=count;await advance(3600000);assert.equal(count,expired);
 identity.hidden=true;observer();status=200;identity.hidden=false;observer();await advance(0);assert(count>expired);
 console.log('PASS: no anonymous/hidden/expired polling; <=13 idle requests/hour; pending-update quick resume; restart recovery and new login resume.');
})().catch(e=>{console.error(e);process.exitCode=1;});
