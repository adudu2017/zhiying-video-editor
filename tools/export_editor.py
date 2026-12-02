"""Export editor source and model weights without application data or credentials."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import importlib.metadata as metadata
import json
import shutil
import sys
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TAG = datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
DEST = ROOT / 'output' / 'delivery' / ('video-editor-' + TAG)
STAGE = DEST / '_source' / 'zhiying-video-editor'
PREFIX = 'zhiying-video-editor/'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(name, text):
    path = STAGE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def copy(path, relative=None):
    target = STAGE / (relative or path.relative_to(ROOT))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)


def main():
    STAGE.mkdir(parents=True, exist_ok=False)
    for folder in ['editor', 'app']:
        for file in (ROOT / folder).rglob('*'):
            if file.is_file() and not {'__pycache__', '.cache', 'node_modules'} & set(file.parts) and file.suffix not in ('.pyc', '.log'):
                copy(file)
    for file in (ROOT / 'tests').glob('test_editor*.py'):
        copy(file)
    copy(ROOT / 'tests/test_platform.py')
    for name in ['package.json', 'package-lock.json', 'requirements.txt', '.gitignore', 'pyproject.toml', 'poetry.lock', 'poetry.toml', 'POETRY.md', 'start-packaged.ps1']:
        copy(ROOT / name)
    package = json.loads((STAGE / 'package.json').read_text())
    package['scripts'] = {k: v for k, v in package['scripts'].items() if 'mock' not in k}
    write('package.json', json.dumps(package, indent=2) + '\n')

    runtime = ['fastapi', 'uvicorn', 'httpx',
               'av', 'imageio-ffmpeg', 'sherpa-onnx', 'sherpa-onnx-core', 'pypdf', 'rapidocr-onnxruntime',
               'numpy', 'Pillow', 'onnxruntime', 'tokenizers', 'pydantic',
               'starlette', 'pytest', 'python-pptx', 'opencc-python-reimplemented']
    cloud = ['cos-python-sdk-v5', 'tencentcloud-sdk-python-asr']
    poetry = ROOT / '.tools/poetry/Scripts/poetry.exe'
    executable = str(poetry) if poetry.is_file() else shutil.which('poetry')
    if not executable: raise RuntimeError('Install Poetry and poetry-plugin-export first')
    subprocess.run([executable, 'check', '--lock'], cwd=ROOT, check=True)
    (STAGE / 'export').mkdir(exist_ok=True)
    for group, filename in [('main', 'requirements-runtime.txt'), ('cloud', 'requirements-cloud-optional.txt'),('whisper','requirements-whisper-optional.txt')]:
        subprocess.run([executable, 'export', '--only', group, '--without-hashes', '-f', 'requirements.txt',
                        '-o', str(STAGE / 'export' / filename)], cwd=ROOT, check=True)
    write('export/environment-snapshot.json', json.dumps({
        'python': sys.version, 'direct_dependencies': {n: metadata.version(n) for n in runtime},
        'optional_cloud_dependencies': {n: metadata.version(n) for n in cloud},
        'opencv_on_export_machine': {'opencv-python-headless': metadata.version('opencv-python-headless')},
        'export_installation_note': 'Fresh installation uses opencv-python 4.11.0.86 to satisfy RapidOCR metadata. Do not install both cv2 distributions.',
        'frontend': json.loads((ROOT / 'package.json').read_text())['dependencies'],
    }, ensure_ascii=False, indent=2))
    write('editor.env.example', '''# Optional settings; no real credentials are included.
# Set environment variables in your shell; this file is not loaded automatically.
EDITOR_PUBLISH_BACKEND=local
STORAGE_BACKEND=local
EDITOR_MAX_UPLOAD_MB=1024
# EDITOR_ALLOWED_HOSTS=editor.company.example
# EDITOR_ASR_MODEL=/absolute/path/to/data/editor-models/sensevoice-small-int8
# EDITOR_SEMANTIC_MODEL=/absolute/path/to/data/editor-models/semantic-minilm
# EDITOR_SOFFICE=/absolute/path/to/soffice
# EDITOR_PDFTOPPM=/absolute/path/to/pdftoppm
# EDITOR_FFMPEG=/absolute/path/to/ffmpeg
# COS_REGION=
# COS_BUCKET=
# TENCENTCLOUD_SECRET_ID=
# TENCENTCLOUD_SECRET_KEY=
# LLM_BASE_URL=
# LLM_API_KEY=
# LLM_MODEL=
''')
    write('export/restore-bundled-models.py', '''"""Optional: restore the exported package-bundled ONNX weights into this venv."""
from pathlib import Path
from importlib.util import find_spec
from importlib.metadata import version
import shutil
root=Path(__file__).resolve().parents[1]
for package,distribution,expected,subfolder in [
    ('rapidocr_onnxruntime','rapidocr-onnxruntime','1.4.4','models'),
]:
    if version(distribution)!=expected:raise SystemExit(f'{distribution} must be {expected}; refusing to overwrite another version')
    spec=find_spec(package)
    if not spec or not spec.origin:raise SystemExit(f'Install {distribution} first')
    source=root/'model-resources'/package/subfolder
    if not source.is_dir():raise SystemExit(f'Extract the model ZIP first: {source}')
    target=Path(spec.origin).resolve().parent/subfolder
    target.mkdir(exist_ok=True)
    for model in source.glob('*.onnx'):
        shutil.copy2(model,target/model.name)
        print(f'Restored {package}/{subfolder}/{model.name}')
''')

    model_files = {}
    for file in (ROOT / 'data/editor-models').rglob('*'):
        if file.is_file() and '.cache' not in file.parts and file.relative_to(ROOT/'data/editor-models').parts[0] in ('sensevoice-small-int8','semantic-minilm'):
            model_files[file.relative_to(ROOT).as_posix()] = file
    asr_bytes=sum(p.stat().st_size for name,p in model_files.items() if '/sensevoice-small-int8/' in name)
    if not asr_bytes or asr_bytes>500_000_000:raise ValueError('ASR model delivery must be present and <=500 MB')
    model_files['proctor/models/yunet.onnx'] = ROOT / 'proctor/models/yunet.onnx'
    for package, subdir in [('rapidocr_onnxruntime', 'models')]:
        location = ROOT / '.venv312/Lib/site-packages' / package / subdir
        for file in location.glob('*.onnx'):
            model_files[f'model-resources/{package}/{subdir}/{file.name}'] = file

    notices = STAGE / 'third-party-notices'
    notices.mkdir()
    sources = {
        'SenseVoice-model-LICENSE.txt': 'https://raw.githubusercontent.com/modelscope/FunASR/main/MODEL_LICENSE',
        'SenseVoice-code-LICENSE.txt': 'https://raw.githubusercontent.com/FunAudioLLM/SenseVoice/main/LICENSE',
        'Whisper-LICENSE.txt': 'https://raw.githubusercontent.com/openai/whisper/main/LICENSE',
        'Silero-VAD-LICENSE.txt': 'https://raw.githubusercontent.com/snakers4/silero-vad/master/LICENSE',
        'RapidOCR-LICENSE.txt': 'https://raw.githubusercontent.com/RapidAI/RapidOCR/main/LICENSE',
        'PaddleOCR-LICENSE.txt': 'https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/main/LICENSE',
        'MiniLM-LICENSE.txt': 'https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/main/LICENSE',
    }
    mit = (ROOT / '.venv312/Lib/site-packages/faster_whisper-1.2.1.dist-info/LICENSE').read_text(encoding='utf-8')
    for name, attribution in [('Whisper', 'Copyright (c) 2022 OpenAI'),
                              ('Silero-VAD', 'Copyright (c) 2020-present Silero Team')]:
        (notices / (name + '-LICENSE.txt')).write_text(
            mit.replace('Copyright (c) 2023 SYSTRAN', attribution), encoding='utf-8')
    apache = (ROOT / '.venv312/Lib/site-packages/cryptography-50.0.2.dist-info/licenses/LICENSE.APACHE').read_text(encoding='utf-8')
    for name in ['RapidOCR', 'PaddleOCR', 'MiniLM']:
        attribution = 'Copyright (c) 2021 RapidOCR Authors. All rights reserved.\n\n' if name == 'RapidOCR' else ''
        (notices / (name + '-LICENSE.txt')).write_text(attribution + apache, encoding='utf-8')
    write('third-party-notices/README.md', '''# Third-party model notices

Whisper and Silero use the standard MIT text with the copyright notices verified
against their upstream LICENSE pages. RapidOCR, PaddleOCR and the included MiniLM
model use Apache-2.0; the full standard license text is reproduced from a locally
installed copy, with RapidOCR's upstream copyright notice retained. These files
are license reproductions, not claims of byte-identical upstream downloads.
Upstream sources are recorded in SOURCES.json and MODEL-MANIFEST.json.
YuNet, faster-whisper and bundled React runtime notices are copied locally.
''')
    copy(ROOT / 'proctor/models/LICENSE-YuNet', 'third-party-notices/YuNet-LICENSE.txt')
    copy(ROOT / '.venv312/Lib/site-packages/faster_whisper-1.2.1.dist-info/LICENSE', 'third-party-notices/faster-whisper-LICENSE.txt')
    copy(ROOT / '.venv312/Lib/site-packages/opencc_python_reimplemented-0.1.7.dist-info/LICENSE.txt', 'third-party-notices/OpenCC-Python-LICENSE.txt')
    copy(ROOT / '.venv312/Lib/site-packages/sherpa_onnx-2.0.3.dist-info/licenses/LICENSE', 'third-party-notices/sherpa-onnx-LICENSE.txt')
    copy(ROOT / 'data/editor-models/sensevoice-small-int8/LICENSE-FunASR-model.txt', 'third-party-notices/SenseVoice-model-LICENSE.txt')
    copy(ROOT / 'data/editor-models/sensevoice-small-int8/LICENSE-SenseVoice-code.txt', 'third-party-notices/SenseVoice-code-LICENSE.txt')
    for name in ['react', 'react-dom', 'scheduler']:
        copy(ROOT / 'node_modules' / name / 'LICENSE', f'third-party-notices/{name}-LICENSE.txt')
    write('third-party-notices/SOURCES.json', json.dumps(sources, indent=2))

    model_manifest = {'exported_at': TAG, 'files': [{'path': path, 'bytes': file.stat().st_size, 'sha256': sha(file)} for path, file in sorted(model_files.items())],
        'repositories': {
            'SenseVoice Small INT8': {'url': 'https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17', 'commit': '2365baeacb507f821a0c8120fcee3d484dba7a07', 'usage': 'Default CPU subtitles; model + tokens + VAD <500 MB'},
            'MiniLM multilingual ONNX': {'url': 'https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2', 'commit': '2c4055b12046f11709e9df2c122e59ffbdc2f900', 'usage': 'Retained semantic chapter backend; not exposed by current MVP UI'},
            'Silero VAD': {'url': 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx', 'usage': 'SenseVoice bounded long-audio segmentation'},
            'PP-OCR detection/recognition/classification': {'url': 'https://github.com/RapidAI/RapidOCR', 'package': 'rapidocr-onnxruntime 1.4.4', 'usage': 'Retained redaction backend'},
            'YuNet': {'url': 'https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet', 'usage': 'Retained face redaction backend'},
        }}
    write('MODEL-MANIFEST.json', json.dumps(model_manifest, ensure_ascii=False, indent=2))
    write('MODELS.md', '''# 本地模型

| 模型 | 用途 | 解压后位置 |
|---|---|---|
| SenseVoice Small INT8 | 默认 CPU AI 字幕，权重约 239 MB | data/editor-models/sensevoice-small-int8/model.int8.onnx |
| Silero VAD | 字幕识别前的人声分段，约 0.64 MB | data/editor-models/sensevoice-small-int8/silero_vad.onnx |
| MiniLM 多语言 ONNX 量化模型 | 后端保留的语义拆课 | data/editor-models/semantic-minilm |
| PP-OCR 检测、识别、方向分类三个 ONNX 模型 | 后端保留的文字脱敏 | model-resources/rapidocr_onnxruntime/models |
| YuNet | 后端保留的人脸遮盖 | proctor/models/yunet.onnx |

模型来自当前机器实际使用的文件，未替换为下载链接。文件大小、SHA-256、来源和原始缓存记录的提交标识见 MODEL-MANIFEST.json；许可证和来源保存在 third-party-notices/。

将模型 ZIP 和源码 ZIP 解压到同一父目录，合并到 zhiying-video-editor 文件夹即可。SenseVoice、MiniLM、YuNet 随代码默认路径读取。ASR 权重 + 词表 + VAD 总计 240,193,589 字节，小于 500 MB。模型参数量约 234M。运行内存与文件体积不同，不承诺整个应用的内存上限。默认推理无需 GPU、PyTorch 或完整 FunASR 训练依赖。

SenseVoice 与 VAD 直接读模型目录，无需恢复到环境。OCR 权重通常已随固定版本 pip 包安装；本次另行导出以便留档。需要恢复 OCR 时，在安装依赖后执行：

```powershell
poetry run python export/restore-bundled-models.py
```

恢复工具仅接受 rapidocr-onnxruntime 1.4.4，不覆盖其他版本。Whisper 已调整为可选依赖组，不再捆绑其权重；已有权重不会被删除。当前 UI 不展示高级语义拆课 / 自动脱敏入口，导出其模型不表示新增界面功能。未配置的大语言模型 API 不属于本地权重，源码包也不含任何 API 密钥。
''')
    write('README.md', '''# 知映视频剪辑平台 · 源码交付

包含当前 React + TypeScript + Vite + Less 前端、Python FastAPI 后端、必要的中台发布适配代码、已构建前端、测试、依赖清单、启动脚本及第三方声明。Poetry 使用说明见 POETRY.md。范围是视频剪辑平台，不包括监考系统和平台 Mock；proctor/models 目录仅用于兼容人脸脱敏模型路径。

本次默认接入 SenseVoice Small INT8，ASR 权重与词表 / VAD 合计约 240 MB，并修复预览比例和窗口高度兼容问题；字幕预览、简体转换、扩大试听热区及时间轴跟随保留。详见 editor/README.md。升级时执行 poetry install --only main 安装 sherpa-onnx / OpenCC 等依赖，并合并新版模型包；保留自己的 data/editor-v2 等业务数据目录。服务继续监听 0.0.0.0:5177。浏览器刷新以加载新版资源。如果配置了 EDITOR_ASR_MODEL 指向旧 Whisper 目录，应移除该覆盖或在页面选择 SenseVoice。

## 解压

将源码 ZIP 与模型 ZIP 解压到同一父目录，二者共同形成 `zhiying-video-editor/`。先看 `MODELS.md`，外部 `SHA256SUMS.txt` 可校验下载 / 复制完整性。

## Windows 快速启动

准备 Python 3.12（64 位）和 Poetry 2.2–2.x。Poetry 安装方法及内网源配置见 POETRY.md；内网请先配置 primary 源并重新生成锁文件，再安装。使用已构建页面启动时不需要 Node.js；修改 / 构建前端时安装 Node.js 22.17 或兼容版本。

```powershell
cd zhiying-video-editor
poetry env use 3.12
poetry install --only main
# 已解压模型 ZIP；下面这步可恢复随依赖提供的 OCR 权重
poetry run python export/restore-bundled-models.py
.\\start-packaged.ps1
```

访问 http://127.0.0.1:5177/ 。如原电脑已有服务占用该端口，先停止原服务或使用下面的命令指定其他端口。首次启动创建全新数据库，不会带入原电脑的素材、录像、草稿、成品或登录信息。

## 局域网访问与旧版本升级

启动脚本默认监听 `0.0.0.0:5177`，浏览器使用 `http://localhost:5177/` 或 `http://服务器IP:5177/`，不要把 0.0.0.0 当成浏览器访问地址。本包已直接包含修复后的访问校验，不需要另行运行补丁。

更新已有项目时，将源码解压到原项目目录并覆盖同名源码，保留原 data 与模型目录。在项目目录执行以下命令重启后端，不需要重新构建前端：

```powershell
# 如访问地址经过代理/NAT，可明确允许该地址；不要填写协议或端口
$env:EDITOR_ALLOWED_HOSTS='99.14.229.113'
.\\editor\\restart.ps1 -SkipFrontendBuild
Invoke-RestMethod 'http://127.0.0.1:5177/healthz'
```

健康检查必须包含 `network_policy: lan-v2`。未启动过的项目可执行 `.\\start-packaged.ps1`。启动和重启均显式指定当前代码目录，重启会检查运行版本；有活跃任务时会拒绝中断。若本机已显示 lan-v2，但其他电脑仍返回“本地剪辑服务仅接受本机访问”，应检查访问 IP、端口转发或代理是否指向另一个旧进程。

```powershell
# 前端开发：先安装 npm 依赖，再启动 5178 开发服务器，后端需同时运行在 5177
npm ci
npm run dev:editor
# 类型检查、重新构建、浏览器集成验收
npm run build:editor
npm run check:editor
```

`editor/start.ps1` 会先构建前端；`start-packaged.ps1` 直接使用本包附带的已构建页面。后者默认本地发布，不需要腾讯云凭据。更多架构与功能说明见 `editor/README.md`。

## Linux / 自定义端口

安装 Poetry 并执行 poetry env use 3.12、poetry install --only main 后，可运行：

```bash
export EDITOR_DATA="$PWD/data/editor-v2"
export APP_DATA="$PWD/data/platform"
export EDITOR_PUBLISH_BACKEND=local
export STORAGE_BACKEND=local
export HF_HUB_OFFLINE=1
poetry run python -m uvicorn editor.server:app --host 0.0.0.0 --port 5177 --workers 1
```

本次交付在 Windows 上检查，Linux 尚未重新验收；本机系统配音依赖 Windows 中文语音，Linux 不提供该辅助能力。服务默认监听 0.0.0.0:5177，可通过服务器局域网 IP 访问；自定义域名通过 EDITOR_ALLOWED_HOSTS 配置。浏览器应访问 localhost 或服务器 IP，不使用 0.0.0.0。

## 外部依赖与边界

- 本包是源码及模型交付，不是全离线运行环境。Python / Node 安装器、pip wheels、node_modules、虚拟环境、LibreOffice 和 Poppler 未打入 ZIP，首次安装依赖需要可访问的软件源。
- 默认安装清单不包含腾讯云 SDK。本地剪辑、SenseVoice 字幕和本地发布不需要它们；启用 COS / 腾讯云 ASR 时再执行 poetry install --with cloud。内网软件源是否收录相应版本需由使用方确认，不必为本地启动更换内网源。Whisper 为独立可选组，默认无需安装。
- 视频处理使用 FFmpeg，通常由 imageio-ffmpeg 的平台安装包提供；也可通过 EDITOR_FFMPEG 指定。PPTX 导入额外安装 LibreOffice、Poppler，并设置 EDITOR_SOFFICE / EDITOR_PDFTOPPM（或放入 PATH）。视频、音频、图片处理不要求 Office 工具。
- pyproject.toml / poetry.lock 是后端依赖来源，锁定直接和传递依赖；export/requirements-runtime.txt 为锁文件导出的 pip 兼容清单，不再从原机器环境拼装。原电脑使用 opencv-python-headless，交付安装清单选同版本 opencv-python 来满足 RapidOCR 的包依赖，不要同时安装两个 cv2 包。
- 当前本地字幕、语义向量、OCR、人脸检测使用附带权重；远程翻译 / 大模型 API、COS 发布需要接收方自行配置，可参考 editor.env.example。它是模板，不会自动加载。
- 素材与导出文件、数据库、录像、访问密钥、.env、浏览器配置、临时文件、模型下载缓存均未包含。模型 ZIP 中的 data/editor-models 仅为模型权重，不是业务数据。

SOURCE-MANIFEST.json / MODEL-MANIFEST.json 分别记录文件校验和。本包未对项目自有源码新增开源许可证；第三方依赖和模型保留其原许可证，详见 third-party-notices/。
''')

    source_files = sorted(p for p in STAGE.rglob('*') if p.is_file())
    manifest = {'exported_at': TAG, 'scope': 'video editor source, required platform adapters and prebuilt React frontend',
        'excluded': ['business data', 'credentials', 'node_modules', 'virtualenv', 'unrelated proctor/mock applications', 'model download cache'],
        'files': [{'path': p.relative_to(STAGE).as_posix(), 'bytes': p.stat().st_size, 'sha256': sha(p)} for p in source_files]}
    write('SOURCE-MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    source_zip = DEST / ('zhiying-video-editor-source-' + TAG + '.zip')
    model_zip = DEST / ('zhiying-video-editor-models-' + TAG + '.zip')
    with zipfile.ZipFile(source_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(STAGE.rglob('*')):
            if p.is_file(): z.write(p, PREFIX + p.relative_to(STAGE).as_posix())
    with zipfile.ZipFile(model_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for relative, p in sorted(model_files.items()):z.write(p, PREFIX+relative)
        for relative in ['MODEL-MANIFEST.json', 'MODELS.md']:
            z.write(STAGE/relative, PREFIX+relative)
        for p in notices.iterdir():z.write(p, PREFIX+'third-party-notices/'+p.name)
    archives = []
    for archive in [source_zip, model_zip]:
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:raise ValueError('ZIP integrity failed')
        archives.append({'name': archive.name, 'bytes': archive.stat().st_size, 'sha256': sha(archive)})
    (DEST/'SHA256SUMS.txt').write_text(''.join(f"{x['sha256']}  {x['name']}\n" for x in archives), encoding='utf-8')
    shutil.copy2(STAGE/'README.md', DEST/'交付与启动说明.md')
    (DEST/'delivery.json').write_text(json.dumps({'archives':archives,'source_file_count':len(manifest['files'])+1,'model_file_count':len(model_files),'model_bytes':sum(p.stat().st_size for p in model_files.values())},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'directory':str(DEST),'archives':archives,'model_files':len(model_files)},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
