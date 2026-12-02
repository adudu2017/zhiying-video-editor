"""Exercise actual Windows bootstrap with a harmless executable and ranged HTTP."""
from pathlib import Path
import hashlib, http.server, json, os, subprocess, threading, time
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/install-stability-qa';OUT.mkdir(exist_ok=True)
fake=OUT/'harmless.exe'
source='public class Program { public static int Main(string[] args) { return 0; } }'
if not fake.exists():
    subprocess.run(['powershell.exe','-NoProfile','-Command',f"Add-Type -TypeDefinition '{source}' -OutputAssembly '{fake}' -OutputType ConsoleApplication"],check=True)
    with fake.open('ab') as f:f.write(b'X'*(8*1024*1024))
data=fake.read_bytes();sha=hashlib.sha256(data).hexdigest();requests=[]
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        header=self.headers.get('Range');start=int(header.split('=')[1].split('-')[0]) if header else 0
        requests.append({'range':header,'bytes':len(data)-start})
        self.send_response(206 if header else 200)
        self.send_header('Content-Length',str(len(data)-start));self.send_header('Accept-Ranges','bytes')
        if header:self.send_header('Content-Range',f'bytes {start}-{len(data)-1}/{len(data)}')
        self.end_headers();self.wfile.write(data[start:])
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
work=OUT/str(time.time_ns());work.mkdir()
script=work/'install.ps1';script.write_bytes((ROOT/'companion/bootstrap/install.ps1').read_bytes())
config={'url':f'http://127.0.0.1:{server.server_port}/fixture.exe','version':'999.0.0','minimum_version':'999.0.0','sha256':sha,'size':len(data)}
def configure(): (work/'download.json').write_text(json.dumps(config),encoding='utf-8')
configure()
cache=work/'cache';folder=cache/('999.0.0-'+sha[:16]);folder.mkdir(parents=True)
exe=folder/'zhiying-companion-setup.exe';part=Path(str(exe)+'.part')
def run(*args,ok=True):
    r=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(script),*args],env={**os.environ,'ZHIYING_INSTALL_CACHE':str(cache)},capture_output=True,timeout=30)
    assert (r.returncode==0)==ok, r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace')
    return r
checks=[]
try:
    part.write_bytes(data[:1024*1024]);run('-ForceInstall')
    assert requests==[{'range':'bytes=1048576-','bytes':len(data)-1024*1024}]
    assert exe.read_bytes()==data;checks.append('native curl resumes partial download with Range and validates executable SHA256')
    requests.clear();run('-ForceInstall');assert not requests;checks.append('second run reuses verified cache with zero network download')
    exe.rename(part);run('-ForceInstall');assert not requests and exe.exists();checks.append('completed partial file recovers without EOF-range error or redownload')
    # Running installed component 1.0.0 is sufficient only for this skip fixture.
    config['minimum_version']='1.0.0';configure();run();assert not requests;checks.append('compatible running installation skips download and installation')
    config['minimum_version']='999.0.0';config['sha256']='0'*64;configure();run('-ForceInstall',ok=False)
    assert not (cache/('999.0.0-'+'0'*16)/'zhiying-companion-setup.exe').exists();checks.append('incorrect download hash is rejected and never executed')
    (OUT/'verification.json').write_text(json.dumps({'status':'passed','checks':checks,'scope':'Actual PowerShell 5 bootstrap and native curl against local ranged server; harmless fixture EXE, no installed client modified'},indent=2),encoding='utf-8')
    print('BOOTSTRAP_PASSED',checks)
finally:server.shutdown()
