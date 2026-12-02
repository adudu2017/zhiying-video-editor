"""Build an isolated Windows web-portal deployment, plus a source-only archive."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib
import importlib.metadata as metadata
import json
import shutil
import sys
import zipfile
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT=Path(__file__).resolve().parents[1]
PORT=5187
TAG=datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
DEST=ROOT/'output/delivery'/f'web-local-{PORT}-{TAG}'
STAGE=DEST/'_stage'/f'zhiying-web-local-{PORT}'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def write(name,text):
    p=STAGE/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8-sig' if p.suffix=='.ps1' else 'utf-8')


def copy(source,relative):
    target=STAGE/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)


def web_dependencies():
    pending=[Requirement('fastapi==0.115.12'),Requirement('uvicorn==0.34.3')];found={}
    while pending:
        r=pending.pop();name=canonicalize_name(r.name)
        if (r.marker and not r.marker.evaluate({'extra':''})) or name in found:continue
        d=metadata.distribution(r.name)
        if r.specifier and d.version not in r.specifier:raise RuntimeError(f'Incompatible dependency: {r}')
        found[name]=d;pending.extend(Requirement(v) for v in d.requires or [])
    return found


def main():
    STAGE.mkdir(parents=True,exist_ok=False)
    for folder in ('editor','app','companion'):
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and not set(p.parts)&{'node_modules','__pycache__','.cache'} and p.suffix not in ('.pyc','.db','.log') and not p.name.startswith('.env'):
                copy(p,p.relative_to(ROOT))
    for p in (ROOT/'tests').glob('test_editor*.py'):copy(p,p.relative_to(ROOT))
    copy(ROOT/'tests/test_companion.py','tests/test_companion.py')
    for name in ('package.json','package-lock.json','pyproject.toml','poetry.lock','poetry.toml','POETRY.md'):
        copy(ROOT/name,name)
    copy(Path(__file__),'tools/export_companion_deploy.py')
    for name in ('check_companion_feedback.mjs','check_companion_deploy.mjs','check_release11.mjs','check_installer11.ps1','check_patch11.mjs','check_covers11.mjs','export_companion_patch.py'):
        copy(ROOT/'tools'/name,'tools/'+name)
    feedback=ROOT/'output/local-companion/feedback-fix/verification.json'
    if feedback.is_file():copy(feedback,'verification/connection-feedback-validation.json')
    cover_evidence=ROOT/'output/cover-fix/verification.json'
    if cover_evidence.is_file():copy(cover_evidence,'verification/cover-fix-browser.json')
    for name in ('browser.json','installer.json','validation.json'):
        evidence=ROOT/'output/release11'/name
        if evidence.is_file():copy(evidence,'verification/release11-'+name)
    copy(ROOT/'README.md','docs/project-history.md')
    copy(ROOT/'output/local-companion/verification.json','verification/previous-feature-validation.json')
    copy(ROOT/'output/local-companion/browser-verification.json','verification/previous-browser-validation.json')
    for name in ('zhiying-companion-setup.exe','manifest.json','INSTALL.txt','zhiying-install.zip','offline-manifest.json'):
        copy(ROOT/'output/local-companion/downloads'/name,'downloads/'+name)
    manifest=json.loads((STAGE/'downloads/manifest.json').read_text())
    assert sha(STAGE/'downloads'/manifest['filename'])==manifest['sha256']
    # This interpreter contains only the web dependencies, not the native compute stack.
    shutil.copytree(Path(sys.base_prefix),STAGE/'web-runtime',ignore=shutil.ignore_patterns('site-packages','__pycache__','*.pyc','Scripts','include','libs','test','tests','idlelib','ensurepip','tkinter','tcl'))
    site=STAGE/'web-runtime/Lib/site-packages';site.mkdir(parents=True,exist_ok=True)
    versions={}
    for name,d in sorted(web_dependencies().items()):
        base=Path(d.locate_file('')).resolve();versions[name]=d.version
        for f in d.files or []:
            source=Path(d.locate_file(f)).resolve()
            if not source.is_file() or base not in source.parents or source.suffix=='.pyc' or '__pycache__' in source.parts:continue
            target=site/source.relative_to(base);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    write('WEB-RUNTIME.json',json.dumps({'python':sys.version,'packages':versions,'native_compute':False},indent=2))
    write('deployment/requirements-web.lock.txt','\n'.join(f'{n}=={v}' for n,v in sorted(versions.items()))+'\n')
    write('deploy.json',json.dumps({'port':PORT,'host':'0.0.0.0','data_dir':f'data/portal-{PORT}','downloads_dir':'downloads','forwarded_allow_ips':'127.0.0.1'},indent=2))
    write('deployment/common.ps1',r'''$ErrorActionPreference='Stop'
$instanceRoot=Split-Path $PSScriptRoot -Parent
$settings=Get-Content -LiteralPath (Join-Path $instanceRoot 'deploy.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$instancePort=[int]$settings.port
if($instancePort -lt 1024 -or $instancePort -gt 65535){throw 'deploy.json port must be 1024..65535'}
function Resolve-InstancePath([string]$Value){
    if([IO.Path]::IsPathRooted($Value)){return [IO.Path]::GetFullPath($Value)}
    return [IO.Path]::GetFullPath((Join-Path $instanceRoot $Value))
}
$instanceData=Resolve-InstancePath $settings.data_dir
$instanceDownloads=Resolve-InstancePath $settings.downloads_dir
$instancePython=if($env:EDITOR_WEB_PYTHON){$env:EDITOR_WEB_PYTHON}else{Join-Path $instanceRoot 'web-runtime/python.exe'}
if(-not (Test-Path -LiteralPath $instancePython)){throw 'Web Python missing. Extract the complete deployment ZIP or set EDITOR_WEB_PYTHON.'}
$instanceLogs=Join-Path $instanceRoot ('logs/portal-'+$instancePort)
$statePath=Join-Path $instanceLogs 'instance.json'
''')
    write('start-packaged.ps1',r'''# Runs only this deployment's lightweight portal, in the background.
. "$PSScriptRoot/deployment/common.ps1"
if(Get-NetTCPConnection -LocalPort $instancePort -State Listen -ErrorAction SilentlyContinue){throw "Port $instancePort is already in use. Nothing was stopped; use stop.ps1 for this instance or change deploy.json."}
New-Item -ItemType Directory -Force -Path $instanceLogs,$instanceData | Out-Null
$env:APP_DATA=$instanceData
$env:EDITOR_DOWNLOADS=$instanceDownloads
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$argsList=@('-m','uvicorn','editor.portal:app','--app-dir',('"'+$instanceRoot+'"'),'--host',[string]$settings.host,'--port',[string]$instancePort,'--workers','1','--proxy-headers','--forwarded-allow-ips',[string]$settings.forwarded_allow_ips)
$process=Start-Process -FilePath $instancePython -ArgumentList $argsList -WorkingDirectory $instanceRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $instanceLogs 'server.out.log') -RedirectStandardError (Join-Path $instanceLogs 'server.err.log')
@{pid=$process.Id;root=$instanceRoot;port=$instancePort;data=$instanceData;started=$process.StartTime.ToUniversalTime().ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding UTF8
for($i=0;$i -lt 60;$i++){
    $process.Refresh()
    if($process.HasExited){throw "Portal exited. See $instanceLogs/server.err.log"}
    try{$health=Invoke-RestMethod ("http://127.0.0.1:"+$instancePort+'/healthz') -TimeoutSec 2;if($health.mode -eq 'web-portal' -and $health.compute -eq $false){Write-Output "Portal ready: http://localhost:$instancePort/ (listen $($settings.host):$instancePort). Use enterprise HTTPS for remote clients.";exit 0}}catch{}
    Start-Sleep -Milliseconds 250
}
throw "Portal startup timed out. Inspect $instanceLogs before retrying."
''')
    write('deployment/check_idle.py',r'''import sqlite3,sys
from pathlib import Path
p=Path(sys.argv[1])/'platform.db'
if p.is_file():
    with sqlite3.connect(f'file:{p.as_posix()}?mode=ro',uri=True) as c:
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='client_exports'").fetchone():
            if c.execute("SELECT 1 FROM client_exports WHERE state='uploading'").fetchone():
                print('Uploads are active. Wait before stopping the portal.');sys.exit(2)
''')
    write('stop.ps1',r'''. "$PSScriptRoot/deployment/common.ps1"
if(-not(Test-Path -LiteralPath $statePath)){throw 'No instance state for this deployment. No process was stopped.'}
$state=Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
$target=Get-CimInstance Win32_Process -Filter "ProcessId=$($state.pid)"
if(-not $target){Write-Output 'This instance is already stopped.';exit 0}
$cmd=[string]$target.CommandLine
$ownedRoot=[regex]::Escape([string]$state.root)
$ownedPort=[regex]::Escape([string]$state.port)
if($state.root -ne $instanceRoot -or $cmd -notmatch 'uvicorn\s+editor\.portal:app' -or $cmd -notmatch ('--app-dir\s+"?'+$ownedRoot+'"?(?:\s|$)') -or $cmd -notmatch ('--port\s+'+$ownedPort+'(?:\s|$)')){throw 'Process identity does not match this deployment. No process was stopped.'}
$process=Get-Process -Id $state.pid
if([math]::Abs(($process.StartTime.ToUniversalTime()-[datetime]::Parse($state.started).ToUniversalTime()).TotalSeconds) -gt 2){throw 'PID has been reused. No process was stopped.'}
& $instancePython (Join-Path $PSScriptRoot 'deployment/check_idle.py') $state.data
if($LASTEXITCODE -ne 0){throw 'Wait for active uploads to finish. No process was stopped.'}
Stop-Process -Id $state.pid
Wait-Process -Id $state.pid -Timeout 15 -ErrorAction SilentlyContinue
Write-Output "Stopped this portal instance on port $($state.port). Local compute assistants are unaffected."
''')
    write('restart.ps1',r'''. "$PSScriptRoot/deployment/common.ps1"
if(Test-Path -LiteralPath $statePath){& "$PSScriptRoot/stop.ps1";if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}}
& "$PSScriptRoot/start-packaged.ps1"
''')
    write('start-web.ps1',r'''& "$PSScriptRoot/start-packaged.ps1"
exit $LASTEXITCODE
''')
    write('editor/start.ps1',r'''& "$PSScriptRoot/../start-packaged.ps1"
exit $LASTEXITCODE
''')
    write('editor/restart.ps1',r'''param([switch]$SkipFrontendBuild)
& "$PSScriptRoot/../restart.ps1"
exit $LASTEXITCODE
''')
    vite=STAGE/'editor/frontend/vite.config.ts'
    vite.write_text(vite.read_text('utf-8').replace('http://127.0.0.1:5177','http://127.0.0.1:5187').replace('port: 5178','port: 5188'),encoding='utf-8')
    write('deployment/nginx-https.example.conf',r'''# Merge into your enterprise HTTPS + SSO gateway. Replace domain/cert paths.
# A remote gateway must be explicitly added to deploy.json forwarded_allow_ips.
server {
    listen 443 ssl;
    server_name video-editor.company.example;
    ssl_certificate /path/to/fullchain.pem;
    ssl_certificate_key /path/to/private.key;
    client_max_body_size 20g;
    location / {
        proxy_pass http://127.0.0.1:5187;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_http_version 1.1;
        proxy_request_buffering off;
        proxy_read_timeout 1800s;
        proxy_send_timeout 1800s;
    }
}
# SSO is configured by your gateway, not by this sample. The native assistant
# uses bearer credentials for /api/transfers/{id}/media and /withdraw; those
# routes must support non-interactive bearer access, not redirect to login.
''')
    readme='''# 知映网页＋本地计算组件：5187 独立部署包

## Windows 服务器快速启动

1. 将整个部署 ZIP 解压到新目录，例如 `E:\\video_platform\\zhiying-web-local-5187`。不要覆盖旧的 5177 部署。
2. 在新目录打开 PowerShell，运行：

```powershell
.\\start-packaged.ps1
```

3. 本机验证地址为 `http://localhost:5187/`；服务监听 `0.0.0.0:5187`。
4. 重启运行 `.\\restart.ps1`，停止运行 `.\\stop.ps1`。已有 `.\\editor\\restart.ps1 -SkipFrontendBuild` 调用也可使用。脚本只处理由本包启动且进程身份匹配的门户；本地助手和原 5177 实例不受影响。

本包包含 Windows x64 Python 3.12 的轻量门户运行环境、已构建 React 前端和完整客户端安装包。部署启动不要求安装 Node、Poetry、FFmpeg 或模型，也不需要执行 pip。源码保留 Poetry 配置用于开发；**源码 ZIP 不含运行环境与客户端安装包，直接部署请使用 deploy ZIP**。

如企业策略禁止脚本执行，请由管理员按组织策略允许这些已审阅脚本，不必修改全局执行策略。

## 端口与目录

| 用途 | 默认值 |
|---|---|
| 新门户监听 | `0.0.0.0:5187` |
| 开发前端（可选） | `5188` |
| 用户电脑计算组件 | `127.0.0.1:17877` |
| 门户数据 | `data/portal-5187` |
| 门户日志 | `logs/portal-5187` |
| 网页提供下载的安装包 | `downloads/zhiying-companion-setup.exe` |

通过 `deploy.json` 调整门户端口、数据目录和下载目录。先停止当前实例，再修改配置。目录可以指定绝对路径；新包默认使用独立目录，不继承原实例的 APP_DATA。不同服务进程不要共用同一门户数据库。

**17877 是员工电脑上的本地端口，不是服务器对外端口，不需要开放防火墙。** 新旧网页可以使用同一个已安装的助手，但授权按完整网页地址区分；换域名或端口后需要重新连接一次。

## 企业线上访问

企业其他电脑访问必须配置浏览器信任的 HTTPS 地址，通过网关反向代理到 5187。普通 `http://服务器IP:5187` 可检查门户是否可达，但新 Chrome 可能阻止该非安全网页连接本机助手，不能把 HTTP 可打开当作剪辑链路已通过。

参考 `deployment/nginx-https.example.conf` 配置 HTTPS、Host、协议转发、上传上限和超时。实际证书和 SSO 由企业环境提供；如代理不在本机，设置 `deploy.json` 的 `forwarded_allow_ips` 为明确的可信代理 IP。不要使用 `*` 信任任意代理。

门户应放在企业访问网关之后；本轮没有新增组织登录系统。发布时本地助手用发布专用 Bearer 凭据访问上传/撤销接口，网关须支持该非交互认证路径。当前发布成片保存在门户磁盘，没有新增 COS 直传。

## 员工首次使用

1. 打开企业 HTTPS 网页，下载约 335 MB 的 `zhiying-install.zip`。完整解压后运行 `install.bat`，直接打开同目录 EXE 的中文安装向导，不再二次下载。程序包含 FFmpeg、SenseVoice Small INT8、VAD 和 Python，无需再手工安装模型。
2. 启动助手，打开本地连接面板，将六位连接码输入网页；如 Chrome 询问本地网络访问权限，请允许。
3. 网页校验通过后进行剪辑。识别和导出在用户电脑运行，只有点击发布才上传最终成片。

安装包约 335 MB，尚未使用企业证书签名；企业分发可签名后更新 downloads/manifest.json 中的 SHA-256。PPT 导入的 LibreOffice/Poppler 仍是可选外部依赖。当前已验证路径不要求浏览器扩展。

## 连接与任务刷新说明

- 网页使用非安全 HTTP 地址时，会在连接按钮旁明确提示 HTTPS 前置条件，不会反复向本地助手发送无效请求。请配置受浏览器信任的 HTTPS 反向代理，再在新地址获取并输入当前电脑助手的连接码。不要把服务器的 localhost 地址用于员工电脑，也不要关闭浏览器安全限制。
- 连接码 5 分钟有效、仅能使用一次；无效、过期、网络失败会显示具体提示。点击“重新检测”会重新获取安装包和组件信息，显示最近检测时间与检测次数。
- 任务进行时约每 2 秒刷新，空闲时每 30 秒刷新；页面隐藏、组件未连接或授权失效时暂停轮询。恢复连接后继续获取任务状态，已挂载的编辑内容保留在页面。
- **本版同时更新网页与计算组件，员工电脑需安装 1.1.0。仅替换门户不能修复导出、多音轨或字幕分段。** 安装升级前完成正在执行的任务，更换门户包后请重新加载网页；如使用反向代理静态资源缓存，请同步更新 HTML 和对应的哈希资源。

## 本版新增与修复

- 恢复已保存授权期间显示加载状态，避免安装页闪现；任务轮询继续在空闲/隐藏页面时降频或暂停。
- 成片下载使用附件响应，直接打开媒体链接也可播放；跨来源素材及成品封面带正确加载设置，失败显示默认封面。
- 新增音轨页，最多 16 条配音、背景音乐或音效；支持拖动位置、源音频裁剪、循环、音量、静音、淡入淡出，预览与 MP4/MP3 导出同时混音。总时长由主素材决定。
- 固定 SenseVoice，语言只保留自动识别/简体中文；中文统一为简体。按标点和停顿分段、合并短碎片，长句仍有限长，需人工校对。既有字幕不自动改写，可重新识别后应用。
- 导入区域支持拖入真实文件；网页 URL 和图片地址请先下载再导入。
- 首次安装有 D 盘时优先安装到 D 盘用户目录，允许自定义程序与工作区目录；无 D 盘时回退到当前用户目录。**升级保留原目录，不自动移动旧资料**。迁移工作区需先退出服务、备份并复制完整工作区，再选择新位置；有 settings.json 自定义绝对路径时须同步修改。详情见 companion/README.md。

## 数据与回退

包内没有业务素材、数据库、账号凭据、连接授权或开发机 settings.json。旧服务的素材和草稿不会被自动迁移。新工作区默认位于选定程序目录的 workspace，数据、日志、缓存在该目录内；同一台已有组件的电脑默认继续使用原工作区。

并行验证通过后，再切换企业网关指向新实例。切换前等待成片上传完成并备份门户数据。回退时停止新实例，把网关切回旧实例；保持新实例数据以便核查，避免把新旧数据库直接覆盖合并。

## 验证与交付

`verification/release11-*.json` 记录本轮后端、多音轨浏览器流程和安装验证；`previous-*` 是此前版本验证，不能替代本轮检查。发布包解压测试结果另见交付目录的 `deployment-verification.json`。这些记录不代表企业 HTTPS、SSO、浏览器策略和跨电脑联调已完成。

SHA256SUMS.txt 用于核对下载完整性，不代替企业代码签名。更完整的客户端安装、卸载和版本管理说明见 `companion/README.md`。
'''
    readme=readme.replace('员工电脑需安装 1.1.0','员工电脑需安装 '+manifest['version'])
    readme=readme.replace('## 本版新增与修复','## 本版新增与修复\n\n本版 '+manifest['version']+' 修复片头黑场导致的黑色封面：有限采样选择非黑帧、旧缓存自动更新、成片首次打开显示封面，播放或定位后恢复真实画面。素材预览增加 poster，草稿封面限定在首片段裁剪范围内。无需重新上传素材。\n')
    write('README.md',readme);(DEST/'部署与启动说明.md').write_text(readme,encoding='utf-8')
    write('PACKAGE.json',json.dumps({'tag':TAG,'default_port':PORT,'bind':'0.0.0.0','client_port':17877,'client_version':manifest['version'],'client_sha256':manifest['sha256'],'platform':'Windows x64','contains_customer_data':False},indent=2))
    paths=[]
    for kind in ('deploy','source'):
        dest=DEST/f'zhiying-web-local-{kind}-{PORT}-{TAG}.zip'
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for p in STAGE.rglob('*'):
                rel=p.relative_to(STAGE)
                if not p.is_file():continue
                if kind=='source' and rel.parts[0] in ('web-runtime','downloads'):continue
                z.write(p,STAGE.name+'/'+rel.as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.exe' and rel.parts[0]=='downloads' else zipfile.ZIP_DEFLATED)
        paths.append({'kind':kind,'path':str(dest),'bytes':dest.stat().st_size,'sha256':sha(dest)})
    (DEST/'SHA256SUMS.txt').write_text(''.join(p['sha256']+'  '+Path(p['path']).name+'\n' for p in paths),encoding='ascii')
    report={'directory':str(DEST),'stage':str(STAGE),'files':paths}
    (DEST/'delivery.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':main()
