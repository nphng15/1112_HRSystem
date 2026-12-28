import asyncio
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.app import db, main


def make_session():
    with db.get_conn() as conn:
        return db.create_session(conn, db.create_candidate(conn), db.create_job(conn, "j", "d"), "voice")


def clip(seconds=1, audio=True):
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=2"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440", "-c:a", "libopus"]
    return subprocess.check_output(cmd + ["-t", str(seconds), "-c:v", "libvpx", "-f", "webm", "-"])


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("HR_VIDEO_TEMP", str(tmp_path / "temp"))
    monkeypatch.delenv("CONFIDENCE_DIR", raising=False)
    with db.get_conn() as conn:
        conn.executescript(Path("backend/app/db/schema.sql").read_text())
    sid = make_session()
    monkeypatch.setitem(main._ENGINES, sid, {"lock": asyncio.Lock(), "mode": "voice"})
    monkeypatch.setattr(main.STTService, "available", lambda self: True)
    monkeypatch.setattr(main.STTService, "transcribe", lambda *args: "An answer")
    with TestClient(main.app) as client:
        yield client, sid
    assert not list((tmp_path / "temp").glob("turn-*"))


def send(room, body):
    client, sid = room
    return client.post(f"/api/v1/interview/{sid}/video", content=body,
                       headers={"Content-Type": "video/webm"})


def test_invalid_media(room):
    assert send(room, b"0" * (50 * 1024**2 + 1)).status_code == 413
    for data in (b"bad", clip(audio=False), clip(181)):
        assert send(room, data).status_code == 422


def test_video_turn(room, monkeypatch):
    client, sid = room
    calls = []

    def answer(session, sess, text, body=None, audio_bytes=None):
        calls.append((session, text, audio_bytes))
        with db.get_conn() as conn:
            return {"transcript_id": db.insert_transcript(conn, session, 1, "candidate", text)}

    monkeypatch.setattr(main, "_process_answer", answer)
    response = send(room, clip())
    assert response.status_code == 200, response.text
    assert calls == [(sid, "An answer", None)]
    result = client.get(f"/api/v1/interview/{sid}/confidence").json()
    assert result == [{"transcript_id": response.json()["transcript_id"],
                       "status": "unavailable", "score": None}]
    with db.get_conn() as conn:
        assert not conn.execute("SELECT * FROM audio_recordings").fetchall()


def test_silence(room, monkeypatch):
    monkeypatch.setattr(main.STTService, "transcribe", lambda *args: "")
    assert send(room, clip()).json()["answer_result"] is None
    monkeypatch.setattr(main.STTService, "available", lambda self: False)
    assert send(room, clip()).status_code == 503


def test_isolation(room):
    from backend.app.agents import confidence_worker as worker
    client, sid = room
    other = make_session()
    with db.get_conn() as conn:
        a, b = [db.insert_transcript(conn, s, 1, "candidate", "reply") for s in (sid, other)]
    for s, t in [(sid, a), (other, b)]:
        worker.record(s, t, "pending")
    worker.record(other, b, "ready", 0)
    worker.record(sid, a, "ready", 1.5)
    for s, t, score in ((sid, a, 1.5), (other, b, 0)):
        assert client.get(f"/api/v1/interview/{s}/confidence").json() == [
            {"transcript_id": t, "score": score, "status": "ready"}]


@pytest.mark.parametrize("case", ["timeout", "full", "restart"])
def test_cleanup(room, monkeypatch, case):
    from backend.app.agents import confidence_worker as worker
    from backend.app.inference import interview_video as media
    client, sid = room
    with db.get_conn() as conn:
        tid = db.insert_transcript(conn, sid, 1, "candidate", "reply")
    path = media.new_path()
    path.write_bytes(b"clip")
    worker.record(sid, tid, "pending")
    if case == "restart":
        worker.recover()
    elif case == "full":
        monkeypatch.setattr(worker, "available", lambda: True)
        monkeypatch.setattr(worker, "slots", __import__("threading").Semaphore(0))
        worker.enqueue(sid, tid, str(path), "reply")
    else:
        def fail(*args, **kwargs):
            raise subprocess.TimeoutExpired("score", 300)
        monkeypatch.setattr(subprocess, "run", fail)
        worker.run_job(sid, tid, str(path), "reply")
    assert not path.exists()
    assert client.get(f"/api/v1/interview/{sid}/confidence").json()[0]["status"] == "unavailable"


def test_unindexed_frames(tmp_path):
    from backend.app.inference.confidence import frames
    path = tmp_path / "test.webm"
    path.write_bytes(clip())
    assert len(frames(str(path))) == 32
