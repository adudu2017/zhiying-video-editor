"""Package the cover-only 1.1.0 -> 1.1.1 update, without any runtime or model."""
from pathlib import Path
import hashlib,json,zipfile,shutil
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'output/delivery/web-local-5187-20261126-193639/_stage/zhiying-web-local-5187'
NEW=ROOT/'output/delivery/web-local-5187-20261126-211957/_stage/zhiying-web-local-5187'
OUT=ROOT/'output/delivery/cover-only-1.1.0-to-1.1.1'
STAGE=OUT/'zhiying-cover-delta-1.1.1'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    STAGE.mkdir(parents=True,exist_ok=True)
    files=[]
    shared=['editor/companion_version.py','editor/media.py','editor/server.py']
    portal=['editor/frontend/src/editor/Workbench.tsx','editor/frontend/src/styles/theme.less']
    portal += [p.relative_to(NEW).as_posix() for p in (NEW/'editor/web-dist').rglob('*') if p.is_file()]
    for rel in shared+portal:
        target=STAGE/'payload'/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(NEW/rel,target)
        files.append({'path':rel,'modes':['Portal','Client'] if rel in shared else ['Portal'],'sha256':sha(target),'before':sha(BASE/rel) if (BASE/rel).is_file() else None})
    (STAGE/'manifest.json').write_text(json.dumps({'id':'cover-1.1.1','base':'1.1.0','version':'1.1.1','launcher_sha256':sha(BASE/'companion/launch.py'),'files':files},indent=2),encoding='utf-8')
    (STAGE/'apply.ps1').write_text((ROOT/'tools/cover_delta/apply.ps1').read_text('utf-8-sig'),encoding='utf-8-sig')
    (STAGE/'update-client.bat').write_bytes(b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Mode Client %*\r\nif errorlevel 1 (echo Update failed. See the message above.) else (echo Update completed. Refresh your web editor.)\r\npause\r\n')
    (STAGE/'使用说明.txt').write_text('''知映封面黑屏专项增量补丁：1.1.0 → 1.1.1

只包含修改文件；不含 EXE、Python、FFmpeg、模型，不联网下载任何依赖。适用于上次 20261126-193639 部署包与已安装的 1.1.0 组件；已经是 1.1.1 无需重复更新。1.0.0 不适用，脚本会拒绝覆盖。

必须分别更新两个位置：服务器门户 + 每台用户电脑计算组件。服务器端口保持原配置（默认 5187）。

一、服务器门户
1. 等待成片上传完成，在门户根目录运行 .\\stop.ps1。
2. 解压本 ZIP，在补丁目录打开 PowerShell，执行（替换实际路径）：
   .\\apply.ps1 -Mode Portal -TargetRoot "E:\\video_platform\\zhiying-web-local-5187"
3. 在门户根目录运行 .\\start-packaged.ps1，浏览器刷新网页。

二、用户电脑
1. 完成当前识别/导出任务，完整解压 ZIP，双击 update-client.bat。
2. 脚本从当前用户的安装记录查找程序目录，校验版本，空闲时退出并更新，再启动组件；不会重新安装或改动数据目录。
3. 若未找到安装目录或使用便携副本，请在补丁目录执行：
   .\\apply.ps1 -Mode Client -TargetRoot "D:\\Zhiying\\你的用户名\\application"
   TargetRoot 是含 runtime、editor、companion 的程序目录，不是素材工作区。
4. 返回网页重新检测并刷新，确认组件版本 1.1.1。旧封面缓存自动失效，无需重新上传素材。

只有服务器更新时，旧组件会提示版本不满足；按上述步骤执行客户端增量补丁即可，不要重复下载安装大包。
本补丁不更换门户 downloads 中的完整安装程序。新员工若仍从该门户首次安装到 1.1.0，安装完成后再运行本增量补丁。已有 1.1.1 完整安装包时无需再补丁。

预检查（不会停服务或修改文件）：
   .\\apply.ps1 -Mode Client -TargetRoot "组件程序目录" -CheckOnly
   .\\apply.ps1 -Mode Portal -TargetRoot "门户目录" -CheckOnly

回退：脚本会在各自程序目录 .cover-patch-backups 下备份改动文件。
门户先 stop.ps1，然后：
   .\\apply.ps1 -Mode Portal -TargetRoot "门户目录" -RollbackBackup "门户目录\\.cover-patch-backups\\对应备份目录"
客户端先完成当前任务，然后：
   .\\apply.ps1 -Mode Client -TargetRoot "组件程序目录" -RollbackBackup "组件程序目录\\.cover-patch-backups\\对应备份目录"
门户回退后再 start-packaged.ps1；客户端脚本自动重启。建议两端一起回退。

保护措施：全部文件先做 SHA256 与原版本校验；有本地代码修改则拒绝覆盖；活动任务或其他安装实例占用 17877 时拒绝更新。不会改动 deploy.json、workspace-path.txt、settings.json、素材、草稿、模型或安装注册信息。
修复范围：避开片头黑帧、自动更新旧封面缓存、为素材播放器与初始成片预览显示封面。播放/定位后仍显示实际画面，不会跳过黑场或改动导出内容。
''',encoding='utf-8-sig')
    archive=OUT/'zhiying-cover-delta-1.1.0-to-1.1.1.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in STAGE.rglob('*'):
            if p.is_file():z.write(p,STAGE.name+'/'+p.relative_to(STAGE).as_posix())
    (OUT/'SHA256SUMS.txt').write_text(sha(archive)+'  '+archive.name+'\n',encoding='ascii')
    print(json.dumps({'path':str(archive),'bytes':archive.stat().st_size,'sha256':sha(archive),'files':len(files)}),flush=True)
if __name__=='__main__':main()
