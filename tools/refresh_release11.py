from pathlib import Path
import json,hashlib,zipfile,shutil
root=Path(__file__).resolve().parents[1]
release=root/'output/delivery/web-local-5187-20261126-193639'
report=json.loads((release/'delivery.json').read_text());stage=Path(report['stage'])
for rel in ['tools/export_companion_deploy.py','tools/export_companion_patch.py','tools/check_patch11.mjs','companion/bootstrap/install.ps1','tests/test_editor_release11.py']:
    dest=stage/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/rel,dest)
for item in report['files']:
    if item['kind']=='patch':continue
    dest=Path(item['path'])
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in stage.rglob('*'):
            rel=p.relative_to(stage)
            if not p.is_file() or (item['kind']=='source' and rel.parts[0] in ('web-runtime','downloads')):continue
            z.write(p,stage.name+'/'+rel.as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.exe' and rel.parts[0]=='downloads' else zipfile.ZIP_DEFLATED)
    item['bytes']=dest.stat().st_size
    with dest.open('rb') as f:item['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
(release/'delivery.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('REFRESHED_FULL_AND_SOURCE',flush=True)
