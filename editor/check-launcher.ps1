param([Parameter(Mandatory=$true)][string]$PythonPath)
$ErrorActionPreference='Stop'
$PythonPath=(Resolve-Path -LiteralPath $PythonPath).Path
$fixture=Join-Path ([System.IO.Path]::GetTempPath()) ('editor launcher '+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'python.ps1') -Destination $fixture
. (Join-Path $fixture 'python.ps1')
$cases=@(
    @{Name='warning with successful exit'; Ready=$true; Expected='Editor runtime ready'; Code="import sys`nprint('pkg_resources is deprecated as an API',file=sys.stderr)`nprint('Editor runtime ready')"},
    @{Name='warning followed by actual failure'; Ready=$false; Expected='Missing or broken runtime dependencies'; Code="import sys`nprint('pkg_resources warning',file=sys.stderr)`nprint('Missing or broken runtime dependencies: fastapi')`nsys.exit(1)"},
    @{Name='exception traceback'; Ready=$false; Expected='ModuleNotFoundError'; Code="raise ModuleNotFoundError('missing test dependency')"},
    @{Name='large output on both streams'; Ready=$true; Expected='final marker'; Code="import sys`nprint('e'*262144,file=sys.stderr)`nprint('o'*262144)`nprint('final marker')"}
)
foreach ($case in $cases) {
    [System.IO.File]::WriteAllText((Join-Path $fixture 'runtime_check.py'),$case.Code,(New-Object System.Text.UTF8Encoding($false)))
    $result=Test-EditorPython $PythonPath
    if ($result.Ready -ne $case.Ready -or $result.Detail -notmatch $case.Expected) {
        throw "FAIL $($case.Name): $($result.Detail)"
    }
    Write-Output "PASS $($case.Name)"
}
$result=Test-EditorPython (Join-Path $fixture 'missing-python.exe')
if ($result.Ready -or $result.Detail -notmatch 'not found') {throw 'Missing executable was not rejected'}
Write-Output 'PASS missing executable'
Write-Output "Launcher checks passed on PowerShell $($PSVersionTable.PSVersion). Fixtures: $fixture"
