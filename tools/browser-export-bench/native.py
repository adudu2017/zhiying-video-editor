"""Run the real editor renderer against an isolated database, never the user's projects."""
import sys, os, json, time, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
out = ROOT/'output/browser-export-bench'
duration = float(sys.argv[1]); name = sys.argv[2]
os.environ['EDITOR_DATA'] = str(out/'native-data'/name)
from editor import store, media
from editor.domain import Project
store.init()
source = out/'mit-sicp-1a-original.mp4'
meta = media.probe(source)
aid = 'a'*24; jid = 'b'*24
with store.db() as c:
    c.execute('INSERT OR REPLACE INTO assets(id,name,path,duration,width,height,audio,video,size,created,expires,media_kind) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
              (aid,source.name,str(source),meta['duration'],meta['width'],meta['height'],meta['audio'],meta['video'],source.stat().st_size,time.time(),None,'video'))
    c.execute('INSERT OR REPLACE INTO jobs(id,kind,body,status,created,updated) VALUES(?,?,?,?,?,?)', (jid,'render','{}','running',time.time(),time.time()))
captions = [{'start': duration*i/3, 'end': duration*(i+1)/3, 'text': f'知映字幕验证 · 第 {i+1} 段 · MIT 公开课程'} for i in range(3)]
project = Project(clips=[{'asset':aid,'start':.37,'end':duration+.37}], resolution=720, watermark='', subtitles=captions)
(out/f'{name}-project.json').write_text(project.model_dump_json(indent=2),encoding='utf-8')
start=time.monotonic()
result=media.render(project,jid)
elapsed=time.monotonic()-start
target=out/f'{name}.mp4'
shutil.copy2(store.data_dir()/'renders'/f'{jid}.mp4',target)
report={'engine':'native-current','name':name,'duration':duration,'seconds':elapsed,'output_bytes':target.stat().st_size,'result':result,
        'settings':'real editor.media.render: 2 passes libx264 veryfast CRF20 threads2, AAC128k, 720p25, ASS captions, trim .37s'}
(out/f'{name}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False),flush=True)

