import {clone,uid,emptyProject,makeClip,duration,total,fmt,parseSubtitles,sourceCaptions,retimeCaptions,srt,trimBounds,initializeCaptionMemory,retimeCaptionProject,syncCaptionMemory} from './core.js';
import {LivePreview} from './preview.js';
import {bindPlayhead} from './playhead.js';

const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const blank=()=>({...emptyProject(),watermark:''});
let project=blank(),assets=[],projects=[],jobs=[],config={},pid=null,revision=0,selected=null;
let history=[],future=[],dirty=false,editVersion=0,saveTimer,saveChain=Promise.resolve(),readonly=false,sourceMode=false;
let zoom=25,dialogMode='',jobSignature='',batch=null,pollTimer,toastTimer,trimSession=null,recentImports=[];
let captionSelected=-1,captionPlaying=-1,captionStop=null,captionTyping=null,keepCaptionDOM=false;
let asrSubmitErrors=new Map(),asrConnectionError='',asrApplied=0;
let tracked={};try{tracked=JSON.parse(localStorage.getItem('zhiying-mvp-jobs')||'{}');}catch{}
const live=new LivePreview($('live-canvas'),()=>({project:trimSession?.draft||project,assets}),updateTime,()=>toast('素材无法在浏览器预览，请检查格式或导出后复核。'));
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,5500);}
const safe=fn=>async(...args)=>{try{await fn(...args);}catch(e){toast(e.message||'操作失败，请重试');}};
async function api(path,{method='GET',body,raw=false}={}){
 const headers={'X-Editor-Token':config.token||''};if(body!==undefined&&!raw)headers['Content-Type']='application/json';
 const r=await fetch('/api'+path,{method,headers,body:body===undefined?undefined:raw?body:JSON.stringify(body)});
 if(!r.ok){let detail;try{detail=(await r.json()).detail;}catch{}throw Error(typeof detail==='string'?detail:`请求失败（${r.status}），请检查输入或稍后重试`);}return r.json();
}
function advanced(p){return !!(p.overlays?.length||p.music||p.title||p.watermark||p.normalize_audio||p.subtitle_size!==30||p.subtitle_color!=='white'||p.clips.some(c=>c.speed!==1||c.rotation!==0||c.fade!==0||c.brightness!==0||c.contrast!==1||c.saturation!==1||c.denoise||c.blur||c.locked||c.volume>1||c.keyframes?.length||c.redactions?.length));}
function writable(){if(readonly)throw Error('此历史草稿为只读，请新建项目');if(trimSession)throw Error('请先完成或取消片段裁剪');}
function persistTracking(){try{localStorage.setItem('zhiying-mvp-jobs',JSON.stringify(Object.fromEntries(Object.entries(tracked).slice(-100))));}catch{}}
function changed(){if(!project.subtitles.length)asrApplied=0;dirty=true;editVersion++;$('save-state').textContent='正在保存…';$('save-state').classList.remove('failed');clearTimeout(saveTimer);saveTimer=setTimeout(()=>save().catch(()=>{}),650);if(keepCaptionDOM){const chip=$('subtitle-track').querySelector(`[data-caption-index="${captionSelected}"]`);if(chip){chip.textContent=project.subtitles[captionSelected].text;chip.title=chip.textContent;}$('undo').disabled=readonly||!history.length;$('redo').disabled=true;live.refresh();}else render();}
function edit(fn,{retime=false,aliases={},typing=null,preserveGroups=false,resetCaptions=false,captionSources=false}={}){
 writable();initializeCaptionMemory(project);const before=clone(project);
 try{fn();if(retime)retimeCaptionProject(before,project,assets,aliases,preserveGroups);
 else if(resetCaptions||captionSources||JSON.stringify(before.subtitles)!==JSON.stringify(project.subtitles))syncCaptionMemory(before,project,{reset:resetCaptions,sources:captionSources?(Array.isArray(captionSources)?captionSources:assets):null});
 if(project.subtitles.length>5000||project.caption_memory.length>20000)throw Error('字幕数量超出上限，请拆分为较短项目');
 }catch(e){project=before;render();throw e;}
 if(JSON.stringify(before)===JSON.stringify(project))return;if(!typing||captionTyping!==typing){history.push(before);if(history.length>60)history.shift();}captionTyping=typing;future=[];changed();
}
function save(){
 clearTimeout(saveTimer);
 const operation=saveChain.catch(()=>{}).then(async()=>{
  if(readonly||!dirty)return;
  const snapshot=clone(project),version=editVersion;
  try{const r=pid?await api('/projects/'+pid,{method:'PUT',body:{project:snapshot,revision}}):await api('/projects',{method:'POST',body:snapshot});pid=r.id;revision=r.revision;
   if(version===editVersion){dirty=false;$('save-state').textContent='已保存';}else $('save-state').textContent='有更改待保存';
   $('save-state').classList.remove('failed');try{localStorage.setItem('zhiying-mvp-last',pid);window.history.replaceState(null,'','/?project='+pid);}catch{}
  }catch(e){$('save-state').textContent='保存失败 · 点击重试';$('save-state').classList.add('failed');throw e;}
 });saveChain=operation;return operation;
}
async function flush(){await save();if(dirty)await save();if(dirty)throw Error('仍有更改未保存，请稍后再试');}
function updateTime(t){const centis=Math.round(t*100),stamp=fmt(Math.floor(centis/100))+'.'+String(centis%100).padStart(2,'0');$('current-time').textContent=stamp;$('seek').value=String(t);const head=$('playhead');head.style.left=(90+t*zoom)+'px';head.setAttribute('aria-valuenow',t.toFixed(2));head.setAttribute('aria-valuemax',total(trimSession?.draft||project).toFixed(2));head.setAttribute('aria-valuetext',stamp);$('playhead-time').textContent=stamp;updateCaptionPlayback(t);}
function timelineMode(){sourceMode=false;$('source-image').hidden=true;$('back-timeline').hidden=true;live.enable();$('preview-kind').textContent='成片预览';$('preview-note').textContent=project.clips.length?'预览剪辑画面与字幕 · 导出成片可下载或发布至中台':'先加入素材，再在时间轴上选择要编辑的片段。';$('empty-stage').hidden=!!project.clips.length;}
function seek(t){captionStop=null;timelineMode();live.seek(t);}
function current(){return project.clips.find(c=>c.id===selected);}
function offset(id){let t=0;for(const c of project.clips){if(c.id===id)return t;t+=duration(c);}return t;}
function renderAssets(){
 const all=assets.filter(a=>a.video||a.audio||a.media_kind==='image'),query=$('asset-search').value.trim().toLowerCase(),rows=all.filter(a=>a.name.toLowerCase().includes(query));$('asset-count').textContent=all.length;
 $('asset-list').innerHTML=rows.map(a=>`<article class="asset-card"><button class="asset-art" data-source="${a.id}" title="预览 ${esc(a.name)}" aria-label="预览 ${esc(a.name)}"><span class="cover-fallback">${a.media_kind==='audio'?'♫':'▷'}</span><img src="/api/assets/${a.id}/cover" loading="lazy" alt="${esc(a.name)}封面"></button><div class="asset-meta"><strong title="${esc(a.name)}">${esc(a.name)}</strong><small>${a.media_kind==='image'?'图片 · 默认 5 秒':fmt(a.duration)+(a.video?' · 视频':' · 音频')}${a.expires?' · 限期留存':''}</small></div><div class="asset-actions"><button class="asset-add" data-add="${a.id}" ${readonly?'disabled':''} title="加入时间轴" aria-label="加入 ${esc(a.name)}">＋</button><button class="asset-delete" data-delete="${a.id}" title="移入回收站" aria-label="删除 ${esc(a.name)}">×</button></div></article>`).join('')||`<div class="empty-small">${query?'没有匹配的素材':'素材库还是空的<br>导入文件或添加示例开始体验'}</div>`;
 $('asset-list').querySelectorAll('img').forEach(img=>img.onerror=()=>img.hidden=true);
 $('asset-list').querySelectorAll('[data-delete]').forEach(b=>b.onclick=safe(async()=>{await flush();const a=assets.find(a=>a.id===b.dataset.delete);confirmAction('删除素材',`将“${a.name}”移入回收站，可恢复。若被草稿或进行中的任务引用，将提示先解除引用。`,async()=>{if(sourceMode){$('player').pause();timelineMode();}await api('/assets/'+a.id,{method:'DELETE'});await refreshAssets();toast('已移入回收站');});}));
 $('asset-list').querySelectorAll('[data-add]').forEach(b=>b.onclick=safe(()=>{const a=assets.find(a=>a.id===b.dataset.add);if(project.clips.length>=200)throw Error('单个项目最多 200 个片段');const c=makeClip(a);selected=c.id;edit(()=>project.clips.push(c),{retime:true});seek(offset(c.id));}));
 $('asset-list').querySelectorAll('[data-source]').forEach(b=>b.onclick=()=>{const a=assets.find(a=>a.id===b.dataset.source);live.disable();$('player').pause();sourceMode=true;$('empty-stage').hidden=true;$('back-timeline').hidden=false;$('preview-kind').textContent=a.video?'视频素材预览':a.media_kind==='image'?'图片素材预览':'音频素材试听';$('preview-note').textContent=a.name+' · 点击 ＋ 加入时间轴';$('source-image').hidden=a.media_kind!=='image';$('player').hidden=a.media_kind==='image';$('player').poster=a.media_kind==='audio'?'/static/audio-cover.png':'';if(a.media_kind==='image')$('source-image').src='/api/assets/'+a.id+'/media';else $('player').src='/api/assets/'+a.id+'/media';});
}
function renderTimeline(){
 const length=total(project),width=Math.max(480,length*zoom);$('timeline-content').style.width=(width+110)+'px';
 const interval=length>600?60:zoom<20?10:5;let marks='';for(let t=0;t<=width/zoom;t+=interval)marks+=`<span style="left:${t*zoom}px">${fmt(t)}</span>`;$('ruler').innerHTML=marks;
 $('main-track').innerHTML=project.clips.map((c,i)=>{const a=assets.find(a=>a.id===c.asset);return `<div class="clip ${a?.media_kind==='image'?'image':a?.media_kind==='audio'?'audio':''} ${c.id===selected?'selected':''}" data-clip="${c.id}" style="width:${duration(c)*zoom}px" title="${i+1}. ${esc(a?.name||'素材已到期或缺失')} · ${duration(c).toFixed(2)} 秒"><button class="trim-handle start" data-edge="start" aria-label="裁剪第 ${i+1} 个片段开头" title="拖动裁剪开头；方向键逐帧调整" ${readonly?'disabled':''}></button><button class="clip-select" aria-label="选择片段 ${esc(a?.name||'素材缺失')}"><strong>${i+1}. ${esc(a?.name||'素材缺失')}</strong><small>${duration(c).toFixed(1)}s</small></button><button class="trim-handle end" data-edge="end" aria-label="裁剪第 ${i+1} 个片段结尾" title="拖动缩短或延长；方向键逐帧调整" ${readonly?'disabled':''}></button></div>`;}).join('')||'<span class="track-placeholder">从左侧素材点击 ＋，加入时间轴</span>';
 $('subtitle-track').innerHTML=project.subtitles.map((r,i)=>`<button class="subtitle-chip" data-caption-index="${i}" data-time="${r.start}" style="left:${r.start*zoom}px;width:${Math.max(2,(r.end-r.start)*zoom)}px" title="${esc(r.text)}">${esc(r.text)}</button>`).join('')||'<span class="track-placeholder">生成或导入字幕后显示在这里</span>';
 $('main-track').querySelectorAll('[data-clip]').forEach(b=>b.onclick=e=>{if(e.target.closest('[data-edge]')||trimSession)return;selected=b.dataset.clip;render();seek(offset(selected));});
 $('main-track').querySelectorAll('[data-edge]').forEach(b=>{b.onpointerdown=beginTrim;b.onclick=e=>e.stopPropagation();b.onkeydown=safe(e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();e.stopPropagation();writable();const c=project.clips.find(c=>c.id===b.closest('[data-clip]').dataset.clip),a=assets.find(a=>a.id===c.asset);if(!a)return;selected=c.id;const bounds=trimBounds(c,a,b.dataset.edge,(e.key==='ArrowLeft'?-.04:.04)*(e.shiftKey?10:1));edit(()=>Object.assign(c,bounds),{retime:true});$('main-track').querySelector(`[data-clip="${c.id}"] [data-edge="${b.dataset.edge}"]`)?.focus();});});
 $('subtitle-track').querySelectorAll('[data-time]').forEach(b=>b.onclick=()=>selectCaption(Number(b.dataset.captionIndex),true));
 $('seek').max=length;$('total-duration').textContent=fmt(length);$('timeline-summary').textContent=project.clips.length+' 个片段 · '+length.toFixed(1)+' 秒';updateTime(live.time);
}
function beginTrim(event){
 if(event.button!==0||readonly||trimSession||scrub.isDragging())return;
 event.preventDefault();event.stopPropagation();
 const handle=event.currentTarget,id=handle.closest('[data-clip]').dataset.clip;
 const c=project.clips.find(c=>c.id===id),a=assets.find(a=>a.id===c.asset);if(!a){toast('素材已到期或缺失');return;}
 selected=id;live.pause();timelineMode();render();
 trimSession={id,edge:handle.dataset.edge,startX:event.clientX,scroll:$('timeline-scroll').scrollLeft,pointer:event.pointerId,original:clone(c),before:clone(project),draft:clone(project),time:live.time};
 document.body.classList.add('is-trimming');$('trim-feedback').hidden=false;
 window.addEventListener('pointermove',moveTrim);window.addEventListener('pointerup',finishTrim);window.addEventListener('pointercancel',cancelTrim);window.addEventListener('blur',cancelTrim);
 moveTrim(event);
}
function moveTrim(event){
 const s=trimSession;if(!s||event.pointerId!==s.pointer)return;
 const scroller=$('timeline-scroll'),rect=scroller.getBoundingClientRect();
 if(rect.width){if(event.clientX>rect.right-30)scroller.scrollLeft+=14;else if(event.clientX<rect.left+105)scroller.scrollLeft-=14;}
 const delta=(event.clientX-s.startX+scroller.scrollLeft-s.scroll)/zoom;
 const a=assets.find(a=>a.id===s.original.asset),bounds=trimBounds(s.original,a,s.edge,delta);
 const c=s.draft.clips.find(c=>c.id===s.id);Object.assign(c,bounds);
 // Keep a valid duration even while extending a still image in a long project.
 const remaining=18000-(total(s.before)-duration(s.original));
 if(duration(c)>remaining){if(s.edge==='end')c.end=c.start+remaining*c.speed;else c.start=c.end-remaining*c.speed;}
 retimeCaptionProject(s.before,s.draft,assets);
 const clip=$('main-track').querySelector(`[data-clip="${s.id}"]`);clip.style.width=duration(c)*zoom+'px';clip.classList.add('trimming');clip.querySelector('small').textContent=duration(c).toFixed(2)+'s';
 $('timeline-content').style.width=Math.max(590,total(s.draft)*zoom+110)+'px';
 $('clip-start').value=c.start.toFixed(2);$('clip-end').value=c.end.toFixed(2);$('clip-length').textContent='片段时长 '+duration(c).toFixed(2)+' 秒';
 $('trim-feedback').textContent=`${s.edge==='start'?'入点':'出点'} ${(s.edge==='start'?c.start:c.end).toFixed(2)}s · 时长 ${duration(c).toFixed(2)}s`;
 $('trim-feedback').style.left=Math.max(12,Math.min(window.innerWidth-300,event.clientX+12))+'px';$('trim-feedback').style.top=Math.max(12,event.clientY-48)+'px';
 $('seek').max=total(s.draft);$('total-duration').textContent=fmt(total(s.draft));$('timeline-summary').textContent=s.draft.clips.length+' 个片段 · '+total(s.draft).toFixed(1)+' 秒';
 const at=offset(s.id);live.seek(s.edge==='start'?at:at+duration(c)-.04);
}
function clearTrim(){const s=trimSession;trimSession=null;window.removeEventListener('pointermove',moveTrim);window.removeEventListener('pointerup',finishTrim);window.removeEventListener('pointercancel',cancelTrim);window.removeEventListener('blur',cancelTrim);document.body.classList.remove('is-trimming');$('trim-feedback').hidden=true;return s;}
function finishTrim(event){
 if(!trimSession||event.pointerId!==trimSession.pointer)return;
 const s=clearTrim(),bounds=s.draft.clips.find(c=>c.id===s.id),c=project.clips.find(c=>c.id===s.id);
 if(c.start!==bounds.start||c.end!==bounds.end)edit(()=>{c.start=bounds.start;c.end=bounds.end;},{retime:true});else render();
 seek(offset(s.id)+(s.edge==='end'?Math.max(0,duration(c)-.04):0));
}
function cancelTrim(){if(!trimSession)return;const s=clearTrim();render();seek(s.time);}
function captionMatches(i){return project.subtitles[i]?.text.toLocaleLowerCase().includes($('caption-search').value.trim().toLocaleLowerCase());}
function captionIndices(){return project.subtitles.map((_,i)=>i).filter(captionMatches);}
function markCaptionSelection(){
 const indices=captionIndices(),at=indices.indexOf(captionSelected);
 $('caption-position').textContent=indices.length?(at<0?`${indices.length} 条字幕`:`${at+1} / ${indices.length}`):'无匹配字幕';
 $('caption-prev').disabled=!indices.length||at===0;$('caption-next-row').disabled=!indices.length||at===indices.length-1;
 $('caption-list').querySelectorAll('[data-caption-row]').forEach(row=>row.classList.toggle('selected',Number(row.dataset.captionRow)===captionSelected));
 $('subtitle-track').querySelectorAll('[data-caption-index]').forEach(row=>row.classList.toggle('selected',Number(row.dataset.captionIndex)===captionSelected));
}
function scrollCaption(i){const row=$('caption-list').querySelector(`[data-caption-row="${i}"]`);if(row?.scrollIntoView)row.scrollIntoView({block:'nearest',behavior:'auto'});}
function selectCaption(i,focus=false){
 const r=project.subtitles[i];if(!r)return;captionSelected=i;
 if(!captionMatches(i)){$('caption-search').value='';renderCaptions();}
 document.querySelector('[data-tab="captions"]').click();live.pause();seek(r.start);markCaptionSelection();scrollCaption(i);
 if(focus)$('caption-list').querySelector(`[data-caption="${i}"][data-key="text"]`)?.focus({preventScroll:true});
}
function updateCaptionPlayback(t){
 if(captionStop!==null&&t>=captionStop){live.pause();captionStop=null;}
 const i=project.subtitles.findIndex(r=>t>=r.start&&t<r.end);
 if(i===captionPlaying)return;captionPlaying=i;
 $('caption-list').querySelectorAll('[data-caption-row]').forEach(row=>row.classList.toggle('playing',Number(row.dataset.captionRow)===i));
 if(i>=0&&live.playing&&!$('tab-captions').hidden&&$('caption-follow').checked&&!$('caption-list').contains(document.activeElement)&&captionMatches(i))scrollCaption(i);
}
function renderCaptions(){
 $('caption-count').textContent=project.subtitles.length;
 if(keepCaptionDOM)return;
 if(captionSelected>=project.subtitles.length)captionSelected=project.subtitles.length-1;
 $('caption-replace').disabled=readonly||!project.subtitles.length;
 $('caption-list').innerHTML=project.subtitles.map((r,i)=>captionMatches(i)?`<article class="caption ${i===captionPlaying?'playing':''}" data-caption-row="${i}"><div class="caption-row-heading"><button data-caption-seek="${i}" title="定位第 ${i+1} 条字幕">${i+1}. 定位</button><span>${(r.end-r.start).toFixed(2)} 秒</span><button data-caption-listen="${i}">▷ 试听本句</button></div><div class="caption-times"><label>开始<input data-caption="${i}" data-key="start" type="number" min="0" max="${Math.max(0,total(project)-.01)}" step="0.01" value="${Number(r.start.toFixed(2))}" aria-label="第 ${i+1} 条字幕开始秒数" ${readonly?'disabled':''}></label><label>结束<input data-caption="${i}" data-key="end" type="number" min="0.01" max="${total(project)}" step="0.01" value="${Number(r.end.toFixed(2))}" aria-label="第 ${i+1} 条字幕结束秒数" ${readonly?'disabled':''}></label><button data-caption-stamp="${i}" data-bound="start" title="将当前播放位置设为开始时间" ${readonly?'disabled':''}>设为开始</button><button data-caption-stamp="${i}" data-bound="end" title="将当前播放位置设为结束时间" ${readonly?'disabled':''}>设为结束</button></div><textarea data-caption="${i}" data-key="text" maxlength="1000" title="每条字幕最多 1000 个字符" aria-label="第 ${i+1} 条字幕文字" ${readonly?'disabled':''}>${esc(r.text)}</textarea><div class="caption-row-actions"><button data-caption-split="${i}" title="先在文字中定位光标，再将播放头移到本句内部" ${readonly?'disabled':''}>按光标拆分</button><button data-caption-merge="${i}" ${readonly||i===project.subtitles.length-1?'disabled':''}>合并下一条</button><button data-delete-caption="${i}" class="danger-text" aria-label="删除第 ${i+1} 条字幕" ${readonly?'disabled':''}>删除</button></div></article>`:'').join('')||`<div class="empty-small">${project.subtitles.length?'没有匹配的字幕，请修改查找文字':'还没有可编辑字幕<br>展开上方工具，识别原声或导入 SRT'}</div>`;
 $('caption-list').querySelectorAll('[data-caption]').forEach(el=>{
  el.onfocus=()=>{captionSelected=Number(el.dataset.caption);markCaptionSelection();};
  const commit=safe(()=>{
   const i=Number(el.dataset.caption),key=el.dataset.key,old=project.subtitles[i];if(!old)return;
   const r={...old,[key]:key==='text'?el.value:Number(el.value)};if(key==='end'&&r.end<=total(project)+.005)r.end=Math.min(r.end,total(project));
   if((key!=='text'&&el.value.trim()==='')||!r.text.trim()||r.text.length>1000||!Number.isFinite(r.start)||!Number.isFinite(r.end)||r.start<0||r.end-r.start<.01||r.end>total(project)+.001){
    if(key==='text'){el.setAttribute('aria-invalid','true');if(r.text.length>1000)toast('每条字幕最多 1000 个字符');return;}
    el.value=old[key];throw Error('时间须在成片时长内且结束晚于开始');
   }
   el.removeAttribute('aria-invalid');keepCaptionDOM=key==='text'&&document.activeElement===el;
   try{edit(()=>{project.subtitles[i]=r;if(key!=='text')project.subtitles.sort((a,b)=>a.start-b.start);captionSelected=project.subtitles.indexOf(r);},{typing:key==='text'?el:null});}finally{keepCaptionDOM=false;}
  });
  el.onchange=commit;
  if(el.dataset.key==='text'){
   el.oninput=e=>{if(!e.isComposing)commit();};el.oncompositionend=commit;
   el.onblur=()=>{captionTyping=null;if(el.getAttribute('aria-invalid')){el.value=project.subtitles[Number(el.dataset.caption)]?.text||'';el.removeAttribute('aria-invalid');toast('字幕不能为空且最多 1000 个字符；如需移除，请点击删除。');}};
  }
 });
 $('caption-list').querySelectorAll('[data-caption-seek]').forEach(b=>b.onclick=()=>selectCaption(Number(b.dataset.captionSeek)));
 $('caption-list').querySelectorAll('[data-caption-listen]').forEach(b=>b.onclick=()=>{const i=Number(b.dataset.captionListen);selectCaption(i);captionStop=project.subtitles[i].end;live.toggle();});
 $('caption-list').querySelectorAll('[data-caption-stamp]').forEach(b=>b.onclick=safe(()=>{const i=Number(b.dataset.captionStamp),key=b.dataset.bound,r={...project.subtitles[i],[key]:live.time};if(r.end-r.start<.01||r.start<0||r.end>total(project))throw Error('请把播放头移到有效的字幕时间范围内');edit(()=>{project.subtitles[i]=r;project.subtitles.sort((a,b)=>a.start-b.start);captionSelected=project.subtitles.indexOf(r);});}));
 $('caption-list').querySelectorAll('[data-delete-caption]').forEach(b=>b.onclick=safe(()=>edit(()=>project.subtitles.splice(Number(b.dataset.deleteCaption),1))));
 $('caption-list').querySelectorAll('[data-caption-split]').forEach(b=>b.onclick=safe(()=>{
  const i=Number(b.dataset.captionSplit),r=project.subtitles[i],t=live.time,box=$('caption-list').querySelector(`[data-caption="${i}"][data-key="text"]`),point=box.selectionStart;
  const left=r.text.slice(0,point).trim(),right=r.text.slice(point).trim();
  if(!left||!right)throw Error('请先在字幕文字中间放置输入光标，再点击拆分');
  if(t-r.start<.04||r.end-t<.04)throw Error('请把红色播放头移到本条字幕内部，作为拆分时间');
  if(project.subtitles.length>=5000)throw Error('最多 5000 条字幕');
  edit(()=>project.subtitles.splice(i,1,{start:r.start,end:t,text:left},{start:t,end:r.end,text:right}));selectCaption(i+1,true);
 }));
 $('caption-list').querySelectorAll('[data-caption-merge]').forEach(b=>b.onclick=safe(()=>{
  const i=Number(b.dataset.captionMerge),a=project.subtitles[i],next=project.subtitles[i+1];if(!next)return;
  const text=a.text+' '+next.text;if(text.length>1000)throw Error('合并后超过 1000 字，请先精简字幕');
  edit(()=>project.subtitles.splice(i,2,{start:a.start,end:Math.max(a.end,next.end),text}));selectCaption(i,true);
 }));markCaptionSelection();
}
function currentAsrJobs(){
 const sources=new Set(project.clips.map(c=>c.asset)),latest=new Map();
 for(const j of jobs){const asset=j.asset||tracked[j.id]?.asset;if(j.kind==='asr'&&sources.has(asset)&&!latest.has(asset))latest.set(asset,j);}
 return latest;
}
function asrFailure(j){return j.failure||{reason:j.status==='cancelled'?'字幕识别已取消':j.error||'字幕识别未完成',action:j.status==='cancelled'?'可重新识别，已有字幕保留。':'请检查原声是否清晰；仍失败时将任务编号提供给管理员，也可导入 SRT。'};}
function asrRetrySources(){const latest=currentAsrJobs();return [...new Set(project.clips.map(c=>c.asset))].filter(id=>assets.find(a=>a.id===id)?.audio&&!['queued','running'].includes(latest.get(id)?.status)&&(asrSubmitErrors.has(id)||['failed','cancelled'].includes(latest.get(id)?.status)));}
function usableAsrAssets(){const latest=currentAsrJobs();return assets.filter(a=>!['queued','running','failed','cancelled'].includes(latest.get(a.id)?.status)&&!asrSubmitErrors.has(a.id));}
function renderCaptionWorkflow(){
 const hasClips=project.clips.length>0,hasAudio=project.clips.some(c=>assets.find(a=>a.id===c.asset)?.audio);
 const latest=currentAsrJobs(),activeJobs=[...latest.values()].filter(j=>['queued','running'].includes(j.status));
 const busy=!!batch?.pending||activeJobs.length>0,rows=sourceCaptions(project.clips,usableAsrAssets()),hasStored=rows.length>0;
 const failures=[...latest].filter(([,j])=>['failed','cancelled'].includes(j.status)).map(([id,j])=>({asset:id,id:j.id,...asrFailure(j)}));
 for(const [asset,f] of asrSubmitErrors)if(project.clips.some(c=>c.asset===asset))failures.push({asset,reason:f.reason,action:f.action});
 $('asr').disabled=readonly||!config.asr||!hasAudio||busy;
 $('asr').textContent=busy?'正在识别…':hasStored||latest.size?'✦ 重新识别全部':'✦ 生成字幕';
 $('apply-asr').hidden=readonly||busy||!hasStored;
 $('apply-asr').textContent=failures.length?'应用已成功的结果':batch?'应用识别结果':'使用已有识别结果';
 let title='准备生成字幕',message='',tone='info';
 if(readonly){title='当前草稿只读';message='此历史草稿包含高级效果，请新建项目生成字幕。';}
 else if(!hasClips){message='先将视频或音频加入时间轴，再生成字幕。';}
 else if(!hasAudio){title='当前素材无法自动识别';message='当前片段没有音轨，无法自动识别；可导入 SRT 或手动添加字幕。';tone='warning';}
 else if(busy){
  const count=batch?.sources?.length||latest.size,done=batch?.sources?.filter(id=>latest.get(id)?.status==='done').length||[...latest.values()].filter(j=>j.status==='done').length;
  const running=activeJobs.find(j=>j.status==='running');
  title=running?'正在生成字幕':'字幕任务排队中';
  message=`已完成 ${done}/${count} 份素材。${running?.stage||'等待前面的任务完成'}。可继续剪辑，无需重复提交。`;
 }else if(failures.length){title=hasStored?'部分素材识别成功':'字幕尚未生成完成';message=hasStored?`可应用当前剪辑中已成功的 ${rows.length} 条字幕，或先重试未成功的素材。已有校对内容不会自动替换。`:'请根据下方原因处理，再重试未成功的素材；也可导入 SRT 或手动添加。';tone='error';}
 else if(asrApplied){title='字幕已应用';message=`当前成片有 ${project.subtitles.length} 条字幕。请在下方逐句试听，校对人名、术语与时间；修改会自动保存，确认后可导出成片。`;tone='success';}
 else if(hasStored){title='识别成功，可以应用字幕';message=`当前剪辑范围内有 ${rows.length} 条字幕。点击“${batch?'应用识别结果':'使用已有识别结果'}”，再逐句校对。识别完成不会自动覆盖现有字幕。`;tone='success';}
 else if([...latest.values()].some(j=>j.status==='done')){title='识别已完成，当前范围无字幕';message='识别结果与当前裁剪范围没有重叠，请调整入点 / 出点至有人声的区间，或手动添加字幕。';tone='warning';}
 else if(!config.asr){title=config.asr_unavailable?.reason||'语音识别暂不可用';message=config.asr_unavailable?.action||'请联系管理员检查本地语音模型与依赖；可先导入 SRT。';tone='warning';}
 else message=project.subtitles.length?'已有字幕可继续校对；重新识别不会自动覆盖人工修改，应用结果前会再次确认。':'导入不会自动生成可编辑字幕。请确认原声包含清晰人声，再点击“生成字幕”。也可直接剪辑和导出。';
 if(asrConnectionError){message+=' '+asrConnectionError;tone='warning';}
 $('asr-status-title').textContent=title;$('asr-state').textContent=message;$('asr-status').dataset.tone=tone;
 const progress=$('asr-progress');progress.hidden=!busy;
 const tasks=batch?.sources?.map(id=>latest.get(id))||[...latest.values()];
 if(tasks.length)progress.value=Math.round(tasks.reduce((sum,j)=>sum+(j?.status==='done'?100:Math.max(0,Math.min(99,j?.progress||0))),0)/tasks.length);else progress.removeAttribute('value');
 $('asr-failures').innerHTML=failures.map(f=>`<div class="asr-failure"><strong>${esc(assets.find(a=>a.id===f.asset)?.name||'素材不可用')}</strong><p>原因：${esc(f.reason)}</p><p>处理建议：${esc(f.action)}</p>${f.id?`<small>任务编号：${esc(f.id)}</small>`:''}</div>`).join('');
 $('asr-retry').hidden=readonly||!asrRetrySources().length;$('asr-retry').disabled=busy||!config.asr;
 $('asr-tasks').hidden=!latest.size&&!batch;$('asr-tasks').textContent=busy?'查看任务 / 取消任务 ↗':'查看任务详情 ↗';
 $('caption-guidance').hidden=!hasClips||readonly||project.subtitles.length>0;
 $('caption-guidance-text').textContent=busy?'字幕正在识别，您可以继续剪辑。':failures.length?'字幕识别未全部完成，点击查看原因与处理建议。':hasStored?'已有识别结果，可应用到当前成片。':hasAudio?'尚无可编辑字幕，可直接导出或生成 AI 字幕。':'当前片段无音轨，可直接导出或手动添加字幕。';
 $('caption-next').textContent=busy?'查看进度':failures.length?'查看原因':hasStored?'查看结果':hasAudio&&config.asr?'去生成字幕':'添加字幕';
 $('add-imported').hidden=!recentImports.length||readonly;
 $('add-imported').textContent=`将刚导入的 ${recentImports.length} 份素材加入时间轴 →`;
}

