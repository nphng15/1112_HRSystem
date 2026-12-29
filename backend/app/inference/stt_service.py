import gc
import io
import os
import numpy as np
from typing import Optional, Union


class STTService:
    def __init__(self, model_size: Optional[str] = None, device: Optional[str] = None,
                 compute_type: Optional[str] = None, language: Optional[str] = None):
        """
        Args:
            model_size: 'tiny' | 'base' | 'small' | 'medium' | 'large-v3-turbo'
            device: 'cuda' | 'cpu' | None (auto-detect CUDA)
            compute_type: 'int8_float16' (CUDA) | 'int8' (CPU)
            language: 'en' | 'vi' | None (auto)
        """
        self.model_size = model_size or os.environ.get("HR_WHISPER_MODEL", "small")
        if device is None:
            device = os.environ.get("HR_WHISPER_DEVICE")
        if not device:
            try:
                import ctranslate2
                device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            except Exception:
                device = "cpu"
        self.device = device
        self.compute_type = compute_type or (
            "int8_float16" if self.device == "cuda" else "int8"
        )
        self.language = language or os.environ.get("HR_WHISPER_LANG") or None
        self._model = None
        self._buffer = bytearray()
        self._backend = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        try:
            from faster_whisper import WhisperModel
            try:
                self._model = WhisperModel(self.model_size, device=self.device,
                                           compute_type=self.compute_type)
            except Exception:
                # Fallback an toàn về CPU int8 nếu CUDA hết VRAM hoặc thiếu DLL
                self.device = "cpu"
                self.compute_type = "int8"
                self._model = WhisperModel(self.model_size, device="cpu",
                                           compute_type="int8")
            self._backend = f"faster-whisper ({self.model_size}/{self.device})"
            return True
        except Exception:
            self._model = None
            self._backend = None
            return False

    def available(self) -> bool:
        """True nếu faster-whisper + model load được (kể cả khi đang tạm nhả VRAM)."""
        return self._backend is not None or self._load()

    def unload(self) -> None:
        """Nhả VRAM khi không phỏng vấn; lần phiên âm sau tự nạp lại."""
        if self.device == "cuda":
            self._model = None
            gc.collect()

    @property
    def backend(self):
        return self._backend

    def feed(self, audio: Union[bytes, np.ndarray, list]) -> None:
        """Nạp audio chunk vào buffer RAM."""
        if isinstance(audio, (bytes, bytearray)):
            self._buffer.extend(audio)
        else:
            arr = np.asarray(audio, dtype=np.float32)
            self._buffer.extend(arr.tobytes())

    def purge(self) -> None:
        """Xóa sạch buffer RAM sau khi transcribe."""
        if self._buffer:
            for i in range(len(self._buffer)):
                self._buffer[i] = 0
            self._buffer.clear()

    @staticmethod
    def _is_container_bytes(raw: bytes) -> bool:
        """Nhận diện các container audio phổ biến từ trình duyệt (webm/ogg/wav/mp4/mp3/flac)."""
        if len(raw) < 12:
            return False
        head = raw[:12]
        return (
            head.startswith(b"\x1a\x45\xdf\xa3")      # WebM / Matroska (EBML)
            or head.startswith(b"OggS")               # Ogg / Opus
            or head.startswith(b"RIFF")               # WAV
            or head.startswith(b"fLaC")               # FLAC
            or head.startswith(b"ID3")                # MP3
            or head[4:8] == b"ftyp"                   # MP4 / M4A
            or (head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)  # MP3 frame sync
        )

    def _run_whisper(
        self,
        source,
        language: Optional[str] = None,
        initial_prompt: Optional[str] = None,
    ) -> str:
        self._load()
        model = self._model  # unload() có thể chạy song song
        lang = language if language is not None else self.language
        if lang in ("", "auto"):
            lang = None
        beam = 5 if self.device == "cuda" else 2
        kwargs = {
            "language": lang,
            "beam_size": beam,
            "vad_filter": True,
            "condition_on_previous_text": False,
        }
        if initial_prompt:
            kwargs["initial_prompt"] = initial_prompt[:400]
        segments, _info = model.transcribe(source, **kwargs)
        text = " ".join(seg.text.strip() for seg in segments).strip()
        if not text:
            # Fallback tắt vad_filter cho các đoạn nói ngắn / âm lượng nhỏ
            if hasattr(source, "seek"):
                source.seek(0)
            kwargs["vad_filter"] = False
            segments, _info = model.transcribe(source, **kwargs)
            text = " ".join(seg.text.strip() for seg in segments).strip()
        return text

    def transcribe(
        self,
        audio: Optional[Union[bytes, np.ndarray]] = None,
        sample_rate: int = 16000,
        language: Optional[str] = None,
        initial_prompt: Optional[str] = None,
    ) -> str:
        """
        Phiên âm audio -> text. Hỗ trợ cả container bytes (webm/ogg/wav/mp4 từ trình duyệt)
        lẫn raw PCM int16 / float32 numpy array, kèm language và initial_prompt từ JD.
        """
        if not self._load():
            return ""
        try:
            if audio is None:
                raw = bytes(self._buffer)
                if not raw:
                    return ""
                audio = raw

            if isinstance(audio, (bytes, bytearray)):
                raw_bytes = bytes(audio)
                if not raw_bytes:
                    return ""
                if self._is_container_bytes(raw_bytes):
                    return self._run_whisper(io.BytesIO(raw_bytes), language=language, initial_prompt=initial_prompt)
                try:
                    return self._run_whisper(io.BytesIO(raw_bytes), language=language, initial_prompt=initial_prompt)
                except Exception:
                    arr = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                    return self._run_whisper(arr, language=language, initial_prompt=initial_prompt) if arr.size else ""

            arr = self._to_float(audio)
            if arr is None or arr.size == 0:
                return ""
            return self._run_whisper(arr, language=language, initial_prompt=initial_prompt)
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
