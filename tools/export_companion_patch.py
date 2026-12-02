"""Create an allowlisted, checksummed portal update without user data or config."""
from pathlib import Path
import hashlib,json,shutil,sys,zipfile

ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

SCRIPT=r'''param([Parameter(Mandatory=$true)][string]$TargetRoot,[string]$RollbackBackup)
$ErrorActionPreference='Stop'
$target=[IO.Path]::GetFullPath($TargetRoot).TrimEnd('\','/')
if(-not(Test-Path -LiteralPath (Join-Path $target 'deploy.json')) -or -not(Test-Path -LiteralPath (Join-Path $target 'deployment/common.ps1'))){throw 'Target is not a packaged Zhiying portal.'}
$settings=Get-Content -LiteralPath (Join-Path $target 'deploy.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if(Get-NetTCPConnection -State Listen -LocalPort ([int]$settings.port) -ErrorAction SilentlyContinue){throw 'Stop this portal using its stop.ps1 before applying or rolling back. No files changed.'}
function SafePath([string]$Root,[string]$Relative){
    if([IO.Path]::IsPathRooted($Relative) -or $Relative -match '(^|[\\/])\.\.([\\/]|$)'){throw 'Invalid manifest path'}
    $rootPath=[IO.Path]::GetFullPath($Root).TrimEnd('\','/')
    $full=[IO.Path]::GetFullPath((Join-Path $rootPath $Relative))
    if(-not $full.StartsWith($rootPath+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Path escapes package root'}
    $cursor=$full
    while($cursor -and $cursor.Length -ge $rootPath.Length){
        if(Test-Path -LiteralPath $cursor){if((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw ('Reparse point is not allowed: '+$cursor)}}
        $cursor=Split-Path $cursor -Parent
    }
    return $full
}
function Digest([string]$Path){
    $stream=[IO.File]::OpenRead($Path);$algorithm=[Security.Cryptography.SHA256]::Create()
    try{return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}
    finally{$stream.Dispose();$algorithm.Dispose()}
}
if($RollbackBackup){
    $backup=[IO.Path]::GetFullPath($RollbackBackup)
    if(-not $backup.StartsWith((Join-Path $target '.patch-backups')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Rollback backup must belong to this portal'}
    $record=Get-Content -LiteralPath (Join-Path $backup 'rollback.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if($record.target -ne $target){throw 'Backup target mismatch'}
    foreach($entry in $record.files){
        $dest=SafePath $target $entry.path
        if(Test-Path -LiteralPath $dest){$digest=Digest $dest;if($digest -ne $entry.after -and $digest -ne $entry.before){throw ('File changed since patch: '+$entry.path)}}
        if($entry.existed){$original=SafePath (Join-Path $backup 'files') $entry.path;if((Digest $original) -ne $entry.before){throw 'Backup checksum failed'}}
    }
    foreach($entry in $record.files){
        $dest=SafePath $target $entry.path
        if($entry.existed){New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null;Copy-Item -LiteralPath (SafePath (Join-Path $backup 'files') $entry.path) -Destination $dest -Force}
        elseif(Test-Path -LiteralPath $dest){Remove-Item -LiteralPath $dest}
    }
    Write-Output 'Portal files restored. Data and deploy.json were not modified. Run start-packaged.ps1.'
    exit 0
}
$manifest=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$package=Get-Content -LiteralPath (Join-Path $target 'PACKAGE.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if($package.tag -notin @($manifest.base_tag,$manifest.tag)){throw 'This patch targets a different deployment version. Use the full deployment ZIP in a new directory.'}
foreach($entry in $manifest.files){
    if($entry.path -match '^(deploy\.json|data[\\/]|logs[\\/]|web-runtime[\\/])'){throw 'Protected path in manifest'}
    $source=SafePath (Join-Path $PSScriptRoot 'payload') $entry.path
    if((Digest $source) -ne $entry.sha256){throw ('Patch checksum failed: '+$entry.path)}
    $dest=SafePath $target $entry.path
    if(Test-Path -LiteralPath $dest){$current=Digest $dest;if($current -ne $entry.before -and $current -ne $entry.sha256){throw ('Locally modified file: '+$entry.path+'. Back up changes and use the full package.') }}
    elseif($entry.before){throw ('Expected original file missing: '+$entry.path)}
}
$backup=SafePath $target ('.patch-backups/'+$manifest.tag+'-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$entries=@()
foreach($entry in $manifest.files){
    $dest=SafePath $target $entry.path;$existed=Test-Path -LiteralPath $dest;$before=$null
    if($existed){$before=Digest $dest;$saved=SafePath (Join-Path $backup 'files') $entry.path;New-Item -ItemType Directory -Force -Path (Split-Path $saved -Parent) | Out-Null;Copy-Item -LiteralPath $dest -Destination $saved}
    $entries+=@{path=$entry.path;existed=$existed;before=$before;after=$entry.sha256}
}
@{target=$target;files=$entries} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup 'rollback.json') -Encoding UTF8
try {
    foreach($entry in $manifest.files){
        $dest=SafePath $target $entry.path;New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null
        Copy-Item -LiteralPath (SafePath (Join-Path $PSScriptRoot 'payload') $entry.path) -Destination $dest -Force
        if((Digest $dest) -ne $entry.sha256){throw ('Written file checksum failed: '+$entry.path)}
    }
} catch {Write-Host ('Patch interrupted. Rollback backup: '+$backup) -ForegroundColor Red;throw}
Write-Output ('Patch complete. Backup: '+$backup)
Write-Output ('Run start-packaged.ps1. Each employee must install version '+$manifest.version+' through the web download ZIP.')
'''

