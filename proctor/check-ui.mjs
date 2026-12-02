import {JSDOM} from 'jsdom';
import {readFile,mkdtemp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {createServer} from 'node:net';
import {createCameraSource} from './static/camera-source.js';

const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const data=await mkdtemp(path.join(tmpdir(),'zhiying-proctor-ui-'));
const proc=spawn(path.resolve('.venv312/Scripts/python.exe'),['-m','uvicorn','proctor.server:app','--host','127.0.0.1','--port',String(port)],{env:{...process.env,PROCTOR_DATA:data},stdio:'pipe',windowsHide:true});
let logs='';proc.stderr.on('data',b=>logs+=b);const base=`http://127.0.0.1:${port}`;
const wait=async(fn,msg)=>{for(let i=0;i<100;i++){if(await fn())return;await new Promise(r=>setTimeout(r,50));}throw Error(msg);};
let dom;
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}},'API startup '+logs);
 dom=new JSDOM(await readFile('proctor/static/index.html','utf8'),{url:base,runScripts:'outside-only'});const w=dom.window,d=w.document,errors=[];
 w.addEventListener('error',e=>errors.push(e.error));w.AbortSignal=AbortSignal;w.fetch=(url,opt)=>fetch(new URL(url,base),opt);w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
 w.createCameraSource=stream=>createCameraSource(stream,{doc:w.document,ImageCaptureClass:class{}});
 const code=(await readFile('proctor/static/app.js','utf8')).replace("import {createCameraSource} from './camera-source.js';",'');await w.eval(`(async()=>{${code}\nwindow.__proctor={switchView,start,stop,refresh,prepareCamera,prepareScreen};})()`);
 const click=s=>{assert.ok(d.querySelector(s),s);d.querySelector(s).click();};
 for(const name of ['dashboard','candidate','review','policy']){w.__proctor.switchView(name);assert.equal(d.querySelector('#'+name).hidden,false);}
 click('#simulate');await wait(()=>d.querySelectorAll('#event-list .event-card').length===6,'simulation timeline');
 assert.ok(d.querySelector('.simulation-banner').textContent.includes('没有采集真人'));
 click('[data-review]');d.querySelector('[name=note]').value='DOM 集成验证：模拟事件证据不足';d.querySelector('[name=status]').value='证据不足';d.querySelector('#review-form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
 await wait(()=>d.querySelector('#audit-list').textContent.includes('DOM 集成验证'),'review persistence');
 w.__proctor.switchView('candidate');await assert.rejects(()=>w.__proctor.start(),/确认采集/);
 d.querySelector('#consent').checked=true;await assert.rejects(()=>w.__proctor.start(),/三路设备/);
 // Simulated device lifecycle, keeping physical webcam/mic untouched.
 class Track extends w.EventTarget{constructor(kind){super();this.kind=kind;this.readyState='live';this.muted=false;}stop(){this.readyState='ended';}getSettings(){return {displaySurface:'monitor'};}}
 class Stream{constructor(kinds){this.tracks=kinds.map(k=>new Track(k));}getTracks(){return this.tracks;}getVideoTracks(){return this.tracks.filter(t=>t.kind==='video');}}
 Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:async()=>new Stream(['video','audio']),getDisplayMedia:async()=>new Stream(['video'])}});
 class Recorder extends w.EventTarget{static isTypeSupported(){return true;}constructor(){super();this.state='inactive';}start(){this.state='recording';}stop(){this.state='inactive';const e=new w.Event('dataavailable');e.data=new Blob(['dom lifecycle fixture'],{type:'video/webm'});this.dispatchEvent(e);this.dispatchEvent(new w.Event('stop'));}}
 w.MediaRecorder=Recorder;w.AudioContext=class{constructor(){this.audioWorklet={addModule:async()=>{}};}async resume(){}async close(){}createMediaStreamSource(){return {connect(){}};}createGain(){return {gain:{},connect(){}};}};w.AudioWorkletNode=class{constructor(){this.port={};}connect(){return {connect(){}};}};
 await w.__proctor.prepareCamera();await w.__proctor.prepareScreen();await w.__proctor.start();assert.equal(d.querySelector('#stop').disabled,false);await w.__proctor.stop();assert.equal(d.querySelector('#stop').disabled,true);assert.ok(d.querySelector('#capture-status').textContent.includes('已保存'));
 const records=await (await fetch(base+'/api/attempts')).json();const real=records.find(x=>x.mode==='real');assert.equal(real.status,'finished');const saved=await (await fetch(base+'/api/attempts/'+real.id)).json();assert.equal(saved.recordings.length,2);assert.ok(saved.recordings.every(x=>x.complete===1));
 assert.deepEqual(errors,[]);console.log('PASS 4 views, real API simulation (6 events), review persistence, consent/device preflight, mocked capture/start/stop and two-track finalization.');
 console.log('Physical devices untouched; media codec validation is covered by Python FFmpeg integration test.');
}finally{dom?.window.close();proc.kill();}
