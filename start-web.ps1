param([int]$Port=5177,[switch]$SkipFrontendBuild)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/editor/python.ps1"
$python=if($env:EDITOR_WEB_PYTHON){$env:EDITOR_WEB_PYTHON}else{Get-EditorPython}
if(-not $env:APP_DATA){$env:APP_DATA=Join-Path $PSScriptRoot 'data/platform'}
if(-not $SkipFrontendBuild){& "$PSScriptRoot/editor/build-frontend.ps1"}
& $python -m uvicorn editor.portal:app --app-dir $PSScriptRoot --host 0.0.0.0 --port $Port --workers 1
exit $LASTEXITCODE