function render(){
 if(!project.clips.some(c=>c.id===selected))selected=project.clips[0]?.id||null;
 $('legacy-banner').hidden=!readonly;$('project-name').value=project.name;$('project-name').disabled=readonly;$('aspect').value=project.aspect;$('resolution').value=project.resolution;$('burn-subtitles').checked=project.burn_subtitles;$('preview-size').textContent=project.aspect+' · '+project.resolution+'p';
 for(const id of ['aspect','resolution','burn-subtitles','import-srt','add-caption','apply-asr'])$(id).disabled=readonly;
 const c=current(),a=assets.find(a=>a.id===c?.asset),index=project.clips.findIndex(c=>c.id===selected);$('clip-fields').hidden=!c;$('clip-empty').hidden=!!c;$('clip-fields').disabled=readonly;
 if(c){$('clip-name').textContent=a?.name||'素材缺失或已到期';$('clip-name').title=$('clip-name').textContent;$('clip-start').value=Number(c.start.toFixed(2));$('clip-end').value=Number(c.end.toFixed(2));$('clip-start').max=Math.max(0,c.end-.1);$('clip-end').min=c.start+.1;$('clip-end').max=Math.min(a?.duration||0,c.start+Math.max(0,18000-total(project)+duration(c))*c.speed);$('clip-fit').value=c.fit;$('clip-mute').checked=c.mute;$('clip-volume').value=c.volume;$('clip-volume').disabled=readonly||c.mute||!a?.audio;$('volume-value').textContent=Math.round(c.volume*100)+'%';$('clip-length').textContent='片段时长 '+duration(c).toFixed(2)+' 秒'+(a?.media_kind==='image'?' · 调整出点可改变展示时长':'');$('clip-retention').textContent=a?.expires?'到期时间：'+new Date(a.expires*1000).toLocaleString():'';}
 for(const id of ['split','duplicate','remove-clip','trim-before','trim-after'])$(id).disabled=readonly||!c;
 $('move-left').disabled=readonly||index<=0;$('move-right').disabled=readonly||index<0||index===project.clips.length-1;$('undo').disabled=readonly||!history.length;$('redo').disabled=readonly||!future.length;
 $('export').disabled=readonly||!project.clips.length;$('live-play').disabled=!project.clips.length;$('download-srt').disabled=!project.subtitles.length;$('asr').disabled=readonly||!config.asr||!project.clips.some(c=>assets.find(a=>a.id===c.asset)?.audio)||!!batch?.pending;
 renderAssets();renderTimeline();renderCaptions();renderCaptionWorkflow();if(!sourceMode)timelineMode();live.refresh();
}
function openDialog(title,html,mode=''){dialogMode=mode;$('dialog-title').textContent=title;$('dialog-body').innerHTML=html;if(!$('dialog').open)$('dialog').showModal();}
function confirmAction(title,message,action){openDialog(title,`<p class="hint">${esc(message)}</p><div class="dialog-actions"><button id="confirm-no">取消</button><button id="confirm-yes" class="primary">确认继续</button></div>`);$('confirm-no').onclick=()=>$('dialog').close();$('confirm-yes').onclick=safe(async()=>{$('dialog').close();await action();});}
async function loadProject(row){await flush();live.pause();project=clone(row.project);initializeCaptionMemory(project);pid=row.id;revision=row.revision;readonly=advanced(project);dirty=false;editVersion++;history=[];future=[];selected=null;batch=null;asrSubmitErrors.clear();asrApplied=0;asrConnectionError='';captionSelected=-1;captionPlaying=-1;captionStop=null;captionTyping=null;$('caption-search').value='';$('apply-asr').hidden=true;$('asr-state').textContent='';$('save-state').textContent=readonly?'历史项目 · 只读':'已保存';$('save-state').classList.remove('failed');timelineMode();live.seek(0);render();try{if(pid)localStorage.setItem('zhiying-mvp-last',pid);else localStorage.removeItem('zhiying-mvp-last');window.history.replaceState(null,'',pid?'/?project='+pid:'/');}catch{}}
async function refreshAssets(){assets=await api('/assets');recentImports=recentImports.filter(id=>assets.some(a=>a.id===id));renderAssets();renderCaptionWorkflow();}
async function submit(body,label){const r=await api('/jobs',{method:'POST',body});tracked[r.id]={kind:body.kind,label,asset:body.asset||null};persistTracking();return r.id;}
let polling=false,knownDone=new Set();
async function poll(){
 if(polling)return;polling=true;
 try{jobs=await api('/jobs');$('job-count').textContent=jobs.filter(j=>['queued','running'].includes(j.status)).length;
  const fresh=jobs.filter(j=>j.status==='done'&&!knownDone.has(j.id));if(fresh.some(j=>['asr','pptx','demo'].includes(j.kind))){await refreshAssets();live.refresh();}fresh.forEach(j=>knownDone.add(j.id));
  asrConnectionError='';
  if(batch){
   const active=batch;const missing=active.ids.filter(id=>!jobs.some(j=>j.id===id));
   if(missing.length){const extra=await Promise.all(missing.map(id=>api('/jobs/'+id)));if(batch!==active)return;jobs.push(...extra);}
   const results=active.ids.map(id=>jobs.find(j=>j.id===id)),wasPending=active.pending;
   active.pending=!!active.submitting||results.some(j=>!j||['queued','running'].includes(j.status));
   if(wasPending&&!active.pending&&results.length){const done=results.filter(j=>j?.status==='done').length;
    toast(done===results.length&&!asrSubmitErrors.size?'字幕识别成功，请应用结果后逐句校对。':`字幕识别结束：${done}/${results.length} 份成功，请查看字幕面板中的原因与建议。`);
   }
  }
  renderCaptionWorkflow();
 }finally{polling=false;}
}
function pollLoop(){return poll().catch(()=>{$('job-count').textContent='!';asrConnectionError='暂时无法获取最新进度，正在自动重连。后台任务可能仍在执行，请勿重复提交。';renderCaptionWorkflow();}).finally(()=>pollTimer=setTimeout(pollLoop,1800));}

