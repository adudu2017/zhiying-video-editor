"""Sample-based output checks; not a claim of exhaustive visual equivalence."""
import json, math, subprocess
from pathlib import Path
import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
OUT=Path(__file__).resolve().parents[2]/'output/browser-export-bench'

def inspect(path):
    with av.open(str(path)) as c:
        rows=[]
        for s in c.streams:
            rows.append({'type':s.type,'codec':s.codec_context.name,'duration':float(s.duration*s.time_base) if s.duration else None,
                         'start':float((s.start_time or 0)*s.time_base),'frames':s.frames,
                         **({'width':s.width,'height':s.height,'fps':float(s.average_rate or s.guessed_rate or s.base_rate or 0),'fps_kind':'average' if s.average_rate else 'demuxer_guess','sar':str(s.sample_aspect_ratio)} if s.type=='video' else {}),
                         **({'sample_rate':s.rate,'channels':s.channels} if s.type=='audio' else {})})
        return {'bytes':path.stat().st_size,'duration':c.duration/1e6,'streams':rows}

def frame(path,seconds):
    with av.open(str(path)) as c:
        s=c.streams.video[0];c.seek(int(seconds/s.time_base),stream=s,backward=True)
        for f in c.decode(s):
            if float(f.pts*f.time_base)+.0001>=seconds:
                return f.to_image(),float(f.pts*f.time_base)
    raise ValueError(f'No frame at {seconds}: {path.name}')

def packet_timing(path):
    # Full packet scan is cheap and finds missing/duplicate presentation times.
    # It is not equivalent to decoding and visually inspecting every frame.
    with av.open(str(path)) as c:
        s=c.streams.video[0];pts=[];dts=[]
        for packet in c.demux(s):
            if packet.size and packet.pts is not None:
                pts.append(float(packet.pts*packet.time_base))
                if packet.dts is not None:dts.append(float(packet.dts*packet.time_base))
        ordered=np.sort(pts);gaps=np.diff(ordered)
        return {'video_packets':len(pts),'first_pts':float(ordered[0]),'last_pts':float(ordered[-1]),
                'duplicate_pts':int(np.sum(gaps<1e-6)),
                'max_pts_gap_seconds':float(gaps.max()) if len(gaps) else 0,
                'nonmonotonic_dts':sum(b<a for a,b in zip(dts,dts[1:])),
                'note':'Entire main-video packet stream scanned; frames only decoded at listed sample points.'}

def audio(path,seconds,length=3):
    p=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-nostdin','-threads','1','-ss',str(seconds),'-i',str(path),'-t',str(length),'-vn','-ac','1','-ar','8000','-f','f32le','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,creationflags=0x08000000)
    return np.frombuffer(p.stdout,dtype='<f4').astype(np.float64)

def alignment(reference,candidate):
    n=min(len(reference),len(candidate));a=reference[:n];b=candidate[:n];a-=a.mean();b-=b.mean()
    if np.linalg.norm(a)<1e-5 or np.linalg.norm(b)<1e-5:return {'lag_ms':None,'correlation':None,'reason':'silence'}
    # FFT correlation with at most +/- 250 ms; positive lag means candidate is delayed.
    size=1<<(2*n-1).bit_length();cor=np.fft.irfft(np.fft.rfft(b,size)*np.conj(np.fft.rfft(a,size)),size)
    lags=np.arange(-2000,2001);values=cor[lags%size];lag=int(lags[np.argmax(values)])
    aa=a[max(0,-lag):min(n,n-lag)];bb=b[max(0,lag):min(n,n+lag)]
    return {'lag_ms':lag/8,'correlation':float(np.dot(aa,bb)/(np.linalg.norm(aa)*np.linalg.norm(bb)))}

def compare(duration,mode='software'):
    names=[f'{engine}-{duration}s-{mode}' for engine in ['native','mediabunny','webav']]
    paths={n:OUT/f'{n}.mp4' for n in names}
    if not all(p.exists() for p in paths.values()):return None
    meta={n:inspect(p) for n,p in paths.items()}
    # Avoid rounding ambiguities at exact subtitle transitions; include pre/post boundaries.
    times=sorted(set([min(2,duration/10),duration/3-.08,duration/3+.08,duration/2,duration*2/3+.08,duration-.12]))
    sheet=Image.new('RGB',(480*3,300*len(times)), '#f4f5f8');draw=ImageDraw.Draw(sheet)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',15)
    results=[]
    for row,t in enumerate(times):
        images={};actual={}
        for col,(n,p) in enumerate(paths.items()):
            im,ts=frame(p,t);images[n]=np.asarray(im).astype(np.float32);actual[n]=ts
            sheet.paste(im.resize((480,270)),(col*480,row*300+30))
            draw.text((col*480+8,row*300+5),f'{n.split("-")[0]} | t={ts:.3f}s',font=font,fill='#151515')
        ref=images[names[0]]
        comparisons={}
        for n in names[1:]:
            candidate=images[n];mse=float(np.mean((ref-candidate)**2))
            comparisons[n]={'rgb_mae':float(np.mean(np.abs(ref-candidate))),'psnr_db':10*math.log10(255**2/mse) if mse else None,
                            'note':'whole-frame difference includes aspect, subtitle rasterization and frame-selection differences; not an encoder-quality ranking'}
        results.append({'requested_seconds':t,'actual_seconds':actual,'comparisons':comparisons})
    sheet.save(OUT/f'comparison-{duration}s.jpg',quality=90)
    audio_checks=[]
    for t in [min(5,duration/4),duration/2,duration-4]:
        samples={n:audio(p,t) for n,p in paths.items()}
        audio_checks.append({'seconds':t,'vs_native':{n:alignment(samples[names[0]].copy(),samples[n].copy()) for n in names[1:]}})
    report={'duration':duration,'metadata':meta,'packet_timing':{n:packet_timing(p) for n,p in paths.items()},'video_samples':results,'audio_alignment_samples':audio_checks,
            'limitations':'Sampled checks only. No all-frame comparison, no ASR semantic check, no multi-clip timeline validation. Original course is SD, not native HD.'}
    (OUT/f'verification-{duration}s.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'duration':duration,'metadata':meta,'audio':audio_checks},ensure_ascii=False),flush=True)
    return report

if __name__=='__main__':
    import sys
    for duration in ([int(x) for x in sys.argv[1:]] or [20,1800,3600]):compare(duration)
