param([switch]$Background)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/editor/python.ps1"
$python=Get-EditorPython
$arguments=@('companion/launch.py')
if($Background){$arguments+='--background'}
& $python @arguments
exit $LASTEXITCODE
