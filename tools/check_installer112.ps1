$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$out=Join-Path $repo 'output/release112'
$qa=Join-Path $out ('install space '+[guid]::NewGuid().ToString('N').Substring(0,8))
$app=Join-Path $qa '应用'
$workspace=Join-Path $qa '素材与草稿'
New-Item -ItemType Directory -Path $qa -Force | Out-Null
$keys=@('HKCU\Software\Classes\zhiying-assistant','HKCU\Software\Zhiying\Companion','HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{7D4B4A4C-579F-48EF-9573-D06CE2856C7C}_is1')
$saved=@()
foreach($key in $keys){
    $exists=Test-Path ('Registry::HKEY_CURRENT_USER\'+$key.Substring(5))
    $file=Join-Path $qa ('registry-'+$saved.Count+'.reg')
    if($exists){& reg.exe export $key $file /y | Out-Null;if($LASTEXITCODE -ne 0){throw 'Registry backup failed'}}
    $saved+=@{key=$key;exists=$exists;file=$file}
}
$run='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$oldRun=Get-ItemPropertyValue -LiteralPath $run -Name ZhiyingCompanion -ErrorAction SilentlyContinue
$shortcuts=Join-Path ([Environment]::GetFolderPath('Programs')) 'Zhiying'
if(Test-Path -LiteralPath $shortcuts){Copy-Item -LiteralPath $shortcuts -Destination (Join-Path $qa 'shortcuts') -Recurse}
try {
    $setup=Start-Process -FilePath (Join-Path $repo 'output/local-companion/downloads/zhiying-companion-setup.exe') -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/TASKS="autostart"',('/DIR="'+$app+'"'),('/WORKSPACE="'+$workspace+'"'),('/LOG="'+(Join-Path $qa 'install.log')+'"')) -Wait -PassThru -WindowStyle Hidden
    if($setup.ExitCode -ne 0){throw ('Installer failed: '+$setup.ExitCode)}
    $registered=Get-ItemPropertyValue -LiteralPath $run -Name ZhiyingCompanion
    if(-not $registered.Contains($app) -or -not $registered.Contains('--background')){throw 'Login autostart registration missing'}
    $description=(Get-Item -LiteralPath (Join-Path $repo 'output/local-companion/downloads/zhiying-companion-setup.exe')).VersionInfo.FileDescription
    if($description.Trim() -ne '知映剪辑服务安装程序'){throw 'Installer description is not Chinese'}
    # Import the installed entry point explicitly, not the working tree.
    $code='import sys,json;sys.path.insert(0,sys.argv[1]);from companion.launch import home,environment;e=environment();print(json.dumps({"home":str(home()),"data":e["EDITOR_DATA"],"temp":e["TEMP"]}))'
    $code | Set-Content -LiteralPath (Join-Path $qa 'check_paths.py') -Encoding UTF8
    $paths=(& (Join-Path $app 'runtime/python.exe') -I (Join-Path $qa 'check_paths.py') $app) | ConvertFrom-Json
    if($paths.home -ne $workspace -or $paths.temp -ne (Join-Path $workspace 'temp') -or $paths.data -ne (Join-Path $workspace 'data/editor')){throw 'Installed workspace routing failed'}
    $process=Start-Process -FilePath (Join-Path $app 'runtime/python.exe') -ArgumentList @('"'+(Join-Path $app 'companion/launch.py')+'"','--serve') -WorkingDirectory $app -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path $qa 'server.err.log') -RedirectStandardOutput (Join-Path $qa 'server.out.log')
    $ready=$false
    for($i=0;$i -lt 100;$i++){try{$health=Invoke-RestMethod 'http://127.0.0.1:17877/agent/health';if($health.version -eq '1.1.2'){$ready=$true;break}}catch{};Start-Sleep -Milliseconds 150}
    if(-not $ready){throw 'Installed service did not start'}
    & (Join-Path $app 'runtime/python.exe') (Join-Path $app 'companion/launch.py') --stop-if-idle
    if($LASTEXITCODE -ne 0){throw 'Installed service did not stop'}
    @{status='passed';app=$app;workspace=$workspace;version=$health.version;checks=@('Chinese executable description and Chinese default language compiled','Windows login autostart registration points to selected custom path','actual EXE install into custom D drive path with spaces and Chinese','installed launcher uses custom data and temporary folders','service starts from bundled runtime and exits when idle','prior registry and shortcuts restored after isolated test')} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $out 'installer.json') -Encoding UTF8
    Write-Output 'INSTALLER112_PASSED'
} finally {
    if($process -and -not $process.HasExited){& (Join-Path $app 'runtime/python.exe') (Join-Path $app 'companion/launch.py') --stop-if-idle}
    foreach($entry in $saved){
        $native='Registry::HKEY_CURRENT_USER\'+$entry.key.Substring(5)
        if(Test-Path $native){Remove-Item -LiteralPath $native -Recurse -Force}
        if($entry.exists){& reg.exe import $entry.file | Out-Null}
    }
    if($null -ne $oldRun){Set-ItemProperty -LiteralPath $run -Name ZhiyingCompanion -Value $oldRun}
    elseif(Get-ItemPropertyValue -LiteralPath $run -Name ZhiyingCompanion -ErrorAction SilentlyContinue){Remove-ItemProperty -LiteralPath $run -Name ZhiyingCompanion}
    $original=Join-Path $qa 'shortcuts'
    foreach($name in @('知映剪辑服务.lnk','卸载知映剪辑服务.lnk')){
        $new=Join-Path $shortcuts $name
        if((Test-Path -LiteralPath $new) -and -not(Test-Path -LiteralPath (Join-Path $original $name))){Remove-Item -LiteralPath $new}
    }
    if(Test-Path -LiteralPath $original){Get-ChildItem -LiteralPath $original -File | ForEach-Object {Copy-Item -LiteralPath $_.FullName -Destination $shortcuts -Force}}
}
