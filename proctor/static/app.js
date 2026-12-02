import {createCameraSource} from './camera-source.js';
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const stamp=ms=>`${String(Math.floor(ms/60000)).padStart(2,'0')}:${String(Math.floor(ms/1000)%60).padStart(2,'0')}`;
let token='',rules={},sessions=[],selected='',detail=null,view='dashboard',cameraStream=null,screenStream=null,active=null,recorders=[],audioContext=null,audioNode=null,stopping=false,camBusy=false,audioBusy=false,captureTimer=null,telemetryTimer=null,clockStart=0;
let polling=false;
let cameraSource=null;
const labels={camera:'摄像头',screen:'屏幕',audio:'音频',telemetry:'页面与轨道',health:'数据健康'};
const statusNames={running:'监考中',finished:'已结束',interrupted:'服务重启中断'};
async function api(path,options={}){
  const headers={'x-proctor-token':token,...options.headers};
  const r=await fetch('/api'+path,{...options,headers,signal:AbortSignal.timeout(30000)});
  if(!r.ok){let message;try{message=(await r.json()).detail;}catch{message=r.statusText;}throw new Error(typeof message==='string'?message:JSON.stringify(message));}
  return r.json();
}
const post=(path,body={})=>api(path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
function error(e){$('#global-error').textContent=e.message||String(e);$('#global-error').hidden=false;}
function toast(text){$('#toast').textContent=text;$('#toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').hidden=true,4000);}
async function bounded(promise,ms,message){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>timer=setTimeout(()=>reject(Error(message)),ms))]);}finally{clearTimeout(timer);}}
function badge(text,tone=''){return `<span class="pill ${tone}">${esc(text)}</span>`;}
function switchView(name){view=name;document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==name);document.querySelectorAll('.sidebar [data-view]').forEach(x=>x.classList.toggle('active',x.dataset.view===name));$('#page-title').textContent=({dashboard:'让每一条异常，都有据可查',candidate:'从设备检查，开始一次真实体验',review:'回到证据，再作判断',policy:'让检测规则清晰、可解释'})[name];$('#global-error').hidden=true;if(name==='review'&&selected)loadDetail(true).catch(error);}
function updateDevices(){
 const live=(stream,kind)=>stream?.getTracks().some(t=>t.kind===kind&&t.readyState==='live'&&!t.muted);
 const surface=screenStream?.getVideoTracks()[0]?.getSettings().displaySurface;
 $('#device-status').innerHTML=[['摄像头',live(cameraStream,'video')],['麦克风',live(cameraStream,'audio')],['屏幕共享',live(screenStream,'video')]].map(([k,v])=>`<div>${k}${badge(v?'已就绪':'未就绪',v?'green':'amber')}</div>`).join('')+`<div>共享范围 <span>${esc(surface||'未选择')}</span></div>`;
 $('#camera-empty').hidden=!!live(cameraStream,'video');
}
function bindTracks(stream){for(const t of stream.getTracks())for(const name of ['ended','mute','unmute'])t.addEventListener(name,()=>{updateDevices();if(active&&!stopping)sendTelemetry().catch(error);});}
async function prepareCamera(){if(active)throw Error('请先结束当前监考');if(!$('#consent').checked)throw Error('请先确认本地采集与保存说明');cameraSource?.dispose();cameraSource=null;cameraStream?.getTracks().forEach(t=>t.stop());cameraStream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480},frameRate:{ideal:15,max:15}},audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});cameraSource=createCameraSource(cameraStream);$('#camera-preview').srcObject=cameraStream;bindTracks(cameraStream);updateDevices();}
async function prepareScreen(){if(active)throw Error('请先结束当前监考');if(!$('#consent').checked)throw Error('请先确认本地采集与保存说明');screenStream?.getTracks().forEach(t=>t.stop());screenStream=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{ideal:5,max:10}},audio:false});$('#screen-preview').srcObject=screenStream;bindTracks(screenStream);updateDevices();}
function release(){if(active)throw Error('请先结束监考并保存录像');cameraSource?.dispose();cameraSource=null;cameraStream?.getTracks().forEach(t=>t.stop());screenStream?.getTracks().forEach(t=>t.stop());cameraStream=screenStream=null;$('#camera-preview').srcObject=null;$('#screen-preview').srcObject=null;updateDevices();}
function telemetry(){const ok=(stream,kind)=>stream?.getTracks().some(t=>t.kind===kind&&t.readyState==='live'&&!t.muted)||false;return {hidden:document.hidden,camera:ok(cameraStream,'video'),mic:ok(cameraStream,'audio'),screen:ok(screenStream,'video')};}
async function sendTelemetry(){if(active&&!stopping)await post(`/attempts/${active}/telemetry`,telemetry());}
function recorderFor(track,stream,aid,mime){
 const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:track==='camera'?600000:1000000,audioBitsPerSecond:64000});
 const item={track,rec,seq:0,chain:Promise.resolve(),failure:null,queued:0,offset:Math.round(performance.now()-clockStart)};
 item.done=new Promise(resolve=>rec.addEventListener('stop',resolve,{once:true}));
 rec.addEventListener('error',e=>{item.failure=e.error||Error('录制失败');error(item.failure);});
 rec.addEventListener('dataavailable',e=>{
  if(!e.data.size||item.failure)return;
  item.queued+=e.data.size;
  if(item.queued>64*1024**2){item.failure=Error('上传积压超过 64MB，录像不完整，请结束本次体验');error(item.failure);return;}
  const seq=item.seq++;
  item.chain=item.chain.then(async()=>{
   if(item.failure)return;
   for(let retry=0;retry<3;retry++){
    try{await api(`/attempts/${aid}/recordings/${track}/chunks/${seq}?start_offset=${item.offset}`,{method:'POST',headers:{'content-type':e.data.type||mime},body:e.data});return;}
    catch(e){if(retry===2)throw e;await new Promise(r=>setTimeout(r,500*(retry+1)));}
   }
  }).catch(e=>{item.failure=e;error(Error(`${labels[track]}录像上传失败：${e.message}。请结束体验，已收到的部分保留为不完整录像。`));}).finally(()=>item.queued-=e.data.size);
 });
 rec.start(2000);return item;
}
async function captureCamera(){
 if(!active||stopping||camBusy||!telemetry().camera)return;
 if(!cameraSource)return;camBusy=true;const aid=active;
 try{const blob=await cameraSource.jpeg();if(stopping||active!==aid)return;
  const data=await api(`/attempts/${aid}/camera`,{method:'POST',headers:{'content-type':'image/jpeg'},body:blob});const o=data.observation;
  const statuses=data.rule_progress||{};const key=o.dark?'camera_dark':o.face_count===0?'face_missing':o.face_count>1?'multiple_faces':null;const state=key?statuses[key]:null;
  $('#model-readout').textContent=`${cameraSource.method} · ${o.dark?'画面过暗，人脸判断暂停':`检测到 ${o.face_count} 张人脸`} · 亮度 ${o.brightness} · ${new Date().toLocaleTimeString()}${state?` · ${state.open?'已触发事件':`持续 ${(state.duration_ms/1000).toFixed(1)} / ${state.threshold_ms/1000} 秒`}`:''}`;
  const overlay=$('#boxes');overlay.width=o.width;overlay.height=o.height;const ctx=overlay.getContext('2d');ctx.clearRect(0,0,overlay.width,overlay.height);ctx.strokeStyle='#7de2b0';ctx.lineWidth=3;o.boxes.forEach(b=>ctx.strokeRect(...b));
 }catch(e){if(!stopping&&active){$('#model-readout').textContent='画面采集/分析失败：'+e.message;error(e);}}finally{camBusy=false;}
}
async function start(){
 if(active)throw Error('已有运行中的会话');if(!$('#consent').checked)throw Error('请确认采集说明');
 const devices=telemetry();if(!devices.camera||!devices.mic||!devices.screen)throw Error('请先授权并检查三路设备');
 const surface=screenStream.getVideoTracks()[0].getSettings().displaySurface;
 if(!$('#allow-window').checked&&surface!=='monitor')throw Error('当前不是可确认的整屏共享。请重选整屏，或勾选本地窗口测试。');
 const mime=['video/webm;codecs=vp8,opus','video/webm','video/mp4'].find(m=>MediaRecorder.isTypeSupported(m));if(!mime)throw Error('当前浏览器不支持所需录像格式，请使用桌面 Chrome 或 Edge');
 $('#start').disabled=true;$('#global-error').hidden=true;
 try{
  audioContext=new AudioContext();await audioContext.resume();await audioContext.audioWorklet.addModule('/static/audio-worklet.js');
  const response=await post('/attempts',{name:$('#candidate-name').value||'本地体验考生',mode:'real',consent:true});active=response.id;selected=active;clockStart=performance.now();stopping=false;recorders=[];
  for(const [track,stream] of [['camera',cameraStream],['screen',screenStream]])recorders.push(recorderFor(track,stream,active,mime));
  const aid=active;audioNode=new AudioWorkletNode(audioContext,'pcm16');const source=audioContext.createMediaStreamSource(cameraStream);source.connect(audioNode);const mute=audioContext.createGain();mute.gain.value=0;audioNode.connect(mute).connect(audioContext.destination);
  audioNode.port.onmessage=async e=>{if(stopping||!active||audioBusy)return;audioBusy=true;try{const data=await api(`/attempts/${aid}/audio`,{method:'POST',headers:{'content-type':'application/octet-stream'},body:e.data});$('#audio-level').value=data.observation.speech_ratio;$('#audio-value').textContent=Math.round(data.observation.speech_ratio*100)+'%';}catch(err){if(!stopping&&active)error(err);}finally{audioBusy=false;}};
  await sendTelemetry();captureTimer=setInterval(captureCamera,1000);telemetryTimer=setInterval(()=>sendTelemetry().catch(error),3000);
  $('#stop').disabled=false;$('#prepare-camera').disabled=$('#prepare-screen').disabled=$('#release').disabled=true;$('#capture-status').textContent='正在本机监考与录制。可离开页面、短暂遮挡镜头或持续说话，体验事件触发。';toast('已开始真实本地监考');await refresh();
 }catch(e){if(active)await stop();else{await audioContext?.close();audioContext=null;}$('#start').disabled=false;throw e;}
}
async function stop(){
 if(!active||stopping)return;stopping=true;$('#stop').disabled=true;$('#capture-status').textContent='正在停止采集并上传最后的录像片段…';clearInterval(captureTimer);clearInterval(telemetryTimer);
 const aid=active;
 try{if(audioNode)audioNode.port.onmessage=null;await bounded(audioContext?.close(),5000,'音频设备关闭超时').catch(error);audioContext=null;
  for(const item of recorders){if(item.rec.state!=='inactive')item.rec.stop();}
  await Promise.all(recorders.map(async item=>{try{await bounded(item.done,15000,labels[item.track]+'录制器未返回结束事件');await bounded(item.chain,45000,labels[item.track]+'录像上传等待超时');if(!item.failure)await post(`/attempts/${aid}/recordings/${item.track}/complete?expected_chunks=${item.seq}`);}catch(e){item.failure=e;}}));
  await post(`/attempts/${aid}/finish`);
  const failures=recorders.filter(r=>r.failure);$('#capture-status').textContent=failures.length?'会话已结束，但部分录像不完整。请在复核页查看，不能视为完整证据。':'监考已结束，录像已保存到本机。可在管理端回放与复核。';
  if(failures.length)error(Error(failures.map(r=>`${labels[r.track]}：${r.failure.message}`).join('；')));else toast('会话与录像已保存');
 }catch(e){error(e);$('#capture-status').textContent='保存或结束确认失败，请在管理端核查会话和录像完整性。';}
 finally{active=null;stopping=false;cameraSource?.dispose();cameraSource=null;cameraStream?.getTracks().forEach(t=>t.stop());screenStream?.getTracks().forEach(t=>t.stop());updateDevices();$('#start').disabled=false;$('#prepare-camera').disabled=$('#prepare-screen').disabled=$('#release').disabled=false;await refresh();}
}
function renderSessions(){
 const sum=(key)=>sessions.reduce((n,s)=>n+(s[key]||0),0);
 $('#metrics').innerHTML=[['考试会话',sessions.length,'真实与模拟来源分开标记'],['正在监考',sessions.filter(s=>s.status==='running').length,'仅本机设备体验'],['异常事件',sum('events'),'包含设备与覆盖缺口'],['待人工复核',sum('pending'),'AI 不自动作出处置']].map(([label,value,hint])=>`<div class="metric"><span>${label}</span><strong>${value}</strong><small>${hint}</small></div>`).join('');
 $('#sessions').innerHTML=sessions.map(s=>`<tr><td><b>${esc(s.name)}</b><small>${new Date(s.started*1000).toLocaleString('zh-CN')}</small></td><td>${badge(s.mode==='real'?'真实设备':'规则模拟',s.mode==='real'?'green':'amber')}</td><td>${badge(statusNames[s.status]||s.status,s.status==='running'?'green':'')}</td><td>${stamp(s.elapsed)}</td><td>${s.events} / ${s.pending||0}</td><td><button class="secondary" data-attempt="${s.id}">查看与复核</button></td></tr>`).join('')||'<tr><td colspan="6" class="empty">还没有会话。可先运行场景模拟验证完整流程。</td></tr>';
 $('#attempt-select').innerHTML='<option value="">请选择会话</option>'+sessions.map(s=>`<option value="${s.id}" ${s.id===selected?'selected':''}>${s.mode==='real'?'真实':'模拟'} · ${esc(s.name)} · ${stamp(s.elapsed)}</option>`).join('');
}
function eventCards(events,aid){return events.map(e=>`<article class="event-card"><span class="time">${stamp(e.start)} — ${e.end===null?'持续中':stamp(e.end)}</span><div class="event-body"><h3>${esc(rules[e.kind]?.label||e.kind)}</h3><p>首次告警 ${stamp(e.created)} · ${esc(e.detail||'观察中')} ${e.note?' · 复核：'+esc(e.note):''}</p></div>${badge(e.status,e.status==='待复核'?'amber':'green')}<div class="actions"><button class="secondary" data-seek="${e.start}" data-event="${e.id}">定位证据</button><button class="secondary" data-review="${e.id}">复核</button></div></article>`).join('')||'<div class="empty">暂无达到阈值的事件；不代表已证明不存在异常。</div>';}
async function loadDetail(full=false){
 if(!selected)return;detail=await api('/attempts/'+selected);const d=detail;
 if(full||!$('#event-list')||$('#event-list').dataset.attempt!==selected){
  $('#review-content').className='';$('#review-content').innerHTML=`<div class="review-summary"><h2>${esc(d.name)}</h2><div>${badge(d.mode==='real'?'真实设备会话':'合成事实模拟',d.mode==='real'?'green':'amber')} ${badge(statusNames[d.status])}</div></div>${d.mode==='simulation'?'<div class="simulation-banner">本会话将预设观察值输入与真实监考相同的规则引擎，验证时长阈值、去重和恢复。没有采集真人画面或声音，也没有生成虚构的录像证据。</div><article class="panel"><h2>90 秒模拟场景</h2><div class="simulation-track"><span>05–18s 无脸</span><span>25–32s 多人</span><span>38–44s 过暗</span><span>48–61s 人声</span><span>65–73s 页面隐藏</span><span>77–82s 共享中断</span></div></article>':`<article class="panel"><div class="section-head"><h2>录像与同步定位</h2>${badge('本地原始录像')}</div><div class="recording-grid">${['camera','screen'].map(track=>{const r=d.recordings.find(r=>r.track===track);return `<div><h3>${labels[track]} ${r?badge(r.complete?'上传完整':'未完成 / 部分录像',r.complete?'green':'amber'):''}</h3>${r?`<video id="replay-${track}" controls preload="metadata" src="/api/attempts/${selected}/media/${track}" data-offset="${r.start_offset}"></video><p class="muted">${(r.bytes/1024**2).toFixed(1)} MB · ${r.next_seq} 个上传块 · 起点 ${r.start_offset}ms</p>`:'<div class="empty">暂无录像</div>'}</div>`;}).join('')}</div><p class="muted">点击事件同时定位两路录像。浏览器录像时间对齐为近似值，未做专业时钟校准；复核时请查看前后上下文。</p><div class="actions"><button id="sync-play" class="secondary">同步播放两路</button><button id="sync-pause" class="secondary">暂停两路</button></div><div id="evidence-preview" class="review-evidence"></div></article>`}<article class="panel spaced"><div class="section-head"><h2>事件时间线</h2><span class="pill">按事件发生时间排列</span></div><div id="event-list" data-attempt="${selected}" class="timeline"></div></article><article class="panel spaced"><h2>人工复核审计</h2><div id="audit-list"></div></article>`;
 }
 $('#event-list').innerHTML=eventCards(d.events,d.id);$('#audit-list').innerHTML=d.reviews.map(r=>`<div class="audit">${new Date(r.at*1000).toLocaleString('zh-CN')} · ${esc(r.status)} · ${esc(r.note)}</div>`).join('')||'<p class="muted">尚无复核记录。</p>';
 $('#end-stale').disabled=d.status!=='running'||d.id===active;
}
async function refresh(){if(polling)return;polling=true;try{sessions=await api('/attempts');renderSessions();if(view==='review'&&selected)await loadDetail();if(active){$('#live-clock').textContent=stamp(performance.now()-clockStart);const d=await api('/attempts/'+active);$('#live-events').className='timeline';$('#live-events').innerHTML=d.events.map(e=>`<div class="event-card"><span class="time">${stamp(e.start)} — ${e.end===null?'持续中':stamp(e.end)}</span><div class="event-body"><h3>${esc(rules[e.kind]?.label||e.kind)}</h3><p>${esc(e.detail||'等待信号恢复')}</p></div>${badge(e.status,'amber')}</div>`).join('')||'<p class="muted">暂无达到阈值的事件。</p>';}}finally{polling=false;}}
function downloadReport(){if(!detail)throw Error('请先选择会话');const data={...detail,disclaimer:'本地原型观察记录，非自动作弊判定；simulation 为合成事实规则测试。'};delete data.state;const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`监考记录-${detail.id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 try{
  if(b.dataset.view)switchView(b.dataset.view);
  if(b.dataset.attempt){selected=b.dataset.attempt;switchView('review');}
  if(b.dataset.review){const event=detail?.events.find(x=>x.id===b.dataset.review);if(!event)return;$('#review-form [name=event]').value=event.id;$('#review-form [name=note]').value=event.note;$('#review-event-label').textContent=`${rules[event.kind]?.label} · ${stamp(event.start)} 起`;$('#review-dialog').showModal();}
  if(b.dataset.seek){const event=detail?.events.find(x=>x.id===b.dataset.event);if(detail?.mode==='simulation'){toast('模拟事件没有真实录像。可对照上方场景时间段检查触发与恢复。');return;}for(const v of document.querySelectorAll('.recording-grid video')){v.currentTime=Math.max(0,(Number(b.dataset.seek)-5000-Number(v.dataset.offset))/1000);v.pause();}$('#evidence-preview').innerHTML=event?.evidence?`<p class="muted">触发时关键帧 · 只显示人脸检测事件保存的原始画面</p><img class="keyframe" src="/api/events/${event.id}/image" alt="事件触发时的摄像头关键帧">`:'<div class="notice">该事件无独立关键帧，请查看录像前后片段与事件来源。录像缺失时应标注证据不足。</div>';}
  switch(b.id){
   case 'prepare-camera':await prepareCamera();break;case 'prepare-screen':await prepareScreen();break;case 'release':release();break;case 'start':await start();break;case 'stop':await stop();break;case 'refresh':await refresh();break;
   case 'simulate':b.disabled=true;try{const result=await post('/simulate');selected=result.id;await refresh();switchView('review');toast('模拟完成：预期产生 6 条事件');}finally{b.disabled=false;}break;
   case 'close-dialog':$('#review-dialog').close();break;case 'export':downloadReport();break;
   case 'end-stale':if(selected){await post('/attempts/'+selected+'/finish');await loadDetail(true);await refresh();toast('该会话已结束');}break;
   case 'sync-play':{const videos=[...document.querySelectorAll('.recording-grid video')];await Promise.all(videos.map(v=>v.play()));break;}
   case 'sync-pause':document.querySelectorAll('.recording-grid video').forEach(v=>v.pause());break;
  }
 }catch(err){error(err);}
});
$('#attempt-select').addEventListener('change',async e=>{selected=e.target.value;if(selected)try{await loadDetail(true);}catch(err){error(err);}});
$('#review-form').addEventListener('submit',async e=>{e.preventDefault();const form=new FormData(e.target);try{await post('/events/'+form.get('event')+'/review',{status:form.get('status'),note:form.get('note')});$('#review-dialog').close();await loadDetail();await refresh();toast('复核意见已保存，审计记录已追加');}catch(err){error(err);}});
document.addEventListener('visibilitychange',()=>{if(active)sendTelemetry().catch(error);});
window.addEventListener('beforeunload',e=>{if(active){e.preventDefault();e.returnValue='正在录制，请先结束并保存';}else{cameraStream?.getTracks().forEach(t=>t.stop());screenStream?.getTracks().forEach(t=>t.stop());}});
try{const config=await api('/bootstrap');token=config.token;rules=config.rules;$('#rules').innerHTML=Object.values(rules).map(r=>`<tr><td>${esc(r.label)}</td><td>${r.duration_ms?r.duration_ms/1000+' 秒':'状态触发'}</td><td>${labels[r.channel]}</td><td>${badge(r.category,r.category==='设备异常'?'amber':'')}</td></tr>`).join('');$('#storage-note').textContent=`存储位置：${config.storage}。本机所有使用者共享这个开发环境；不要将此服务暴露到局域网或公网。`;updateDevices();await refresh();setInterval(()=>refresh().catch(error),2500);}catch(err){error(err);}
