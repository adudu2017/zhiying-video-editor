"""Remove the smaller source caption layer, preserving the narrated caption and audio."""
import json,time,shutil
from pathlib import Path
import av,httpx
from . import make_walkthrough as video

def main():
    original=video.OUT/'walkthrough-build-natural'
    cleaned=video.OUT/'walkthrough-build-single-subtitles';cleaned.mkdir(exist_ok=True)
    source=video.OUT/'课件关键帧示例_无字幕.mp4'
    if not source.exists():
        report=json.loads((video.OUT/'验收结果.json').read_text('utf8'))
        with httpx.Client(base_url='http://127.0.0.1:5177',trust_env=False,timeout=120) as c:
            c.headers['X-Editor-Token']=c.get('/api/config').json()['token']
            p=next(row['project'] for row in c.get('/api/projects').json() if row['id']==report['walkthrough_project'])
            p['burn_subtitles']=False;p['name']='讲解视频素材 · 无源字幕'
            response=c.post('/api/jobs',json={'kind':'export','project':p});response.raise_for_status();jid=response.json()['id']
            for _ in range(240):
                j=next(row for row in c.get('/api/jobs').json() if row['id']==jid)
                if j['status']=='failed':raise RuntimeError(j['error'])
                if j['status']=='done':break
                time.sleep(.5)
            else:raise TimeoutError(jid)
            response=c.get(j['result']['url']);response.raise_for_status();source.write_bytes(response.content)
    video.WORK=cleaned;parts=[]
    for i,section in enumerate(video.sections):
        for name in (f'voice-{i:02}.wav',f'sub-{i:02}.ass'):shutil.copy2(original/name,cleaned/name)
        with av.open(str(cleaned/f'voice-{i:02}.wav')) as c:seconds=float(c.duration)/av.time_base
        bg=video.card(section,i)
        args=['-loop','1','-framerate','25','-i',bg.name,'-i',f'voice-{i:02}.wav']
        graph=f'[0:v]{video.clean_card_filter(section)},subtitles=sub-{i:02}.ass[v]'
        if section[1]=='让重点更容易被看见':
            args+=['-stream_loop','-1','-i',str(source)]
            graph=f'[2:v]scale=1220:686[demo];[0:v][demo]overlay=620:212,subtitles=sub-{i:02}.ass[v]'
        graph=graph.replace('[v]',f',fade=t=in:d=0.3,fade=t=out:st={seconds-.3}:d=0.3[v]')
        part=f'chapter-{i:02}.mp4';parts.append(part)
        video.run([*args,'-filter_complex',graph,'-map','[v]','-map','1:a','-af','loudnorm=I=-18:TP=-2:LRA=9','-t',seconds,'-c:v','libx264','-preset','veryfast','-crf','21','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-b:a','128k',part],f'chapter-{i:02}')
        print('Cleaned chapter',i,flush=True)
    (cleaned/'parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts),'ascii')
    target=video.OUT/'知映视频中台_功能讲解_文案优化版_单字幕.mp4'
    video.run(['-f','concat','-safe','1','-i','parts.txt','-c','copy','-movflags','+faststart',str(target)],'final')
    print(target,flush=True)

if __name__=='__main__':main()
