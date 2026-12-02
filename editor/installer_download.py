"""Serve the prebuilt EXE + BAT ZIP without per-request compression."""
import json
import re
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse

FILENAME='zhiying-install.zip'

def offline_info(folder:Path):
    unavailable={'available':False,'version':'','reason':'完整安装包尚未就绪，请联系管理员更新下载文件'}
    try:
        value=json.loads((folder/'offline-manifest.json').read_text('utf-8-sig'))
        if (value['filename']!=FILENAME or not re.fullmatch(r'\d+\.\d+\.\d+',value['version'])
                or not re.fullmatch(r'[a-f0-9]{64}',value['sha256'])
                or type(value['size']) is not int or value['size']<=0
                or (folder/FILENAME).stat().st_size!=value['size']):return unavailable
        result={**value,'available':True,'format':'zip','installation':'offline',
                'url':'/downloads/'+FILENAME,'payload_size':value['size']}
        try:
            direct=json.loads((folder/'manifest.json').read_text('utf-8-sig'))
            if (direct['filename']=='zhiying-companion-setup.exe' and direct['version']==value['version']
                    and (folder/direct['filename']).stat().st_size==direct['size']):
                result['direct_url']='/downloads/'+direct['filename']
        except (OSError,ValueError,KeyError,TypeError):pass
        return result
    except (OSError,ValueError,KeyError,TypeError):return unavailable

def offline_download(folder:Path):
    if not offline_info(folder)['available']:
        raise HTTPException(503,'完整安装包尚未就绪，请联系管理员更新下载文件')
    return FileResponse(folder/FILENAME,media_type='application/zip',filename=FILENAME,
                        headers={'Cache-Control':'no-cache'})
