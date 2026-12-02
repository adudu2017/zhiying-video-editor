from pathlib import Path
import json,hashlib,zipfile,sys
root=Path(__file__).resolve().parents[1]
release=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'output/delivery/web-local-5187-20261126-193639'
report=json.loads((release/'delivery.json').read_text())
for item in report['files']:
    file=Path(item['path'])
    with file.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==item['sha256']
    with zipfile.ZipFile(file) as z:
        assert z.testzip() is None
        assert not any(n.endswith(('.db','.env','settings.json','companion.json')) or '/node_modules/' in n for n in z.namelist())
        if item['kind']=='deploy':
            destination=release/'_verification/deployment space 5187';destination.mkdir(parents=True,exist_ok=True);z.extractall(destination)
        if item['kind']=='patch':
            destination=release/'_verification/patch space';destination.mkdir(parents=True,exist_ok=True);z.extractall(destination)
old=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root/'output/delivery/web-local-5187-20261126-164152/zhiying-web-local-deploy-5187-20261126-164152.zip'
with zipfile.ZipFile(old) as z:z.extractall(release/'_verification/previous deployment')
print('ARCHIVE_INTEGRITY_AND_EXTRACTION_PASSED',flush=True)
