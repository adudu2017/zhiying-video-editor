"""Bounded FFmpeg rendering with immutable project snapshots and local file inputs."""
import json
import os
import re
import shutil
import subprocess
import time
import threading
from pathlib import Path
import av
from .domain import Project
from .store import asset, data_dir, job, update_job


def ffmpeg():
    configured=os.getenv('EDITOR_FFMPEG') or shutil.which('ffmpeg')
    if configured: return configured
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe(path):
    with av.open(str(path),options={'protocol_whitelist':'file,pipe'}) as container:
        video=next(iter(container.streams.video),None)
        audio=next(iter(container.streams.audio),None)
        duration=float(container.duration or 0)/av.time_base
        if not duration:
            duration=max((float(s.duration*s.time_base) for s in container.streams if s.duration and s.time_base),default=0)
        if not (video or audio) or not 0<duration<=18000:
            raise ValueError('仅支持有明确时长、最长 5 小时的视频或音频文件')
        w,h=(video.width,video.height) if video else (0,0)
        if w*h>16777216: raise ValueError('画面分辨率过高，请先压缩至 4K')
        return {'duration':duration,'width':w,'height':h,'video':int(video is not None),'audio':int(audio is not None)}


def run(args,cwd,jid=None,progress=(0,90),seconds=0,timeout=7200):
    cwd=Path(cwd); cwd.mkdir(parents=True,exist_ok=True)
    log=cwd/'ffmpeg.log'; stats=cwd/'progress.log'
    command=[ffmpeg(),'-hide_banner','-nostdin','-y','-threads','2','-filter_threads','2','-filter_complex_threads','2',
             '-progress',str(stats),'-nostats',*map(str,args)]
    with log.open('wb') as output:
        proc=subprocess.Popen(command,cwd=cwd,stdout=subprocess.DEVNULL,stderr=output,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        started=time.monotonic()
        try:
            while proc.poll() is None:
                if time.monotonic()-started>timeout: raise ValueError('媒体处理超过时限')
                if jid:
                    current=job(jid)
                    if current['status']=='cancelled': raise ValueError('任务已取消')
                    if current['expires'] and current['expires']<=time.time(): raise ValueError('素材已到期，停止处理')
                    if seconds and stats.exists():
                        matches=re.findall(r'out_time_us=(\d+)',stats.read_text(errors='ignore')[-20000:])
                        if matches:
                            fraction=min(1,int(matches[-1])/1000000/seconds)
                            update_job(jid,progress=int(progress[0]+fraction*(progress[1]-progress[0])))
                time.sleep(.15)
        except BaseException:
            proc.kill();proc.wait();raise
    if proc.returncode:
        # Diagnostics stay local, not reflected as arbitrary backend messages.
        raise ValueError('媒体处理失败；请检查文件兼容性，本地任务日志已保留')


def dimensions(project,preview=False):
    size=480 if preview else project.resolution
    if project.aspect=='16:9': return int(size*16/9)//2*2,size
    if project.aspect=='9:16': return size,int(size*16/9)//2*2
    return size,size


def validate_project(project,require_clips=True):
    if require_clips and not project.clips: raise ValueError('请先添加视频片段')
    if project.duration>18000: raise ValueError('成片不能超过 5 小时')
    assets={aid:asset(aid) for aid in project.asset_ids()}
    for clip in project.clips:
        a=assets[clip.asset]
        if not (a['video'] or a['audio']): raise ValueError('素材不包含可用画面或音频')
        if clip.end>a['duration']+.05: raise ValueError('片段超出源素材时长')
    for row in project.subtitles:
        if row.end>project.duration+.05: raise ValueError('字幕超出成片，请同步或调整字幕时间')
    clip_assets={c.id:assets[c.asset] for c in project.clips}
    anchor_ids=set()
    for row in project.caption_memory or []:
        if row.id in anchor_ids or row.clip_id not in clip_assets:
            raise ValueError('字幕源记录重复或引用了不存在的片段')
        anchor_ids.add(row.id)
        if row.end>clip_assets[row.clip_id]['duration']+.05:
            raise ValueError('字幕源记录超出原始素材时长')
    for overlay in project.overlays:
        a=assets[overlay.asset]
        if not a['video'] or overlay.source_start+overlay.duration>a['duration']+.05:
            raise ValueError('画中画片段超出源素材')
        if overlay.start+overlay.duration>project.duration+.05: raise ValueError('画中画超出成片')
    if project.music and (not assets[project.music.asset]['audio'] or project.music.start>=project.duration):
        raise ValueError('配乐必须有音轨且在成片结束前开始')
    for track in project.audio_tracks:
        source=assets[track.asset]
        if not source['audio'] or track.source_end>source['duration']+.05:raise ValueError('音轨裁剪范围超出源音频或素材没有声音')
    return assets


def mix_audio_tracks(project,assets,args,filters,input_index,work,jid,base='0:a'):
    """One bounded PCM input per layer; looping uses the trimmed source range."""
    labels=[f'[{base}]']
    for track in project.audio_tracks:
        length=min(track.duration,project.duration-track.start)
        if track.mute or length<=0:continue
        if track.loop:
            source=work/f'loop-{input_index}.wav'
            run(['-protocol_whitelist','file,pipe','-ss',track.source_start,'-t',track.source_end-track.source_start,'-i',assets[track.asset]['path'],'-vn','-ar','48000','-ac','2','-c:a','pcm_s16le',str(source)],work,jid)
            args+=['-stream_loop','-1','-i',str(source)]
        else:args+=['-protocol_whitelist','file,pipe','-ss',track.source_start,'-t',track.source_end-track.source_start,'-i',assets[track.asset]['path']]
        chain=['aresample=48000','aformat=channel_layouts=stereo','asetpts=PTS-STARTPTS']
        chain += [f'atrim=duration={length}',f'volume={track.volume}']
        for kind,fade in [('in',track.fade_in),('out',track.fade_out)]:
            fade=min(fade,length/2)
            if fade:chain.append(f'afade=t={kind}:st={0 if kind=="in" else length-fade}:d={fade}')
        chain.append(f'adelay={round(track.start*1000)}:all=1')
        label=f'layer{input_index}'
        filters.append(f'[{input_index}:a]'+','.join(chain)+f'[{label}]')
        labels.append(f'[{label}]');input_index+=1
    if len(labels)>1:
        filters.append(''.join(labels)+f'amix=inputs={len(labels)}:duration=first:normalize=0[layers]')
        return 'layers'
    return base


def tempo(speed):
    filters=[]
    while speed<.5: filters.append('atempo=0.5');speed/=.5
    while speed>2: filters.append('atempo=2');speed/=2
    return ','.join(filters+[f'atempo={speed}'])


def keyframe_expression(keys,field,clock):
    keys=sorted(keys,key=lambda k:k.time)
    expression=str(getattr(keys[-1],field))
    for left,right in reversed(list(zip(keys,keys[1:]))):
        a=getattr(left,field);b=getattr(right,field)
        value=f'({a}+({b-a})*({clock}-{left.time})/{right.time-left.time})'
        expression=f'if(lt({clock},{right.time}),{value},{expression})'
    return f'if(lt({clock},{keys[0].time}),{getattr(keys[0],field)},{expression})'


def fitted_rect(rect,clip,a,w,h):
    x,y,r,b=rect.x,rect.y,rect.x+rect.w,rect.y+rect.h
    sw,sh=a['width'],a['height']
    if clip.rotation==90:x,y,r,b=1-b,x,1-y,r;sw,sh=sh,sw
    elif clip.rotation==180:x,y,r,b=1-r,1-b,1-x,1-y
    elif clip.rotation==270:x,y,r,b=y,1-r,b,1-x;sw,sh=sh,sw
    scale=(max if clip.fit=='cover' else min)(w/sw,h/sh)
    ox=(w-sw*scale)/2;oy=(h-sh*scale)/2
    left=max(0,min(w,ox+x*sw*scale));top=max(0,min(h,oy+y*sh*scale))
    right=max(0,min(w,ox+r*sw*scale));bottom=max(0,min(h,oy+b*sh*scale))
    return left,top,right-left,bottom-top


def ass_time(t):
    centis=round(t*100);h,rest=divmod(centis,360000);m,rest=divmod(rest,6000);s,c=divmod(rest,100)
    return f'{h}:{m:02}:{s:02}.{c:02}'


def safe_ass(text):
    return text.replace('\\','＼').replace('{','（').replace('}','）').replace('\r','').replace('\n',r'\N')


def write_ass(project,path,w,h):
    size=round(project.subtitle_size*h/720)
    color='&H0000FFFF' if project.subtitle_color=='yellow' else '&H00FFFFFF'
    lines=['[Script Info]','ScriptType: v4.00+',f'PlayResX: {w}',f'PlayResY: {h}','WrapStyle: 0','',
           '[V4+ Styles]', 'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
           f'Style: Caption,Microsoft YaHei,{size},{color},&H000000FF,&H00151515,&H66000000,0,0,0,0,100,100,0,0,1,2,1,2,28,28,{round(h*.06)},1',
           f'Style: Title,Microsoft YaHei,{round(h*.055)},&H00FFFFFF,&H000000FF,&H00151515,&H66000000,-1,0,0,0,100,100,0,0,1,2,1,8,40,40,{round(h*.1)},1',
           f'Style: Watermark,Microsoft YaHei,{round(h*.027)},&H88FFFFFF,&H000000FF,&H55151515,&H66000000,0,0,0,0,100,100,0,0,1,1,0,9,20,20,20,1',
           '', '[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    rows=[(r.start,r.end,'Caption',r.text) for r in project.subtitles] if project.burn_subtitles else []
    if project.title: rows.append((0,min(project.title_duration,project.duration),'Title',project.title))
    if project.watermark: rows.append((0,project.duration,'Watermark',project.watermark))
    lines += [f'Dialogue: 0,{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{safe_ass(text)}' for start,end,style,text in rows]
    Path(path).write_text('\n'.join(lines),encoding='utf-8-sig')


def render(project,jid,preview=False):
    assets=validate_project(project);w,h=dimensions(project,preview)
    work=data_dir()/'work'/jid;work.mkdir(exist_ok=True)
    parts=[]
    for index,clip in enumerate(project.clips):
        update_job(jid,stage=f'处理片段 {index+1}/{len(project.clips)}')
        a=assets[clip.asset];d=clip.duration
        args=(['-loop','1','-framerate','25','-t',clip.end-clip.start,'-i',a['path']] if a.get('media_kind')=='image' else ['-protocol_whitelist','file,pipe','-ss',clip.start,'-t',clip.end-clip.start,'-i',a['path']])
        if not a['audio']: args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        vf=[f'setpts=(PTS-STARTPTS)/{clip.speed}']
        vf+= {0:[],90:['transpose=1'],180:['hflip','vflip'],270:['transpose=2']}[clip.rotation]
        if clip.fit=='cover': vf += [f'scale={w}:{h}:force_original_aspect_ratio=increase',f'crop={w}:{h}']
        else: vf += [f'scale={w}:{h}:force_original_aspect_ratio=decrease',f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x11151d']
        vf += ['setsar=1','fps=25',f'eq=brightness={clip.brightness}:contrast={clip.contrast}:saturation={clip.saturation}']
        fade=min(clip.fade,d/2)
        for redaction in clip.redactions:
            if not redaction.rect: continue
            x,y,bw,bh=fitted_rect(redaction.rect,clip,a,w,h)
            if bw<1 or bh<1: continue
            s=max(0,(redaction.start-clip.start)/clip.speed);e=min(d,(redaction.end-clip.start)/clip.speed)
            if e>s:vf.append(f"drawbox=x={x}:y={y}:w={bw}:h={bh}:color=black:t=fill:enable='between(t,{s},{e})'")
        video_input=0
        if not a['video']:
            # Audio is edited on the same primary timeline, with a consistent cover.
            args+=['-loop','1','-framerate','25','-i',str(Path(__file__).parent/'static/audio-cover.png')]
            video_input=1
        filters=[f'[{video_input}:v]'+','.join(vf)+'[base]']
        if clip.blur:
            r=clip.blur;bw=max(2,int(r.w*w)//2*2);bh=max(2,int(r.h*h)//2*2);x=min(w-bw,int(r.x*w));y=min(h-bh,int(r.y*h))
            filters += [f'[base]split[clean][area]',f'[area]crop={bw}:{bh}:{x}:{y},boxblur={min(12,bw//4,bh//4)}:2[blur]',f'[clean][blur]overlay={x}:{y}[v]']
        else: filters += ['[base]null[v]']
        tail=[]
        if clip.keyframes:
            clock=f'(on/25*{clip.speed}+{clip.start})'
            z=keyframe_expression(clip.keyframes,'zoom',clock);cx=keyframe_expression(clip.keyframes,'x',clock);cy=keyframe_expression(clip.keyframes,'y',clock)
            tail.append(f"zoompan=z='{z}':x='max(0,min(iw-iw/zoom,iw*({cx})-iw/zoom/2))':y='max(0,min(ih-ih/zoom,ih*({cy})-ih/zoom/2))':d=1:s={w}x{h}:fps=25")
        if fade:tail += [f'fade=t=in:d={fade}',f'fade=t=out:st={d-fade}:d={fade}']
        filters.append('[v]'+(','.join(tail) if tail else 'null')+'[vout]')
        af=[tempo(clip.speed),'aresample=48000','aformat=channel_layouts=stereo',f'volume={0 if clip.mute else clip.volume}']
        for redaction in clip.redactions:
            s=max(0,(redaction.start-clip.start)/clip.speed);e=min(d,(redaction.end-clip.start)/clip.speed)
            if redaction.mute and e>s:af.append(f"volume=0:enable='between(t,{s},{e})'")
        if clip.denoise: af+=['afftdn=nf=-25']
        if fade: af += [f'afade=t=in:d={fade}',f'afade=t=out:st={d-fade}:d={fade}']
        af += [f'apad=whole_dur={d}',f'atrim=duration={d}','asetpts=PTS-STARTPTS']
        filters += [f'[{0 if a["audio"] else 1}:a]'+','.join(af)+'[a]']
        part=f'part-{index:03}.mp4';parts.append(part)
        args += ['-filter_complex',';'.join(filters),'-map','[vout]','-map','[a]','-t',d,
                 '-c:v','libx264','-preset','veryfast','-crf','24' if preview else '20','-pix_fmt','yuv420p',
                 '-threads','2','-c:a','aac','-b:a','128k',part]
        run(args,work,jid,(index/len(project.clips)*65,(index+1)/len(project.clips)*65),d)
    (work/'parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts),encoding='ascii')
    update_job(jid,stage='合成视频与音轨',progress=65)
    run(['-f','concat','-safe','1','-i','parts.txt','-c','copy','joined.mp4'],work,jid,(65,70),project.duration)
    write_ass(project,work/'captions.ass',w,h)
    args=['-i','joined.mp4'];filters=[];v='0:v';a='0:a';input_index=1
    for overlay in project.overlays:
        oa=assets[overlay.asset]
        args+=(['-loop','1','-framerate','25','-t',overlay.duration,'-i',oa['path']] if oa.get('media_kind')=='image' else ['-protocol_whitelist','file,pipe','-ss',overlay.source_start,'-t',overlay.duration,'-i',oa['path']])
        width=max(2,int(overlay.width*w)//2*2)
        filters.append(f'[{input_index}:v]scale={width}:-2,setpts=PTS-STARTPTS+{overlay.start}/TB[ov{input_index}]')
        filters.append(f'[{v}][ov{input_index}]overlay=x={int(w*overlay.x)}:y={int(h*overlay.y)}:eof_action=pass:enable=\'between(t,{overlay.start},{overlay.start+overlay.duration})\'[v{input_index}]')
        v=f'v{input_index}';input_index+=1
    if project.music:
        m=project.music
        if m.loop: args+=['-stream_loop','-1']
        args+=['-protocol_whitelist','file,pipe','-i',assets[m.asset]['path']]
        length=project.duration-m.start;fade=min(m.fade,length/2)
        filters.append(f'[{input_index}:a]atrim=duration={length},asetpts=PTS-STARTPTS,volume={m.volume},afade=t=in:d={fade},afade=t=out:st={length-fade}:d={fade},adelay={round(m.start*1000)}|{round(m.start*1000)}[music]')
        filters.append('[0:a][music]amix=inputs=2:duration=first:normalize=0[mix]');a='mix'
        input_index+=1
    a=mix_audio_tracks(project,assets,args,filters,input_index,work,jid,a)
    filters.append(f'[{a}]'+('loudnorm=I=-16:TP=-1.5:LRA=11,' if project.normalize_audio else '')+'alimiter=limit=0.95:level=0[aout]')
    filters.append(f'[{v}]subtitles=captions.ass[vout]')
    target=data_dir()/'renders'/f'{jid}.mp4'
    args+=['-filter_complex',';'.join(filters),'-map','[vout]','-map','[aout]','-t',project.duration,
           '-c:v','libx264','-preset','veryfast','-crf','24' if preview else '20','-threads','2',
           '-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-b:a','128k','-movflags','+faststart',str(target)]
    update_job(jid,stage='叠加字幕并生成成片',progress=70)
    run(args,work,jid,(70,98),project.duration)
    meta=probe(target)
    if abs(meta['duration']-project.duration)>.25: raise ValueError('导出时长校验未通过')
    for filename in [*parts,'joined.mp4']:
        (work/filename).unlink(missing_ok=True)
    for path in work.glob('loop-*.wav'):path.unlink()
    return {'url':f'/api/jobs/{jid}/media','duration':meta['duration'],'width':meta['width'],'height':meta['height'],'size':target.stat().st_size}


def render_audio(project,jid):
    """Render the edited primary audio track directly, without encoding video."""
    assets=validate_project(project)
    if project.music or project.overlays: raise ValueError('音频导出仅支持基础剪辑项目')
    if not any(a['audio'] for a in assets.values()):raise ValueError('时间轴没有可导出的音频')
    work=data_dir()/'work'/jid;work.mkdir(exist_ok=True);parts=[]
    for index,clip in enumerate(project.clips):
        a=assets[clip.asset];d=clip.duration
        args=(['-protocol_whitelist','file,pipe','-ss',clip.start,'-t',clip.end-clip.start,'-i',a['path']]
              if a['audio'] else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo'])
        af=[tempo(clip.speed),'aresample=48000','aformat=channel_layouts=stereo',f'volume={0 if clip.mute else clip.volume}']
        for r in clip.redactions:
            s=max(0,(r.start-clip.start)/clip.speed);e=min(d,(r.end-clip.start)/clip.speed)
            if r.mute and e>s:af.append(f"volume=0:enable='between(t,{s},{e})'")
        if clip.denoise:af.append('afftdn=nf=-25')
        fade=min(clip.fade,d/2)
        if fade:af += [f'afade=t=in:d={fade}',f'afade=t=out:st={d-fade}:d={fade}']
        af += [f'apad=whole_dur={d}',f'atrim=duration={d}','asetpts=PTS-STARTPTS']
        part=f'audio-{index:03}.wav';parts.append(part)
        update_job(jid,stage=f'处理音频片段 {index+1}/{len(project.clips)}')
        run([*args,'-vn','-af',','.join(af),'-t',d,'-c:a','pcm_s16le',part],work,jid,(index/len(project.clips)*80,(index+1)/len(project.clips)*80),d)
    (work/'audio-parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts),encoding='ascii')
    target=data_dir()/'renders'/f'{jid}.mp3'
    af=('loudnorm=I=-16:TP=-1.5:LRA=11,' if project.normalize_audio else '')+'alimiter=limit=0.95:level=0'
    update_job(jid,stage='生成 MP3 成品',progress=80)
    args=['-f','concat','-safe','1','-i','audio-parts.txt'];filters=[]
    mixed=mix_audio_tracks(project,assets,args,filters,1,work,jid)
    filters.append(f'[{mixed}]'+af+'[audioout]')
    run([*args,'-filter_complex',';'.join(filters),'-map','[audioout]','-t',project.duration,'-c:a','libmp3lame','-b:a','192k',str(target)],work,jid,(80,98),project.duration)
    meta=probe(target)
    if abs(meta['duration']-project.duration)>.25:raise ValueError('导出时长校验未通过')
    for part in parts:(work/part).unlink(missing_ok=True)
    for path in work.glob('loop-*.wav'):path.unlink()
    return {'url':f'/api/jobs/{jid}/media','format':'mp3','duration':meta['duration'],'width':0,'height':0,'size':target.stat().st_size}


COVER_LOCK=threading.Lock()


def cover_image(source,target,start=0,end=None):
    """Bounded representative-frame sampling, never an unbounded video scan."""
    from PIL import Image, ImageOps, ImageStat, ImageDraw
    target=Path(target)
    with COVER_LOCK:
        if target.is_file():return target
        picture=None;deadline=time.monotonic()+5
        with av.open(str(source),options={'protocol_whitelist':'file,pipe'}) as container:
            stream=container.streams.video[0]
            length=float(stream.duration*stream.time_base) if stream.duration else float(container.duration or 0)/av.time_base
            stop=min(length,end if end is not None else length)
            if not 0<=start<stop:raise ValueError('封面时间范围无效')
            span=stop-start
            # Prefer the beginning; later samples recover long black intros.
            offsets=sorted(set(min(span*.98,t) for t in (0,.5,1,2,3,5,10,20,span*.25,span*.5,span*.75)))
            origin=float((stream.start_time or 0)*stream.time_base)
            for offset in offsets:
                if time.monotonic()>deadline:break
                at=start+offset
                container.seek(int((origin+at)/stream.time_base),stream=stream,backward=True)
                candidate=None
                for n,frame in enumerate(container.decode(stream)):
                    if n>=180 or time.monotonic()>deadline:break
                    stamp=float(frame.time or 0)-origin
                    if stamp>=stop:break
                    if stamp+.001<at:continue
                    candidate=frame.to_image().convert('RGB');break
                if candidate is None:continue
                small=candidate.resize((96,54)).convert('L');stats=ImageStat.Stat(small)
                bright=sum(small.histogram()[41:])/(96*54)
                if stats.mean[0]>24 or (stats.stddev[0]>8 and bright>.01):
                    picture=ImageOps.pad(candidate,(480,270),color='#f5f6fa');break
        if picture is None:
            # A black-only video is valid media; show a visible placeholder.
            picture=Image.new('RGB',(480,270),'#e9edf4');draw=ImageDraw.Draw(picture)
            draw.rounded_rectangle((190,85,290,185),radius=18,fill='#c8152d')
            draw.polygon([(228,110),(228,160),(263,135)],fill='white')
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=target.with_name(target.stem+f'-{time.time_ns()}.tmp')
        try:
            picture.save(temp,format='JPEG',quality=85)
            os.replace(temp,target)
        finally:temp.unlink(missing_ok=True)
    return target


def detect_silence(a,jid):
    work=data_dir()/'work'/jid
    run(['-protocol_whitelist','file,pipe','-i',a['path'],'-vn','-af','silencedetect=noise=-35dB:d=0.6','-f','null','-'],work,jid,(0,98),a['duration'])
    log=(work/'ffmpeg.log').read_text(errors='ignore')
    intervals=[];start=None
    for match in re.finditer(r'silence_(start|end):\s*([\d.]+)',log):
        kind,number=match.groups()
        if kind=='start': start=float(number)
        elif start is not None:
            intervals.append({'start':start,'end':min(float(number),a['duration'])});start=None
    if start is not None: intervals.append({'start':start,'end':a['duration']})
    return {'asset':a['id'],'silences':intervals,'method':'本地音频能量规则（-35 dBFS，至少 0.6 秒），请试听确认'}
