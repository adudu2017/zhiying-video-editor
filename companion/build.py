"""Build an offline Windows installer from the locked, already installed runtime.

No project media, databases, credentials, cache, or optional Whisper/Torch is copied.
"""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from editor.companion_version import VERSION
OUT=ROOT/'output/local-companion'


def dependencies():
    roots=tomllib.loads((ROOT/'pyproject.toml').read_text('utf-8'))['project']['dependencies']
    pending=[Requirement(r) for r in roots];seen={}
    while pending:
        req=pending.pop();name=canonicalize_name(req.name)
        if req.marker and not req.marker.evaluate({'extra':''}):continue
        if name in seen:continue
        try:dist=metadata.distribution(req.name)
        except metadata.PackageNotFoundError:
            if name!='opencv-python':raise
            # This deployed editor uses the ABI-equivalent headless wheel, with no GUI.
            name='opencv-python-headless';dist=metadata.distribution(name)
        if req.specifier and dist.version not in req.specifier:raise RuntimeError(f'{name} installed {dist.version} does not satisfy {req.specifier}')
        seen[name]=dist
        for raw in dist.requires or []:
            child=Requirement(raw)
            if not child.marker or child.marker.evaluate({'extra':''}) or any(child.marker.evaluate({'extra':e}) for e in req.extras):pending.append(child)
    return seen


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--compiler',required=True);parser.add_argument('--skip-stage',action='store_true');args=parser.parse_args()
    stage=OUT/'payload';target=OUT/'downloads';target.mkdir(parents=True,exist_ok=True)
    if not args.skip_stage:
        # Delete only this build-owned staging directory after resolving containment.
        assert stage.resolve().parent==OUT.resolve()
        if stage.exists():shutil.rmtree(stage)
        stage.mkdir()
        base=Path(sys.base_prefix)
        shutil.copytree(base,stage/'runtime',ignore=shutil.ignore_patterns('site-packages','__pycache__','*.pyc','Scripts','include','libs','test','tests','idlelib','ensurepip','tkinter','tcl'))
        site=stage/'runtime/Lib/site-packages';site.mkdir(parents=True,exist_ok=True)
        records=[]
        for name,dist in sorted(dependencies().items()):
            dist_root=Path(dist.locate_file('')).resolve()
            for file in dist.files or []:
                path=Path(dist.locate_file(file)).resolve()
                if dist_root not in path.parents or not path.is_file() or path.suffix=='.pyc' or '__pycache__' in path.parts:continue
                dest=site/path.relative_to(dist_root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
            records.append({'name':name,'version':dist.version})
        for folder in ('editor','app','companion'):
            dest=stage/folder;dest.mkdir()
            for path in (ROOT/folder).glob('*.py'):
                if path.name.startswith(('check','test','build','make','fix')):continue
                shutil.copy2(path,dest/path.name)
        for name in ('audio-cover.png','speak.ps1'):
            source=ROOT/'editor'/('static/'+name if name.endswith('.png') else name)
            dest=stage/'editor'/('static/'+name if name.endswith('.png') else name);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
        # StaticFiles requires this directory. Agent never serves the web workbench.
        (stage/'editor/web-dist/editor-assets').mkdir(parents=True)
        model=ROOT/'data/editor-models/sensevoice-small-int8'
        shutil.copytree(model,stage/'data/editor-models/sensevoice-small-int8',ignore=shutil.ignore_patterns('.cache'))
        (stage/'RUNTIME-MANIFEST.json').write_text(json.dumps({'version':VERSION,'python':sys.version,'packages':records},ensure_ascii=False,indent=2),encoding='utf-8')
        for name in ('README.md','THIRD-PARTY.txt'):
            p=ROOT/'companion'/name
            if p.is_file():shutil.copy2(p,stage/name)
        print('Staged offline runtime',flush=True)
        subprocess.run([str(stage/'runtime/python.exe'),'-I','-c','import fastapi,uvicorn,av,sherpa_onnx,opencc,numpy; import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'],check=True)
    # Always refresh owned source files, including when reusing the heavy runtime stage.
    for name in ('audio-cover.png','draft-cover.svg'):
        dest=stage/'editor/static'/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/'editor/static'/name,dest)
    for folder in ('editor','app','companion'):
        for path in (ROOT/folder).glob('*.py'):
            if not path.name.startswith(('check','test','build','make','fix')):shutil.copy2(path,stage/folder/path.name)
    for name in ('README.md','THIRD-PARTY.txt'):
        p=ROOT/'companion'/name
        if p.is_file():shutil.copy2(p,stage/name)
    compiled=OUT/'compiler-output';compiled.mkdir(exist_ok=True)
    with (OUT/'installer-build.log').open('wb') as log:
        subprocess.run([args.compiler,f'/DPayload={stage}',f'/DOutput={compiled}',f'/DAppVersion={VERSION}',str(ROOT/'companion/installer.iss')],check=True,stdout=log,stderr=subprocess.STDOUT)
    exe=target/'zhiying-companion-setup.exe'
    os.replace(compiled/exe.name,exe)
    info={'version':VERSION,'protocol':1,'filename':exe.name,'size':exe.stat().st_size,'sha256':hashlib.file_digest(exe.open('rb'),'sha256').hexdigest(),'platform':'Windows x64','signed':False}
    manifest=target/'manifest.tmp';manifest.write_text(json.dumps(info,indent=2),encoding='utf-8');os.replace(manifest,target/'manifest.json')
    (target/'INSTALL.txt').write_text('双击安装包完成安装，启动助手后回到网页输入连接码。安装包自带运行环境、FFmpeg 和 SenseVoice，不需要 pip 或 Poetry。\n企业分发前可使用组织代码签名证书签名，再更新 manifest.json 的 SHA-256。\n',encoding='utf-8')
    print(json.dumps(info),flush=True)
    from companion.build_offline import build
    print(json.dumps(build(target)),flush=True)


if __name__=='__main__':main()
