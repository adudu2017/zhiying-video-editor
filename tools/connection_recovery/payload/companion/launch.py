"""Bundled entry point. Only the portal is LAN-facing; compute binds loopback."""
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parents[1]
PORT=17877


def home():
    if os.getenv('ZHIYING_HOME'):return Path(os.environ['ZHIYING_HOME'])
    selected=ROOT/'workspace-path.txt'
    if selected.is_file():
        raw=selected.read_bytes()
        try:value=raw.decode('utf-8-sig').strip()
        except UnicodeDecodeError:value=raw.decode('mbcs').strip()
        if value:return Path(value)
    return ROOT/'workspace'


def environment():
    result=os.environ.copy();data=home()/'data'
    settings_path=home()/'settings.json'
    settings=json.loads(settings_path.read_text('utf-8')) if settings_path.is_file() else {}
    editor_data=Path(settings.get('editor_data',str(data/'editor'))).resolve()
    platform_data=Path(settings.get('platform_data',str(data/'platform'))).resolve()
    result.update(EDITOR_COMPANION='1',EDITOR_DATA=str(editor_data),APP_DATA=str(platform_data),
                  EDITOR_PUBLISH_BACKEND='local',STORAGE_BACKEND='local',HF_HUB_OFFLINE='1',PYTHONUTF8='1',PYTHONPATH=str(ROOT))
    cache=home()/'temp';cache.mkdir(parents=True,exist_ok=True)
    result.update(TEMP=str(cache),TMP=str(cache),PYTHONDONTWRITEBYTECODE='1')
    bundled=ROOT/'data/editor-models/sensevoice-small-int8'
    if bundled.is_dir():result['EDITOR_ASR_MODEL']=str(bundled)
    binaries=ROOT/'runtime/Lib/site-packages/imageio_ffmpeg/binaries'
    if binaries.is_dir():
        binary=next(binaries.glob('ffmpeg-*.exe'),None)
        if binary:result['EDITOR_FFMPEG']=str(binary)
    return result


def alive():
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/agent/health',timeout=2) as r:
            return json.load(r).get('product')=='zhiying-companion'
    except Exception:return False


def main():
    if '--stop-if-idle' in sys.argv:
        if alive():
            req=urllib.request.Request(f'http://127.0.0.1:{PORT}/agent/local-stop',data=b'',headers={'Origin':f'http://127.0.0.1:{PORT}'})
            with urllib.request.urlopen(req,timeout=5) as response:
                if not json.load(response).get('ok'):sys.exit(2)
            for _ in range(40):
                if not alive():break
                time.sleep(.25)
            else:sys.exit(2)
        from companion.process_guard import stop_guard
        if not stop_guard():sys.exit(2)
        return
    if '--supervise' in sys.argv:
        from companion.process_guard import supervise
        folder=home()/'logs';folder.mkdir(parents=True,exist_ok=True)
        supervise([sys.executable,str(Path(__file__).resolve()),'--serve'],environment(),ROOT,folder/'companion.log')
        return
    if '--serve' in sys.argv:
        import ctypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.restype=ctypes.c_void_p
        mutex=kernel.CreateMutexW(None,True,'Local\\ZhiyingCompanion17877')
        if not mutex:raise RuntimeError('无法创建本地助手实例锁')
        if ctypes.get_last_error()==183:
            kernel.CloseHandle(ctypes.c_void_p(mutex));return
        os.environ.update(environment());os.chdir(ROOT)
        from companion.windows_transport import install
        if install():logging.getLogger(__name__).warning('Local compute I/O: WindowsSelectorEventLoop')
        import uvicorn
        from editor.server import app
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=PORT,workers=1,access_log=False,log_config=None))
        app.state.companion_shutdown=lambda:setattr(server,'should_exit',True)
        try:server.run()
        finally:kernel.CloseHandle(ctypes.c_void_p(mutex))
        return
    if not alive():
        folder=home()/'logs';folder.mkdir(parents=True,exist_ok=True)
        python=Path(sys.executable).with_name('pythonw.exe')
        if not python.is_file():python=Path(sys.executable)
        with (folder/'companion.log').open('ab') as log:
            subprocess.Popen([str(python),str(Path(__file__).resolve()),'--supervise'],cwd=ROOT,env=environment(),stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(160):
            if alive():break
            time.sleep(.25)
        else:raise RuntimeError('本地助手未能启动，请查看 '+str(folder/'companion.log'))
    if '--background' not in sys.argv:webbrowser.open(f'http://127.0.0.1:{PORT}/connect')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    try:main()
    except Exception as exc:
        if '--stop-if-idle' in sys.argv:sys.exit(2)
        if '--serve' in sys.argv or '--supervise' in sys.argv:raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,str(exc),'知映本地剪辑助手',16)
