import {duration,total} from './core.js';
export function interpolate(keys=[],t){
 const k=[...keys].sort((a,b)=>a.time-b.time);if(!k.length)return {zoom:1,x:.5,y:.5};if(t<=k[0].time)return k[0];
 for(let i=1;i<k.length;i++)if(t<k[i].time){const a=k[i-1],b=k[i],f=(t-a.time)/(b.time-a.time);return Object.fromEntries(['zoom','x','y'].map(n=>[n,a[n]+(b[n]-a[n])*f]));}return k.at(-1);
}
export function fittedRect(r,c,a,w,h){
 let {x,y}=r,right=x+r.w,bottom=y+r.h,sw=a.width,sh=a.height;
 if(c.rotation===90){[x,y,right,bottom]=[1-bottom,x,1-y,right];[sw,sh]=[sh,sw];}
 else if(c.rotation===180)[x,y,right,bottom]=[1-right,1-bottom,1-x,1-y];
 else if(c.rotation===270){[x,y,right,bottom]=[y,1-right,bottom,1-x];[sw,sh]=[sh,sw];}
 const s=(c.fit==='cover'?Math.max:Math.min)(w/sw,h/sh),ox=(w-sw*s)/2,oy=(h-sh*s)/2;
 const l=Math.max(0,Math.min(w,ox+x*sw*s)),top=Math.max(0,Math.min(h,oy+y*sh*s));
 return [l,top,Math.max(0,Math.min(w,ox+right*sw*s)-l),Math.max(0,Math.min(h,oy+bottom*sh*s)-top)];
}
export class LivePreview{
 constructor(canvas,state,onTime,onError,controls){this.controls=controls;this.disposed=false;this.canvas=canvas;this.ctx=canvas.getContext('2d');this.state=state;this.onTime=onTime;this.onError=onError;this.cache=new Map();this.time=0;this.playing=false;this.enabled=true;this.last=0;this.scratch=document.createElement('canvas');this.buffer=document.createElement('canvas');this.frame=this.frame.bind(this);this.raf=requestAnimationFrame(this.frame);}
 enable(){if(this.controls){this.enabled=true;this.refresh();return;}this.enabled=true;this.canvas.hidden=false;document.getElementById('player').hidden=true;document.getElementById('player').pause();document.getElementById('preview-kind').textContent='实时合成预览';document.getElementById('preview-note').textContent='画面实时合成；降噪、响度统一与精确字体排版以生成预览/正式导出为准。';this.refresh();}
 disable(){if(this.controls){this.pause();this.enabled=false;return;}this.pause();this.enabled=false;this.canvas.hidden=true;document.getElementById('player').hidden=false;}
 pause(){this.playing=false;for(const m of this.cache.values())if(m.tagName!=='IMG')m.pause();if(this.controls)this.controls.onPlaying(false);else document.getElementById('live-play').textContent='▶ 播放';}
 seek(t){this.time=Math.max(0,Math.min(total(this.state().project),Math.round(t*25)/25));this.last=0;this.draw();this.onTime(this.time);}
 toggle(){this.enable();if(this.playing)this.pause();else{if(this.time>=total(this.state().project))this.seek(0);this.playing=true;this.last=0;if(this.controls)this.controls.onPlaying(true);else document.getElementById('live-play').textContent='Ⅱ 暂停';}}
 refresh(){if(this.enabled){if(!this.controls){this.canvas.hidden=false;document.getElementById('player').hidden=true;}this.time=Math.min(this.time,total(this.state().project));this.draw();}}
 media(a,key,t,speed=1,volume=0){
  const id=key+':'+a.id;let m=this.cache.get(id);
  const source=a.preview_url||`/api/assets/${a.id}/media`;
  if(m&&m.getAttribute('src')!==source){m.removeAttribute('src');if(m.tagName!=='IMG')m.load();this.cache.delete(id);m=null;}
  if(!m){m=document.createElement(a.media_kind==='image'?'img':a.video?'video':'audio');m.crossOrigin='anonymous';if(m.tagName!=='IMG'){m.preload='auto';m.playsInline=true;}m.src=source;m.onerror=()=>this.onError('实时预览无法解码素材，请检查文件格式');this.cache.set(id,m);}
  this.active.add(id);
  if(m.tagName==='IMG'){if(!m.complete)this.buffering=true;return m.complete&&m.naturalWidth?m:null;}
  m.playbackRate=speed;m.volume=Math.min(1,Math.max(0,volume));
  if(m.readyState>=1&&Math.abs(m.currentTime-t)>(this.playing?.25:.018)&&!m.seeking)m.currentTime=Math.max(0,t);
  if(this.playing&&m.paused)m.play().catch(()=>{});else if(!this.playing&&!m.paused)m.pause();
  if(m.readyState<2||m.seeking){this.buffering=true;return m.readyState>=2?m:null;}return m;
 }
 frame(now){if(this.disposed)return;if(this.enabled&&this.ctx){const dt=this.last?Math.min(.1,(now-this.last)/1000):0;if(this.playing&&!this.buffering)this.time+=dt;const end=total(this.state().project);if(this.time>=end){this.time=end;this.pause();}this.last=now;this.draw();this.onTime(this.time);}this.raf=requestAnimationFrame(this.frame);}
 dispose(){this.disposed=true;cancelAnimationFrame(this.raf);this.pause();for(const m of this.cache.values()){m.removeAttribute('src');if(m.tagName!=='IMG')m.load();}this.cache.clear();}
 draw(){
  if(!this.ctx||!this.enabled)return;const {project:p,assets}=this.state(),[w,h]=p.aspect==='9:16'?[540,960]:p.aspect==='1:1'?[720,720]:[960,540];
  // Each canvas has its own backing store. The visible canvas may already have
  // the target dimensions in HTML while offscreen canvases still default to
  // 300x150; checking only the visible canvas clips the first composition.
  for(const surface of [this.canvas,this.scratch,this.buffer]){
   if(surface.width!==w)surface.width=w;
   if(surface.height!==h)surface.height=h;
  }
  const ctx=this.ctx,s=this.scratch.getContext('2d'),b=this.buffer.getContext('2d');ctx.fillStyle='#11151d';ctx.fillRect(0,0,w,h);this.active=new Set();this.buffering=false;
  let at=0,c;for(const clip of p.clips){if(this.time<at+duration(clip)||clip===p.clips.at(-1)){c=clip;break;}at+=duration(clip);}
  if(c){const a=assets.find(a=>a.id===c.asset);if(a){const t=Math.min(c.end-.001,c.start+(this.time-at)*c.speed),d=duration(c),local=this.time-at,fade=Math.min(c.fade,d/2),alpha=fade?Math.max(0,Math.min(1,local/fade,(d-local)/fade)):1;
    const muted=c.mute||(c.redactions||[]).some(r=>r.mute&&t>=r.start&&t<=r.end);let m=this.media(a,'main',t,c.speed,muted?0:c.volume*alpha);
    let visual=a;
    if(!a.video&&a.media_kind!=='image'){
      visual={...a,media_kind:'image',width:1280,height:720,preview_url:'/static/audio-cover.png'};
      m=this.media(visual,'audio-cover',0);
    }
    s.fillStyle='#11151d';s.fillRect(0,0,w,h);
    if(m){s.save();s.translate(w/2,h/2);s.rotate(c.rotation*Math.PI/180);const rotated=c.rotation%180!==0,sw=rotated?visual.height:visual.width,sh=rotated?visual.width:visual.height,scale=(c.fit==='cover'?Math.max:Math.min)(w/sw,h/sh);s.filter=`brightness(${1+c.brightness}) contrast(${c.contrast}) saturate(${c.saturation})`;s.drawImage(m,-visual.width*scale/2,-visual.height*scale/2,visual.width*scale,visual.height*scale);s.restore();}
    for(const r of c.redactions||[])if(r.rect&&t>=r.start&&t<=r.end){s.fillStyle='#000';s.fillRect(...fittedRect(r.rect,c,a,w,h));}
    if(c.blur){const r=c.blur,x=r.x*w,y=r.y*h,rw=r.w*w,rh=r.h*h;b.clearRect(0,0,w,h);b.drawImage(this.scratch,0,0);s.save();s.beginPath();s.rect(x,y,rw,rh);s.clip();s.filter='blur(12px)';s.drawImage(this.buffer,0,0);s.restore();}
    const k=interpolate(c.keyframes,t),cw=w/k.zoom,ch=h/k.zoom,x=Math.max(0,Math.min(w-cw,w*k.x-cw/2)),y=Math.max(0,Math.min(h-ch,h*k.y-ch/2));ctx.globalAlpha=alpha;ctx.drawImage(this.scratch,x,y,cw,ch,0,0,w,h);ctx.globalAlpha=1;
  }}
  p.overlays.forEach((o,i)=>{if(this.time<o.start||this.time>=o.start+o.duration)return;const a=assets.find(a=>a.id===o.asset);if(!a)return;const m=this.media(a,'overlay'+i,o.source_start+this.time-o.start);if(m)ctx.drawImage(m,o.x*w,o.y*h,o.width*w,o.width*w*a.height/a.width);});
  if(p.music&&this.time>=p.music.start){const m=p.music,a=assets.find(a=>a.id===m.asset);if(a){const t=this.time-m.start,len=total(p)-m.start,fade=Math.min(m.fade,len/2),v=fade?Math.max(0,Math.min(1,t/fade,(len-t)/fade)):1;if(m.loop||t<a.duration)this.media(a,'music',m.loop?t%a.duration:t,1,m.volume*v);}}
  for(const track of p.audio_tracks||[]){
   const a=assets.find(a=>a.id===track.asset),t=this.time-track.start,len=Math.min(track.duration,total(p)-track.start);
   if(!a||track.mute||t<0||t>=len)continue;
   const span=track.source_end-track.source_start,fi=Math.min(track.fade_in,len/2),fo=Math.min(track.fade_out,len/2);
   const gain=(fi?Math.min(1,t/fi):1)*(fo?Math.min(1,(len-t)/fo):1);
   this.media(a,'layer-'+track.id,track.source_start+(track.loop?t%span:t),1,track.volume*gain);
  }
  const text=(value,y,size,color='white',align='center')=>{ctx.font=`${size}px "Microsoft YaHei",sans-serif`;ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=color;ctx.strokeStyle='#11151d';ctx.lineWidth=3;const lines=[];for(const para of value.split('\n')){let line='';for(const char of para){if(ctx.measureText(line+char).width>w-60){lines.push(line);line=char;}else line+=char;}lines.push(line);}lines.forEach((line,i)=>{const x=align==='right'?w-20:w/2,yy=y+(i-(lines.length-1)/2)*size*1.25;ctx.strokeText(line,x,yy);ctx.fillText(line,x,yy);});};
  if(p.title&&this.time<p.title_duration)text(p.title,h*.13,h*.055);
  if(p.watermark)text(p.watermark,25,h*.027,'#ffffffaa','right');
  if(p.burn_subtitles)for(const r of p.subtitles)if(this.time>=r.start&&this.time<r.end)text(r.text,h*.91,p.subtitle_size*h/720,p.subtitle_color);
  for(const [key,m] of this.cache)if(!this.active.has(key)){if(m.tagName!=='IMG')m.pause();if(this.cache.size>16){m.removeAttribute('src');if(m.tagName!=='IMG')m.load();this.cache.delete(key);}}
 }
}
