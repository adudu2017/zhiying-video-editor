param(
    [int]$Port = 5175,
    [string]$PublicOrigin = '',
    [string]$CertPath = '',
    [string]$KeyPath = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv312/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw '缺少 .venv312 Python 环境，请先安装项目依赖。' }
$bindAddress = '127.0.0.1'
$serverArgs = @('-m', 'uvicorn', 'proctor.remote_server:app', '--port', "$Port", '--no-access-log', '--no-proxy-headers', '--ws-max-size', '65536')
if ($PublicOrigin) {
    $originUri = [uri]$PublicOrigin
    if ($originUri.Scheme -ne 'https' -or $originUri.AbsolutePath -ne '/' -or $originUri.Query -or $originUri.Fragment -or $originUri.UserInfo -or $originUri.Port -ne $Port) {
        throw 'PublicOrigin 必须是与 Port 一致的 HTTPS 根地址，例如 https://exam.example.internal:5175。'
    }
    if (-not $CertPath -or -not $KeyPath) { throw '局域网启动需要受浏览器信任且覆盖域名的证书及私钥路径。' }
    $certificateFile = (Resolve-Path -LiteralPath $CertPath).Path
    $privateKeyFile = (Resolve-Path -LiteralPath $KeyPath).Path
    $serverArgs += @('--ssl-certfile', $certificateFile, '--ssl-keyfile', $privateKeyFile)
    $bindAddress = '0.0.0.0'
}
$oldOrigin = $env:REMOTE_PUBLIC_ORIGIN
try {
    $env:REMOTE_PUBLIC_ORIGIN = $PublicOrigin.TrimEnd('/')
    Push-Location $projectRoot
    Write-Host "远程监考服务：$(if ($PublicOrigin) {$PublicOrigin} else {"http://127.0.0.1:$Port"})"
    & $pythonPath @serverArgs --host $bindAddress
} finally {
    Pop-Location
    $env:REMOTE_PUBLIC_ORIGIN = $oldOrigin
}
