"""Bounded, CPU-only SenseVoice inference. No torch, cloud, or runtime downloads."""
import re
import wave
from pathlib import Path
import numpy as np
from .asr_text import simplified

FILES = ('model.int8.onnx', 'tokens.txt', 'silero_vad.onnx')
MAX_MODEL_BYTES = 500_000_000
_recognizer = None
_key = None


def ready(directory):
    directory=Path(directory)
    return all((directory/f).is_file() for f in FILES) and sum((directory/f).stat().st_size for f in FILES)<=MAX_MODEL_BYTES


def release():
    global _recognizer, _key
    _recognizer=None
    _key=None


def clean(text):
    return re.sub(r'<\|[^|]*\|>', '', text).replace('▁', ' ').strip()


def subtitle_rows(result, offset, duration, language):
    """Use CTC token times when available; never fabricate word times from text length."""
    text=clean(result.text)
    if not text:return []
    chinese=language=='zh' or getattr(result,'lang','') in ('zh','yue','<|zh|>','<|yue|>') or bool(re.search(r'[\u3400-\u9fff]',text))
    convert=simplified if chinese else lambda value:value
    tokens=list(getattr(result,'tokens',[]) or [])
    times=list(getattr(result,'timestamps',[]) or [])
    durations=list(getattr(result,'durations',[]) or [])
    pieces=[]
    if len(tokens)==len(times):
        for i,(token,start) in enumerate(zip(tokens,times)):
            value=clean(token)
            if not value:continue
            # Preserve spaces in Latin subwords, but remove SenseVoice metadata tags.
            value=re.sub(r'<\|[^|]*\|>', '', token).replace('▁',' ')
            start=max(0.,min(duration,float(start)))
            end=float(times[i+1]) if i+1<len(times) else duration
            if len(durations)==len(tokens):end=start+float(durations[i])
            pieces.append((value,start,min(duration,max(start+.02,end))))
    normalize=lambda value:re.sub(r'\s+','',value)
    aligned=pieces and normalize(''.join(p[0] for p in pieces))==normalize(text)
    if not aligned:
        # ITN/runtime output can differ from token text. Keep the real VAD interval
        # instead of inventing per-character alignment. Each interval is <=20s.
        return [{'start':round(offset,3),'end':round(offset+duration,3),'text':convert(text)}]
    rows=[];group=[]
    for i,piece in enumerate(pieces):
        group.append(piece)
        value=''.join(p[0] for p in group).strip()
        boundary=bool(re.search(r'[。！？!?；;.]\s*$',piece[0]))
        pause=i+1<len(pieces) and pieces[i+1][1]-piece[2]>=.65
        clause=bool(re.search(r'[，,、：:]\s*$',piece[0])) and (len(value)>=24 or piece[2]-group[0][1]>=6)
        if boundary or clause or (pause and len(value)>=12) or len(value)>=72 or piece[2]-group[0][1]>=12 or i==len(pieces)-1:
            if value and piece[2]>group[0][1]:
                rows.append({'start':round(offset+group[0][1],3),'end':round(offset+piece[2],3),'text':convert(value)})
            group=[]
    return rows


def sentence_rows(rows):
    """Join adjacent VAD fragments without moving real speech timestamps."""
    merged=[]
    for row in rows:
        row=dict(row);row['text']=simplified(row['text']).strip()
        prev=merged[-1] if merged else None
        if prev and not re.search(r'[。！？!?；;.]\s*$',prev['text']) and 0<=row['start']-prev['end']<=.8 and row['end']-prev['start']<=12 and len(prev['text'])+len(row['text'])<=72:
            space=' ' if re.search(r'[A-Za-z0-9]$',prev['text']) and re.match(r'[A-Za-z0-9]',row['text']) else ''
            prev.update(end=row['end'],text=prev['text']+space+row['text'])
        else:merged.append(row)
    return merged


def transcribe(path, directory, language='zh', check=lambda:None, progress=lambda fraction:None):
    global _recognizer, _key
    import sherpa_onnx
    directory=Path(directory)
    if not ready(directory):raise ValueError('本地语音模型尚未安装或模型文件超过 500 MB 限制')
    key=(str(directory.resolve()),language)
    if _key!=key or _recognizer is None:
        release()
        _recognizer=sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(directory/'model.int8.onnx'),tokens=str(directory/'tokens.txt'),
            num_threads=2,provider='cpu',language=language,use_itn=True,debug=False)
        _key=key
    config=sherpa_onnx.VadModelConfig()
    config.silero_vad.model=str(directory/'silero_vad.onnx')
    config.silero_vad.min_silence_duration=.65
    config.silero_vad.min_speech_duration=.15
    config.silero_vad.max_speech_duration=20
    config.sample_rate=16000
    config.num_threads=1
    config.provider='cpu'
    detector=sherpa_onnx.VoiceActivityDetector(config,buffer_size_in_seconds=30)
    rows=[];languages=set()
    with wave.open(str(path),'rb') as audio:
        if (audio.getframerate(),audio.getnchannels(),audio.getsampwidth())!=(16000,1,2):
            raise ValueError('音频提取或解码失败：需要 16 kHz 单声道 PCM')
        count=audio.getnframes();length=count/16000;read=0
        def drain():
            while not detector.empty():
                check()
                segment=detector.front
                offset=segment.start/16000
                samples=np.asarray(segment.samples,dtype=np.float32)
                duration=min(len(samples)/16000,length-offset)
                if duration<=0:detector.pop();continue
                stream=_recognizer.create_stream()
                stream.accept_waveform(16000,samples)
                _recognizer.decode_stream(stream)
                check()
                result=stream.result
                languages.add(re.sub(r'[<|>]', '', getattr(result,'lang','')) or language)
                rows.extend(subtitle_rows(result,offset,duration,language))
                detector.pop()
        while chunk:=audio.readframes(512):
            if read%16384==0:check();progress(read/max(1,count))
            samples=np.frombuffer(chunk,dtype='<i2').astype(np.float32)/32768
            read+=len(samples)
            if len(samples)<512:samples=np.pad(samples,(0,512-len(samples)))
            detector.accept_waveform(samples)
            drain()
        detector.flush();drain();check();progress(1)
    rows=sentence_rows(rows)
    return {'subtitles':rows,'language':','.join(sorted(languages)) or language,
            'model':'sensevoice-small-int8','script':'simplified' if any(re.search(r'[\u3400-\u9fff]',r['text']) for r in rows) else 'original',
            'method':'SenseVoice Small INT8 · 本地 CPU · VAD 分段 / CTC 时间戳 · 中文简体'}
