"""Offline real-model smoke, long-audio segmentation, cancellation, and memory report."""
import ctypes
import json
import sqlite3
import subprocess
import time
import wave
from pathlib import Path
import imageio_ffmpeg
from editor import asr_sensevoice

root=Path(__file__).resolve().parents[1]
output=root/'output/sensevoice-preview';output.mkdir(parents=True,exist_ok=True)
data=Path(json.loads((root/'output/react-migration/verification.json').read_text())['data'])
database=next(data.glob('*.sqlite*'),None) or next(data.glob('*.db'))
with sqlite3.connect(database) as db:
    source=db.execute("SELECT path FROM assets WHERE origin='本机系统配音' ORDER BY created DESC LIMIT 1").fetchone()[0]
audio=output/'sample.wav'
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-y','-v','error','-i',source,'-ar','16000','-ac','1','-c:a','pcm_s16le',str(audio)],check=True)
model=root/'data/editor-models/sensevoice-small-int8'
size=sum((model/f).stat().st_size for f in asr_sensevoice.FILES)
assert size<500_000_000
started=time.perf_counter();result=asr_sensevoice.transcribe(audio,model);elapsed=time.perf_counter()-started
with wave.open(str(audio),'rb') as reader:frames=reader.readframes(reader.getnframes());duration=reader.getnframes()/16000
assert result['subtitles'] and all(0<=r['start']<r['end']<=duration+.001 for r in result['subtitles'])
print(json.dumps({'elapsed_with_load':elapsed,'duration':duration,'result':result},ensure_ascii=False),flush=True)
long=output/'long.wav'
with wave.open(str(long),'wb') as writer:writer.setparams((1,2,16000,0,'NONE','not compressed'));writer.writeframes(frames*4)
started=time.perf_counter();long_result=asr_sensevoice.transcribe(long,model);long_elapsed=time.perf_counter()-started
assert len(long_result['subtitles'])>=len(result['subtitles'])*3
assert all(0<=r['start']<r['end']<=duration*4+.001 for r in long_result['subtitles'])
assert all(a['end']<=b['start']+.001 for a,b in zip(long_result['subtitles'],long_result['subtitles'][1:]))
silent=output/'silence.wav'
with wave.open(str(silent),'wb') as writer:writer.setparams((1,2,16000,0,'NONE','not compressed'));writer.writeframes(bytes(16000*2*5))
assert asr_sensevoice.transcribe(silent,model)['subtitles']==[]
class Cancelled(Exception):pass
def cancelled():raise Cancelled()
try:asr_sensevoice.transcribe(audio,model,check=cancelled)
except Cancelled:pass
else:raise AssertionError('cancellation not observed')
memory={}
if hasattr(ctypes,'windll'):
    class Counters(ctypes.Structure):
        _fields_=[('cb',ctypes.c_ulong),('PageFaultCount',ctypes.c_ulong),*[(name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]]
    counters=Counters();counters.cb=ctypes.sizeof(counters)
    ctypes.windll.kernel32.GetCurrentProcess.restype=ctypes.c_void_p
    handle=ctypes.windll.kernel32.GetCurrentProcess()
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(handle),ctypes.byref(counters),counters.cb):
        memory={'peak_working_set_bytes':counters.PeakWorkingSetSize,'working_set_bytes':counters.WorkingSetSize}
report={'status':'passed','model_bytes_including_vad_and_tokens':size,'audio_seconds':duration,
        'cold_seconds':round(elapsed,3),'long_audio_seconds':duration*4,'warm_long_seconds':round(long_elapsed,3),
        'memory_scope':'Whole dedicated Python probe process; not entire editor or a hard memory cap',**memory,
        'result':result,'long_subtitle_count':len(long_result['subtitles']),
        'checks':['real CPU INT8 recognition','bounded long-audio timestamps','silence produces no subtitles','cancellation'],
        'limitations':'Clean synthetic Chinese narration, not representative business accuracy benchmark'}
(output/'sensevoice-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False),flush=True)
