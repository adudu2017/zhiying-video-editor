import {Input, BlobSource, ALL_FORMATS, Output, Mp4OutputFormat, StreamTarget, Conversion, Quality} from 'mediabunny';
import {MP4Clip, Combinator, OffscreenSprite} from '@webav/av-cliper';

const W=1280,H=720,FPS=25,START=.37;
const configs=[];
for(const name of ['VideoEncoder','VideoDecoder','AudioEncoder']) {
  const proto=globalThis[name]?.prototype;
  if(!proto) continue;
  const original=proto.configure;
  proto.configure=function(config){
    const safe={...config};delete safe.description;
    const text=JSON.stringify({name,...safe});if(!configs.includes(text))configs.push(text);
    return original.call(this,config);
  };
}
function caption(ctx,t,duration){
  const n=Math.min(3,Math.max(1,Math.floor((t+1e-6)/(duration/3))+1));
  ctx.save();ctx.font='30px "Microsoft YaHei"';ctx.textAlign='center';ctx.textBaseline='bottom';
  ctx.lineWidth=4;ctx.strokeStyle='#151515';ctx.fillStyle='white';
  const text=`知映字幕验证 · 第 ${n} 段 · MIT 公开课程`;
  ctx.strokeText(text,W/2,H-43);ctx.fillText(text,W/2,H-43);ctx.restore();
}
function renderFrame(ctx,image,sw,sh,t,duration){
  const scale=Math.min(W/sw,H/sh),w=sw*scale,h=sh*scale;
  ctx.fillStyle='#11151d';ctx.fillRect(0,0,W,H);
  ctx.drawImage(image,(W-w)/2,(H-h)/2,w,h);caption(ctx,t,duration);
}
window.runBench=async ({engine,duration,name,mode='software'})=>{
  const file=document.querySelector('input').files[0];if(!file)throw Error('Input file required');
  await document.fonts.load('30px "Microsoft YaHei"');
  const started=performance.now();configs.length=0;window.benchProgress=0;
  const hw=mode==='software'?'prefer-software':'no-preference';
  const root=await navigator.storage.getDirectory();
  const handle=await root.getFileHandle(`${name}.mp4`,{create:true});
  const writable=await handle.createWritable();
  let frames=0;
  if(engine==='mediabunny'){
    const input=new Input({source:new BlobSource(file),formats:ALL_FORMATS});
    const canvas=new OffscreenCanvas(W,H),ctx=canvas.getContext('2d',{alpha:false});
    const output=new Output({format:new Mp4OutputFormat({fastStart:'fragmented'}),target:new StreamTarget(writable,{chunked:true,chunkSize:1024*1024})});
    const conversion=await Conversion.init({input,output,tracks:'primary',copy:false,trim:{start:START,end:START+duration},
      video:{codec:'avc',width:W,height:H,fit:'contain',frameRate:FPS,quality:new Quality({bitrate:2e6}),forceTranscode:true,hardwareAcceleration:hw,
        processedWidth:W,processedHeight:H,process(sample){
          const scale=Math.min(W/sample.displayWidth,H/sample.displayHeight),w=sample.displayWidth*scale,h=sample.displayHeight*scale;
          ctx.fillStyle='#11151d';ctx.fillRect(0,0,W,H);sample.draw(ctx,(W-w)/2,(H-h)/2,w,h);
          // Conversion already maps processed samples to output time after trim.
          caption(ctx,sample.timestamp,duration);frames++;return canvas;
        }},
      audio:{codec:'aac',sampleRate:48000,numberOfChannels:2,quality:new Quality({bitrate:128000}),forceTranscode:true}});
    if(!conversion.isValid||conversion.discardedTracks.length)throw Error(JSON.stringify(conversion.discardedTracks));
    conversion.onProgress=p=>{window.benchProgress=p;};
    try{await conversion.execute();}finally{input.dispose();}
  } else {
    const source=new MP4Clip(file.stream(),{__unsafe_hardwareAcceleration__:hw});await source.ready;
    const [before,clip]=await source.split(START*1e6);before.destroy();source.destroy();
    const canvas=new OffscreenCanvas(W,H),ctx=canvas.getContext('2d',{alpha:false});
    clip.tickInterceptor=async(t,ret)=>{
      if(ret.video){const v=ret.video;renderFrame(ctx,v,v.displayWidth,v.displayHeight,t/1e6,duration);
        const frame=new VideoFrame(canvas,{timestamp:Math.round(t)});v.close();frames++;return {...ret,video:frame};}
      return ret;
    };
    const sprite=new OffscreenSprite(clip);await sprite.ready;
    sprite.rect.x=0;sprite.rect.y=0;sprite.rect.w=W;sprite.rect.h=H;sprite.time={offset:0,duration:duration*1e6};
    const com=new Combinator({width:W,height:H,fps:FPS,bitrate:2e6,bgColor:'#11151d',__unsafe_hardwareAcceleration__:hw});
    com.on('OutputProgress',p=>{window.benchProgress=p;});
    await com.addSprite(sprite,{main:true});
    try{await com.output({maxTime:duration*1e6}).pipeTo(writable);}finally{com.destroy();sprite.destroy();clip.destroy();}
  }
  const seconds=(performance.now()-started)/1000;
  const saved=await handle.getFile();
  window.benchDownload=async()=>{
    for(let offset=0;offset<saved.size;offset+=8*1024*1024){
      const response=await fetch(`/save?name=${encodeURIComponent(name)}&offset=${offset}`,{method:'POST',body:await saved.slice(offset,offset+8*1024*1024).arrayBuffer()});
      if(!response.ok)throw Error('Verification copy failed');
    }
  };
  return {engine,duration,name,mode,adapter_version:'1.1-caption-output-time',seconds,output_bytes:saved.size,processed_frames:frames,configs:configs.map(JSON.parse),
    output:'OPFS streaming; download/copy for verification excluded',input_bytes:file.size,browser:navigator.userAgent,hardwareConcurrency:navigator.hardwareConcurrency};
};
