"""Đọc câu hỏi phỏng vấn thành tiếng bằng Piper. Chạy trên CPU, không gửi dữ liệu ra ngoài."""
from collections import OrderedDict
import io
import os
from pathlib import Path
import re
import threading
import unicodedata
import wave

# Tập dữ liệu gốc: LJ Speech (public domain) và VAIS-1000 (CC BY 4.0).
VOICES = {"en": "en_US-ljspeech-medium", "vi": "vi_VN-vais1000-medium"}
_CACHED = 32
# Dấu móc, trăng, hỏi, nặng và chữ đ. Bỏ sắc, huyền, ngã, mũ vì có trong từ mượn như résumé.
_VIETNAMESE = re.compile("[\u031b\u0306\u0309\u0323đĐ]")


class TTSUnavailable(RuntimeError):
    pass


def language(text: str) -> str:
    return "vi" if _VIETNAMESE.search(unicodedata.normalize("NFD", text)) else "en"


def voice_dir() -> Path:
    return Path(os.getenv("HR_TTS_DIR") or Path.home() / ".hrsystem" / "tts").expanduser()


class TTSService:
    def __init__(self):
        self._voices = {}
        self._speech = OrderedDict()
        self._lock = threading.Lock()  # espeak-ng trong Piper không an toàn khi chạy song song

    def _voice(self, name):
        if name not in self._voices:
            path = voice_dir() / f"{name}.onnx"
            if not path.is_file():
                raise TTSUnavailable(f"missing voice {path}")
            try:
                from piper_tts import PiperVoice
            except ImportError as exc:
                raise TTSUnavailable("piper-tts is not installed") from exc
            self._voices[name] = PiperVoice.load(path)
        return self._voices[name]

    def speak(self, text: str) -> bytes:
        """WAV của câu hỏi; TTSUnavailable khi chưa cài Piper hoặc thiếu file giọng."""
        text = " ".join(re.sub(r"[*_`#/]+", " ", text).split())
        text = re.sub(r" ([?.!,;:])", r"\1", text)
        with self._lock:
            if text not in self._speech:
                voice = self._voice(VOICES[language(text)])
                out = io.BytesIO()
                with wave.open(out, "wb") as sound:
                    voice.synthesize_wav(text, sound)
                self._speech[text] = out.getvalue()
                if len(self._speech) > _CACHED:
                    self._speech.popitem(last=False)
            return self._speech[text]