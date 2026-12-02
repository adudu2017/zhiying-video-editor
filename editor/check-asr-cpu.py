"""Compare local CPU models on the fixed narration from the isolated React E2E.

This is a synthetic smoke sample, not a representative ASR accuracy benchmark.
Run after check-react.mjs. No downloads and no changes to project data.
"""
import gc
import json
import platform
import sqlite3
import time
from pathlib import Path

from faster_whisper import WhisperModel
from editor.asr_text import simplified

root = Path(__file__).resolve().parents[1]
verification=json.loads((root/'output/react-migration/verification.json').read_text())
data=Path(verification['data'])
database=next(data.glob('*.sqlite*'),None) or next(data.glob('*.db'))
with sqlite3.connect(database) as db:
    db.row_factory=sqlite3.Row
    sample=dict(db.execute("SELECT * FROM assets WHERE origin='本机系统配音' ORDER BY created DESC LIMIT 1").fetchone())
reference='欢迎参加企业培训。今天我们学习项目管理的基本方法。首先需要明确项目目标，然后制定详细计划。完成工作以后，请认真检查结果，并及时总结经验。'
normalize=lambda text:''.join(c.lower() for c in simplified(text) if c.isalnum())
def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return prev[-1]
results=[]
for profile in ('tiny','small'):
    begin=time.perf_counter()
    model=WhisperModel(str(root/'data/editor-models'/('faster-whisper-'+profile)),device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
    loaded=time.perf_counter()
    segments,info=model.transcribe(sample['path'],language='zh',task='transcribe',beam_size=5,vad_filter=True,word_timestamps=True,
        initial_prompt='以下是普通话讲解，请使用简体中文和标点。',condition_on_previous_text=False)
    rows=[{'start':r.start,'end':r.end,'text':simplified(r.text.strip())} for r in segments]
    elapsed=time.perf_counter()-loaded
    text=''.join(r['text'] for r in rows)
    result={'model':profile,'cpu_threads':2,'compute_type':'int8','load_seconds':round(loaded-begin,2),'transcribe_seconds':round(elapsed,2),
            'audio_seconds':sample['duration'],'real_time_factor':round(elapsed/sample['duration'],3),
            'synthetic_sample_character_error_rate':round(distance(normalize(reference),normalize(text))/len(normalize(reference)),4),'text':text,'rows':rows}
    print(json.dumps(result,ensure_ascii=False),flush=True);results.append(result)
    del model;gc.collect()
output={'scope':'Single clean Windows TTS sample; not representative of accents, noise or business terms. Timings are specific to this machine/run.',
        'processor':platform.processor(),'reference':reference,'results':results}
(root/'output/subtitle-ux/asr-cpu-comparison.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
