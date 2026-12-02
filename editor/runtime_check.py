"""Check an interpreter without creating databases or loading model weights."""
import importlib
import sys


def main():
    if sys.version_info[:2] != (3, 12):
        print(f'Python 3.12 required; found {sys.version.split()[0]}')
        return 1
    packages = {
        'fastapi': 'fastapi', 'uvicorn': 'uvicorn', 'httpx': 'httpx',
        'pydantic': 'pydantic', 'av': 'av', 'numpy': 'numpy', 'Pillow': 'PIL',
        'pypdf': 'pypdf', 'imageio-ffmpeg': 'imageio_ffmpeg',
        'sherpa-onnx': 'sherpa_onnx', 'rapidocr-onnxruntime': 'rapidocr_onnxruntime',
        'onnxruntime': 'onnxruntime', 'tokenizers': 'tokenizers', 'opencv-python': 'cv2',
        'opencc-python-reimplemented': 'opencc',
    }
    errors = []
    for package, module in packages.items():
        try:
            importlib.import_module(module)
        except Exception as exc:
            errors.append(f'{package}: {type(exc).__name__}: {exc}')
    if errors:
        print('Missing or broken runtime dependencies:\n' + '\n'.join(errors))
        return 1
    print('Editor runtime ready')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
