param([switch]$ForceInstall)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
function FileDigest([string]$Path){
    $stream=[IO.File]::OpenRead($Path);$algorithm=[Security.Cryptography.SHA256]::Create()
    try{return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}
    finally{$stream.Dispose();$algorithm.Dispose()}
}
function RunningVersion(){
    try{$health=Invoke-RestMethod 'http://127.0.0.1:17877/agent/health' -TimeoutSec 2;if($health.product -eq 'zhiying-companion' -and $health.protocol -eq 1){return [version]$health.version}}catch{}
    return $null
}
function StartExisting([version]$Required){
    $version=RunningVersion
    if($version -and $version -ge $Required){return $true}
    if($version){return $false}
    $installed=Get-ItemPropertyValue -Path 'HKCU:\Software\Zhiying\Companion' -Name InstallDir -ErrorAction SilentlyContinue
    if(-not $installed){$installed=Join-Path $env:LOCALAPPDATA 'ZhiyingCompanion/application'}
    $versionFile=Join-Path $installed 'editor/companion_version.py'
    if(Test-Path -LiteralPath $versionFile){
        $match=[regex]::Match([IO.File]::ReadAllText($versionFile),'(?m)^VERSION\s*=\s*[''"](?<v>\d+\.\d+\.\d+)[''"]')
        $python=Join-Path $installed 'runtime/python.exe';$launcher=Join-Path $installed 'companion/launch.py'
        if($match.Success -and [version]$match.Groups['v'].Value -ge $Required -and (Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $launcher)){
            Write-Host '已安装兼容版本，正在启动，无需重新下载……'
            & $python $launcher --background | Out-Host
            $version=RunningVersion
            return ($version -and $version -ge $Required)
        }
    }
    return $false
}
function DownloadFile([Uri]$Url,[string]$Part){
    $curl=Join-Path $env:SystemRoot 'System32/curl.exe'
    if(Test-Path -LiteralPath $curl){
        & $curl --fail --location --progress-bar --retry 2 --connect-timeout 10 --speed-limit 1024 --speed-time 30 --proto '=http,https' --proto-redir '=http,https' --continue-at - --output $Part $Url.AbsoluteUri
        $code=$LASTEXITCODE
        if($code -eq 33 -or $code -eq 36){
            Remove-Item -LiteralPath $Part -ErrorAction SilentlyContinue
            & $curl --fail --location --progress-bar --retry 2 --connect-timeout 10 --proto '=http,https' --proto-redir '=http,https' --output $Part $Url.AbsoluteUri
            $code=$LASTEXITCODE
        }
        if($code -ne 0){throw "下载中断（错误码 $code）。已保留下载进度，恢复网络后再次运行即可。也可在网页直接下载安装程序。"}
    }else{
        Add-Type -AssemblyName System.Net.Http
        $handler=New-Object Net.Http.HttpClientHandler
        $client=New-Object Net.Http.HttpClient($handler);$client.Timeout=[TimeSpan]::FromMinutes(30)
        $response=$null;$stream=$null;$file=$null
        try{
            $response=$client.GetAsync($Url,[Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
            $response.EnsureSuccessStatusCode() | Out-Null
            $stream=$response.Content.ReadAsStreamAsync().GetAwaiter().GetResult();$file=[IO.File]::Create($Part)
            $copy=$stream.CopyToAsync($file,1048576)
            while(-not $copy.IsCompleted){Start-Sleep -Milliseconds 500}
            $copy.GetAwaiter().GetResult()
        }finally{if($file){$file.Dispose()};if($stream){$stream.Dispose()};if($response){$response.Dispose()};$client.Dispose();$handler.Dispose()}
    }
}
try {
    [Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
    $config=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'download.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $url=[Uri]$config.url
    if($url.Scheme -notin @('http','https') -or $url.UserInfo -or $config.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or $config.version -notmatch '^\d+\.\d+\.\d+$'){throw '下载配置无效，请从知映网页重新获取引导包。'}
    $required=if($config.minimum_version){[version]$config.minimum_version}else{[version]$config.version}
    if(-not $ForceInstall -and (StartExisting $required)){Write-Host '剪辑服务已就绪，请回到网页。无需重复安装。需要主动升级或修复时运行 install.bat -ForceInstall。';exit 0}
    $cache=if($env:ZHIYING_INSTALL_CACHE){$env:ZHIYING_INSTALL_CACHE}elseif(Test-Path -LiteralPath 'D:\'){Join-Path 'D:\Zhiying' ($env:USERNAME+'\installer-cache')}else{Join-Path $PSScriptRoot 'installer-download'}
    $folder=Join-Path $cache ($config.version+'-'+$config.sha256.Substring(0,16))
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    try{$cacheLock=[IO.File]::Open((Join-Path $folder 'download.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)}catch{throw '另一个安装窗口正在使用此下载缓存，请等待其完成后重试。'}
    $exe=Join-Path $folder 'zhiying-companion-setup.exe';$part=$exe+'.part'
    $beside=Join-Path $PSScriptRoot 'zhiying-companion-setup.exe'
    if(-not(Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $beside) -and (FileDigest $beside) -eq $config.sha256){Copy-Item -LiteralPath $beside -Destination $exe}
    if((Test-Path -LiteralPath $exe) -and (FileDigest $exe) -eq $config.sha256){Write-Host '已找到完整安装包，跳过下载。'}else{
        Write-Host ('正在下载知映 '+$config.version+'，支持断点续传，请保持窗口打开。')
        Write-Host ('下载缓存：'+$folder)
        [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
        if((Test-Path -LiteralPath $part) -and (FileDigest $part) -eq $config.sha256){Write-Host '已恢复完整下载文件，无需再次下载。'}else{DownloadFile $url $part}
        Write-Host '下载完成，正在校验文件……'
        if((FileDigest $part) -ne $config.sha256){Remove-Item -LiteralPath $part;throw '安装包校验失败，文件未执行。请重试或联系管理员更新下载包。'}
        Move-Item -LiteralPath $part -Destination $exe -Force
    }
    Write-Host '正在打开中文安装向导，请选择安装目录和素材工作区。'
    $setup=Start-Process -FilePath $exe -ArgumentList '/LANG=chinesesimplified' -Wait -PassThru
    if($setup.ExitCode -notin @(0,3010)){throw "安装未完成（退出码 $($setup.ExitCode)）。安装包已缓存，再次运行无需重复下载。"}
    Write-Host '安装完成，请回到知映网页。安装包已缓存，可在不需要时手动删除。'
}catch{Write-Host $_.Exception.Message -ForegroundColor Red;exit 1}finally{if($cacheLock){$cacheLock.Dispose()}}
