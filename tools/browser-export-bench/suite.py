"""Serial suite; optionally wait for an already running pilot before starting."""
import sys, subprocess, time, json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE/'pydeps'))
import psutil
OUT=ROOT/'output/browser-export-bench'
if len(sys.argv)>1:
    try:
        p=psutil.Process(int(sys.argv[1]))
        print('Waiting for initial measured run',p.pid,flush=True)
        p.wait()
    except psutil.NoSuchProcess:pass
jobs=[('native',1800),('webav',1800),('mediabunny',3600),('native',3600),('webav',3600)]
for engine,duration in jobs:
    name=f'{engine}-{duration}s-software'
    state={'current':name,'started':time.time(),'status':'running'}
    (OUT/'suite-state.json').write_text(json.dumps(state),encoding='utf-8')
    print('SUITE START',name,flush=True)
    p=subprocess.Popen(['node',str(HERE/'run.mjs'),engine,str(duration),'software'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=0x08000000)
    with (OUT/f'{name}-runner.log').open('wb') as log:
        for line in p.stdout:
            log.write(line);log.flush()
            print(line.decode('utf-8',errors='replace').rstrip(),flush=True)
    p.wait();state.update(status='passed' if p.returncode==0 else 'failed',finished=time.time(),returncode=p.returncode)
    (OUT/'suite-state.json').write_text(json.dumps(state),encoding='utf-8')
    print('SUITE FINISH',name,p.returncode,flush=True)
(OUT/'suite-state.json').write_text(json.dumps({'status':'complete','finished':time.time()}),encoding='utf-8')
