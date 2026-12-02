import { editorPython, editorFfmpeg } from "./python.mjs";
// No example captions: synthesize an H.264/AAC source with speech and no text
// overlays or subtitle streams, then drive the real import/edit/ASR/export UI.
import {JSDOM} from 'jsdom';
import {readFile,mkdtemp,writeFile,mkdir,copyFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import assert from 'node:assert/strict';
import * as core from './static/core.js';

const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const data=await mkdtemp(path.join(tmpdir(),'zhiying-plain-video-'));
const python=editorPython(),ffmpeg=editorFfmpeg();
const run=(exe,args)=>new Promise((resolve,reject)=>{const p=spawn(exe,args,{windowsHide:true,stdio:'pipe'});let output='',error='';p.stdout.on('data',b=>output+=b);p.stderr.on('data',b=>error+=b);p.on('error',reject);p.on('exit',code=>code===0?resolve(output):reject(Error(error.slice(-2000))));});
const proc=spawn(python,['-m','uvicorn','editor.server:app','--host','127.0.0.1','--port',String(port)],{env:{...process.env,EDITOR_DATA:data,APP_DATA:path.join(data,'platform')},stdio:'pipe',windowsHide:true});
let logs='';proc.stderr.on('data',b=>logs+=b);const base=`http://127.0.0.1:${port}`;
const wait=async(fn,label,limit=600)=>{for(let i=0;i<limit;i++){if(await fn())return;await new Promise(r=>setTimeout(r,50));}throw Error('Timeout: '+label+'\n'+logs.slice(-1500));};
let dom;
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}},'startup');
 const config=await (await fetch(base+'/api/config')).json();assert.ok(config.asr,'local ASR model required');
 const api=async(url,body)=>{const r=await fetch(base+'/api'+url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(r.ok,await r.clone().text());return r.json();};
 const done=async id=>{let out;await wait(async()=>{const j=(await api('/jobs')).find(j=>j.id===id);if(j?.status==='failed')throw Error(j.error);if(j?.status==='done'){out=j;return true;}},'job '+id,2400);return out;};
 const speech=await done((await api('/jobs',{kind:'tts',text:'欢迎参加企业培训。今天我们学习项目管理的基本方法。首先需要明确项目目标，然后制定详细计划。完成工作以后，请认真检查结果，并及时总结经验。'})).id);
 const wav=path.join(data,'speech.wav'),plain=path.join(data,'plain.mp4'),silent=path.join(data,'silent.mp4');
 await writeFile(wav,Buffer.from(await (await fetch(base+'/api/assets/'+speech.result.asset.id+'/media')).arrayBuffer()));
 await run(ffmpeg,['-y','-f','lavfi','-i','testsrc2=size=640x360:rate=25','-i',wav,'-map','0:v','-map','1:a','-shortest','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',plain]);
 await run(ffmpeg,['-y','-f','lavfi','-i','testsrc2=size=640x360:rate=25','-t','4','-an','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',silent]);
 const streamInfo=JSON.parse(await run(python,['-c','import av,json,sys; c=av.open(sys.argv[1]); print(json.dumps([s.type for s in c.streams]))',plain]));assert.deepEqual(streamInfo,['video','audio']);
 const errors=[];
 async function mount(storage={}){
  dom=new JSDOM(await readFile('editor/static/index.html','utf8'),{url:base,runScripts:'outside-only'});const w=dom.window;
  w.addEventListener('error',e=>errors.push(String(e.error)));w.fetch=(url,opt)=>fetch(new URL(url,base),opt);for(const [k,v] of Object.entries(storage))w.localStorage.setItem(k,v);
  w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
  w.HTMLMediaElement.prototype.pause=function(){};w.HTMLMediaElement.prototype.play=async function(){};w.HTMLCanvasElement.prototype.getContext=()=>null;w.requestAnimationFrame=()=>0;w.cancelAnimationFrame=()=>{};Object.assign(w,core);
  w.eval((await readFile('editor/static/preview.js','utf8')).replace(/^import .*?;\s*/gm,'').replaceAll('export ','')+'\nwindow.LivePreview=LivePreview;');
  w.eval((await readFile('editor/static/playhead.js','utf8')).replace('export function','function')+'\nwindow.bindPlayhead=bindPlayhead;');
  w.eval((await readFile('editor/static/mvp.js','utf8')).replace(/^import .*?;\s*/gm,'').replace('init().catch(e=>','window.ready=init().catch(e=>'));await w.ready;
 }
 const el=id=>dom.window.document.getElementById(id),click=s=>{const n=dom.window.document.querySelector(s);assert.ok(n,s);n.click();};
 const set=(id,value)=>{el(id).value=value;el(id).dispatchEvent(new dom.window.Event('change',{bubbles:true}));};
 const save=async()=>{click('#save-state');await wait(()=>el('save-state').textContent==='已保存','save');};
 async function upload(file,name){Object.defineProperty(el('asset-upload'),'files',{value:[Object.assign(new Blob([await readFile(file)]),{name})],configurable:true});el('asset-upload').dispatchEvent(new dom.window.Event('change'));await wait(()=>el('upload-state').textContent.startsWith('文件已接收'),'upload');return (await api('/assets')).find(a=>a.name===name);}
 async function exportUI(){const previous=new Set((await api('/jobs')).map(j=>j.id));click('#export');await wait(()=>el('confirm-export'),'export dialog');click('#confirm-export');let id;await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='export'&&!previous.has(j.id));if(j){id=j.id;return true;}},'export submitted');const j=await done(id);click('#close-dialog');return j;}
 await mount();
 const source=await upload(plain,'普通视频_无字幕.mp4');assert.deepEqual(source.transcript,[]);assert.equal(source.audio,1);assert.equal(source.video,1);assert.equal(el('add-imported').hidden,false);
 click('#add-imported');assert.equal(dom.window.document.querySelectorAll('.clip').length,1);assert.equal(el('caption-count').textContent,'0');assert.equal(el('caption-guidance').hidden,false);assert.match(el('caption-guidance-text').textContent,/直接导出/);assert.equal(el('asr').disabled,false);
 set('clip-start','1');set('clip-end','5');await save();
 click('#export');await wait(()=>el('confirm-export'),'plain export summary');assert.match(el('export-summary').textContent,/无字幕画面导出/);click('#close-dialog');
 const before=await exportUI();assert.ok(Math.abs(before.result.duration-4)<.2);assert.equal((await fetch(base+'/api/assets/'+source.id+'/cover')).status,200);
 console.log('PASS plain video: no subtitle stream or transcript, real upload, add-to-timeline guidance, trim and subtitle-free MP4 export');
 click('#caption-next');assert.equal(el('tab-captions').hidden,false);click('#asr');let asr;
 await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='asr'&&j.status==='done');const failed=(await api('/jobs')).find(j=>j.kind==='asr'&&j.status==='failed');if(failed)throw Error(failed.error);if(j){asr=j;return true;}},'actual speech recognition',2400);
 // Refresh after recognition, before applying: persisted transcript must be reusable.
 await save();const storage=Object.fromEntries(Object.keys(dom.window.localStorage).map(k=>[k,dom.window.localStorage.getItem(k)]));dom.window.close();await mount(storage);
 assert.equal(el('caption-count').textContent,'0');assert.equal(el('apply-asr').hidden,false);assert.match(el('apply-asr').textContent,/已有/);click('#apply-asr');assert.ok(Number(el('caption-count').textContent)>0);assert.equal(el('caption-guidance').hidden,true);
 const first=dom.window.document.querySelector('[data-caption="0"][data-key="text"]');first.value='人工校对后的培训字幕';first.dispatchEvent(new dom.window.Event('change',{bubbles:true}));await save();click('#apply-asr');assert.ok(el('confirm-no'));click('#confirm-no');assert.match(el('caption-list').textContent,/人工校对后的培训字幕/);
 const current=(await api('/projects')).find(p=>p.id===storage['zhiying-mvp-last']);assert.ok(current.project.subtitles.every(r=>r.start>=0&&r.end<=4.001));
 const after=await exportUI();assert.equal((await api('/jobs')).filter(j=>j.kind==='asr').length,1,'reuse must not launch recognition again');
 const sampleTime=(current.project.subtitles[0].start+current.project.subtitles[0].end)/2;
 const delta=Number(await run(python,['-c',`import av,numpy as np,sys\ndef frame(p):\n c=av.open(p)\n for f in c.decode(video=0):\n  if f.time>=float(sys.argv[3]):return f.to_ndarray(format='rgb24')\na,b=frame(sys.argv[1]),frame(sys.argv[2]); print(float(np.abs(a[int(a.shape[0]*.75):].astype(float)-b[int(b.shape[0]*.75):].astype(float)).mean()))`,path.join(data,'renders',before.id+'.mp4'),path.join(data,'renders',after.id+'.mp4'),String(sampleTime)]));assert.ok(delta>.5,'burned subtitles should change the lower image area');
 const sourceBytes=Buffer.from(await (await fetch(base+'/api/assets/'+source.id+'/media')).arrayBuffer());assert.deepEqual(sourceBytes,await readFile(plain),'editing must preserve the source');
 console.log('PASS subtitles: actual local ASR, reload recovery without duplicate work, manual edit protection, trim-relative timing and visible burned subtitles in export');
 click('#new-project');await wait(()=>dom.window.document.querySelectorAll('.clip').length===0,'new silent project');const mute=await upload(silent,'普通视频_无音轨.mp4');assert.equal(mute.audio,0);click('#add-imported');assert.equal(el('asr').disabled,true);assert.match(el('asr-state').textContent,/没有音轨/);assert.match(el('caption-guidance-text').textContent,/无音轨/);assert.equal(el('export').disabled,false);await save();const silentExport=await exportUI();assert.ok(silentExport.result.duration>=3.9);
 console.log('PASS silent video: useful disabled-state explanation, manual subtitle alternative and successful export without audio');
 assert.deepEqual(errors,[]);
 const destination=path.resolve('output/plain-video-check');await mkdir(destination,{recursive:true});
 await copyFile(plain,path.join(destination,'普通视频_无字幕.mp4'));await copyFile(silent,path.join(destination,'普通视频_无音轨.mp4'));await copyFile(path.join(data,'renders',before.id+'.mp4'),path.join(destination,'裁剪成品_无字幕.mp4'));await copyFile(path.join(data,'renders',after.id+'.mp4'),path.join(destination,'裁剪成品_校对字幕.mp4'));
 const report={status:'passed',sample:'synthetic moving test pattern + local Chinese system narration; no burned text or subtitle streams',sourceStreams:streamInfo,sourceDuration:source.duration,editedDuration:before.result.duration,recognitionText:asr.result.subtitles.map(r=>r.text).join(''),appliedCaptions:current.project.subtitles,subtitlePixelDelta:delta,silentExportDuration:silentExport.result.duration,checks:['upload','timeline add','source unchanged','no-caption export','local ASR','reload reuse','manual edit preservation','caption time mapping','subtitle pixels in MP4','no-audio guidance and export'],testEnvironment:data,uiVerification:'DOM interaction with real backend; media decoded via PyAV, not a real browser screenshot test'};
 await writeFile(path.join(destination,'验证结果.json'),JSON.stringify(report,null,2));console.log('Artifacts: '+destination);
}finally{dom?.window.close();proc.kill();}
