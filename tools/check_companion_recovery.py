"""Crash only an isolated QA service, never the user's installed worker."""
from pathlib import Path
import json,os,re,socket,struct,subprocess,time,urllib.request,urllib.error
ROOT=Path(__file__).resolve().parents[1]
APP=Path(json.loads((ROOT/'output/release112/installer.json').read_text('utf-8-sig'))['app'])
OUT=ROOT/'output/connection-reset-qa';OUT.mkdir(exist_ok=True)
home=OUT/('workspace-'+str(time.time_ns()));home.mkdir()
env={**os.environ,'ZHIYING_HOME':str(home),'EDITOR_WORKER':'false'}
python=APP/'runtime/python.exe';launcher=APP/'companion/launch.py'
files=['launch.py','process_guard.py','windows_transport.py'];before={n:(APP/'companion'/n).read_bytes() if (APP/'companion'/n).exists() else None for n in files}
def run(*args):return subprocess.run([str(python),str(launcher),*args],env=env,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
def request(path,body=None,token=None):
    headers={'Origin':'https://recovery.example.test'}
    if token:headers['Authorization']='Bearer '+token
    data=None if body is None else json.dumps(body).encode()
    if data is not None:headers['Content-Type']='application/json'
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:17877'+path,data=data,headers=headers),timeout=5) as r:return json.load(r)
def wait(fn,seconds=30):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            result=fn()
            if result:return result
        except (OSError,urllib.error.URLError):pass
        time.sleep(.2)
    raise AssertionError('Timed out')
def owner():
    command='$ownerId=(Get-NetTCPConnection -LocalPort 17877 -State Listen -ErrorAction Stop | Select-Object -First 1).OwningProcess;Get-CimInstance Win32_Process -Filter "ProcessId=$ownerId" | Select-Object ProcessId,ExecutablePath | ConvertTo-Json -Compress'
    r=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,text=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(r.stdout)
checks=[]
try:
    for name in files:(APP/'companion'/name).write_bytes((ROOT/'companion'/name).read_bytes())
    started=run('--background');assert started.returncode==0,started.stderr
    wait(lambda:request('/agent/health')['status']=='running');pid=owner()
    assert Path(pid['ExecutablePath']).parent==APP/'runtime'
    for _ in range(100):
        s=socket.create_connection(('127.0.0.1',17877),timeout=2)
        try:
            s.sendall(b'GET /agent/health HTTP/1.1\r\nHost: 127.0.0.1:17877\r\n\r\n')
            s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('HH',1,0))
        except ConnectionError:pass  # The reset is deliberately injected by this test.
        finally:s.close()
    assert wait(lambda:request('/agent/health')['status']=='running')
    assert owner()['ProcessId']==pid['ProcessId'];checks.append('100 real TCP resets leave same service process healthy')
    with urllib.request.urlopen('http://127.0.0.1:17877/connect') as r:code=re.search(r'id="pair-code">(\d+)',r.read().decode()).group(1)
    token=request('/agent/pair',{'code':code})['token']
    job=request('/api/jobs',{'kind':'demo'},token)
    assert run('--stop-if-idle').returncode!=0
    assert request('/agent/health')['status']=='running';checks.append('active queued task prevents requested stop and keeps service running')
    # Only force-kill the verified isolated QA worker; the supervisor is left alive.
    current=owner();assert current['ProcessId']==pid['ProcessId'] and Path(current['ExecutablePath']).parent==APP/'runtime'
    subprocess.run(['taskkill','/PID',str(pid['ProcessId']),'/F'],check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    wait(lambda:request('/agent/health')['status']=='running')
    assert owner()['ProcessId']!=pid['ProcessId']
    rows=request('/api/jobs',token=token);assert any(r['id']==job['id'] for r in rows)
    request('/agent/session',{},token);checks.append('unexpected worker exit restarts automatically and preserves existing authorization and job records')
    request('/api/jobs/'+job['id']+'/cancel',{},token)
    assert run('--stop-if-idle').returncode==0
    time.sleep(3)
    try:request('/agent/health');raise AssertionError('service restarted after intentional stop')
    except urllib.error.URLError:pass
    checks.append('intentional idle stop also exits supervisor and does not restart')
    log=(home/'logs/companion.log').read_text('utf-8',errors='replace')
    assert 'Exception in callback' not in log
    assert 'exited unexpectedly' in log
    (OUT/'verification.json').write_text(json.dumps({'status':'passed','checks':checks,'workspace':str(home),'log':str(home/'logs/companion.log')},indent=2),encoding='utf-8')
    print('RECOVERY_PASSED',checks)
finally:
    stopped=run('--stop-if-idle')
    if stopped.returncode:
        # Only this test-owned installation may be killed after a failed test.
        quoted=str(APP).replace("'","''")
        script=f"$qaRoot='{quoted}';Get-CimInstance Win32_Process | Where-Object {{$_.ExecutablePath -and $_.ExecutablePath.StartsWith($qaRoot+'\\',[StringComparison]::OrdinalIgnoreCase) -and $_.CommandLine -match '--serve|--supervise'}} | ForEach-Object {{Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue}}"
        subprocess.run(['powershell.exe','-NoProfile','-Command',script],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        time.sleep(1)
    for name,value in before.items():
        p=APP/'companion'/name
        if value is None:p.unlink(missing_ok=True)
        else:p.write_bytes(value)
