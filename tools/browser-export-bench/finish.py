"""After the serial suite, rerun the corrected pilot adapter and verify outputs."""
import sys, subprocess, json, hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];OUT=ROOT/'output/browser-export-bench'
sys.path.insert(0,str(HERE/'pydeps'))
import psutil
try:psutil.Process(int(sys.argv[1])).wait()
except psutil.NoSuchProcess:pass
for duration in [20,1800]:
    name=f'mediabunny-{duration}s-software'
    print('CORRECTED ADAPTER RETEST',name,flush=True)
    with (OUT/f'{name}-runner-v2.log').open('wb') as log:
        p=subprocess.Popen(['node',str(HERE/'run.mjs'),'mediabunny',str(duration),'software'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=0x08000000)
        for line in p.stdout:
            log.write(line);log.flush();print(line.decode('utf-8',errors='replace').rstrip(),flush=True)
        p.wait()
        if p.returncode:raise SystemExit(p.returncode)
print('VERIFYING OUTPUTS',flush=True)
subprocess.run([sys.executable,str(HERE/'verify.py')],cwd=ROOT,check=True)
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir() if p.is_file() and p.suffix in ['.js','.mjs','.py','.json']}
(OUT/'harness-sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
subprocess.run([sys.executable,str(HERE/'report.py')],cwd=ROOT,check=True)
print('ALL MEASUREMENTS AND SAMPLED CHECKS COMPLETE',flush=True)
