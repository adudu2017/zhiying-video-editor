"""Small 1.1.0/1.1.1 -> 1.1.2 delta; full installer is an optional separate file."""
from pathlib import Path
import hashlib,json,zipfile,shutil
ROOT=Path(__file__).resolve().parents[1]
BASES=[ROOT/f'output/delivery/web-local-5187-{tag}/_stage/zhiying-web-local-5187' for tag in ('20261126-193639','20261126-211957')]
OUT=ROOT/'output/delivery/stability-1.1.2-20261127'
STAGE=OUT/'zhiying-stability-delta-1.1.2'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    assert STAGE.resolve().parent==OUT.resolve()
    if STAGE.exists():shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True,exist_ok=True)
    shared=['editor/companion_version.py','editor/companion.py','editor/media.py','editor/server.py']
    portal=['editor/portal.py','editor/installer_download.py','companion/installer.iss','companion/README.md',
      'companion/languages/ChineseSimplified.isl','companion/languages/SOURCE.txt',
      'companion/bootstrap/install.bat','companion/bootstrap/install.ps1','companion/bootstrap/README.txt',
      'editor/frontend/src/localCompute.ts','editor/frontend/src/components/LocalCompute.tsx',
      'editor/frontend/src/components/connectionCopy.ts','editor/frontend/src/editor/store.ts','editor/frontend/src/pages/Collections.tsx',
      'editor/frontend/src/editor/Workbench.tsx','editor/frontend/src/styles/theme.less']
    portal += [p.relative_to(ROOT).as_posix() for p in (ROOT/'editor/web-dist').rglob('*') if p.is_file()]
    files=[]
    for rel in shared+portal:
        source=ROOT/rel;before=list(dict.fromkeys(sha(b/rel) for b in BASES if (b/rel).is_file()))
        missing=any(not (b/rel).exists() for b in BASES)
        if not missing and before==[sha(source)]:continue
        dest=STAGE/'payload'/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
        files.append({'path':rel,'modes':['Portal','Client'] if rel in shared else ['Portal'],
          'sha256':sha(dest),'before':before,'allow_missing':missing})
    (STAGE/'manifest.json').write_text(json.dumps({'id':'stability-1.1.2','base':['1.1.0','1.1.1'],'version':'1.1.2',
      'launcher_sha256':sha(BASES[0]/'companion/launch.py'),'files':files},indent=2),encoding='utf-8')
    shutil.copy2(ROOT/'tools/stability_delta/apply.ps1',STAGE/'apply.ps1')
    (STAGE/'update-client.bat').write_bytes('@echo off\r\nchcp 65001 >nul\r\nsetlocal\r\ncd /d "%~dp0"\r\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Mode Client %*\r\nif errorlevel 1 (echo 更新未完成，请查看上方原因。) else (echo 更新完成，请刷新知映网页。)\r\npause\r\n'.encode('utf-8'))
    (STAGE/'使用说明.txt').write_text('''知映 1.1.2 安装体验与连接稳定性增量更新

适用：20261126 的 1.1.0 / 1.1.1 门户部署包及对应已安装组件；也支持上次封面增量补丁后的版本。不是独立部署包，不适用于 1.0.0。
不含 EXE、Python、FFmpeg、模型；不会下载安装这些大文件。包含上次封面修复，尚未安装 1.1.1 的用户无需先打旧补丁。

一、服务器门户（原端口 5187 / 监听 0.0.0.0 配置保持不变）
1. 在门户目录执行 .\\stop.ps1。
2. 解压本 ZIP，在补丁目录打开 PowerShell：
   .\\apply.ps1 -Mode Portal -TargetRoot "E:\\video_platform\\zhiying-web-local-5187"
3. 在门户目录执行 .\\start-packaged.ps1，然后刷新网页。
4. 此补丁更新网页、连接策略、BAT 下载器源码。已有用户可以继续使用兼容组件；补丁发布不再强制所有用户下载安装。

二、已安装用户电脑（推荐更新，获得授权续期与封面修复）
1. 完成当前识别、导出任务，解压 ZIP，双击 update-client.bat。
2. 自动查找当前用户安装路径；校验后空闲退出、覆盖少量源码并启动，网页自动恢复。
3. 自定义/便携安装可执行：
   .\\apply.ps1 -Mode Client -TargetRoot "D:\\Zhiying\\你的用户名\\application"
TargetRoot 是含 runtime、editor、companion 的程序目录。保留原工作区、素材、草稿、模型、授权、启动方式；无需重装 EXE。

三、中文安装程序分发（管理员可选，单独提供）
zhiying-installer-distribution-1.1.2.zip 是面向首次安装的完整中文安装程序，包含 downloads 下 EXE 和 manifest.json。将其中 downloads 合并到门户根目录即可更新网页的首次安装下载。需同时替换 EXE 与 manifest.json，建议停门户后替换。
此大包不需要发给每个已安装用户；他们使用上面的增量包即可。仅打增量补丁时，网页仍提供原下载目录中的安装版本，不会谎报为新版，也不推荐降级。
门户按访问地址动态生成 zhiying-install.zip，请从实际门户下载，不要复用其他地址生成的 download.json。

四、下载与安装体验
- install.bat 检测已有兼容组件，直接启动，不重复下载安装。
- 主动升级/修复：install.bat -ForceInstall；或在网页点击“直接下载 EXE 安装程序”。
- 使用 Windows 自带 curl 续传，完整文件经 SHA256 校验后缓存；重复运行无须再次下载。旧系统无 curl 时使用缓冲流下载。
- 默认缓存 D:\\Zhiying\\当前用户名\\installer-cache；没有 D 盘放在解压目录 installer-download，可设置 ZHIYING_INSTALL_CACHE 修改。缓存可手动删除。
- 中文向导默认优先 D 盘，可选程序目录和素材工作区。升级保留旧路径。建议勾选登录 Windows 后自动启动。

五、连接恢复与边界
兼容基线 1.1.0 / 协议 1，当前 1.1.2。可见页面每分钟轻量探测，断线退避 2～30 秒自动重试，重新激活页面提前检查；隐藏页面暂停。编辑器与当前状态保留，不自动重复提交任务。
1.1.2 在有效会话续期时滚动延长授权 30 天，媒体凭据提前续期。网站重开、组件重启及保留工作区升级时可恢复授权。主动撤销、过期、清除浏览器数据或改用新网站地址，仍需连接码重新授权，无须重装。
本次未修改企业网络/浏览器安全策略；HTTPS、来源授权规则保持。未实际重启整台电脑；已测试进程重启、登录启动注册、网站重开、离线恢复和兼容版本。

六、预检查与回退
预检查不改文件：上述 apply.ps1 命令后加 -CheckOnly。
备份位于目标目录 .stability-patch-backups，每次更新后打印路径。
门户先停止；回退命令：
   .\\apply.ps1 -Mode Portal -TargetRoot "门户目录" -RollbackBackup "门户目录\\.stability-patch-backups\\对应备份目录"
客户端回退：
   .\\apply.ps1 -Mode Client -TargetRoot "组件程序目录" -RollbackBackup "组件程序目录\\.stability-patch-backups\\对应备份目录"
门户回退后手动启动，客户端自动启动。全部载荷与原版本先校验，有本地修改/活动任务则拒绝覆盖；不会删除业务数据。首次安装分发文件单独更新/回退。
''',encoding='utf-8-sig')
    archive=OUT/'zhiying-stability-delta-1.1.0-1.1.1-to-1.1.2.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in STAGE.rglob('*'):
            if p.is_file():z.write(p,STAGE.name+'/'+p.relative_to(STAGE).as_posix())
    full=OUT/'zhiying-installer-distribution-1.1.2.zip'
    with zipfile.ZipFile(full,'w',zipfile.ZIP_STORED) as z:
        for name in ('zhiying-companion-setup.exe','manifest.json','INSTALL.txt'):
            z.write(ROOT/'output/local-companion/downloads'/name,'downloads/'+name)
    report={'version':'1.1.2','artifacts':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in (archive,full)]}
    (OUT/'delivery.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)
if __name__=='__main__':main()
