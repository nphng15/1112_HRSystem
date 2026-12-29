import io
import sys
import types
import wave
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import db, main
from backend.app.inference import tts_service
from backend.app.inference.stt_service import STTService


@pytest.fixture
def piper(tmp_path, monkeypatch):
    """Piper replaced by a recorder, with the voice installed."""
    spoken = []

    class Voice:
        def __init__(self, name):
            self.name = name

        @classmethod
        def load(cls, path):
            return cls(Path(path).stem)

        def synthesize_wav(self, text, out):
            spoken.append((self.name, text))
            out.setparams((1, 2, 22050, 0, "NONE", ""))
            out.writeframes(b"\0\0" * 100)

    monkeypatch.setitem(sys.modules, "piper_tts", types.SimpleNamespace(PiperVoice=Voice))
    monkeypatch.setenv("HR_TTS_DIR", str(tmp_path))
    (tmp_path / f"{tts_service.VOICE}.onnx").touch()
    return spoken


@pytest.fixture
def interview(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("HR_VIDEO_TEMP", str(tmp_path / "video"))
    monkeypatch.setattr(main, "_tts", tts_service.TTSService())
    with db.get_conn() as conn:
        conn.executescript(Path("backend/app/db/schema.sql").read_text())
        sid = db.create_session(conn, db.create_candidate(conn), db.create_job(conn, "j", "d"), "video")
        db.insert_transcript(conn, sid, 0, "agent", "Tell me about SQL.")
        db.insert_transcript(conn, sid, 1, "candidate", "Private answer")
        db.insert_transcript(conn, sid, 2, "agent", "How do you use Python?")
    with TestClient(main.app) as client:
        yield lambda number, session=sid: client.get(
            f"/api/v1/interview/{session}/question/{number}/speech")


def test_each_question_is_read(interview, piper):
    for number in (1, 2):
        response = interview(number)
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert wave.open(io.BytesIO(response.content)).getnframes() == 100
    assert piper == [("en_US-ljspeech-medium", "Tell me about SQL."),
                     ("en_US-ljspeech-medium", "How do you use Python?")]


def test_only_questions_of_the_session_can_be_read(interview, piper):
    assert interview(3).status_code == 404
    assert interview(0).status_code == 422
    assert interview(1, "unknown").status_code == 404
    assert piper == []


def test_replaying_does_not_synthesize_again(interview, piper):
    assert interview(1).content == interview(1).content
    assert len(piper) == 1


def test_missing_voice_or_library_keeps_the_text_interview(interview, piper, tmp_path, monkeypatch, caplog):
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "piper_tts", None)
        assert interview(1).status_code == 503
    (tmp_path / "en_US-ljspeech-medium.onnx").unlink()
    assert interview(2).status_code == 503
    assert "missing voice" in caplog.text


def test_answers_are_transcribed_as_english(monkeypatch):
    monkeypatch.setenv("HR_WHISPER_LANG", "vi")  # biến cũ, không còn tác dụng
    used = []
    stt = STTService(device="cpu")
    stt._model = types.SimpleNamespace(transcribe=lambda source, **options: (
        used.append(options["language"]) or [types.SimpleNamespace(text="An answer")], None))
    assert stt.transcribe(np.ones(16000, dtype=np.float32)) == "An answer"
    assert used == ["en"]


def test_symbols_are_not_read_aloud(interview, piper):
    with db.get_conn() as conn:
        conn.execute("UPDATE transcripts SET content='How do you use **CI/CD** with `Docker`?' WHERE turn_index=0")
    interview(1)
    assert piper[0][1] == "How do you use CI CD with Docker?"
