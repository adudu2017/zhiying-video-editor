// Isolated state/DOM checks: simulated network and job outcomes, no user files.
import {JSDOM} from 'jsdom';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
import * as core from './static/core.js';

const html=await readFile('editor/static/index.html','utf8');
const scripts=await Promise.all(['preview','playhead','form-limits','mvp'].map(n=>readFile(`editor/static/${n}.js`,'utf8')));
let assets=[],jobs=[],requests=[],rejectSecond=true,disconnect=false,modelReady=true,serial=0;
const audio=id=>({id,name:`培训人声${id}.mp4`,duration:10,audio:1,video:1,media_kind:'video',transcript:[]});
async function snapshot(dom,name){
 await mkdir('output/asr-feedback',{recursive:true});
 const css=await readFile('editor/static/theme.css','utf8');
 const page=dom.serialize().replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'').replace('<link rel="stylesheet" href="/static/theme.css">','<style>'+css+'</style>');
 await writeFile(`output/asr-feedback/${name}.html`,page);
}
const response=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
async function mockFetch(url,options={}){
 const path=new URL(url,'http://localhost').pathname;
 if(path==='/api/config')return response({token:'test',asr:modelReady,asr_unavailable:modelReady?null:{reason:'本地语音模型尚未安装',action:'请联系管理员安装模型，再刷新页面。'},max_upload_mb:1024});
 if(path==='/api/assets')return response(assets);
 if(path==='/api/projects'&&options.method==='POST')return response({id:'project',revision:1});
 if(path.startsWith('/api/projects/')&&options.method==='PUT')return response({id:'project',revision:JSON.parse(options.body).revision+1});
 if(path==='/api/projects')return response([]);
 if(path==='/api/jobs'&&options.method==='POST'){
  const body=JSON.parse(options.body);requests.push(body.asset);
  if(body.asset==='b'&&rejectSecond)return response({detail:'任务队列已满，请等待后再提交'},429);
  const job={id:`job-${++serial}`,kind:'asr',asset:body.asset,status:'queued',progress:0,stage:'等待处理',result:{}};jobs.unshift(job);return response({id:job.id});
 }
 if(path==='/api/jobs'){if(disconnect)throw Error('Failed to fetch');return response(jobs);}
 if(path.startsWith('/api/jobs/'))return response(jobs.find(j=>j.id===path.split('/').at(-1)));
 throw Error('Unexpected request '+path);
}
async function open(){
 const dom=new JSDOM(html,{url:'http://localhost',runScripts:'outside-only'}),w=dom.window;
 w.fetch=mockFetch;Object.assign(w,core);w.HTMLCanvasElement.prototype.getContext=()=>null;w.requestAnimationFrame=()=>0;w.cancelAnimationFrame=()=>{};
 for(const method of ['pause','load'])w.HTMLMediaElement.prototype[method]=function(){};w.HTMLMediaElement.prototype.play=async()=>{};
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
 w.eval(scripts[0].replace(/^import .*?;\s*/gm,'').replaceAll('export ','')+'\nwindow.LivePreview=LivePreview;');
 w.eval(scripts[1].replace('export function','function')+'\nwindow.bindPlayhead=bindPlayhead;');w.eval(scripts[2]);
 w.eval(scripts[3].replace(/^import .*?;\s*/gm,'').replace('init().catch(e=>','window.ready=init().catch(e=>')+'\nwindow.checkPoll=poll;window.checkLoop=pollLoop;');await w.ready;
 return dom;
}
const wait=async(fn)=>{for(let n=0;n<100;n++){if(fn())return;await new Promise(r=>setTimeout(r,10));}throw Error('State did not settle');};
const windows=[];
try{
 assets=[audio('a'),audio('b'),{id:'image',name:'课件',media_kind:'image',video:1,audio:0,duration:18000,transcript:[]}];
 const dom=await open();windows.push(dom);const w=dom.window,d=w.document,el=id=>d.getElementById(id),click=selector=>d.querySelector(selector).click();
 assert.match(el('asr-state').textContent,/先将/);assert.ok(el('asr').disabled);assert.match(d.querySelector('.asr-help').textContent,/整个源文件/);
 click('[data-add="image"]');assert.match(el('asr-state').textContent,/没有音轨/);click('#new-project');await wait(()=>d.querySelectorAll('.clip').length===0);
 click('[data-add="a"]');click('[data-add="b"]');click('[data-tab="captions"]');click('#asr');
 await wait(()=>requests.length===2&&el('asr-failures').textContent.includes('队列已满'));
 assert.equal(el('asr').disabled,true);assert.equal(el('asr-progress').hidden,false);assert.match(el('asr-status-title').textContent,/排队/);
 jobs[0].status='running';jobs[0].stage='正在识别人声并生成字幕';jobs[0].progress=55;await w.checkPoll();assert.match(el('asr-state').textContent,/正在识别人声/);
 jobs[0].status='done';jobs[0].progress=100;assets[0].transcript=[{start:1,end:3,text:'成功的人声字幕'}];jobs[0].result={subtitles:assets[0].transcript};await w.checkPoll();
 assert.match(el('asr-status-title').textContent,/部分/);assert.equal(el('asr-progress').hidden,true);assert.equal(el('apply-asr').hidden,false);assert.match(el('asr-failures').textContent,/队列已满/);assert.equal(el('asr-retry').disabled,false);
 click('#apply-asr');assert.match(el('dialog-body').textContent,/未成功素材/);click('#confirm-yes');assert.equal(el('caption-count').textContent,'1');assert.match(el('toast').textContent,/字幕已应用/);
 rejectSecond=false;click('#asr-retry');await wait(()=>requests.length===3&&jobs.length===2);await w.checkPoll();assert.deepEqual(requests,['a','b','b'],'retry does not resubmit the successful source');
 const second=jobs[0];second.status='failed';second.error='没有识别到有效语音';second.failure={code:'no_speech',reason:'没有识别到有效语音',action:'请试听原声。纯音乐、提示音和静音无法生成字幕。'};await w.checkPoll();
 assert.match(el('asr-failures').textContent,/提示音/);assert.match(el('asr-failures').textContent,new RegExp(second.id));await snapshot(dom,'failure');assert.equal(el('caption-count').textContent,'1','failure preserves edited project');
 disconnect=true;await w.checkLoop();assert.match(el('asr-state').textContent,/自动重连/);assert.equal(second.status,'failed');disconnect=false;await w.checkPoll();assert.ok(!el('asr-state').textContent.includes('自动重连'));
 const reloaded=await open();windows.push(reloaded);const rd=reloaded.window.document;rd.querySelector('[data-add="a"]').click();rd.querySelector('[data-add="b"]').click();await reloaded.window.checkPoll();assert.match(rd.getElementById('asr-failures').textContent,/有效语音/,'refresh recovers server-provided task sources without localStorage');
 click('#asr-retry');await wait(()=>requests.length===4&&jobs.length===3);const retry=jobs[0];retry.status='done';retry.progress=100;assets[1].transcript=[{start:2,end:4,text:'第二份讲解'}];retry.result={subtitles:assets[1].transcript};await w.checkPoll();
 assert.match(el('asr-status-title').textContent,/识别成功/);assert.equal(el('asr-failures').textContent,'');click('#apply-asr');assert.match(el('dialog-body').textContent,/人工校对/);click('#confirm-no');assert.equal(el('caption-count').textContent,'1');click('#apply-asr');click('#confirm-yes');assert.equal(el('caption-count').textContent,'2');assert.equal(el('asr-status-title').textContent,'字幕已应用');await snapshot(dom,'success');
 // Finished job but no overlap with the trimmed source interval is not an ASR failure.
 click('#remove-clip');el('clip-start').value='6';el('clip-start').dispatchEvent(new w.Event('change'));await w.checkPoll();assert.match(el('asr-status-title').textContent,/当前范围无字幕/);assert.equal(el('apply-asr').hidden,true);
 // Reloading with no old jobs provides a clear missing-model explanation.
 jobs=[];assets=[audio('fresh')];modelReady=false;const unavailable=await open();windows.push(unavailable);unavailable.window.document.querySelector('[data-add]').click();assert.match(unavailable.window.document.getElementById('asr-state').textContent,/管理员安装模型/);assert.equal(unavailable.window.document.getElementById('asr').disabled,true);
 console.log('PASS ASR guidance: prerequisites, queue/running progress, partial submission, reasons/actions, targeted retry, reload recovery, connection loss, safe apply confirmation, success and missing model');
}finally{for(const dom of windows)dom.window.close();}
