"""Build the complete website installer once, outside download requests."""
from pathlib import Path
import hashlib,json,os,zipfile

def build(downloads:Path):
    source=Path(__file__).resolve().parent/'offline'
    manifest=json.loads((downloads/'manifest.json').read_text('utf-8'))
    exe=downloads/manifest['filename']
    with exe.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=manifest['sha256']:raise ValueError('EXE checksum mismatch')
    temp=downloads/'zhiying-install.zip.tmp';target=downloads/'zhiying-install.zip'
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_STORED) as z:
        for name in ('install.bat','使用说明.txt'):z.write(source/name,'zhiying-install/'+name)
        z.write(exe,'zhiying-install/'+exe.name)
    with temp.open('rb') as f:checksum=hashlib.file_digest(f,'sha256').hexdigest()
    info={'filename':target.name,'version':manifest['version'],'size':temp.stat().st_size,
          'sha256':checksum,'platform':'Windows x64','protocol':1}
    os.replace(temp,target)
    meta=downloads/'offline-manifest.json.tmp';meta.write_text(json.dumps(info,indent=2),encoding='utf-8')
    os.replace(meta,downloads/'offline-manifest.json')
    return info

if __name__=='__main__':
    print(json.dumps(build(Path(__file__).resolve().parents[1]/'output/local-companion/downloads')))
