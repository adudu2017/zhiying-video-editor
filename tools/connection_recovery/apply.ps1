param(
    [Parameter(Mandatory=$true)][ValidateSet('Client')][string]$Mode,
    [string]$TargetRoot,
    [string]$RollbackBackup,
    [switch]$CheckOnly,
    [switch]$RecoverStale
)
$ErrorActionPreference='Stop'
function SafePath([string]$Root,[string]$Relative){
    if([IO.Path]::IsPathRooted($Relative) -or $Relative -match '(^|[\\/])\.\.([\\/]|$)'){throw 'Invalid relative path'}
    $base=[IO.Path]::GetFullPath($Root).TrimEnd([char]92,[char]47)
    $full=[IO.Path]::GetFullPath((Join-Path $base $Relative))
    if(-not $full.StartsWith($base+[char]92,[StringComparison]::OrdinalIgnoreCase)){throw 'Path escapes root'}
    $cursor=$full
    while($cursor -and $cursor.Length -ge $base.Length){
        if(Test-Path -LiteralPath $cursor){if((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw ('Reparse point not supported: '+$cursor)}}
        $cursor=Split-Path $cursor -Parent
    }
    return $full
}
function Digest([string]$Path){
    $stream=[IO.File]::OpenRead($Path);$algorithm=[Security.Cryptography.SHA256]::Create()
    try{return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}
    finally{$stream.Dispose();$algorithm.Dispose()}
}
$manifest=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if(-not $TargetRoot){
    if($Mode -eq 'Portal'){throw 'Provide -TargetRoot with the portal directory'}
    $TargetRoot=Get-ItemPropertyValue -Path 'HKCU:\Software\Zhiying\Companion' -Name InstallDir -ErrorAction SilentlyContinue
    if(-not $TargetRoot){$TargetRoot=Join-Path $env:LOCALAPPDATA 'ZhiyingCompanion/application'}
}
$target=[IO.Path]::GetFullPath($TargetRoot).TrimEnd([char]92,[char]47)
$entries=@($manifest.files | Where-Object {$_.modes -contains $Mode})
if($Mode -eq 'Portal'){
    $config=Get-Content -LiteralPath (SafePath $target 'deploy.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if(-not(Test-Path -LiteralPath (SafePath $target 'deployment/common.ps1'))){throw 'Not a packaged portal'}
    $port=[int]$config.port
}else{
    $port=17877
    $python=SafePath $target 'runtime/python.exe'
    $launcher=SafePath $target 'companion/launch.py'
    if(-not(Test-Path -LiteralPath $python) -or (Digest $launcher) -notin @($manifest.launcher_sha256)){throw 'Expected an existing 1.1.0 or 1.1.1 client installation'}
}
# Validate the entire payload and baseline before stopping anything or writing.
foreach($entry in $entries){
    if((Digest (SafePath (Join-Path $PSScriptRoot 'payload') $entry.path)) -ne $entry.sha256){throw ('Patch checksum failed: '+$entry.path)}
    $dest=SafePath $target $entry.path
    if(-not $RollbackBackup){
        if(Test-Path -LiteralPath $dest){$current=Digest $dest;if($current -notin @($entry.before) -and $current -ne $entry.sha256){throw ('Unsupported version or locally modified file: '+$entry.path)}}
        elseif($entry.before -and -not $entry.allow_missing){throw ('Original file missing: '+$entry.path)}
    }
}
$record=$null
if($RollbackBackup){
    $backup=[IO.Path]::GetFullPath($RollbackBackup)
    $backupRoot=SafePath $target '.stability-patch-backups'
    if(-not $backup.StartsWith($backupRoot+[char]92,[StringComparison]::OrdinalIgnoreCase)){throw 'Backup must belong to this installation'}
    $record=Get-Content -LiteralPath (SafePath $backup 'rollback.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if($record.target -ne $target -or $record.mode -ne $Mode -or $record.patch -ne $manifest.id -or $record.files.Count -ne $entries.Count){throw 'Backup does not match this patch and target'}
    foreach($entry in $record.files){
        $allowed=$entries | Where-Object path -eq $entry.path
        if(-not $allowed -or $entry.after -ne $allowed.sha256 -or ($entry.before -and $entry.before -notin (@($allowed.before)+@($allowed.sha256)))){throw 'Invalid rollback entry'}
        $dest=SafePath $target $entry.path
        if(Test-Path -LiteralPath $dest){if((Digest $dest) -notin @($entry.after,$entry.before)){throw ('File changed after patch: '+$entry.path)}}
        if($entry.existed){if((Digest (SafePath (Join-Path $backup 'files') $entry.path)) -ne $entry.before){throw 'Backup checksum failed'}}
    }
}

function Get-ComponentProcesses {
    $executables=@((SafePath $target 'runtime/python.exe'),(SafePath $target 'runtime/pythonw.exe'))
    $pattern='(?:^|\s)(?:"'+[regex]::Escape($launcher)+'"|'+[regex]::Escape($launcher)+')(?:\s|$)'
    Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -in $executables -and $_.CommandLine -and
        $_.CommandLine.Replace('/','\') -match $pattern -and
        $_.CommandLine -match '--(?:serve|supervise)([ \t]|$)'
    }
}
function Assert-IdleWorkspace {
    $output=& $python -I (Join-Path $PSScriptRoot 'probe-idle.py') $target
    if($LASTEXITCODE -ne 0){throw '无法确认组件任务状态，未结束任何进程。请确认使用安装时的账户及工作区配置。'}
    $state=$output | ConvertFrom-Json
    if($state.active_jobs -gt 0 -or $state.publishing -gt 0){throw ('检测到未结束任务 '+$state.active_jobs+' 个，发布任务 '+$state.publishing+' 个。未强制结束进程，请确认任务状态后再处理。')}
}
function Recover-IdleComponent {
    $targets=@(Get-ComponentProcesses)
    Assert-IdleWorkspace
    Write-Output '正在确认端口持续不可用，以及进程是否仍为空闲状态…'
    for($i=0;$i -lt 5;$i++){
        Start-Sleep -Seconds 1
        if(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue){throw '端口已恢复，请重新运行普通更新；未结束进程。'}
    }
    Assert-IdleWorkspace
    $current=@(Get-ComponentProcesses)
    if($targets.Count -ne $current.Count){throw '组件进程发生变化，请重新检测；未结束进程。'}
    foreach($item in $targets){
        $match=@($current | Where-Object {$_.ProcessId -eq $item.ProcessId -and $_.CreationDate -eq $item.CreationDate})
        if($match.Count -ne 1){throw '组件进程已变化，请重新检测；未结束进程。'}
    }
    # End this installation's supervisor first, so it cannot restart its worker.
    foreach($item in @($targets | Sort-Object @{Expression={$_.CommandLine -match '--supervise'};Descending=$true})){
        $verified=Get-CimInstance Win32_Process -Filter ('ProcessId='+$item.ProcessId)
        if($verified -and $verified.CreationDate -eq $item.CreationDate -and $verified.ExecutablePath -eq $item.ExecutablePath){
            Write-Output ('正在结束失效的组件进程 PID '+$item.ProcessId)
            Stop-Process -Id $item.ProcessId -Force -ErrorAction Stop
        }
    }
    Start-Sleep -Milliseconds 500
    if(@(Get-ComponentProcesses).Count -or (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)){throw '组件尚未完全退出，请重试；未修改程序文件。'}
    Write-Output '失效进程已退出；素材、草稿和授权保持原样。'
}

if($CheckOnly){Write-Output 'CHECK_PASSED: compatible files and valid payload. Nothing was changed.';exit 0}
$listener=Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if($listener){
    if($Mode -eq 'Portal'){throw 'Stop this portal with stop.ps1 before applying or rolling back. No files changed.'}
    foreach($owner in @($listener.OwningProcess | Select-Object -Unique)){
        $process=Get-CimInstance Win32_Process -Filter "ProcessId=$owner"
        if(-not $process.ExecutablePath -or -not $process.ExecutablePath.StartsWith($target+[char]92,[StringComparison]::OrdinalIgnoreCase)){
            throw 'Another client installation is running on 17877. Exit that instance or select its installation directory. No files changed.'
        }
    }
    & $python $launcher --stop-if-idle
    if($LASTEXITCODE -ne 0 -or (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)){throw 'Client has active tasks or cannot stop. Nothing was changed.'}
}
if(-not $listener){
    $stale=@(Get-ComponentProcesses | Where-Object {$_.CommandLine -match '--serve([ \t]|$)'})
    if($stale){
        if(-not $RecoverStale){throw '组件进程仍在运行但端口未监听。请运行 recover-and-update.bat，或加 -RecoverStale 定向恢复；未改动文件。'}
        Recover-IdleComponent
    }
    & $python $launcher --stop-if-idle
    if($LASTEXITCODE -ne 0){throw '组件未能完全停止，请稍后重试；未改动文件。'}
}
if($record){
    foreach($entry in $record.files){
        $dest=SafePath $target $entry.path
        if($entry.existed){Copy-Item -LiteralPath (SafePath (Join-Path $backup 'files') $entry.path) -Destination $dest -Force}
        elseif(Test-Path -LiteralPath $dest){Remove-Item -LiteralPath $dest}
    }
    Write-Output 'ROLLBACK_COMPLETE. Data and installation settings are unchanged.'
}else{
    $backup=SafePath $target ('.stability-patch-backups/'+$manifest.id+'-'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    $saved=@()
    foreach($entry in $entries){
        $dest=SafePath $target $entry.path;$existed=Test-Path -LiteralPath $dest;$before=$null
        if($existed){
            $before=Digest $dest;$original=SafePath (Join-Path $backup 'files') $entry.path
            New-Item -ItemType Directory -Force -Path (Split-Path $original -Parent) | Out-Null
            Copy-Item -LiteralPath $dest -Destination $original
        }
        $saved+=@{path=$entry.path;existed=$existed;before=$before;after=$entry.sha256}
    }
    @{target=$target;mode=$Mode;patch=$manifest.id;files=$saved} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup 'rollback.json') -Encoding UTF8
    try {
        foreach($entry in $entries){
            $dest=SafePath $target $entry.path
            New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null
            Copy-Item -LiteralPath (SafePath (Join-Path $PSScriptRoot 'payload') $entry.path) -Destination $dest -Force
            if((Digest $dest) -ne $entry.sha256){throw ('Written checksum failed: '+$entry.path)}
        }
    }catch{
        # Restore all original files after a partial write; never delete data.
        foreach($entry in $saved){
            $dest=SafePath $target $entry.path
            if($entry.existed){Copy-Item -LiteralPath (SafePath (Join-Path $backup 'files') $entry.path) -Destination $dest -Force}
            elseif(Test-Path -LiteralPath $dest){Remove-Item -LiteralPath $dest}
        }
        throw
    }
    Write-Output ('PATCH_COMPLETE. Backup: '+$backup)
}
if($Mode -eq 'Client'){
    # The launcher starts its worker hidden and preserves the selected workspace.
    & $python $launcher --background
    if($LASTEXITCODE -ne 0){throw 'Files updated, but client restart failed. Start it manually; the backup is retained.'}
    $health=Invoke-RestMethod 'http://127.0.0.1:17877/agent/health'
    Write-Output ('Client ready: '+$health.version)
}else{Write-Output 'Run start-packaged.ps1 in the portal directory, then refresh the web page.'}
