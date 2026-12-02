"""Local observations and deterministic, quality-gated temporal rules."""
import threading
from pathlib import Path
import cv2
import numpy as np
import webrtcvad

MODEL = Path(__file__).parent / 'models' / 'yunet.onnx'
_lock = threading.Lock()
_detector = None

RULES = {
    'camera_dark': ('摄像头画面过暗', 'camera', 3000, '设备异常'),
    'face_missing': ('持续未检测到人脸', 'camera', 10000, '待复核'),
    'multiple_faces': ('画面出现多张人脸', 'camera', 3000, '待复核'),
    'speech': ('持续检测到人声', 'audio', 8000, '待复核'),
    'page_hidden': ('考试页面不可见', 'telemetry', 5000, '待复核'),
    'screen_lost': ('屏幕共享中断', 'telemetry', 0, '设备异常'),
    'camera_lost': ('摄像头采集中断', 'telemetry', 0, '设备异常'),
    'mic_lost': ('麦克风采集中断', 'telemetry', 0, '设备异常'),
    'connection_lost': ('客户端心跳中断', 'health', 0, '设备异常'),
    'camera_analysis_lost': ('摄像头分析数据中断', 'health', 0, '设备异常'),
    'audio_analysis_lost': ('音频分析数据中断', 'health', 0, '设备异常'),
}

def camera_observation(raw):
    global _detector
    if len(raw) > 2_000_000:
        raise ValueError('图片超过 2MB')
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if frame is None or frame.shape[0] * frame.shape[1] > 4_000_000:
        raise ValueError('无效图片或图片分辨率过大')
    h, w = frame.shape[:2]
    frame = cv2.resize(frame, (640, max(32, round(h * 640 / w))))
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    light = float(np.mean(gray))
    dark = light < 35
    with _lock:
        if _detector is None:
            _detector = cv2.FaceDetectorYN.create(str(MODEL), '', (640, 480), .8, .3, 5000)
        _detector.setInputSize((frame.shape[1], frame.shape[0]))
        _, faces = _detector.detect(frame) if not dark else (None, None)
    boxes = [] if faces is None else [[round(float(x), 2) for x in row[:4]] for row in faces]
    return {'face_count': None if dark else len(boxes), 'brightness': round(light, 1),
            'dark': dark, 'boxes': boxes, 'width': frame.shape[1], 'height': frame.shape[0],
            'model': 'YuNet-2023mar / OpenCV 4.11'}

def audio_observation(raw):
    # Exactly one second of 16 kHz, signed little-endian PCM16, mono.
    if len(raw) != 32000:
        raise ValueError('需要 1 秒 / 16kHz / 单声道 / PCM16 音频，共 32000 字节')
    vad = webrtcvad.Vad(2)
    frames = [raw[i:i+640] for i in range(0, len(raw), 640)]
    ratio = sum(vad.is_speech(f, 16000) for f in frames) / len(frames)
    samples = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768
    return {'speech_ratio': round(ratio, 3), 'speech': ratio >= .6,
            'rms': round(float(np.sqrt(np.mean(samples**2))), 4), 'model': 'WebRTC VAD mode 2'}

def conditions(channel, value):
    if channel == 'camera':
        return {'camera_dark': value['dark'],
                'face_missing': not value['dark'] and value['face_count'] == 0,
                'multiple_faces': not value['dark'] and (value['face_count'] or 0) > 1}
    if channel == 'audio':
        return {'speech': value['speech']}
    if channel == 'telemetry':
        return {'page_hidden': value['hidden'], 'screen_lost': not value['screen'],
                'camera_lost': not value['camera'], 'mic_lost': not value['mic']}
    return value

def advance(states, channel, value, now_ms, thresholds=None):
    """Return opened/closed rule transitions. Gaps break continuity, never prove absence."""
    transitions = []
    for key, active in conditions(channel, value).items():
        state = states.setdefault(key, {'since': None, 'last': None, 'open': False})
        gap = state['last'] is not None and now_ms - state['last'] > (6500 if channel == 'telemetry' else 2500)
        if state['last'] is not None and now_ms < state['last']:
            continue
        if gap and state['open'] and channel != 'health':
            transitions.append(('close', key, state['last'], '数据中断，无法确认后续状态'))
            state['open'] = False
        if gap and channel != 'health':
            state['since'] = None
        if active:
            if state['since'] is None:
                state['since'] = now_ms
            threshold = (thresholds or {}).get(key, RULES[key][2])
            if not state['open'] and now_ms - state['since'] >= threshold:
                state['open'] = True
                transitions.append(('open', key, state['since'], ''))
        else:
            if state['open']:
                transitions.append(('close', key, now_ms, '观察信号恢复'))
            state['open'] = False
            state['since'] = None
        state['last'] = now_ms
    return transitions
