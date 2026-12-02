"""Build the narrated walkthrough from verified UI captures and actual exports."""
import json,subprocess,math,re
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import av
from .media import ffmpeg,ass_time,safe_ass

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'output/editor-v2';WORK=OUT/'walkthrough-build-natural';WORK.mkdir(exist_ok=True)
FONT='C:/Windows/Fonts/msyh.ttc';BOLD='C:/Windows/Fonts/msyhbd.ttc'
sections=json.loads((ROOT/'editor/walkthrough_copy.json').read_text('utf8'))
EDITION='文案优化版'


def font(size,bold=False):return ImageFont.truetype(BOLD if bold else FONT,size)
def wrap(text,width,draw,size):
    lines=[]
    for para in text.split('\n'):
        line=''
        for char in para:
            if draw.textlength(line+char,font=font(size))>width:lines.append(line);line=char
            else:line+=char
        lines.append(line)
    return lines

def card(section,index):
    number,title,headline,shot,bullets,_=section
    im=Image.new('RGB',(1920,1080),'#0d151e');d=ImageDraw.Draw(im)
    for y in range(1080):
        d.line((0,y,1920,y),fill=(13+int(y/180),21+int(y/160),30+int(y/120)))
    d.rounded_rectangle((64,50,110,96),radius=10,fill='#96e6ba');d.text((73,53),'◩',font=font(30),fill='#16352a')
    d.text((132,50),'知映  /  视频中台',font=font(32,True),fill='#eaf3f5')
    d.text((1420,60),'本机实测  ·  产品功能讲解',font=font(22),fill='#9dafbf')
    d.line((64,126,1856,126),fill='#33424e',width=2)
    d.text((78,176),number,font=font(90,True),fill='#96e6ba')
    d.text((80,294),title,font=font(30),fill='#96e6ba')
    for i,line in enumerate(headline.split('\n')):d.text((76,365+i*75),line,font=font(48,True),fill='#f5f7fc')
    y=574
    for bullet in bullets:
        d.ellipse((82,y+14,90,y+22),fill='#96e6ba')
        for line in wrap(bullet,460,d,25):d.text((107,y),line,font=font(25),fill='#b4c4d1');y+=38
        y+=25
    source=Image.open(OUT/'screens'/shot).convert('RGB')
    source.thumbnail((1220,686),Image.Resampling.LANCZOS)
    d.rounded_rectangle((607,199,1853,911),radius=18,fill='#25333f',outline='#536574',width=2)
    im.paste(source,(620+(1220-source.width)//2,212+(686-source.height)//2))
    d.rounded_rectangle((60,966,1860,1052),radius=14,fill='#0a1119')
    d.rectangle((64,1065,64+int(1792*(index+1)/len(sections)),1070),fill='#96e6ba')
    target=WORK/f'card-{index:02}.png';im.save(target);return target

def clean_card_filter(section):
    """Remove embedded source captions from the captured preview, not UI transcript tracks."""
    # Coordinates refer to the 1536x864 captures, fitted into the card's 1220x686 pane.
    shot=section[3];sx=1220/1536;sy=686/864
    regions={
        '01-workbench.png':(582,403,375,20,'0x172d43'),
        '05-redaction.png':(625,400,280,24,'0xf5f7fb'),
    }
    if shot in regions:
        x,y,w,h,color=regions[shot]
        return f'drawbox=x={int(620+x*sx)}:y={int(212+y*sy)}:w={math.ceil(w*sx)}:h={math.ceil(h*sy)}:color={color}:t=fill'
    if shot=='07-library.png':
        # Interpolate the existing player-control gradient behind the old caption.
        return f'delogo=x={int(620+455*sx)}:y={int(212+780*sy)}:w={math.ceil(620*sx)}:h={math.ceil(31*sy)}:show=0'
    return 'null'

def run(args,label):
    with (WORK/(label+'.log')).open('wb') as log:
        p=subprocess.run([ffmpeg(),'-hide_banner','-nostdin','-y','-threads','2','-filter_complex_threads','2','-filter_threads','2',*map(str,args)],cwd=WORK,stdout=subprocess.DEVNULL,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=300)
    if p.returncode:raise RuntimeError(label+' failed; see log')

def main():
    speech=[]
    for i,s in enumerate(sections):
        for n,line in enumerate(s[-1]):speech.append({'name':f'{i:02}-{n:02}','text':line})
    (WORK/'speech.json').write_text(json.dumps(speech,ensure_ascii=False),'utf-8-sig')
    script=WORK/'narrate.ps1'
    script.write_text('''param([string]$InputPath,[string]$OutputDir)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$speaker=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $voice=$speaker.GetInstalledVoices() | Where-Object {$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh-*'} | Select-Object -First 1
 if (-not $voice) {throw 'Chinese voice unavailable'}
 $speaker.SelectVoice($voice.VoiceInfo.Name);$speaker.Rate=0
 $rows=Get-Content -LiteralPath $InputPath -Raw -Encoding UTF8 | ConvertFrom-Json
 foreach($row in $rows){$target=Join-Path $OutputDir ($row.name+'.wav');$speaker.SetOutputToWaveFile($target);$speaker.Speak($row.text)}
} finally {$speaker.Dispose()}
''','utf8')
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(script),'-InputPath',str(WORK/'speech.json'),'-OutputDir',str(WORK)],check=True,timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    (OUT/f'讲解文案_{EDITION}.txt').write_text('知映视频中台｜产品演示讲解稿（优化版）\n\n'+'\n\n'.join(s[0]+' '+s[1]+'\n\n'+'\n'.join(s[-1]) for s in sections),'utf8')
    cursor=0;all_subtitles=[];chapters=[];parts=[]
    for i,section in enumerate(sections):
        local=0;subtitles=[];audio=[]
        for n,line in enumerate(section[-1]):
            path=WORK/f'{i:02}-{n:02}.wav'
            with av.open(str(path)) as media:seconds=float(media.duration)/av.time_base
            # Split a narration sentence into readable captions; proportional timing within spoken sentence.
            phrases=[x for x in re.split(r'(?<=[，。；])',line) if x];weights=[max(1,len(x)) for x in phrases];at=local
            for text,weight in zip(phrases,weights):
                end=at+seconds*weight/sum(weights);subtitles.append((at,end,text));all_subtitles.append((cursor+at,cursor+end,text));at=end
            local+=seconds;audio.append(path.name)
        (WORK/f'audio-{i:02}.txt').write_text(''.join(f"file '{p}'\n" for p in audio),'ascii')
        run(['-f','concat','-safe','1','-i',f'audio-{i:02}.txt','-c:a','pcm_s16le',f'voice-{i:02}.wav'],f'audio-{i:02}')
        bg=card(section,i)
        ass=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','WrapStyle: 0','[V4+ Styles]','Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding','Style: Default,Microsoft YaHei,34,&H00FFFFFF,&H00FFFFFF,&H0011191F,&H0011191F,0,0,0,0,100,100,0,0,1,1,0,2,100,100,41,1','[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
        ass += [f'Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{safe_ass(t)}' for a,b,t in subtitles]
        (WORK/f'sub-{i:02}.ass').write_text('\n'.join(ass),'utf-8-sig')
        args=['-loop','1','-framerate','25','-i',bg.name,'-i',f'voice-{i:02}.wav']
        graph=f'[0:v]{clean_card_filter(section)},subtitles=sub-{i:02}.ass[v]'
        if section[1]=='让重点更容易被看见':
            args+=['-stream_loop','-1','-i',str(OUT/'课件关键帧示例_无字幕.mp4')]
            graph=f'[2:v]scale=1220:686[demo];[0:v][demo]overlay=620:212,subtitles=sub-{i:02}.ass[v]'
        # Small fade applies to visuals only; narration remains uncut.
        graph=graph.replace('[v]',f',fade=t=in:d=0.3,fade=t=out:st={max(0,local-.3)}:d=0.3[v]')
        name=f'chapter-{i:02}.mp4';parts.append(name)
        run([*args,'-filter_complex',graph,'-map','[v]','-map','1:a','-af','loudnorm=I=-18:TP=-2:LRA=9','-t',local,'-c:v','libx264','-preset','veryfast','-crf','21','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-b:a','128k',name],f'chapter-{i:02}')
        chapters.append({'title':section[1],'start':round(cursor,3),'end':round(cursor+local,3)});cursor+=local;print('Rendered',i,section[1],round(local,1),flush=True)
    (WORK/'parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts),'ascii')
    target=OUT/f'知映视频中台_功能讲解_{EDITION}.mp4'
    run(['-f','concat','-safe','1','-i','parts.txt','-c','copy','-movflags','+faststart',str(target)],'final')
    def stamp(t):
        ms=round(t*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000);return f'{h:02}:{m:02}:{s:02},{ms:03}'
    (OUT/f'知映视频中台_功能讲解_{EDITION}.srt').write_text('\n\n'.join(f'{n+1}\n{stamp(a)} --> {stamp(b)}\n{t}' for n,(a,b,t) in enumerate(all_subtitles)),'utf8')
    (OUT/f'讲解章节_{EDITION}.json').write_text(json.dumps({'duration':cursor,'chapters':chapters,'narration':speech,'source':'本机实际界面截图＋真实关键帧导出，系统中文配音'},ensure_ascii=False,indent=2),'utf8')
    print(target,round(cursor,2),target.stat().st_size,flush=True)

if __name__=='__main__':main()
