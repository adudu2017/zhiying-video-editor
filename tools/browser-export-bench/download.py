"""Download the explicitly downloadable MIT course, retaining attribution."""
import json, time, urllib.request, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/browser-export-bench'
OUT.mkdir(parents=True, exist_ok=True)
url = 'https://archive.org/download/MIT_Structure_of_Computer_Programs_1986/lec1a.mp4'
dest = OUT / 'mit-sicp-1a-original.mp4'
metadata = {
    'title': 'SICP Lecture 1A: Overview and Introduction to Lisp',
    'creators': ['Hal Abelson', 'Gerald Jay Sussman'],
    'provider': 'MIT OpenCourseWare / Internet Archive',
    'page': 'https://ocw.mit.edu/courses/6-001-structure-and-interpretation-of-computer-programs-spring-2005/resources/1a-overview-and-introduction-to-lisp/index.html',
    'license_page': 'https://groups.csail.mit.edu/mac/classes/6.001/abelson-sussman-lectures/',
    'license_note': 'MIT CSAIL states Creative Commons Attribution Share-Alike; retain attribution and license for derived samples. Research copies, not published to the product.',
    'download': url,
}
if not dest.exists():
    start = time.monotonic()
    with urllib.request.urlopen(url, timeout=60) as response, dest.with_suffix('.part').open('wb') as stream:
        total = int(response.headers.get('Content-Length', 0)); done = 0; last = 0
        print(json.dumps({'download_bytes': total, 'resolved_url': response.url}), flush=True)
        while chunk := response.read(1024 * 1024):
            stream.write(chunk); done += len(chunk)
            if time.monotonic() - last > 15:
                print(f'Downloaded {done/1e6:.1f} MB', flush=True); last = time.monotonic()
    dest.with_suffix('.part').replace(dest)
    metadata['download_seconds'] = time.monotonic()-start
metadata['bytes'] = dest.stat().st_size
metadata['sha256'] = hashlib.file_digest(dest.open('rb'), 'sha256').hexdigest()
(OUT/'SOURCE.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(metadata, ensure_ascii=False), flush=True)
