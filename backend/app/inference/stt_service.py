import os
import numpy as np
from typing import Optional, Union


class STTService:
    def __init__(self, model_size: Optional[str] = None, device: str = "cpu",
                 compute_type: str = "int8", language: Optional[str] = None):
        """
        Args:
            model_size: 'tiny' | 'base' | 'small' | 'medium' — tiny/base cho CPU real-time
            compute_type: 'int8' khuyến nghị CPU (nhẹ, nhanh)
            language: 'en' | 'vi' | None(auto)
        """
        self.model_size = model_size or os.environ.get("HR_WHISPER_MODEL", "base")
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._model = None
        self._buffer = bytearray()     # RAM-only rolling buffer
        self._backend = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model_size, device=self.device,
                                       compute_type=self.compute_type)
            self._backend = "faster-whisper"
            return True
        except Exception:
            self._model = None
            self._backend = None
            return False

    def available(self) -> bool:
        """True nếu faster-whisper + model load được."""
        return self._load()

    @property
    def backend(self):
        return self._backend

    def feed(self, audio: Union[bytes, np.ndarray, list]) -> None:
        """Nạp audio chunk vào buffer RAM (không ghi đĩa)."""
        if isinstance(audio, (bytes, bytearray)):
            self._buffer.extend(audio)
        else:
            arr = np.asarray(audio, dtype=np.float32)
            self._buffer.extend(arr.tobytes())

    def purge(self) -> None:
        """Privacy Guard: xóa sạch buffer — ghi đè 0 rồi clear."""
        if self._buffer:
            for i in range(len(self._buffer)):
                self._buffer[i] = 0
            self._buffer.clear()

    def transcribe(self, audio: Optional[Union[bytes, np.ndarray]] = None,
                   sample_rate: int = 16000) -> str:
        """
        Phiên âm audio -> text. Nếu truyền `audio` thì dùng trực tiếp; nếu không,
        dùng buffer đã feed. SAU KHI xong luôn purge buffer (privacy).
        """
        if not self._load():
            return ""
        try:
            arr = self._to_float(audio)
            if arr is None or arr.size == 0:
                return ""
            segments, _info = self._model.transcribe(
                arr, language=self.language, beam_size=1, vad_filter=True)
            return " ".join(seg.text.strip() for seg in segments).strip()
        except Exception:
            return ""
        finally:
            self.purge() 

    def _to_float(self, audio) -> Optional[np.ndarray]:
        """Chuẩn hóa audio về float32 mono [-1,1] cho faster-whisper."""
        if audio is None:
            raw = bytes(self._buffer)
            if not raw:
                return None
            audio = raw
        if isinstance(audio, (bytes, bytearray)):
            a = np.frombuffer(bytes(audio), dtype=np.int16).astype(np.float32) / 32768.0
        else:
            a = np.asarray(audio, dtype=np.float32)
        if a.ndim > 1:               
            a = a.mean(axis=1)
        return a


if __name__ == "__main__":
    stt = STTService(model_size="tiny")
    print("available:", stt.available(), "| backend:", stt.backend)
    # test purge
    stt.feed(np.zeros(16000, dtype=np.float32))
    stt.purge()
    print("buffer after purge:", len(stt._buffer))
