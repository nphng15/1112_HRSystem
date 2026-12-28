import asyncio
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time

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
    monkeypatch.setitem(main._ENGINES, sid, {
        "lock": asyncio.Lock(), "mode": "voice", "state": {"transcript": [{"speaker": "agent"}]}})
    monkeypatch.setattr(main.STTService, "available", lambda self: True)
    monkeypatch.setattr(main.STTService, "transcribe", lambda *args: "An answer")
    with TestClient(main.app) as client:
        yield client, sid
    assert not list((tmp_path / "temp").glob("turn-*"))


def send(room, body, question=1):
    client, sid = room
    return client.post(f"/api/v1/interview/{sid}/video?question={question}", content=body,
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
        monkeypatch.setattr(worker, "TIMEOUT", .5)
        monkeypatch.setattr(worker, "command",
                            lambda path: [sys.executable, "-c", "import time; time.sleep(20)"])
        worker.run_job(sid, tid, str(path), "reply")
    assert not path.exists()
    assert client.get(f"/api/v1/interview/{sid}/confidence").json()[0]["status"] == "unavailable"


def test_unindexed_frames(tmp_path):
    from backend.app.inference.confidence import frames
    path = tmp_path / "test.webm"
    path.write_bytes(clip())
    assert len(frames(str(path))) == 32


# --- Regressions found in branch review -------------------------------------
def real_session(monkeypatch, sid):
    from backend.app.agents.graph import InterviewEngine
    from backend.app.agents.state import new_state
    state = new_state(sid, "Data Engineer", "cv", jd_skills=["SQL"], max_questions=1)
    state["transcript"] = [{"turn_index": 0, "speaker": "agent", "content": "Tell me about SQL?"}]
    state["question_count"] = 1
    sess = {"engine": InterviewEngine(use_llm=False), "state": state,
            "lock": asyncio.Lock(), "mode": "voice", "flag_count": 0}
    monkeypatch.setitem(main._ENGINES, sid, sess)
    return sess


def candidate_rows(sid):
    with db.get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM transcripts WHERE session_id=?"
                            " AND speaker='candidate'", (sid,)).fetchone()[0]


def test_question_is_answered_once(room, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    _, sid = room
    real_session(monkeypatch, sid)
    body = clip()
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: send(room, body), range(2)))
    assert codes == [200, 409]
    assert send(room, body).status_code == 409
    assert candidate_rows(sid) == 1


def test_failed_save_can_be_retried(room, monkeypatch):
    _, sid = room
    sess = real_session(monkeypatch, sid)
    real = db.insert_evaluation

    def locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "insert_evaluation", locked)
    with pytest.raises(sqlite3.OperationalError):
        send(room, clip())
    assert len(sess["state"]["transcript"]) == 1
    monkeypatch.setattr(db, "insert_evaluation", real)
    assert send(room, clip()).status_code == 200
    assert candidate_rows(sid) == 1


def test_long_picture_with_short_sound(room):
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=2:duration=200",
           "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", "-c:v", "libvpx",
           "-f", "webm", "-"]
    assert send(room, subprocess.check_output(cmd)).status_code == 422


def test_relative_temp_folder_is_cleaned(tmp_path, monkeypatch):
    from backend.app.inference import interview_video as media
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HR_VIDEO_TEMP", "sub/../videos")
    path = media.new_path()
    path.write_bytes(b"clip")
    media.cleanup(path)
    assert not path.parent.exists()


def turn(sid, index=1):
    from backend.app.inference import interview_video as media
    with db.get_conn() as conn:
        tid = db.insert_transcript(conn, sid, index, "candidate", "reply")
    path = media.new_path()
    path.write_bytes(b"clip")
    return tid, path


def fake_model(monkeypatch, code):
    from backend.app.agents import confidence_worker as worker
    monkeypatch.setattr(worker, "available", lambda: True)
    monkeypatch.setattr(worker, "command", lambda path: [sys.executable, "-c", code, path])
    return worker


def results(room):
    client, sid = room
    return {r["transcript_id"]: (r["status"], r["score"])
            for r in client.get(f"/api/v1/interview/{sid}/confidence").json()}


def wait_result(room, tid, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if results(room).get(tid, ("pending",))[0] != "pending":
            break
        time.sleep(.1)
    return results(room)[tid]


def test_score_survives_database_lock(room, monkeypatch):
    # The writer holds the lock longer than SQLite's default five second wait.
    worker = fake_model(monkeypatch, "import sys,time; time.sleep(1);"
                                     "assert sys.stdin.read() == 'reply'; print(2.5)")
    _, sid = room
    tid, path = turn(sid)
    worker.enqueue(sid, tid, str(path), "reply")
    lock = sqlite3.connect(os.environ["HR_DB_PATH"], isolation_level=None, check_same_thread=False)
    lock.execute("BEGIN IMMEDIATE")
    timer = threading.Timer(7, lambda: lock.execute("ROLLBACK"))
    timer.start()
    try:
        assert results(room)[tid] == ("pending", None)
        assert wait_result(room, tid) == ("ready", 2.5)
        assert not path.exists()
    finally:
        timer.join()
        lock.close()


def test_lost_job_is_not_pending_forever(room):
    from backend.app.agents import confidence_worker as worker
    from backend.app.inference import interview_video as media
    _, sid = room
    tid, path = turn(sid)
    media.cleanup(path)
    worker.record(sid, tid, "pending")
    assert results(room)[tid] == ("unavailable", None)


def test_model_error_is_logged_from_any_folder(room, monkeypatch, tmp_path, caplog):
    from backend.app.agents import confidence_worker as worker
    _, sid = room
    tid, path = turn(sid)
    monkeypatch.chdir(tmp_path)
    worker.run_job(sid, tid, str(path), "private words")
    assert "KeyError: 'CONFIDENCE_DIR'" in caplog.text
    assert "private words" not in caplog.text


def test_shutdown_stops_jobs(room, monkeypatch):
    worker = fake_model(monkeypatch, "import time; time.sleep(8)")
    _, sid = room
    turns = [turn(sid, i) for i in (1, 3, 5)]
    for tid, path in turns:
        worker.enqueue(sid, tid, str(path), "reply")
    time.sleep(.5)
    begin = time.monotonic()
    worker.stop()
    assert time.monotonic() - begin < 4
    assert set(results(room).values()) == {("unavailable", None)}
    assert not any(path.exists() for _, path in turns)
    worker.start()


def test_missing_database_does_not_block_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "missing" / "hr.db"))
    monkeypatch.setenv("HR_VIDEO_TEMP", str(tmp_path / "temp"))
    with TestClient(main.app):
        pass