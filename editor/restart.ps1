# Restart only the verified editor process, refusing to interrupt active tasks.
param([switch]$SkipFrontendBuild)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$editorData=Join-Path $projectRoot 'data/editor-v2'
. "$PSScriptRoot/python.ps1"
$python=Get-EditorPython
if (-not $SkipFrontendBuild) {& "$PSScriptRoot/build-frontend.ps1"}
$listeners=@(Get-NetTCPConnection -LocalPort 5177 -State Listen -ErrorAction SilentlyContinue)
$owners=@($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
if ($owners.Count -gt 1) { throw 'More than one listener; inspect port 5177 manually.' }
if ($owners.Count -eq 1) {
    $target=Get-CimInstance Win32_Process -Filter "ProcessId=$($owners[0])"
    if ($target.CommandLine -notmatch 'uvicorn\s+editor\.(server|portal):app' -or $target.CommandLine -notmatch '--port\s+5177(?:\s|$)') {
        throw 'Port 5177 belongs to an unexpected process; nothing was stopped.'
    }
    if($target.CommandLine -match 'editor\.server:app') {
        $tasks=Invoke-RestMethod 'http://127.0.0.1:5177/api/jobs'
        if (@($tasks | Where-Object {$_.status -in @('queued','running')}).Count) {throw 'Editor tasks are active. Wait for them to finish.'}
    }
    Stop-Process -Id $owners[0]
    Wait-Process -Id $owners[0] -Timeout 10 -ErrorAction SilentlyContinue
}
$env:EDITOR_DATA=$editorData
if (-not $env:APP_DATA) {$env:APP_DATA=Join-Path $projectRoot 'data/platform'}
if (-not $env:EDITOR_PUBLISH_BACKEND) {$env:EDITOR_PUBLISH_BACKEND='local'}
New-Item -ItemType Directory -Path $editorData -Force | Out-Null
Start-Process -FilePath $python -ArgumentList '-m','uvicorn','editor.portal:app','--app-dir',('"'+$projectRoot+'"'),'--host','0.0.0.0','--port','5177','--workers','1' -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $editorData 'server.out.log') -RedirectStandardError (Join-Path $editorData 'server.err.log')
$ready=$false
for ($attempt=0; $attempt -lt 20; $attempt++) {
    try {
        $health=Invoke-RestMethod 'http://127.0.0.1:5177/healthz' -TimeoutSec 2
        if ($health.status -eq 'ok' -and $health.mode -eq 'web-portal') {$ready=$true; break}
    } catch {}
    Start-Sleep -Milliseconds 300
}
if (-not $ready) {throw 'The new backend did not become ready. Check data/editor-v2/server.err.log and confirm the correct source directory.'}
Write-Output 'Web portal listening on 0.0.0.0:5177; no compute worker runs here. Open http://localhost:5177/. Use enterprise HTTPS for other computers. Install and pair the local assistant from the page.'
