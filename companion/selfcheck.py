"""Run out-of-process so model checks cannot corrupt an active ASR singleton."""
import json
import tempfile
import wave
from pathlib import Path


def main():
    from editor.server import model_path
    from editor.asr_sensevoice import transcribe
    with tempfile.TemporaryDirectory(prefix='zhiying-model-check-') as folder:
        path=Path(folder)/'silence.wav'
        with wave.open(str(path),'wb') as wav:
            wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(b'\0\0'*16000)
        transcribe(path,model_path('sensevoice'))
    print(json.dumps({'ok':True,'message':'SenseVoice 和 VAD 已实际加载，并完成静音样本推理校验。'},ensure_ascii=True))


if __name__=='__main__':main()
