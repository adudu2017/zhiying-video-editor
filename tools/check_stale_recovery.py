"""Simulate an alive process with a closed listener in an isolated installation."""
from pathlib import Path
import os,json,re,sqlite3,subprocess,time,urllib.request,urllib.error
ROOT=Path(__file__).resolve().parents[1]
APP=Path(json.loads((ROOT/'output/release112/installer.json').read_text('utf-8-sig'))['app'])
PATCH=ROOT/'output/delivery/connection-recovery-v2-20261127/zhiying-connection-recovery-patch'
OUT=ROOT/'output/stale-recovery-qa'/str(time.time_ns());OUT.mkdir(parents=True)
home=OUT/'workspace';hook=OUT/'hook';hook.mkdir()
# Test-only instrumentation: close the listener without stopping the application.
(hook/'sitecustomize.py').write_text('''import asyncio,os
from pathlib import Path
import uvicorn
original=uvicorn.Server.startup
async def startup(self,*args,**kwargs):
    await original(self,*args,**kwargs)
    async def close_listener():
        while not Path(os.environ['TEST_CLOSE_LISTENER']).exists():await asyncio.sleep(.1)
        for server in self.servers:server.close()
    self.test_close_task=asyncio.create_task(close_listener())
uvicorn.Server.startup=startup
''',encoding='utf-8')
env={**os.environ,'ZHIYING_HOME':str(home),'EDITOR_WORKER':'false','PYTHONPATH':str(hook),'TEST_CLOSE_LISTENER':str(OUT/'close-listener')}
python=APP/'runtime/python.exe';launcher=APP/'companion/launch.py'
before=launcher.read_bytes();backup=None
def api(path,body=None,token=None):
    headers={'Origin':'https://stale.example.test'}
    if token:headers['Authorization']='Bearer '+token
    if body is not None:headers['Content-Type']='application/json'
    req=urllib.request.Request('http://127.0.0.1:17877'+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req,timeout=2) as r:return json.load(r)
def wait(fn,seconds=30):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:
            if fn():return
        except (OSError,urllib.error.URLError):pass
        time.sleep(.1)
    raise AssertionError('Timeout')
def ps(*args,ok=True):
    r=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(PATCH/'apply.ps1'),'-Mode','Client','-TargetRoot',str(APP),*args],env=env,capture_output=True,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
    text=r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace')
    assert (r.returncode==0)==ok,text
    return text
log=(OUT/'service.log').open('wb')
proc=subprocess.Popen([str(python),str(launcher),'--serve'],env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
unrelated=subprocess.Popen([str(python),'-c','import time;time.sleep(180)'],creationflags=subprocess.CREATE_NO_WINDOW)
try:
    wait(lambda:api('/agent/health')['status']=='running')
    with urllib.request.urlopen('http://127.0.0.1:17877/connect') as r:code=re.search(r'id="pair-code">(\d+)',r.read().decode()).group(1)
    token=api('/agent/pair',{'code':code})['token']
    job=api('/api/jobs',{'kind':'demo'},token)
    (OUT/'close-listener').touch()
    def refused():
        try:api('/agent/health');return False
        except urllib.error.URLError:return True
    wait(refused);assert proc.poll() is None
    ps('-RecoverStale',ok=False);assert proc.poll() is None and launcher.read_bytes()==before
    # Cancel only the synthetic job in this test's isolated database.
    with sqlite3.connect(home/'data/editor/editor.db') as c:c.execute("UPDATE jobs SET status='cancelled' WHERE id=?",(job['id'],))
    ps(ok=False);assert proc.poll() is None
    output=ps('-RecoverStale')
    name=re.search(r'PATCH_COMPLETE\. Backup: (.+)',output).group(1).strip().split('\\')[-1]
    backup=APP/'.stability-patch-backups'/name
    wait(lambda:api('/agent/health')['status']=='running')
    assert proc.poll() is not None and unrelated.poll() is None
    assert api('/agent/session',{},token)['media_token']
    # Remove test instrumentation before restoring the original launcher.
    env.pop('PYTHONPATH',None);env.pop('TEST_CLOSE_LISTENER',None)
    ps('-RollbackBackup',str(backup));backup=None
    assert launcher.read_bytes()==before
    result={'status':'passed','checks':['reproduced alive service process with closed listener','pending task blocks recovery without changing files or terminating processes','explicit RecoverStale required','idle stale process terminated by exact executable and launcher identity','unrelated Python process in same runtime remains alive','patch starts healthy service without reboot and preserves authorization','rollback restores original launcher']}
    (PATCH.parent/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('STALE_RECOVERY_PASSED')
finally:
    env.pop('PYTHONPATH',None);env.pop('TEST_CLOSE_LISTENER',None)
    if backup:ps('-RollbackBackup',str(backup))
    subprocess.run([str(python),str(launcher),'--stop-if-idle'],env=env,capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.poll() is None:proc.kill();proc.wait()
    unrelated.kill();unrelated.wait();log.close()
