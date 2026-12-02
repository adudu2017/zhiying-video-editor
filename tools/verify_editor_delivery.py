"""Verify the exported archives in a new directory using the existing Python runtime."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile

delivery = Path(sys.argv[1]).resolve()
record = json.loads((delivery / 'delivery.json').read_text(encoding='utf-8'))
target = delivery / '_verification'
target.mkdir(exist_ok=False)
for archive in record['archives']:
    path = delivery / archive['name']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == archive['sha256']
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            resolved = (target / info.filename).resolve()
            assert resolved.is_relative_to(target)
            assert not set(Path(info.filename).parts) & {'node_modules', '__pycache__', '.venv312', '.git', '.cache'}
            assert Path(info.filename).suffix not in {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.mp4', '.wav', '.mp3'}
            assert Path(info.filename).name != '.env'
        z.extractall(target)
root = target / 'zhiying-video-editor'
checked = 0
for name in ['SOURCE-MANIFEST.json', 'MODEL-MANIFEST.json']:
    for entry in json.loads((root / name).read_text(encoding='utf-8'))['files']:
        path = root / entry['path']
        assert path.stat().st_size == entry['bytes'], path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256'], path
        checked += 1
print(f'Archive checks and {checked} file checksums passed.', flush=True)

env = os.environ.copy()
for key in list(env):
    if key.startswith(('EDITOR_', 'APP_', 'LLM_', 'COS_', 'TENCENTCLOUD_')):
        env.pop(key)
env.update(EDITOR_DATA=str(target / 'runtime/editor'), APP_DATA=str(target / 'runtime/platform'),
           EDITOR_WORKER='false', EDITOR_PUBLISH_BACKEND='local', STORAGE_BACKEND='local',
           HF_HUB_OFFLINE='1', PYTHONIOENCODING='utf-8')
smoke = r'''
import json
from pathlib import Path
import numpy as np
import onnxruntime as ort
from fastapi.testclient import TestClient
from editor import server, semantic
from editor import asr_sensevoice
import wave
import sys
from rapidocr_onnxruntime import RapidOCR
import cv2

root=Path.cwd()
with TestClient(server.app) as client:
    for route in ['/', '/drafts', '/library', '/tasks', '/healthz']:
        response=client.get(route)
        assert response.status_code==200, (route, response.status_code)
    config=client.get('/api/config').json()
    assert config['asr'] and config['semantic'] and config['ocr'] and config['simplify']
    assert config['asr_model']=='sensevoice-small-int8'
    assert next(m['available'] for m in config['asr_models'] if m['id']=='sensevoice')
    assert not any(m['available'] for m in config['asr_models'] if m['id']!='sensevoice')
    response=client.post('/api/subtitles/simplify',headers={'X-Editor-Token':config['token']},json={'texts':['企業培訓']})
    assert response.json()['texts']==['企业培训']
    import re
    for asset in re.findall(r'(?:src|href)="(/editor-assets/[^"]+)"',client.get('/').text):
        assert client.get(asset).status_code==200, asset
    assert client.get('/api/assets').json()==[]
print('Exported app startup, four pages, static bundles and empty data passed.',flush=True)

assert sum(p.stat().st_size for p in server.model_path().iterdir() if p.is_file())<500_000_000
silent=root.parent/'runtime/silence.wav'
with wave.open(str(silent),'wb') as writer:
    writer.setparams((1,2,16000,0,'NONE','not compressed'));writer.writeframes(bytes(16000*2))
assert asr_sensevoice.transcribe(silent,server.model_path())['subtitles']==[]
assert not any(name in sys.modules for name in ('torch','faster_whisper','ctranslate2'))
options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
print('Exported SenseVoice + VAD CPU inference passed, ASR files <500 MB, no Torch/Whisper/CTranslate2 imports.',flush=True)
vectors=semantic.embed(['视频剪辑和字幕编辑','企业培训素材管理'])
assert vectors.shape==(2,384) and np.isfinite(vectors).all()
print('Exported MiniLM inference passed.',flush=True)
ocr_dir=root/'model-resources/rapidocr_onnxruntime/models'
ocr=RapidOCR(det_model_path=str(ocr_dir/'ch_PP-OCRv4_det_infer.onnx'),
            rec_model_path=str(ocr_dir/'ch_PP-OCRv4_rec_infer.onnx'),
            cls_model_path=str(ocr_dir/'ch_ppocr_mobile_v2.0_cls_infer.onnx'),
            intra_op_num_threads=2,inter_op_num_threads=1)
blank=np.zeros((320,320,3),dtype=np.uint8)
ocr(blank)
face=cv2.FaceDetectorYN.create(str(root/'proctor/models/yunet.onnx'),'',(320,320),.75,.3,5000)
face.detect(blank)
print('Exported OCR and YuNet loading/inference smoke checks passed.',flush=True)
'''
result = subprocess.run([sys.executable, '-c', smoke], cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', timeout=180)
print(result.stdout, flush=True)
(delivery / 'verification-smoke.log').write_text(result.stdout + result.stderr, encoding='utf-8')
assert result.returncode == 0, result.stderr
tests = subprocess.run([sys.executable, '-m', 'pytest', '-q', 'tests/test_editor.py',
    'tests/test_editor_media_mvp.py', 'tests/test_editor_asr_feedback.py', 'tests/test_editor_form_limits.py',
    'tests/test_editor_asr_chinese.py','tests/test_editor_network.py','tests/test_editor_sensevoice.py'],
    cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', timeout=240)
print(tests.stdout, flush=True)
(delivery / 'verification-tests.log').write_text(tests.stdout + tests.stderr, encoding='utf-8')
assert tests.returncode == 0, tests.stderr
(delivery / 'verification.json').write_text(json.dumps({
    'archive_integrity': 'passed', 'file_checksums_verified': checked,
    'extracted_app_startup': 'passed', 'four_react_routes_and_static_assets': 'passed',
    'exported_models_load_and_smoke_inference': 'passed', 'backend_regression_tests': 'passed',
    'limitations': 'Windows existing Python environment; not a fresh dependency installation or full offline runtime. Model smoke checks do not assess accuracy.',
}, ensure_ascii=False, indent=2), encoding='utf-8')
