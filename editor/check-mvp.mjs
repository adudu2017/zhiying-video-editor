import { editorPython, editorFfmpeg } from "./python.mjs";
// Isolated UI + real API/FFmpeg integration. Never writes user projects.
import {JSDOM} from 'jsdom';
import {readFile,mkdtemp,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import assert from 'node:assert/strict';
import * as core from './static/core.js';

const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const data=await mkdtemp(path.join(tmpdir(),'zhiying-mvp-'));
const proc=spawn(editorPython(),['-m','uvicorn','editor.server:app','--host','127.0.0.1','--port',String(port)],{env:{...process.env,EDITOR_DATA:data,APP_DATA:path.join(data,'platform')},stdio:'pipe',windowsHide:true});
let logs='';proc.stderr.on('data',b=>logs+=b);const base=`http://127.0.0.1:${port}`;
const wait=async(fn,label,limit=300)=>{for(let i=0;i<limit;i++){if(await fn())return;await new Promise(r=>setTimeout(r,50));}throw Error('Timeout: '+label+'\n'+logs.slice(-2500));};
let dom;
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}},'startup');
 const config=await (await fetch(base+'/api/config')).json();
 const api=async(url,body,method)=>{const r=await fetch(base+'/api'+url,{method:method||(body?'POST':'GET'),headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(r.ok,await r.clone().text());return r.json();};
 const task=await api('/jobs',{kind:'demo'});await wait(async()=>{const j=(await api('/jobs')).find(j=>j.id===task.id);if(j.status==='failed')throw Error(j.error);return j.status==='done';},'demo',600);
 const initialAssets=await api('/assets');
 dom=new JSDOM(await readFile('editor/static/index.html','utf8'),{url:base,runScripts:'outside-only'});const w=dom.window,d=w.document,errors=[];
 w.addEventListener('error',e=>errors.push(String(e.error)));let rejectSave=false;
 w.fetch=(url,opt)=>{if(rejectSave&&String(url).startsWith('/api/projects')&&opt?.method==='PUT')return Promise.resolve(new Response(JSON.stringify({detail:'模拟保存冲突'}),{status:409}));return fetch(new URL(url,base),opt);};
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
 for(const method of ['pause','load'])w.HTMLMediaElement.prototype[method]=function(){};w.HTMLMediaElement.prototype.play=async function(){};
 Object.assign(w,core);w.HTMLCanvasElement.prototype.getContext=()=>null;w.requestAnimationFrame=()=>0;
 w.eval((await readFile('editor/static/preview.js','utf8')).replace(/^import .*?;\s*/gm,'').replaceAll('export ','')+'\nwindow.LivePreview=LivePreview;');
 w.cancelAnimationFrame=()=>{};
 w.eval((await readFile('editor/static/playhead.js','utf8')).replace('export function','function')+'\nwindow.bindPlayhead=bindPlayhead;');
 w.eval(await readFile('editor/static/form-limits.js','utf8'));
 const code=(await readFile('editor/static/mvp.js','utf8')).replace(/^import .*?;\s*/gm,'').replace('init().catch(e=>','window.ready=init().catch(e=>');w.eval(code+'\nwindow.openSavedDraft=id=>api("/projects/"+id).then(loadProject);window.captionTest={advance:t=>{live.time=t;updateTime(t);},isPlaying:()=>live.playing};');await w.ready;
 const click=s=>{const el=d.querySelector(s);assert.ok(el,s);el.click();};
 const set=(id,value,event='change')=>{const el=d.getElementById(id);if(el.type==='checkbox')el.checked=value;else el.value=value;el.dispatchEvent(new w.Event(event,{bubbles:true}));};
 const save=async()=>{click('#save-state');await wait(()=>d.getElementById('save-state').textContent==='已保存','save');};
 assert.equal(d.querySelectorAll('.asset-card').length,2);assert.equal(d.getElementById('empty-stage').hidden,false);
 assert.equal(d.getElementById('exam-material'),null);assert.equal(d.querySelectorAll('.asset-art img').length,2);assert.ok(d.querySelector('.brand-logo'));
 for(const id of ['zoom-preset','text-edit','chapters','music-name','key-list','scan-sensitive'])assert.equal(d.getElementById(id),null,'advanced entry removed '+id);
 click('[data-add]');assert.equal(d.querySelectorAll('.clip').length,1);assert.equal(d.querySelectorAll('.caption').length,2);
 // Caption review: real project persistence, focused typing and bounded editing.
 click('.subtitle-chip');assert.equal(d.getElementById('tab-captions').hidden,false);assert.equal(d.getElementById('caption-tools').open,false);assert.ok(d.querySelector('.workspace.caption-mode'));
 let box=d.querySelector('[data-caption="0"][data-key="text"]');assert.equal(d.activeElement,box);const originalText=box.value;
 box.value='校对字幕';box.dispatchEvent(new w.InputEvent('input',{bubbles:true}));box.value='校对字幕第二版';box.setSelectionRange(3,3);box.dispatchEvent(new w.InputEvent('input',{bubbles:true}));
 assert.equal(d.activeElement,box,'typing keeps the same focused node');assert.equal(box.selectionStart,3,'typing preserves caret');await save();
 let captionDraft=(await api('/projects')).find(r=>r.project.subtitles[0]?.text==='校对字幕第二版');assert.ok(captionDraft,'typing persists without blur');
 box.blur();click('#undo');assert.equal(d.querySelector('[data-caption="0"][data-key="text"]').value,originalText,'one undo for one typing session');click('#redo');assert.equal(d.querySelector('[data-caption="0"][data-key="text"]').value,'校对字幕第二版');click('#undo');
 click('#caption-next-row');assert.equal(d.activeElement.dataset.caption,'1');click('#caption-prev');assert.equal(d.activeElement.dataset.caption,'0');
 box=d.activeElement;box.value='';box.dispatchEvent(new w.InputEvent('input',{bubbles:true}));assert.equal(box.getAttribute('aria-invalid'),'true');box.blur();assert.equal(box.value,originalText,'blank text cannot silently erase a caption');
 set('caption-search',originalText.slice(0,3),'input');assert.equal(d.querySelectorAll('.caption').length,1);set('caption-search','','input');
 click('#caption-replace');set('replace-find',originalText.slice(0,3),'input');set('replace-with','替换测试');assert.equal(d.getElementById('replace-all').disabled,false);click('#replace-all');assert.match(d.querySelector('[data-caption="0"][data-key="text"]').value,/替换测试/);click('#undo');assert.equal(d.querySelector('[data-caption="0"][data-key="text"]').value,originalText);
 set('seek','2','input');box=d.querySelector('[data-caption="0"][data-key="text"]');box.focus();box.setSelectionRange(4,4);click('[data-caption-split="0"]');assert.equal(d.querySelectorAll('.caption').length,3);assert.equal(d.querySelector('[data-caption="0"][data-key="end"]').value,'2');assert.equal(d.querySelector('[data-caption="1"][data-key="start"]').value,'2');
 click('[data-caption-merge="0"]');assert.equal(d.querySelectorAll('.caption').length,2);assert.equal(d.querySelector('[data-caption="0"][data-key="end"]').value,'5');click('#undo');assert.equal(d.querySelectorAll('.caption').length,3);click('#undo');assert.equal(d.querySelectorAll('.caption').length,2);
 set('seek','1','input');click('[data-caption-stamp="0"][data-bound="start"]');assert.equal(d.querySelector('[data-caption="0"][data-key="start"]').value,'1');click('#undo');
 set('seek','10','input');click('[data-caption-stamp="0"][data-bound="start"]');assert.match(d.getElementById('toast').textContent,/有效/);assert.equal(d.querySelector('[data-caption="0"][data-key="start"]').value,'0');
 click('[data-caption-listen="0"]');assert.match(d.getElementById('live-play').textContent,/暂停/);w.captionTest.advance(4.99);assert.equal(w.captionTest.isPlaying(),true);w.captionTest.advance(5);assert.equal(w.captionTest.isPlaying(),false,'sentence playback stops at the caption end');set('seek','7','input');click('#caption-locate');assert.equal(d.activeElement.dataset.caption,'1');
 click('[data-tab="assets"]');assert.ok(!d.querySelector('.workspace.caption-mode'));
 console.log('PASS caption review: timeline focus, stable live typing and save, typing-session undo, navigation, search/replace, split/merge, time stamping and invalid-input protection');
 // Crop past a manually corrected sentence, persist, reopen, and restore it.
 let restoredBox=d.querySelector('[data-caption="0"][data-key="text"]');restoredBox.value='入出点裁剪保留校对';restoredBox.dispatchEvent(new w.Event('change',{bubbles:true}));
 set('clip-start','6');set('clip-end','9');assert.ok(!d.getElementById('caption-list').textContent.includes('入出点裁剪保留校对'));await save();
 const cropped=(await api('/projects')).find(r=>r.project.caption_memory?.some(a=>a.text==='入出点裁剪保留校对'));assert.ok(cropped,'hidden text persisted separately from visible captions');
 assert.ok(cropped.project.subtitles.every(r=>r.end<=3));
 click('#new-project');await wait(()=>d.querySelectorAll('.clip').length===0,'new after cropped save');await w.openSavedDraft(cropped.id);await wait(()=>d.querySelectorAll('.clip').length===1,'loaded crop');
 set('clip-start','0');set('clip-end','12');assert.equal(d.querySelector('[data-caption="0"][data-key="text"]').value,'入出点裁剪保留校对');assert.equal(d.querySelectorAll('.caption').length,2);
 set('clip-end','2');assert.equal(d.querySelectorAll('.caption').length,1);set('clip-end','12');assert.equal(d.querySelectorAll('.caption').length,2,'extending restores hidden sentences');
 restoredBox=d.querySelector('[data-caption="0"][data-key="text"]');restoredBox.value=originalText;restoredBox.dispatchEvent(new w.Event('change',{bubbles:true}));
 console.log('PASS persistent caption trim: edited text survives crop, save/reopen and re-extension; only in-range subtitles remain visible');
 set('clip-start','1');set('clip-end','5');assert.equal(d.getElementById('total-duration').textContent,'00:04');
 const pointer=(target,type,x)=>{const event=new w.MouseEvent(type,{bubbles:true,button:0,clientX:x,clientY:400});Object.defineProperty(event,'pointerId',{value:7});target.dispatchEvent(event);};
 pointer(d.querySelector('.clip.selected [data-edge="end"]'),'pointerdown',300);pointer(w,'pointermove',250);
 assert.equal(d.getElementById('clip-end').value,'3.00');assert.equal(d.getElementById('trim-feedback').hidden,false);
 pointer(w,'pointerup',250);assert.equal(d.getElementById('clip-end').value,'3');assert.equal(d.getElementById('total-duration').textContent,'00:02');
 click('#undo');assert.equal(d.getElementById('clip-end').value,'5');click('#redo');assert.equal(d.getElementById('clip-end').value,'3');click('#undo');
 pointer(d.querySelector('.clip.selected [data-edge="start"]'),'pointerdown',300);pointer(w,'pointermove',325);assert.equal(d.getElementById('clip-start').value,'2.00');pointer(w,'pointercancel',325);assert.equal(d.getElementById('clip-start').value,'1');
 pointer(d.querySelector('.clip.selected [data-edge="end"]'),'pointerdown',300);pointer(w,'pointermove',900);assert.equal(Number(d.getElementById('clip-end').value),initialAssets[0].duration);d.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));assert.equal(d.getElementById('clip-end').value,'5');
 set('seek','2','input');click('#trim-before');assert.equal(d.getElementById('clip-start').value,'3');click('#undo');set('seek','2','input');click('#trim-after');assert.equal(d.getElementById('clip-end').value,'3');click('#undo');
 assert.equal(d.getElementById('trim-feedback').hidden,true);
 let text=d.querySelector('[data-caption="0"][data-key="text"]');text.value='校正后的培训字幕';text.dispatchEvent(new w.Event('change',{bubbles:true}));
 set('clip-start','2');assert.match(d.getElementById('caption-list').textContent,/校正后的培训字幕/);
 click('#undo');assert.equal(d.getElementById('clip-start').value,'1');click('#redo');assert.equal(d.getElementById('clip-start').value,'2');click('#undo');
 set('seek','2','input');click('#split');assert.equal(d.querySelectorAll('.clip').length,2);click('#move-left');click('#duplicate');assert.equal(d.querySelectorAll('.clip').length,3);click('#remove-clip');assert.equal(d.querySelectorAll('.clip').length,2);
 set('clip-end','0');assert.match(d.getElementById('toast').textContent,/有效范围/);assert.notEqual(d.getElementById('clip-end').value,'0');
 set('clip-mute',true);assert.equal(d.getElementById('clip-volume').disabled,true);set('clip-mute',false);
 set('project-name','MVP 集成验收');await save();const saved=(await api('/projects')).find(r=>r.project.name==='MVP 集成验收');assert.ok(saved);assert.equal(saved.project.clips.length,2);assert.equal(saved.project.watermark,'');
 set('seek','1','input');pointer(d.getElementById('playhead'),'pointerdown',100);pointer(w,'pointermove',125);pointer(w,'pointerup',125);assert.equal(d.getElementById('seek').value,'2');assert.equal(d.getElementById('playhead').getAttribute('aria-valuetext'),'00:02.00');
 await save();assert.equal((await api('/projects')).find(r=>r.id===saved.id).revision,saved.revision,'scrubbing must not edit or save the project');
 rejectSave=true;set('project-name','冲突后重试');click('#save-state');await wait(()=>d.getElementById('save-state').textContent.includes('保存失败'),'save error');click('#new-project');await new Promise(r=>setTimeout(r,100));assert.equal(d.getElementById('project-name').value,'冲突后重试','switch must not discard dirty draft');rejectSave=false;await save();
 click('#export');await wait(()=>d.getElementById('confirm-export'),'export dialog');click('#confirm-export');
 let exported;await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='export');if(j?.status==='failed')throw Error(j.error);if(j?.status==='done'){exported=j;return true;}},'real export',1200);
 await wait(()=>d.querySelector('#dialog-body a[href="/tasks"]'),'export task page link');assert.equal(d.querySelector('.job-card'),null);
 const media=await fetch(base+exported.result.url,{headers:{Range:'bytes=0-99'}});assert.equal(media.status,206);assert.equal((await media.arrayBuffer()).byteLength,100);
 await api('/jobs/'+exported.id+'/publish',{category:'MVP 验收'});const published=await api('/platform/assets');assert.equal(published.length,1);assert.equal(published[0].category,'MVP 验收');assert.equal(published[0].title,'冲突后重试');
 const again=await api('/jobs/'+exported.id+'/publish',{category:'MVP 验收'});assert.equal(again.video_id,published[0].id);assert.equal((await fetch(base+'/api/platform/assets/'+published[0].id+'/media')).status,200);
 console.log('PASS timeline: drag left/right edges, source bounds, pointer cancellation/Escape, single-step undo/redo, trim before/after playhead');
 console.log('PASS MVP: real trim/split/reorder/duplicate/delete, subtitle retiming, undo/redo, save conflict recovery, FFmpeg export, MP4 Range, idempotent publishing');
 // Legacy effects must never be silently discarded by the simplified editor.
 const legacy={...core.emptyProject(),name:'历史脱敏项目',clips:[{...core.makeClip(initialAssets[0],0,3),redactions:[{start:0,end:1,mute:true,label:'保密'}]}]};
 const legacyRow=await api('/projects',legacy);click('#close-dialog');await w.openSavedDraft(legacyRow.id);await wait(()=>!d.getElementById('legacy-banner').hidden,'legacy readonly');assert.equal(d.getElementById('export').disabled,true);assert.equal(d.getElementById('clip-fields').disabled,true);assert.equal(d.getElementById('asr').disabled,true);click('#save-state');await new Promise(r=>setTimeout(r,100));const after=(await api('/projects')).find(r=>r.id===legacyRow.id);assert.equal(after.revision,1);assert.deepEqual(after.project.clips[0].redactions,legacyRow.project.clips[0].redactions);
 click('#new-project');await wait(()=>d.getElementById('project-name').value==='未命名培训视频','new');assert.equal(d.querySelectorAll('.clip').length,0);assert.equal(d.getElementById('legacy-banner').hidden,true);
 // Real upload through the MVP file handler (png), then image duration editing.
 const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64');
 const upload=d.getElementById('asset-upload');Object.defineProperty(upload,'files',{value:[Object.assign(new Blob([png],{type:'image/png'}),{name:'MVP图片.png'})],configurable:true});upload.dispatchEvent(new w.Event('change'));await wait(()=>d.querySelectorAll('.asset-card').length===3,'upload image');const img=(await api('/assets')).find(a=>a.name==='MVP图片.png');assert.ok(img);click(`[data-add="${img.id}"]`);assert.equal(d.getElementById('total-duration').textContent,'00:05');set('clip-end','2');assert.equal(d.getElementById('total-duration').textContent,'00:02');assert.equal(d.getElementById('asr').disabled,true);
 // Caption import uses output timestamps; rejected out-of-range text leaves draft untouched.
 const sub=d.getElementById('subtitle-upload');Object.defineProperty(sub,'files',{value:[{size:100,text:async()=> '1\n00:00:00,000 --> 00:00:01,000\n导入字幕\n'}],configurable:true});sub.dispatchEvent(new w.Event('change'));await wait(()=>d.querySelectorAll('.caption').length===1,'SRT import');assert.match(d.getElementById('caption-list').textContent,/导入字幕/);await save();
 console.log('PASS MVP: legacy redaction preservation/read-only, real image upload, image duration, SRT import, removed advanced navigation');
 // Real local ASR via Chinese system narration, wrapped as a test video.
 if(config.asr){
  const speech=await api('/jobs',{kind:'tts',text:'欢迎参加企业培训。今天我们学习项目管理的基本方法。首先需要明确项目目标，然后制定详细计划。完成工作以后，请认真检查结果，并及时总结经验。'});let voice;
  await wait(async()=>{const j=(await api('/jobs')).find(j=>j.id===speech.id);if(j.status==='failed')throw Error(j.error);if(j.status==='done'){voice=j.result.asset;return true;}},'test narration',1200);
  const wav=path.join(data,'speech.wav'),video=path.join(data,'speech.mp4');await writeFile(wav,Buffer.from(await (await fetch(base+'/api/assets/'+voice.id+'/media')).arrayBuffer()));
  const ffmpeg=editorFfmpeg();
  await new Promise((resolve,reject)=>{const p=spawn(ffmpeg,['-y','-f','lavfi','-i','color=c=0x30334f:s=640x360:r=25','-i',wav,'-shortest','-c:v','libx264','-preset','ultrafast','-c:a','aac',video],{windowsHide:true,stdio:'ignore'});p.on('exit',code=>code===0?resolve():reject(Error('speech video '+code)));p.on('error',reject);});
  Object.defineProperty(upload,'files',{value:[Object.assign(new Blob([await readFile(video)]),{name:'语音识别验收.mp4'})],configurable:true});upload.dispatchEvent(new w.Event('change'));await wait(async()=> (await api('/assets')).some(a=>a.name==='语音识别验收.mp4'),'speech upload');await wait(()=>d.getElementById('upload-state').textContent.startsWith('文件已接收'),'upload UI');
  const spoken=(await api('/assets')).find(a=>a.name==='语音识别验收.mp4');click('#new-project');await wait(()=>d.querySelectorAll('.clip').length===0,'new ASR project');click(`[data-add="${spoken.id}"]`);click('[data-tab="captions"]');click('#asr');
  await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='asr');if(j?.status==='failed')throw Error(j.error);return j?.status==='done';},'local ASR',2400);
  await wait(()=>!d.getElementById('apply-asr').hidden,'apply ASR');click('#apply-asr');assert.ok(d.querySelectorAll('.caption').length>0);assert.match(d.getElementById('caption-list').textContent,/培训|项目|管理|计划/);
  console.log('PASS MVP: actual local Whisper recognition, explicit application, editable Chinese subtitles');
 }
 const audioAsset=(await api('/assets')).find(a=>a.media_kind==='audio');assert.ok(audioAsset);
 click('#new-project');await wait(()=>d.querySelectorAll('.clip').length===0,'new audio project');
 click(`[data-delete="${audioAsset.id}"]`);await wait(()=>d.getElementById('confirm-yes'),'delete confirm');click('#confirm-yes');await wait(()=>!d.querySelector(`[data-add="${audioAsset.id}"]`),'deleted');
 click('#trash');await wait(()=>d.querySelector(`[data-restore="${audioAsset.id}"]`),'trash');click(`[data-restore="${audioAsset.id}"]`);await wait(()=>d.querySelector(`[data-add="${audioAsset.id}"]`),'restored');await new Promise(r=>setTimeout(r,100));click('#close-dialog');
 click(`[data-add="${audioAsset.id}"]`);set('clip-end','2');set('project-name','MVP 音频成品');await save();
 click('#export');await wait(()=>d.getElementById('confirm-export'),'audio export');set('export-format','audio_export');assert.match(d.getElementById('export-summary').textContent,/仅声音/);click('#confirm-export');
 let audioOutput;await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='audio_export');if(j?.status==='failed')throw Error(j.error);if(j?.status==='done'){audioOutput=j;return true;}},'actual audio export',800);
 assert.ok(d.querySelector('#dialog-body a[href="/tasks"]'));
 const library=new JSDOM(await readFile('editor/static/library.html','utf8'),{url:base+'/library',runScripts:'outside-only'}),lw=library.window,ld=lw.document;
 try{
  lw.fetch=(url,opt)=>fetch(new URL(url,base),opt);lw.HTMLMediaElement.prototype.pause=function(){};
  lw.HTMLDialogElement.prototype.showModal=function(){this.open=true;};lw.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new lw.Event('close'));};
  lw.eval(await readFile('editor/static/form-limits.js','utf8'));
  lw.eval((await readFile('editor/static/library.js','utf8')).replace("location.href='/?project='+row.id","window.destination='/?project='+row.id").replace('init().catch(e=>','window.ready=init().catch(e=>'));await lw.ready;
  assert.equal(ld.querySelectorAll('.output-card').length,2);ld.querySelector('[data-status="unpublished"]').click();await wait(()=>ld.querySelectorAll('.output-card').length===1,'unpublished filter');
  ld.querySelector('[data-play]').click();assert.ok(ld.querySelector('audio'));ld.getElementById('close-dialog').click();
  ld.querySelector('[data-publish]').click();ld.getElementById('publish-confirm').click();await wait(()=>ld.querySelectorAll('.output-card').length===0,'audio publish');
  ld.querySelector('[data-status="published"]').click();await wait(()=>ld.querySelectorAll('.output-card').length===2,'published filter');
  const search=ld.getElementById('output-search');search.value='MVP 音频';search.dispatchEvent(new lw.Event('input'));await wait(()=>ld.querySelectorAll('.output-card').length===1,'output search');assert.match(ld.getElementById('published').textContent,/MP3/);
  const publication=(await api('/platform/assets')).find(a=>a.title==='MVP 音频成品');assert.ok(publication);
  ld.querySelector('[data-unpublish]').click();ld.getElementById('unpublish-cancel').click();assert.ok(ld.querySelector('[data-unpublish]'),'cancel preserves publication');
  ld.querySelector('[data-unpublish]').click();ld.getElementById('unpublish-confirm').click();await wait(()=>ld.querySelectorAll('.output-card').length===0,'withdraw removes from published filter');
  assert.equal((await fetch(base+'/api/platform/assets/'+publication.id+'/media')).status,404);
  ld.querySelector('[data-status="unpublished"]').click();await wait(()=>ld.querySelectorAll('.output-card').length===1,'withdrawn output retained');
  assert.ok(ld.querySelector('[data-play]'));assert.ok(ld.querySelector('a[download]'));
  ld.querySelector('[data-publish]').click();ld.getElementById('publish-confirm').click();await wait(()=>ld.querySelectorAll('.output-card').length===0,'republish');
  ld.querySelector('[data-status="published"]').click();await wait(()=>ld.querySelectorAll('.output-card').length===1,'republished output');
  assert.equal((await api('/platform/assets')).find(a=>a.title==='MVP 音频成品').id,publication.id,'republish must reuse platform asset');
  console.log('PASS unpublish UI: cancel, confirm, published/unpublished filters, output retained, platform media revoked and duplicate-free republish');
  // Unpublished output editing creates a separate, fully editable draft.
  await api('/jobs/'+audioOutput.id+'/unpublish',{});ld.querySelector('[data-status="unpublished"]').click();await wait(()=>ld.querySelector('[data-edit]'),'secondary editing action');
  const beforeIds=new Set((await api('/projects')).map(r=>r.id));
  // JSDOM has no navigation; observe the same destination without leaving this test DOM.
  const button=ld.querySelector('[data-edit]');button.click();let copied;
  await wait(async()=>{copied=(await api('/projects')).find(r=>!beforeIds.has(r.id));return copied;},'secondary draft creation');
  assert.equal(copied.project.clips.length,1);assert.match(copied.project.name,/再编辑/);
  ld.querySelector('[data-delete]').click();ld.getElementById('delete-cancel').click();assert.equal((await api('/outputs?status=unpublished')).total,1);
  ld.querySelector('[data-delete]').click();ld.getElementById('delete-confirm').click();await wait(()=>ld.querySelectorAll('.output-card').length===0,'delete pending output');
  assert.equal((await fetch(base+'/api/jobs/'+audioOutput.id+'/media')).status,410);assert.equal((await api('/projects/'+copied.id)).id,copied.id);
  const draftUI=new JSDOM(await readFile('editor/static/drafts.html','utf8'),{url:base+'/drafts',runScripts:'outside-only'}),dw=draftUI.window,dd=dw.document;
  try{
   dw.fetch=(url,opt)=>fetch(new URL(url,base),opt);dw.HTMLDialogElement.prototype.showModal=function(){this.open=true;};dw.HTMLDialogElement.prototype.close=function(){this.open=false;};
   dw.eval(await readFile('editor/static/form-limits.js','utf8'));
   dw.eval((await readFile('editor/static/drafts.js','utf8')).replace('init().catch(e=>','window.ready=init().catch(e=>'));await dw.ready;
   assert.equal(dd.querySelector(`[data-edit="${copied.id}"]`).getAttribute('href'),'/?project='+copied.id);assert.ok(dd.querySelector('.output-card .output-cover img'));
   dd.querySelector(`[data-delete="${copied.id}"]`).click();dd.getElementById('delete-cancel').click();assert.ok(dd.querySelector(`[data-edit="${copied.id}"]`));
   dd.querySelector(`[data-delete="${copied.id}"]`).click();await dd.getElementById('delete-confirm').onclick();await wait(()=>!dd.querySelector(`[data-edit="${copied.id}"]`),'delete draft');
  }finally{dw.close();}
  const tasksUI=new JSDOM(await readFile('editor/static/tasks.html','utf8'),{url:base+'/tasks',runScripts:'outside-only'}),tw=tasksUI.window,td=tw.document;
  try{
   tw.fetch=(url,opt)=>fetch(new URL(url,base),opt);tw.HTMLDialogElement.prototype.showModal=function(){};tw.HTMLDialogElement.prototype.close=function(){};
   tw.eval(await readFile('editor/static/form-limits.js','utf8'));
   tw.eval((await readFile('editor/static/tasks.js','utf8')).replace('init().catch(e=>','window.ready=init().catch(e=>'));await tw.ready;
   assert.ok(td.querySelectorAll('.task-card').length>0);await td.querySelector('[data-status="done"]').onclick();await wait(()=>[...td.querySelectorAll('.task-card .pill')].every(n=>n.textContent==='已完成'),'task filter');
   assert.equal(td.querySelector('dialog').open,false);assert.ok(td.querySelector('a[href="/library"]'));
  }finally{tw.close();}
  console.log('PASS collection pages: draft covers/edit links, confirmed draft/output deletion, independent secondary draft, task page and completed filter');


 }finally{library.window.close();}
 console.log('PASS new media UI: delete/restore, audio trim/export, finished-works listing, filters, search, MP3 playback and publish');
 assert.equal(errors.length,0,errors.join('\n'));await writeFile(path.join(data,'verification.json'),JSON.stringify({status:'passed',export:exported.id,published:published[0].id,audioExport:audioOutput.id},null,2));console.log('MVP acceptance artifacts: '+data);
}finally{dom?.window.close();proc.kill();}
