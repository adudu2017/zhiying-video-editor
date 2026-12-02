"""Package only source and reviewed deployment files; never include credentials/data."""
import hashlib
import json
from pathlib import Path
import tarfile

root = Path(__file__).resolve().parent.parent
out = root / 'dist'
out.mkdir(exist_ok=True)
allowed = [root / name for name in (
    'README.md', 'requirements.txt', 'Dockerfile', 'compose.yaml',
    '.env.example', '.dockerignore', '.gitignore')]
for dirname in ('app', 'deploy', 'tests', 'editor'):
    allowed.extend(p for p in (root / dirname).rglob('*') if p.is_file()
                   and '__pycache__' not in p.parts and p.suffix != '.pyc')
manifest = {}
archive = out / 'video-platform-release.tar.gz'
with tarfile.open(archive, 'w:gz') as tar:
    for path in sorted(allowed):
        name = path.relative_to(root).as_posix()
        manifest[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        tar.add(path, arcname='video-platform/' + name, recursive=False)
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / 'video-platform-release.sha256').write_text(digest+'  '+archive.name+'\n', encoding='ascii')
print(json.dumps({'archive': str(archive), 'files': len(manifest), 'bytes': archive.stat().st_size, 'sha256': digest}))