$('close-dialog').onclick=()=>$('dialog').close();$('dialog').addEventListener('close',()=>{$('dialog-body').querySelectorAll('audio,video').forEach(v=>v.pause());dialogMode='';});
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{document.querySelector('.workspace').classList.toggle('caption-mode',b.dataset.tab==='captions');if(b.dataset.tab==='captions')$('caption-tools').open=!project.subtitles.length;document.querySelectorAll('[data-tab]').forEach(t=>{const on=t===b;t.setAttribute('aria-selected',on);$('tab-'+t.dataset.tab).hidden=!on;});});
$('asset-search').oninput=renderAssets;$('timeline-zoom').oninput=()=>{zoom=Number($('timeline-zoom').value);renderTimeline();};
$('trash').onclick=safe(async()=>{const rows=await api('/assets?trash=true');openDialog('素材回收站','<p class="hint">恢复后可再次加入时间轴。原有到期时间仍然有效；回收站文件仍占用存储空间。</p>'+rows.map(a=>`<article class="draft-row"><div><strong>${esc(a.name)}</strong><small>${fmt(a.duration)} · ${a.media_kind==='audio'?'音频':a.media_kind==='image'?'图片':'视频'}</small></div><button data-restore="${a.id}">恢复</button></article>`).join('')+(rows.length?'':'<div class="empty-small">回收站为空</div>'));$('dialog-body').querySelectorAll('[data-restore]').forEach(b=>b.onclick=safe(async()=>{await api('/assets/'+b.dataset.restore+'/restore',{method:'POST'});await refreshAssets();$('trash').click();toast('素材已恢复');}));});
$('save-state').onclick=safe(()=>save());$('project-name').onchange=safe(()=>{const name=$('project-name').value.trim();if(!name||name.length>100){$('project-name').value=project.name;throw Error('项目名称需填写 1～100 个字符');}edit(()=>project.name=name);});
$('new-project').onclick=safe(async()=>{await flush();await loadProject({id:null,revision:0,project:blank()});readonly=false;$('save-state').textContent='尚未保存';try{localStorage.removeItem('zhiying-mvp-last');}catch{}render();});
$('open-project').onclick=safe(async()=>{await flush();location.href='/drafts';});
for(const id of ['upload','empty-upload'])$(id).onclick=()=>$('asset-upload').click();
$('add-imported').onclick=safe(()=>{writable();const items=recentImports.map(id=>assets.find(a=>a.id===id)).filter(Boolean);if(project.clips.length+items.length>200)throw Error('单个项目最多 200 个片段');if(!items.length)return;edit(()=>{const clips=items.map(a=>makeClip(a));project.clips.push(...clips);selected=clips[0].id;if(project.name==='未命名培训视频'&&project.clips.length===clips.length)project.name=items[0].name.replace(/\.[^.]+$/,'').slice(0,100).replace(/[\uD800-\uDBFF]$/,'')||project.name;},{retime:true});recentImports=[];renderCaptionWorkflow();seek(offset(selected));toast('已加入时间轴，拖动播放头预览，拖动片段两端裁剪');});
$('caption-next').onclick=()=>{document.querySelector('[data-tab="captions"]').click();$('asr').focus({preventScroll:true});};
$('asset-upload').onchange=safe(async e=>{const files=[...e.target.files];recentImports=[];$('add-imported').hidden=true;$('upload').disabled=true;try{for(let i=0;i<files.length;i++){const f=files[i];if(f.name.length>200)throw Error('文件名最多 200 个字符，请重命名后导入');if(f.size>config.max_upload_mb*1024*1024)throw Error('单个文件不能超过 '+config.max_upload_mb+' MB');const params=new URLSearchParams({name:f.name});$('upload-state').textContent=`正在导入 ${i+1}/${files.length}：${f.name}`;const a=await api('/assets?'+params,{method:'POST',body:f,raw:true});if(a.job_id){tracked[a.job_id]={kind:'pptx',label:f.name};persistTracking();toast('PPT 已进入逐页转换队列，完成后将出现在素材库');}else recentImports.push(a.id);await refreshAssets();}$('upload-state').textContent='文件已接收，可加入时间轴开始剪辑；PPT 转换进度见任务。';}catch(e){$('upload-state').textContent='导入未完成：'+e.message;throw e;}finally{e.target.value='';$('upload').disabled=false;}});
$('demo').onclick=safe(async()=>{const b=$('demo');b.disabled=true;try{await submit({kind:'demo'},'练习素材（合成画面与提示音）');toast('正在生成示例，完成后点击素材右侧 ＋ 加入时间轴');}finally{b.disabled=false;}});
$('caption-search').oninput=renderCaptions;
for(const [id,delta] of [['caption-prev',-1],['caption-next-row',1]])$(id).onclick=()=>{const rows=captionIndices(),at=rows.indexOf(captionSelected);selectCaption(rows[Math.max(0,Math.min(rows.length-1,at<0?0:at+delta))],true);};
$('caption-locate').onclick=()=>{const i=project.subtitles.findIndex(r=>live.time>=r.start&&live.time<r.end);if(i<0){toast('当前播放位置没有字幕');return;}selectCaption(i,true);};
$('caption-replace').onclick=safe(()=>{
 writable();openDialog('批量查找替换',`<p class="hint">按原文字匹配（区分大小写），替换当前项目的所有匹配项；不改变时间，可一键撤销。</p><label>查找<input id="replace-find" value="${esc($('caption-search').value)}" maxlength="1000"></label><label>替换为<input id="replace-with" maxlength="1000"></label><p id="replace-count" class="hint" role="status"></p><div class="dialog-actions"><button id="replace-all" class="primary">替换全部</button></div>`);
 const count=()=>{const q=$('replace-find').value,n=q?project.subtitles.filter(r=>r.text.includes(q)).length:0;$('replace-count').textContent=`将修改 ${n} 条字幕`;$('replace-all').disabled=!n;};$('replace-find').oninput=count;count();
 $('replace-all').onclick=safe(()=>{const q=$('replace-find').value,v=$('replace-with').value;if(!q)return;if(q.length>1000||v.length>1000)throw Error('查找和替换内容最多 1000 个字符');const rows=project.subtitles.map(r=>({...r,text:r.text.split(q).join(v)}));if(rows.some(r=>!r.text.trim()||r.text.length>1000))throw Error('替换后字幕不能为空或超过 1000 字');$('caption-search').value='';edit(()=>project.subtitles=rows);$('dialog').close();toast('替换完成，可通过撤销恢复');});
});
document.addEventListener('keydown',e=>{if(e.isComposing||!e.altKey||!['ArrowUp','ArrowDown'].includes(e.key)||$('tab-captions').hidden||$('dialog').open)return;e.preventDefault();$(e.key==='ArrowUp'?'caption-prev':'caption-next-row').click();});
$('back-timeline').onclick=()=>timelineMode();$('live-play').onclick=()=>{captionStop=null;timelineMode();live.toggle();$('preview-kind').textContent='成片预览';$('preview-note').textContent='预览剪辑画面与字幕 · 导出成片可下载或发布至中台';};$('seek').oninput=()=>seek(Number($('seek').value));
const scrub=bindPlayhead({head:$('playhead'),ruler:$('ruler'),scroller:$('timeline-scroll'),getDuration:()=>total(project),getZoom:()=>zoom,getTime:()=>live.time,pause:()=>live.pause(),seek,canStart:()=>!trimSession});
for(const id of ['clip-start','clip-end'])$(id).onchange=safe(()=>{const c=current();if(!c)return;if($(id).value.trim()===''){render();throw Error('请输入有效的入点或出点时间');}const start=id==='clip-start'?Number($('clip-start').value):c.start,a=assets.find(a=>a.id===c.asset),requestedEnd=id==='clip-end'?Number($('clip-end').value):c.end,end=a&&requestedEnd<=a.duration+.005?Math.min(requestedEnd,a.duration):requestedEnd;if(!Number.isFinite(start)||!Number.isFinite(end)||start<0||end-start<.1-1e-8||!a||end>a.duration+.001||total(project)-duration(c)+(end-start)/c.speed>18000+.001){render();throw Error('请填写有效范围，片段至少 0.1 秒、不能超出素材，成片最长 5 小时');}edit(()=>{c.start=start;c.end=end;},{retime:true});seek(offset(c.id));});
$('clip-fit').onchange=safe(()=>edit(()=>current().fit=$('clip-fit').value));$('clip-mute').onchange=safe(()=>edit(()=>current().mute=$('clip-mute').checked));$('clip-volume').onchange=safe(()=>edit(()=>current().volume=Number($('clip-volume').value)));
for(const id of ['aspect','resolution','burn-subtitles'])$(id).onchange=safe(()=>edit(()=>{if(id==='aspect')project.aspect=$(id).value;else if(id==='resolution')project.resolution=Number($(id).value);else project.burn_subtitles=$(id).checked;}));
$('undo').onclick=safe(()=>{writable();captionTyping=null;if(!history.length)return;future.push(clone(project));project=history.pop();changed();});$('redo').onclick=safe(()=>{writable();captionTyping=null;if(!future.length)return;history.push(clone(project));project=future.pop();changed();});
$('split').onclick=safe(()=>{const c=current();if(!c)return;const time=live.time-offset(c.id),point=c.start+time*c.speed;if(point-c.start<.1||c.end-point<.1)throw Error('请将播放位置移到所选片段内部，分割后每段至少 0.1 秒');if(project.clips.length>=200)throw Error('最多 200 个片段');const right={...clone(c),id:uid(),start:point};edit(()=>{c.end=point;project.clips.splice(project.clips.indexOf(c)+1,0,right);selected=right.id;},{retime:true,aliases:{[right.id]:c.id},preserveGroups:true});});
for(const [id,edge] of [['trim-before','start'],['trim-after','end']])$(id).onclick=safe(()=>{const c=current();if(!c)return;const point=c.start+(live.time-offset(c.id))*c.speed;if(point<=c.start||point>=c.end||(edge==='start'?c.end-point:point-c.start)<.1)throw Error('请先把播放位置移到所选片段内，并保留至少 0.1 秒');edit(()=>{c[edge]=point;},{retime:true});seek(offset(c.id));});
for(const [id,direction] of [['move-left',-1],['move-right',1]])$(id).onclick=safe(()=>{const i=project.clips.findIndex(c=>c.id===selected),j=i+direction;if(i<0||j<0||j>=project.clips.length)return;edit(()=>{[project.clips[i],project.clips[j]]=[project.clips[j],project.clips[i]];},{retime:true});seek(offset(selected));});
$('duplicate').onclick=safe(()=>{const c=current();if(!c)return;if(project.clips.length>=200)throw Error('最多 200 个片段');const copy={...clone(c),id:uid()};edit(()=>{project.clips.splice(project.clips.indexOf(c)+1,0,copy);selected=copy.id;},{retime:true,aliases:{[copy.id]:c.id}});seek(offset(selected));});
$('remove-clip').onclick=safe(()=>edit(()=>project.clips=project.clips.filter(c=>c.id!==selected),{retime:true}));
$('import-srt').onclick=()=>$('subtitle-upload').click();$('subtitle-upload').onchange=safe(async e=>{try{writable();const file=e.target.files[0];if(!file)return;if(file.size>5*1024*1024)throw Error('字幕文件最大 5 MB');const rows=parseSubtitles(await file.text());if(rows.length>5000||rows.some(r=>r.end>total(project)+.001))throw Error('字幕数量超过 5000 条或时间超出成片范围');const apply=()=>edit(()=>project.subtitles=rows,{resetCaptions:true});if(project.subtitles.length||project.caption_memory?.length)confirmAction('替换成片字幕','导入将替换当前字幕。替换后可以撤销。',apply);else apply();}finally{e.target.value='';}});
$('download-srt').onclick=()=>{const url=URL.createObjectURL(new Blob([srt(project.subtitles)],{type:'text/plain;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=project.name+'.srt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('add-caption').onclick=safe(()=>{const start=live.time,end=Math.min(total(project),start+3);if(end-start<.1)throw Error('请先加入素材，并将播放位置移到成片结束前');if(project.subtitles.length>=5000)throw Error('最多 5000 条字幕');const row={id:uid(),start,end,text:'在这里输入字幕'};edit(()=>{project.subtitles.push(row);project.subtitles.sort((a,b)=>a.start-b.start);});selectCaption(project.subtitles.findIndex(r=>r.id===row.id),true);});
async function startAsr(requested){
 writable();if(batch?.pending)return;
 const ids=requested||[...new Set(project.clips.map(c=>c.asset))].filter(id=>assets.find(a=>a.id===id)?.audio);
 if(!ids.length)throw Error('时间轴中没有含声音的视频或音频');
 const active={ids:[],sources:ids,pending:true,submitting:true};batch=active;asrApplied=0;asrConnectionError='';
 $('caption-tools').open=true;renderCaptionWorkflow();
 try{
  await flush();
  for(const asset of ids){
   if(batch!==active)return;
   try{const id=await submit({kind:'asr',asset},'字幕识别 · '+assets.find(a=>a.id===asset)?.name);active.ids.push(id);asrSubmitErrors.delete(asset);}
   catch(e){asrSubmitErrors.set(asset,{reason:/fetch|network|load failed/i.test(e.message)?'无法连接服务，暂时无法确认任务是否已提交':e.message,action:'请确认服务连接正常，再点击重试。已成功提交的任务会继续执行，不会自动覆盖现有字幕。'});}
  }
 }catch(e){for(const asset of ids)asrSubmitErrors.set(asset,{reason:'提交前保存草稿失败：'+e.message,action:'请先保存草稿，解决保存冲突或连接问题后再重试。'});}
 finally{active.submitting=false;if(batch===active){active.pending=!!active.ids.length;renderCaptionWorkflow();try{await poll();}catch{asrConnectionError='暂时无法获取最新进度，正在自动重连。请勿重复提交。';renderCaptionWorkflow();}}}
}
$('asr').onclick=safe(()=>startAsr());
$('asr-retry').onclick=safe(()=>startAsr(asrRetrySources()));
$('apply-asr').onclick=safe(()=>{
 writable();if(batch?.pending||[...currentAsrJobs().values()].some(j=>['queued','running'].includes(j.status)))throw Error('字幕尚未识别完成');
 const sources=usableAsrAssets(),rows=sourceCaptions(project.clips,sources);if(!rows.length)throw Error('当前剪辑范围内没有识别文字，请检查原声或手动导入字幕');
 const partial=asrRetrySources().length>0;
 const apply=()=>{edit(()=>project.subtitles=rows,{captionSources:sources});batch=null;asrApplied=rows.length;renderCaptionWorkflow();toast(`字幕已应用，共 ${rows.length} 条。请逐句试听和校对，再导出成片。`);};
 if(project.subtitles.length||project.caption_memory?.length||partial)confirmAction('应用 AI 字幕',(partial?'本次仅应用已成功素材的结果，未成功素材对应的区间可能没有字幕。':'')+'将按当前剪辑顺序替换成片字幕，已有人工校对内容可通过撤销恢复。',apply);else apply();
});
$('show-jobs').onclick=safe(async()=>{await flush();location.href='/tasks';});
$('export').onclick=safe(async()=>{writable();await flush();const expired=project.clips.some(c=>!assets.some(a=>a.id===c.asset&&(!a.expires||a.expires>Date.now()/1000)));if(expired)throw Error('部分素材已到期或缺失，请移除后导出');const snapshot=clone(project);openDialog('导出成片',`<div class="export-summary" id="export-summary"><b>${esc(snapshot.name)}</b>${snapshot.clips.length} 个片段 · ${total(snapshot).toFixed(1)} 秒<br>${snapshot.aspect} · ${snapshot.resolution}p · MP4<br>${snapshot.burn_subtitles&&snapshot.subtitles.length?'包含画面字幕':'无字幕画面导出'} · ${snapshot.subtitles.length} 条字幕</div><p class="hint">导出后可下载视频，或继续发布到中台。限期素材的成片继承原到期时间。</p><label>成品格式<select id="export-format"><option value="export">MP4 视频（音频片段显示统一封面）</option><option value="audio_export">MP3 音频（仅声音，不包含画面与字幕）</option></select></label><div class="dialog-actions"><button id="confirm-export" class="primary">开始导出</button></div>`);$('export-format').onchange=()=>{const audio=$('export-format').value==='audio_export';$('export-summary').innerHTML=`<b>${esc(snapshot.name)}</b>${snapshot.clips.length} 个片段 · ${total(snapshot).toFixed(1)} 秒<br>${audio?'MP3 · 192 kbps · 仅声音':snapshot.aspect+' · '+snapshot.resolution+'p · MP4'}<br>${audio?'画面与字幕不包含在 MP3 中，可单独导出 SRT':snapshot.burn_subtitles&&snapshot.subtitles.length?'包含画面字幕':'无字幕画面导出'}`;};$('confirm-export').onclick=safe(async()=>{const b=$('confirm-export');b.disabled=true;try{const kind=$('export-format').value;if(kind==='audio_export'&&!snapshot.clips.some(c=>assets.find(a=>a.id===c.asset)?.audio))throw Error('时间轴没有可导出的声音');await submit({kind,project:snapshot},snapshot.name);openDialog('导出任务已提交','<p class="hint">导出将在后台继续处理，可在任务中心查看进度，完成后在成品库播放、编辑或发布。</p><div class="dialog-actions"><a class="button" href="/library">成品库</a><a class="button primary" href="/tasks">查看任务</a></div>');}finally{b.disabled=false;}});});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
document.addEventListener('keydown',e=>{if(scrub.isDragging())return;if(trimSession){if(e.key==='Escape'){e.preventDefault();cancelTrim();}return;}if(e.target.closest('input,textarea,select')||$('dialog').open)return;if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();$(e.shiftKey?'redo':'undo').click();}else if(e.code==='Space'){e.preventDefault();$('live-play').click();}else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();seek(live.time+(e.key==='ArrowLeft'?-.04:.04));}});
async function init(){config=await api('/config');[assets,projects]=await Promise.all([api('/assets'),api('/projects')]);let last;try{last=localStorage.getItem('zhiying-mvp-last');}catch{}const requested=new URLSearchParams(location.search).get('project');const saved=requested?await api('/projects/'+encodeURIComponent(requested)):projects.find(r=>r.id===last&&!advanced(r.project));if(saved)await loadProject(saved);render();await poll();pollTimer=setTimeout(pollLoop,1800);}
init().catch(e=>{toast('加载失败：'+e.message);$('save-state').textContent='服务连接失败，请刷新重试';});
