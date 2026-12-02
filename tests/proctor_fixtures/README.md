# Local inference fixtures

- `face.jpg`: OpenCV's public `samples/data/lena.jpg`, used solely to check face-count detection; no identity matching.
  Source: https://github.com/opencv/opencv/blob/master/samples/data/lena.jpg
- `speech.raw`: WebRTC VAD project's test audio, 8 kHz PCM16; tests resample to 16 kHz.
  Source: https://github.com/daanzu/py-webrtcvad-wheels/blob/master/test-audio.raw
- Recording integration tests generate a three-second test pattern and sine wave using FFmpeg. No camera or microphone is accessed by tests.

These limited fixtures verify integration, not real-world accuracy or fairness. Synthetic rule tests must not be represented as trained-model accuracy tests.
