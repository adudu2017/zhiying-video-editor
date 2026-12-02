"""Local image and slide import. Office documents are rendered, never executed."""
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from PIL import Image,ImageOps
from pypdf import PdfReader
from .store import data_dir,uid,db,asset,public_asset,update_job,job


def office_binary():
    choices=[os.getenv('EDITOR_SOFFICE'),shutil.which('soffice'),'D:/Program Files/LibreOffice/program/soffice.exe','C:/Program Files/LibreOffice/program/soffice.exe']
    return next((p for p in choices if p and Path(p).is_file()),None)


def poppler_binary():
    choices=[os.getenv('EDITOR_PDFTOPPM'),shutil.which('pdftoppm'),str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe')]
    return next((p for p in choices if p and Path(p).is_file()),None)


def import_image(path,name,expires=None,origin='图片导入'):
    Image.MAX_IMAGE_PIXELS=25000000
    try:
        with Image.open(path) as source:
            source.load();image=ImageOps.exif_transpose(source).convert('RGBA')
            if image.width*image.height>25000000: raise ValueError('图片不能超过 2500 万像素')
            image.thumbnail((3840,3840))
            # Flatten transparency consistently for browser and FFmpeg rendering.
            bg=Image.new('RGBA',image.size,'#11151d');bg.alpha_composite(image);image=bg.convert('RGB')
    except Exception as exc:
        raise ValueError('无法读取图片，请使用完整的 PNG、JPEG 或 WebP 文件') from exc
    aid=uid();target=data_dir()/'assets'/f'{aid}.png';image.save(target)
    import time
    with db() as c:
        c.execute('INSERT INTO assets(id,name,path,duration,width,height,audio,video,size,created,expires,transcript,origin,media_kind) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (aid,name,str(target),18000,image.width,image.height,0,1,target.stat().st_size,time.time(),expires,'[]',origin,'image'))
    return public_asset(asset(aid))


def validate_pptx(path):
    try:
        with zipfile.ZipFile(path) as z:
            items=z.infolist()
            if len(items)>15000 or sum(i.file_size for i in items)>500*1024*1024:
                raise ValueError('课件解压后过大')
            if '[Content_Types].xml' not in z.namelist() or 'ppt/presentation.xml' not in z.namelist():
                raise ValueError('不是有效的 PPTX 课件')
            if any('vbaproject' in i.filename.lower() or '/embeddings/' in i.filename.lower() for i in items):
                raise ValueError('暂不支持含宏或嵌入可执行对象的课件，请另存为普通 PPTX')
            # Never resolve external pictures/media during headless import.
            from xml.etree import ElementTree as ET
            for i in items:
                if i.filename.endswith('.rels'):
                    for relation in ET.fromstring(z.read(i)):
                        if relation.attrib.get('TargetMode')=='External' and not relation.attrib.get('Type','').endswith('/hyperlink'):
                            raise ValueError('课件包含外链媒体，请先将图片和音视频嵌入课件')
    except zipfile.BadZipFile: raise ValueError('PPTX 文件损坏') from None


def import_pptx(path,name,jid,expires=None):
    validate_pptx(path)
    office=office_binary();poppler=poppler_binary()
    if not office or not poppler: raise ValueError('PPT 导入需要本机 LibreOffice 和 Poppler，请检查配置')
    work=data_dir()/'work'/jid;out=work/'slides';out.mkdir(exist_ok=True)
    profile=work/'office-profile';profile.mkdir(exist_ok=True)
    (profile/'user').mkdir(exist_ok=True)
    (profile/'user/registrymodifications.xcu').write_text('<?xml version="1.0"?><oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>',encoding='utf8')
    update_job(jid,stage='将 PPTX 渲染为静态页面',progress=5)
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    result=subprocess.run([office,'-env:UserInstallation='+profile.as_uri(),'--headless','--convert-to','pdf:impress_pdf_Export','--outdir',str(out),str(path)],capture_output=True,timeout=180,creationflags=flags)
    pdf=out/(Path(path).stem+'.pdf')
    if result.returncode or not pdf.exists(): raise ValueError('课件转换失败，请确认文件可正常打开')
    pages=len(PdfReader(pdf).pages)
    if not 1<=pages<=100: raise ValueError('单次支持 1 至 100 页课件')
    created=[]
    try:
        for n in range(1,pages+1):
            if job(jid)['status']=='cancelled': raise ValueError('任务已取消')
            update_job(jid,stage=f'导入课件第 {n}/{pages} 页',progress=10+int(n/pages*85))
            prefix=out/f'slide-{n:03}'
            subprocess.run([poppler,'-f',str(n),'-l',str(n),'-singlefile','-scale-to','1600','-png',str(pdf),str(prefix)],capture_output=True,timeout=45,check=True,creationflags=flags)
            a=import_image(prefix.with_suffix('.png'),f'{name} · 第 {n} 页',expires,'PPTX 静态页面')
            created.append(a)
        return {'assets':created,'pages':pages,'method':'PPTX 按原版式渲染为图片；不保留动画、视频和讲者备注'}
    except Exception:
        for a in created:
            p=Path(asset(a['id'])['path']);p.unlink(missing_ok=True)
            with db() as c:c.execute('DELETE FROM assets WHERE id=?',(a['id'],))
        raise
    finally:
        for f in out.glob('*'):
            if f.is_file(): f.unlink(missing_ok=True)
        shutil.rmtree(profile,ignore_errors=True)
