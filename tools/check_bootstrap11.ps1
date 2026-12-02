$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$repo=Split-Path $PSScriptRoot -Parent
$qa=Join-Path $repo ('output/release11/bootstrap-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $qa -Force | Out-Null
$zip=Join-Path $qa 'download.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:5187/downloads/zhiying-install.zip' -OutFile $zip
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($zip,$qa)
# Verify the real bootstrap download/hash workflow without opening an interactive
# installer twice; execution of the same EXE is covered by check_installer11.ps1.
$probe=@{opened=$false}
function Start-Process {
    param([string]$FilePath,[switch]$Wait,[switch]$PassThru)
    if((Get-Item -LiteralPath $FilePath).Length -lt 300000000){throw 'Installer download incomplete'}
    if([Diagnostics.FileVersionInfo]::GetVersionInfo($FilePath).ProductVersion -notlike '1.1.0*'){throw 'Unexpected downloaded installer version'}
    $probe.opened=$true
    return @{ExitCode=0}
}
& (Join-Path $qa 'install.ps1')
if(-not $probe.opened){throw 'Bootstrap did not reach verified installer launch'}
if(Test-Path -LiteralPath (Join-Path $qa 'installer-download/zhiying-companion-setup.exe')){throw 'Temporary installer was not cleaned up'}
@{status='passed';checks=@('ZIP downloaded from deployed portal','PowerShell downloads full real EXE from per-origin config','SHA256 validated before launch','temporary EXE removed after success');note='Start-Process intercepted here to avoid repeated interactive setup; real EXE installation verified separately'} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $repo 'output/release11/bootstrap.json') -Encoding UTF8
Write-Output 'BOOTSTRAP_DOWNLOAD_PASSED'
