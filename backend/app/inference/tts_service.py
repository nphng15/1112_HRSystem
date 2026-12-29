"""Đọc câu hỏi phỏng vấn thành tiếng bằng Piper. Chạy trên CPU, không gửi dữ liệu ra ngoài."""
from collections import OrderedDict
import io
import os
from pathlib import Path
import re
import threading
import wave

VOICE = "en_US-ljspeech-medium"  # tập dữ liệu gốc LJ Speech, public domain
_CACHED = 32


class TTSUnavailable(RuntimeError):
    pass


def voice_dir() -> Path:
    return Path(os.getenv("HR_TTS_DIR") or Path.home() / ".hrsystem" / "tts").expanduser()


class TTSService:
    def __init__(self):
        self._voice = None
        self._speech = OrderedDict()
        self._lock = threading.Lock()  # espeak-ng trong Piper không an toàn khi chạy song song

    def _load(self):
        if self._voice is None:
            path = voice_dir() / f"{VOICE}.onnx"
            if not path.is_file():
                raise TTSUnavailable(f"missing voice {path}")
            try:
                from piper_tts import PiperVoice
            except ImportError as exc:
                raise TTSUnavailable("piper-tts is not installed") from exc
            self._voice = PiperVoice.load(path)
        return self._voice

    def speak(self, text: str) -> bytes:
        """WAV của câu hỏi; TTSUnavailable khi chưa cài Piper hoặc thiếu file giọng."""
        text = " ".join(re.sub(r"[*_`#/]+", " ", text).split())
        text = re.sub(r" ([?.!,;:])", r"\1", text)
        with self._lock:
            if text not in self._speech:
                voice = self._load()
                out = io.BytesIO()
                with wave.open(out, "wb") as sound:
                    voice.synthesize_wav(text, sound)
                self._speech[text] = out.getvalue()
                if len(self._speech) > _CACHED:
                    self._speech.popitem(last=False)
            return self._speech[text]
