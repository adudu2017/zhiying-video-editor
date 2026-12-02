export const clone=x=>JSON.parse(JSON.stringify(x));
export const uid=()=>globalThis.crypto?.randomUUID?.().replaceAll('-','')||Math.random().toString(36).slice(2);
export const emptyProject=()=>({name:'未命名培训视频',clips:[],subtitles:[],caption_memory:null,overlays:[],music:null,audio_tracks:[],aspect:'16:9',resolution:720,title:'',title_duration:4,watermark:'知映 · 企业培训',subtitle_size:30,subtitle_color:'white',burn_subtitles:true,normalize_audio:false});
export const makeClip=(a,start=0,end=(a.media_kind==='image'?5:a.duration))=>({id:uid(),asset:a.id,start,end,speed:1,volume:1,rotation:0,fit:'contain',fade:0,brightness:0,contrast:1,saturation:1,denoise:false,mute:false,blur:null,keyframes:[],redactions:[],locked:false});
export const duration=c=>(c.end-c.start)/c.speed;
// Edge dragging changes the source interval, never the playback speed.
export function trimBounds(clip,asset,edge,delta){
 const frame=1/25,min=.1;
 const quantize=value=>Math.round(value/frame)*frame;
 if(edge==='start')return {start:Math.max(0,Math.min(clip.end-min,quantize(clip.start+delta*clip.speed))),end:clip.end};
 return {start:clip.start,end:Math.max(clip.start+min,Math.min(asset.duration,quantize(clip.end+delta*clip.speed)))};
}
export const total=p=>p.clips.reduce((n,c)=>n+duration(c),0);
export const fmt=t=>{t=Math.max(0,Number(t)||0);const h=Math.floor(t/3600),m=Math.floor(t/60)%60,s=Math.floor(t)%60;return (h?h+':':'')+String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');};
export function parseSubtitles(text){
 text=text.replace(/^\uFEFF/,'').replaceAll('\r','').trim();let rows;
 if(text.startsWith('[')||text.startsWith('{')){const data=JSON.parse(text);rows=(Array.isArray(data)?data:data.segments).map(r=>({start:r.start??r.start_ms/1000,end:r.end??r.end_ms/1000,text:r.text}));}
 else{const stamp=s=>{const m=s.trim().match(/^(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})$/);if(!m)throw Error('字幕时间格式无效');return Number(m[1]||0)*3600+Number(m[2])*60+Number(m[3])+Number(m[4])/1000;};rows=[];for(const block of text.split(/\n\s*\n/)){const lines=block.split('\n'),index=lines.findIndex(s=>s.includes('-->'));if(index<0)continue;const [start,end]=lines[index].split('-->').map(s=>s.trim().split(/\s+/)[0]);rows.push({start:stamp(start),end:stamp(end),text:lines.slice(index+1).join('\n').replace(/<[^>]*>/g,'').trim()});}}
 if(!rows?.length||rows.some(r=>!Number.isFinite(r.start)||!Number.isFinite(r.end)||r.start<0||r.end<=r.start||typeof r.text!=='string'||!r.text.trim()||r.text.length>1000))throw Error('字幕为空，或时间范围/文字不合法');return rows.sort((a,b)=>a.start-b.start);
}
export function sourceCaptions(clips,assets){let at=0;const rows=[];for(const c of clips){const a=assets.find(a=>a.id===c.asset);for(const r of a?.transcript||[]){const s=Math.max(c.start,r.start),e=Math.min(c.end,r.end);if(e>s)rows.push({start:at+(s-c.start)/c.speed,end:at+(e-c.start)/c.speed,text:r.text});}at+=duration(c);}return rows;}
export function retimeCaptions(oldClips,newClips,rows,assets=[],aliases={}){
 let offset=0;const old=new Map();for(const c of oldClips){old.set(c.id,{clip:c,at:offset});offset+=duration(c);}
 let at=0;const out=[];for(const c of newClips){const before=old.get(aliases[c.id]||c.id);if(before){const prev=before.clip;for(const r of rows){const s=Math.max(before.at,r.start),e=Math.min(before.at+duration(prev),r.end);if(e<=s)continue;const sourceStart=prev.start+(s-before.at)*prev.speed,sourceEnd=prev.start+(e-before.at)*prev.speed,ns=Math.max(c.start,sourceStart),ne=Math.min(c.end,sourceEnd);if(ne>ns)out.push({start:at+(ns-c.start)/c.speed,end:at+(ne-c.start)/c.speed,text:r.text});}}
 else{for(const r of sourceCaptions([c],assets))out.push({...r,start:r.start+at,end:r.end+at});}at+=duration(c);}return out.sort((a,b)=>a.start-b.start);
}
export function srt(rows){const stamp=t=>{let ms=Math.round(t*1000),h=Math.floor(ms/3600000);ms%=3600000;let m=Math.floor(ms/60000);ms%=60000;return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(Math.floor(ms/1000)).padStart(2,'0')},${String(ms%1000).padStart(3,'0')}`;};return rows.map((r,i)=>`${i+1}\n${stamp(r.start)} --> ${stamp(r.end)}\n${r.text}\n`).join('\n');}
export function sliceProject(p,start,end){
 const out=clone(p);out.caption_memory=null;out.clips=[];let at=0;for(const c of p.clips){const d=duration(c),s=Math.max(start,at),e=Math.min(end,at+d);if(e>s)out.clips.push({...c,id:uid(),start:c.start+(s-at)*c.speed,end:c.start+(e-at)*c.speed});at+=d;}
 out.subtitles=p.subtitles.filter(r=>r.end>start&&r.start<end).map(r=>({...r,start:Math.max(start,r.start)-start,end:Math.min(end,r.end)-start}));
 out.overlays=p.overlays.filter(o=>o.start+o.duration>start&&o.start<end).map(o=>{const s=Math.max(start,o.start),e=Math.min(end,o.start+o.duration);return {...o,start:s-start,source_start:o.source_start+s-o.start,duration:e-s};});
 if(out.music){if(out.music.start>=end)out.music=null;else out.music.start=Math.max(0,out.music.start-start);}
 return out;
}
export function keepOutsideSilence(length,silences,padding=.15){let at=0;const rows=[];for(const r of [...silences].sort((a,b)=>a.start-b.start)){const s=Math.max(at,r.start+padding),e=Math.min(length,r.end-padding);if(e<=s)continue;if(s-at>=.1)rows.push({start:at,end:s});at=e;}if(length-at>=.1)rows.push({start:at,end:length});return rows;}

// Keep source-time anchors separate from the currently visible/exported captions.
// Cropping changes only the projection; manual deletion removes the anchor too.
const captionEpsilon=1e-7;
function anchorRows(rows,clips){
 const out=[];
 for(const row of rows){let at=0,first=true;const group=uid();
  for(const c of clips){const start=Math.max(at,row.start),end=Math.min(at+duration(c),row.end);
   if(end-start>captionEpsilon){out.push({id:first&&row.id?row.id:uid(),group_id:group,clip_id:c.id,start:c.start+(start-at)*c.speed,end:c.start+(end-at)*c.speed,text:row.text});first=false;}at+=duration(c);
  }
 }return out;
}
function projectAnchors(p){
 let at=0;const parts=[],byClip=new Map();
 for(const a of p.caption_memory||[]){if(!byClip.has(a.clip_id))byClip.set(a.clip_id,[]);byClip.get(a.clip_id).push(a);}
 for(const c of p.clips){for(const a of byClip.get(c.id)||[]){const start=Math.max(c.start,a.start),end=Math.min(c.end,a.end);
   if(end-start>captionEpsilon)parts.push({id:a.id,group:a.group_id,start:at+(start-c.start)/c.speed,end:at+(end-c.start)/c.speed,text:a.text,members:[a.id]});
  }at+=duration(c);
 }
 parts.sort((a,b)=>a.start-b.start||a.end-b.end);const out=[];
 for(const row of parts){const prev=out.at(-1);if(prev&&prev.group===row.group&&prev.text===row.text&&Math.abs(prev.end-row.start)<captionEpsilon){prev.end=row.end;prev.members.push(...row.members);}else out.push(row);}
 return out;
}
function visibleCaptions(p){return projectAnchors(p).map(({id,start,end,text})=>({id,start,end,text}));}
export function initializeCaptionMemory(p){
 if(!Array.isArray(p.caption_memory)){p.caption_memory=anchorRows(p.subtitles,p.clips);p.subtitles=visibleCaptions(p);}
}
export function sourceCaptionMemory(clips,assets){
 const memory=[];for(const c of clips){const a=assets.find(a=>a.id===c.asset);for(const r of a?.transcript||[]){const start=Math.max(0,r.start),end=Math.min(a.duration,r.end);if(end>start)memory.push({id:uid(),group_id:uid(),clip_id:c.id,start,end,text:r.text});}}
 return memory;
}
export function retimeCaptionProject(before,after,assets=[],aliases={},preserveGroups=false){
 initializeCaptionMemory(before);const memory=[];
 for(const c of after.clips){const original=aliases[c.id]||c.id,exists=before.clips.some(c=>c.id===original);
  if(!exists){memory.push(...sourceCaptionMemory([c],assets));continue;}
  const groups=new Map();for(const a of before.caption_memory.filter(a=>a.clip_id===original)){
   if(original===c.id){memory.push(clone(a));continue;}
   if(!groups.has(a.group_id))groups.set(a.group_id,preserveGroups?a.group_id:uid());
   memory.push({...a,id:uid(),clip_id:c.id,group_id:groups.get(a.group_id)});
  }
 }
 after.caption_memory=memory;after.subtitles=visibleCaptions(after);
}
export function syncCaptionMemory(before,after,{reset=false,sources=null}={}){
 initializeCaptionMemory(before);
 if(sources){after.caption_memory=sourceCaptionMemory(after.clips,sources);after.subtitles=visibleCaptions(after);return;}
 if(reset){after.caption_memory=anchorRows(after.subtitles,after.clips);after.subtitles=visibleCaptions(after);return;}
 const projected=projectAnchors(before),old=new Map(projected.map(r=>[r.id,r])),ids=new Set(after.subtitles.map(r=>r.id));
 const removed=new Set(projected.filter(r=>!ids.has(r.id)).flatMap(r=>r.members));
 let memory=clone(before.caption_memory).filter(a=>!removed.has(a.id));
 for(const r of after.subtitles){const prev=old.get(r.id);
  if(!prev){memory.push(...anchorRows([r],after.clips));continue;}
  if(Math.abs(prev.start-r.start)<captionEpsilon&&Math.abs(prev.end-r.end)<captionEpsilon){if(r.text!==prev.text){for(const a of memory)if(prev.members.includes(a.id))a.text=r.text;}continue;}
  // Timing edits replace visible bounds, but preserve any unchanged cropped edge.
  const anchors=anchorRows([r],after.clips),first=before.caption_memory.find(a=>a.id===prev.members[0]),last=before.caption_memory.find(a=>a.id===prev.members.at(-1));
  if(anchors.length){if(Math.abs(prev.start-r.start)<captionEpsilon&&anchors[0].clip_id===first.clip_id)anchors[0].start=first.start;
   if(Math.abs(prev.end-r.end)<captionEpsilon&&anchors.at(-1).clip_id===last.clip_id)anchors.at(-1).end=last.end;
   anchors.forEach(a=>a.group_id=prev.group);
  }
  memory=memory.filter(a=>!prev.members.includes(a.id));memory.push(...anchors);
 }
 after.caption_memory=memory;after.subtitles=visibleCaptions(after);
}
