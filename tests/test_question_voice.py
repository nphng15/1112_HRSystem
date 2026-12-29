import io
import sys
import types
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import db, main
from backend.app.inference import tts_service


@pytest.fixture
def piper(tmp_path, monkeypatch):
    """Piper replaced by a recorder, with both default voices installed."""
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
    for name in tts_service.VOICES.values():
        (tmp_path / f"{name}.onnx").touch()
        (tmp_path / f"{name}.onnx.json").touch()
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
        db.insert_transcript(conn, sid, 2, "agent", "Bạn đã dùng Python thế nào?")
    with TestClient(main.app) as client:
        yield lambda number, session=sid: client.get(
            f"/api/v1/interview/{session}/question/{number}/speech")


def test_questions_are_read_in_their_own_language(interview, piper):
    for number in (1, 2):
        response = interview(number)
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert wave.open(io.BytesIO(response.content)).getnframes() == 100
    assert piper == [("en_US-ljspeech-medium", "Tell me about SQL."),
                     ("vi_VN-vais1000-medium", "Bạn đã dùng Python thế nào?")]


def test_only_questions_of_the_session_can_be_read(interview, piper):
    assert interview(3).status_code == 404
    assert interview(0).status_code == 422
    assert interview(1, "unknown").status_code == 404
    assert piper == []


def test_replaying_does_not_synthesize_again(interview, piper):
    assert interview(1).content == interview(1).content
    assert len(piper) == 1


def test_missing_voice_or_library_keeps_the_text_interview(interview, piper, tmp_path, monkeypatch, caplog):
    (tmp_path / "vi_VN-vais1000-medium.onnx").unlink()
    assert interview(2).status_code == 503
    assert "vi_VN-vais1000-medium" in caplog.text
    monkeypatch.setitem(sys.modules, "piper_tts", None)
    assert interview(1).status_code == 503


@pytest.mark.parametrize("text,voice", [
    ("Walk me through your résumé.", "en"), ("Is a naïve approach enough?", "en"),
    ("Vì sao bạn chọn SQL?", "vi"), ("Bạn làm gì?", "vi")])
def test_language(text, voice):
    assert tts_service.language(text) == voice


def test_symbols_are_not_read_aloud(interview, piper):
    with db.get_conn() as conn:
        conn.execute("UPDATE transcripts SET content='How do you use **CI/CD** with `Docker`?' WHERE turn_index=0")
    interview(1)
    assert piper[0][1] == "How do you use CI CD with Docker?"