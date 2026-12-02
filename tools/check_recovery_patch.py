from pathlib import Path
import subprocess,json,re,time,urllib.request
ROOT=Path(__file__).resolve().parents[1]
APP=Path(json.loads((ROOT/'output/release112/installer.json').read_text('utf-8-sig'))['app'])
PATCH=ROOT/'output/connection-recovery-patch-qa/zhiying-connection-recovery-patch'
names=['launch.py','process_guard.py','windows_transport.py']
before={name:(APP/'companion'/name).read_bytes() if (APP/'companion'/name).exists() else None for name in names}
def ps(*args):
    r=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(PATCH/'apply.ps1'),'-Mode','Client','-TargetRoot',str(APP),*args],capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    assert r.returncode==0,r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace')
    return r.stdout.decode('utf-8',errors='replace')
backup=None
try:
    ps('-CheckOnly');output=ps()
    name=re.search(r'PATCH_COMPLETE\. Backup: (.+)',output).group(1).strip().split('\\')[-1]
    backup=APP/'.stability-patch-backups'/name
    with urllib.request.urlopen('http://127.0.0.1:17877/agent/health') as r:assert json.load(r)['status']=='running'
    ps('-CheckOnly');ps() # Applying twice must not reject the updated launcher.
    output=ps('-RollbackBackup',str(backup));backup=None
    for name,data in before.items():
        p=APP/'companion'/name
        if data is None:assert not p.exists()
        else:assert p.read_bytes()==data
    with urllib.request.urlopen('http://127.0.0.1:17877/agent/health') as r:assert json.load(r)['status']=='running'
    out=ROOT/'output/delivery/connection-recovery-20261127'
    (out/'patch-verification.json').write_text(json.dumps({'status':'passed','checks':['final ZIP preflight','isolated client patch and start','repeat application accepts updated launcher and stops supervisor before replacement','rollback restores original launcher, removes patch-only helpers and starts original service']},indent=2),encoding='utf-8')
    print('RECOVERY_PATCH_APPLY_REAPPLY_ROLLBACK_PASSED')
finally:
    if backup:ps('-RollbackBackup',str(backup))
    subprocess.run([str(APP/'runtime/python.exe'),str(APP/'companion/launch.py'),'--stop-if-idle'],capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