def main():
    release=Path(sys.argv[1]).resolve();base=Path(sys.argv[2]).resolve()
    report=json.loads((release/'delivery.json').read_text('utf-8'));stage=Path(report['stage'])
    new=json.loads((stage/'PACKAGE.json').read_text());old=json.loads((base/'PACKAGE.json').read_text())
    assert json.loads((stage/'WEB-RUNTIME.json').read_text())['packages']==json.loads((base/'WEB-RUNTIME.json').read_text())['packages'],'Web runtime changes require full deployment'
    folder=release/'_patch'/('zhiying-patch-'+new['tag']);folder.mkdir(parents=True,exist_ok=True)
    entries=[]
    for path in sorted(stage.rglob('*')):
        rel=path.relative_to(stage)
        if not path.is_file() or rel.parts[0] in ('web-runtime','data','logs') or str(rel)=='deploy.json':continue
        previous=base/rel;digest=sha(path);before=sha(previous) if previous.is_file() else None
        if digest==before:continue
        dest=folder/'payload'/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
        entries.append({'path':rel.as_posix(),'sha256':digest,'before':before})
    (folder/'manifest.json').write_text(json.dumps({'base_tag':old['tag'],'tag':new['tag'],'version':new['client_version'],'files':entries},indent=2),encoding='utf-8')
    (folder/'apply-patch.ps1').write_text(SCRIPT,encoding='utf-8-sig')
    readme=f'''# 知映 {new['client_version']} 补丁包

适用于此前交付的 `web-local-5187-{old['tag']}` 门户包；其他版本请使用完整部署包。包含新客户端 EXE，因此体积接近 335 MB。补丁不重装门户 Python，不修改 deploy.json、业务数据、日志和用户工作区。

1. 等待成片发布上传完成，在旧门户根目录运行 `.\\stop.ps1`，备份业务数据。
2. 将本补丁完整解压至独立目录，在补丁目录执行（替换实际路径）：

```powershell
.\\apply-patch.ps1 -TargetRoot "E:\\video_platform\\zhiying-web-local-5187"
```

3. 返回旧门户目录，运行 `.\\start-packaged.ps1`，刷新网页。监听地址沿用 deploy.json（默认 0.0.0.0:5187）。如有静态缓存，同步刷新 HTML 与资源。
4. **每台用户电脑也需更新至 {new['client_version']}**：网页下载 ZIP，解压后执行 install.bat，按向导安装。计算任务完成后才能升级；保留原工作区即可保留草稿和授权。本版修复片头黑帧封面及初始预览，旧封面自动刷新，无需重新上传素材。

补丁先核对所有文件、基线版本和本地修改，再备份受影响文件到门户 `.patch-backups`，最后覆盖。旧的哈希前端文件保留以兼容已打开页面；不会删除素材。若文件有自定义修改会拒绝覆盖，改用完整包并人工合并配置。

回退：先停止门户，再执行下列命令，将 Backup 路径替换成应用补丁时打印的目录，然后重新启动门户。

```powershell
.\\apply-patch.ps1 -TargetRoot "E:\\video_platform\\zhiying-web-local-5187" -RollbackBackup "E:\\video_platform\\zhiying-web-local-5187\\.patch-backups\\实际备份目录"
```

回退只恢复门户文件，不回退员工计算组件与业务数据。新多音轨草稿不能交由旧 1.0.0 组件编辑，避免丢失新字段。生产切换前仍需在企业 HTTPS、SSO 与远程电脑上联调。
'''
    (folder/'README.md').write_text(readme,encoding='utf-8')
    dest=release/f"zhiying-web-local-patch-5187-{new['tag']}.zip"
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in folder.rglob('*'):
            if p.is_file():z.write(p,folder.name+'/'+p.relative_to(folder).as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.exe' else zipfile.ZIP_DEFLATED)
    item={'kind':'patch','path':str(dest),'bytes':dest.stat().st_size,'sha256':sha(dest)};report['files']=[p for p in report['files'] if p['kind']!='patch']+[item]
    (release/'delivery.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (release/'SHA256SUMS.txt').write_text(''.join(p['sha256']+'  '+Path(p['path']).name+'\n' for p in report['files']),encoding='ascii')
    print(json.dumps({'patch':item,'stage':str(folder),'files':len(entries)}),flush=True)

if __name__=='__main__':main()
