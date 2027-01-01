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

from backend.app import auth, db, main


def make_session():
    with db.get_conn() as conn:
        return db.create_session(conn, db.create_candidate(conn), db.create_job(conn, "j", "d"), "video")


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
    with db.get_conn() as conn:
        token = auth.create_link(conn, sid)["token"]
    monkeypatch.setitem(main._ENGINES, sid, {
        "lock": asyncio.Lock(), "mode": "video", "state": {"transcript": [{"speaker": "agent"}]}})
    monkeypatch.setattr(main.STTService, "available", lambda self: True)
    monkeypatch.setattr(main.STTService, "transcribe", lambda *args: "An answer")
    with TestClient(main.app) as client:
        assert client.post(f"/api/v1/candidate/{token}/contact",
                           json={"email": "test@example.org", "phone": "0912345678"}).status_code == 200
        yield client, sid
    assert not list((tmp_path / "temp").glob("turn-*"))


def send(room, body, question=1):
    client, sid = room
    with db.get_conn() as conn:
        token = conn.execute("SELECT token FROM interview_links WHERE session_id=?", (sid,)).fetchone()[0]
    return client.post(f"/api/v1/candidate/{token}/video?question={question}", content=body,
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
    with db.get_conn() as conn:
        tid = conn.execute("SELECT transcript_id FROM transcripts WHERE speaker='candidate'").fetchone()[0]
        assert result == [{"transcript_id": tid, "status": "unavailable", "score": None}]
        assert not conn.execute("SELECT * FROM audio_recordings").fetchall()


def test_missing_speech_recognition(room, monkeypatch):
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
    sess = {"engine": InterviewEngine(), "state": state,
            "lock": asyncio.Lock(), "mode": "video", "flag_count": 0}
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
    assert send(room, body).status_code == 410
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
    """An answer whose clip waits for the interview to end."""
    from backend.app.agents import confidence_worker as worker
    from backend.app.inference import interview_video as media
    with db.get_conn() as conn:
        tid = db.insert_transcript(conn, sid, index, "candidate", "reply")
    path = media.new_path()
    path.write_bytes(b"clip")
    worker.hold(sid, tid, path)
    return tid, media.held_path(tid)


def end_interview(sid):
    from backend.app.agents import confidence_worker as worker
    with db.get_conn() as conn:
        db.update_session_status(conn, sid, "completed", set_ended=True)
    worker.wake()


def fake_model(monkeypatch, code):
    from backend.app.agents import confidence_worker as worker
    from backend.app.inference import confidence
    monkeypatch.setattr(worker, "available", lambda: True)
    monkeypatch.setattr(confidence, "command", lambda path: [sys.executable, "-c", code, path])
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


def wait_gone(path, seconds=5):
    end = time.monotonic() + seconds
    while path.exists() and time.monotonic() < end:
        time.sleep(.05)
    return not path.exists()


def test_videos_are_scored_only_after_the_interview(room, monkeypatch, tmp_path):
    from backend.app.inference import interview_video as media
    ran = tmp_path / "ran"
    fake_model(monkeypatch, f"open({str(ran)!r}, 'a').write('x'); print(2)")
    _, sid = room
    real_session(monkeypatch, sid)["state"]["max_questions"] = 2
    assert send(room, clip()).json()["done"] is False
    time.sleep(1)
    (first, state), = results(room).items()
    assert state == ("pending", None)
    assert media.held_path(first).exists() and not ran.exists()
    assert send(room, clip(), question=2).json()["done"] is True
    last, = results(room).keys() - {first}
    for tid in (first, last):
        assert wait_result(room, tid) == ("ready", 2)
        assert wait_gone(media.held_path(tid).parent)
    assert ran.read_text() == "xx"


def test_each_mode_accepts_only_its_own_answers(room, monkeypatch):
    client, sid = room
    sess = real_session(monkeypatch, sid)
    typed = {"json": {"text": "An answer"}}
    spoken = {"data": {"text": "An answer"}, "files": {"file": ("a.webm", b"sound", "audio/webm")}}
    base = f"/api/v1/interview/{sid}"
    assert client.post(f"{base}/answer", **typed).status_code == 400
    assert client.post(f"{base}/audio", **spoken).status_code == 400
    sess["mode"] = "voice"
    assert client.post(f"{base}/answer", **typed).status_code == 400
    assert candidate_rows(sid) == 0
    assert client.post(f"{base}/audio", **spoken).status_code == 200


def test_video_interview_starts_on_an_older_database(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "old.db"))
    monkeypatch.setenv("HR_VIDEO_TEMP", str(tmp_path / "temp"))
    monkeypatch.setattr(main, "_llm", main.LLM(provider="rule"))
    schema = Path("backend/app/db/schema.sql").read_text()
    old = schema.replace("'voice','text','video'", "'voice','text'")
    assert old != schema
    with db.get_conn() as conn:
        conn.executescript(old)
        cand, job = db.create_candidate(conn), db.create_job(conn, "j", "d")
        kept = db.create_session(conn, cand, job, "voice")
        db.insert_transcript(conn, kept, 0, "agent", "Old question")
        before = conn.execute("SELECT * FROM interview_sessions").fetchall()
    with TestClient(main.app) as client:
        start = lambda mode: client.post("/api/v1/interview/start", json={
            "candidate_id": cand, "job_id": job, "mode": mode})
        assert start("phone").status_code == 422
        for _ in range(2):
            assert start("video").status_code == 201
    with db.get_conn() as conn:
        assert conn.execute("SELECT * FROM interview_sessions WHERE session_id=?",
                            (kept,)).fetchall() == before
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        indexes = {r["name"] for r in conn.execute("PRAGMA index_list(interview_sessions)")}
        assert {"idx_sessions_candidate", "idx_sessions_job"} <= indexes
        conn.execute("DELETE FROM interview_sessions WHERE session_id=?", (kept,))
        assert not conn.execute("SELECT * FROM transcripts WHERE session_id=?", (kept,)).fetchall()
        with pytest.raises(sqlite3.IntegrityError):
            db.create_session(conn, cand, job, "phone")


def test_restart_resumes_waiting_videos(room, monkeypatch):
    from backend.app.inference import interview_video as media
    worker = fake_model(monkeypatch, "print(3)")
    _, sid = room
    tid, path = turn(sid)
    upload = media.new_path()
    worker.stop()
    worker.start()
    assert wait_gone(upload.parent)
    assert path.exists() and results(room)[tid] == ("pending", None)
    worker.stop()
    end_interview(sid)
    worker.start()
    assert wait_result(room, tid) == ("ready", 3)
    assert wait_gone(path.parent)


def test_shutdown_keeps_the_video_being_scored(room, monkeypatch):
    worker = fake_model(monkeypatch, "import time; time.sleep(30)")
    _, sid = room
    tid, path = turn(sid)
    end_interview(sid)
    time.sleep(.7)
    begin = time.monotonic()
    worker.stop()
    assert time.monotonic() - begin < 4
    assert path.exists() and results(room)[tid] == ("pending", None)
    fake_model(monkeypatch, "print(0)")
    worker.start()
    assert wait_result(room, tid) == ("ready", 0)


def test_abandoned_interview_loses_its_video_after_a_day(room, monkeypatch):
    worker = fake_model(monkeypatch, "print(3)")
    _, sid = room
    (old, old_path), (new, new_path) = turn(sid), turn(sid, 3)
    day_ago = time.time() - 25 * 3600
    os.utime(old_path, (day_ago, day_ago))
    worker.wake()
    assert wait_result(room, old) == ("unavailable", None)
    assert wait_gone(old_path.parent)
    assert new_path.exists() and results(room)[new] == ("pending", None)


# --- HR xem lại video trong thời hạn lưu ----------------------------------
def keep(sid, days=7):
    with db.get_conn() as conn:
        db.ensure_video_retention(conn)
        conn.execute("INSERT OR REPLACE INTO video_retention VALUES (?,?)", (sid, days))


def age(path, days):
    then = time.time() - days * 86400
    os.utime(path, (then, then))


def videos(room):
    return room[0].get(f"/api/v1/interview/{room[1]}/videos").json()


@pytest.mark.parametrize("scored", [True, False])
def test_hr_can_replay_an_answer(room, monkeypatch, tmp_path, scored):
    if scored:
        fake_model(monkeypatch, "print(2)")
    client, sid = room
    keep(sid)
    real_session(monkeypatch, sid)
    assert send(room, clip(3)).json()["done"] is True
    (tid,) = results(room)
    assert wait_result(room, tid) == (("ready", 2) if scored else ("unavailable", None))
    time.sleep(.3)  # đợi lượt dọn sau khi chấm
    data = videos(room)
    assert data["days"] == 7 and [v["transcript_id"] for v in data["videos"]] == [tid]
    assert abs(data["videos"][0]["expires_at"] - time.time() - 7 * 86400) < 60
    url = f"/api/v1/interview/{sid}/video/{tid}"
    full = client.get(url)
    assert full.status_code == 200 and full.headers["content-type"] == "video/webm"
    part = client.get(url, headers={"Range": "bytes=10-19"})
    assert part.status_code == 206 and part.content == full.content[10:20]
    (tmp_path / "got.webm").write_bytes(full.content)
    length = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                      "-of", "csv=p=0", str(tmp_path / "got.webm")])
    assert 2.5 < float(length) < 3.5  # có độ dài thì trình duyệt mới tua được
    assert client.get(f"/api/v1/interview/{make_session()}/video/{tid}").status_code == 404


@pytest.mark.parametrize("days", [7, 14, 21])
def test_video_is_deleted_when_the_period_ends(room, monkeypatch, days):
    worker = fake_model(monkeypatch, "print(2)")
    client, sid = room
    keep(sid, days)
    (old, old_path), (new, new_path) = turn(sid), turn(sid, 3)
    end_interview(sid)
    for tid in (old, new):
        assert wait_result(room, tid) == ("ready", 2)
    time.sleep(.3)
    age(old_path, days + .01)
    age(new_path, days - .01)
    # Hết hạn là không xem được, kể cả khi lượt dọn chưa chạy.
    assert [v["transcript_id"] for v in videos(room)["videos"]] == [new]
    assert client.get(f"/api/v1/interview/{sid}/video/{old}").status_code == 404
    worker.wake()
    assert wait_gone(old_path.parent)
    assert new_path.exists()
    assert results(room)[old] == ("ready", 2)  # điểm vẫn còn


def test_unfinished_interview_keeps_its_video_for_the_period(room, monkeypatch):
    worker = fake_model(monkeypatch, "print(3)")
    _, sid = room
    keep(sid)
    tid, path = turn(sid)
    age(path, 2)
    worker.wake()
    time.sleep(.5)
    assert path.exists() and results(room)[tid] == ("pending", None)
    age(path, 8)
    worker.wake()
    assert wait_gone(path.parent)
    assert results(room)[tid] == ("unavailable", None)


def test_interview_without_a_period_never_shows_its_video(room, monkeypatch):
    fake_model(monkeypatch, "print(3)")
    _, sid = room
    tid, path = turn(sid)
    assert path.exists()
    assert videos(room) == {"days": None, "videos": []}


def test_clearing_data_deletes_the_videos(room, monkeypatch):
    fake_model(monkeypatch, "print(3)")
    client, sid = room
    keep(sid)
    _, path = turn(sid)
    assert client.post("/api/v1/db/clear").status_code == 200
    assert wait_gone(path.parent)


def test_deleted_answer_does_not_leave_a_video(room, monkeypatch):
    worker = fake_model(monkeypatch, "print(3)")
    _, sid = room
    tid, path = turn(sid)
    with db.get_conn() as conn:
        conn.execute("DELETE FROM transcripts WHERE transcript_id=?", (tid,))
    worker.wake()
    assert wait_gone(path.parent)


def test_slow_model_is_stopped(room, monkeypatch):
    from backend.app.inference import confidence
    fake_model(monkeypatch, "import time; time.sleep(20)")
    monkeypatch.setattr(confidence, "TIMEOUT", .5)
    _, sid = room
    tid, path = turn(sid)
    end_interview(sid)
    assert wait_result(room, tid, 5) == ("unavailable", None)
    assert wait_gone(path.parent)


def test_score_survives_database_lock(room, monkeypatch):
    # The writer holds the lock longer than SQLite's default five second wait.
    fake_model(monkeypatch, "import sys,time; time.sleep(1);"
                            "assert sys.stdin.read() == 'reply'; print(2.5)")
    _, sid = room
    tid, path = turn(sid)
    end_interview(sid)
    time.sleep(.5)
    lock = sqlite3.connect(os.environ["HR_DB_PATH"], isolation_level=None, check_same_thread=False)
    lock.execute("BEGIN IMMEDIATE")
    timer = threading.Timer(7, lambda: lock.execute("ROLLBACK"))
    timer.start()
    try:
        assert results(room)[tid] == ("pending", None)
        assert wait_result(room, tid) == ("ready", 2.5)
        assert wait_gone(path.parent)
    finally:
        timer.join()
        lock.close()


def test_lost_video_is_not_pending_forever(room, monkeypatch):
    from backend.app.inference import interview_video as media
    fake_model(monkeypatch, "print(3)")
    _, sid = room
    tid, path = turn(sid)
    media.cleanup(path)
    assert results(room)[tid] == ("unavailable", None)


def test_model_error_is_logged_from_any_folder(room, monkeypatch, tmp_path, caplog):
    from backend.app.agents import confidence_worker as worker
    monkeypatch.setattr(worker, "available", lambda: True)
    _, sid = room
    monkeypatch.chdir(tmp_path)
    tid, _ = turn(sid)
    with db.get_conn() as conn:
        conn.execute("UPDATE transcripts SET content='private words' WHERE transcript_id=?", (tid,))
    end_interview(sid)
    assert wait_result(room, tid) == ("unavailable", None)
    assert "KeyError: 'CONFIDENCE_DIR'" in caplog.text
    assert "private words" not in caplog.text


@pytest.mark.parametrize("broken", [False, True])
def test_interview_models_leave_the_gpu_before_scoring(room, monkeypatch, tmp_path, broken):
    freed = tmp_path / "freed"
    worker = fake_model(monkeypatch, f"import os; print(3 if os.path.exists({str(freed)!r}) else 0)")

    def free():
        freed.touch()
        if broken:
            raise RuntimeError("ollama is offline")

    monkeypatch.setattr(worker, "free_gpu", free)
    _, sid = room
    tid, _ = turn(sid)
    end_interview(sid)
    assert wait_result(room, tid) == ("ready", 3)


def test_inspector_assesses_confidence_apart_from_injection(monkeypatch):
    from backend.app.agents.inspector import InspectorAgent
    fake_model(monkeypatch, "import sys; print(len(sys.stdin.read()) / 2)")
    assert InspectorAgent.assess_confidence("clip.webm", "abc") == 1.5
    fake_model(monkeypatch, "print(9)")
    with pytest.raises(ValueError):
        InspectorAgent.assess_confidence("clip.webm", "abc")


def test_unloading_interview_models():
    from backend.app.agents.llm import LLM
    from backend.app.inference.stt_service import STTService
    calls = []

    class Client:
        def generate(self, **kwargs):
            calls.append(kwargs)

    llm = LLM(provider="ollama", model="gemma3:4b")
    llm.unload()  # never connected: nothing to release
    llm._client = Client()
    llm.unload()
    assert calls == [{"model": "gemma3:4b", "prompt": "", "keep_alive": 0}]
    stt = STTService(device="cuda")
    stt._model, stt._backend = object(), "faster-whisper (small/cuda)"
    stt.unload()
    assert stt._model is None
    assert stt.available() and stt._model is None  # health checks must not reload it
    cpu = STTService(device="cpu")
    cpu._model = object()
    cpu.unload()
    assert cpu._model is not None


def test_missing_database_does_not_block_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "missing" / "hr.db"))
    monkeypatch.setenv("HR_VIDEO_TEMP", str(tmp_path / "temp"))
    with TestClient(main.app):
        pass


# --- Hai phút cho mỗi câu ----------------------------------------------------
def candidate(room):
    client, sid = room
    with db.get_conn() as conn:
        token = conn.execute("SELECT token FROM interview_links WHERE session_id=?", (sid,)).fetchone()[0]
    base = f"/api/v1/candidate/{token}"
    return lambda method, path="": getattr(client, method)(base + path)


def rewind(sid, seconds):
    with db.get_conn() as conn:
        conn.execute("UPDATE answer_clocks SET started_at=started_at-? WHERE session_id=?", (seconds, sid))


def two_questions(room, monkeypatch):
    client, sid = room
    real_session(monkeypatch, sid)["state"]["max_questions"] = 2
    with db.get_conn() as conn:
        db.insert_transcript(conn, sid, 0, "agent", "Tell me about SQL?")
    return candidate(room), sid


def signals(room):
    client, sid = room
    return [(s["silence_seconds"], s["away"], s["restarts"])
            for s in client.get(f"/api/v1/evaluations/{sid}").json()["signals"]]


def test_question_is_hidden_until_the_candidate_opens_it(room, monkeypatch):
    call, sid = two_questions(room, monkeypatch)
    seen = call("get").json()
    assert (seen["question"], seen["opened"], seen["transcript"]) == (1, False, [])
    assert call("get", "/question/1/speech").status_code == 409
    assert call("post", "/question/1/start").status_code == 409
    assert call("post", "/question/2/open").status_code == 409
    assert call("post", "/question/1/open").json() == {"content": "Tell me about SQL?", "expired": False}
    seen = call("get").json()
    assert seen["opened"] and seen["transcript"][0]["content"] == "Tell me about SQL?"

    spoken = []
    monkeypatch.setattr(main._tts, "speak", spoken.append)
    answer = send(room, clip()).json()
    assert answer == {"text": "An answer", "done": False}
    nxt = main._ENGINES[sid]["state"]["next_question"]
    assert spoken == [nxt]  # giọng đọc đã sẵn sàng trước khi nút hiện ra
    seen = call("get").json()
    assert (seen["question"], seen["opened"]) == (2, False) and nxt not in str(seen)
    assert call("post", "/question/2/open").json()["content"] == nxt


def test_reload_restarts_the_clock_once(room, monkeypatch):
    call, sid = two_questions(room, monkeypatch)
    start = lambda: call("post", "/question/1/start").json()["remaining"]
    call("post", "/question/1/open")
    assert start() > 119
    rewind(sid, 50)
    assert start() > 119
    rewind(sid, 50)
    call("post", "/question/1/open")
    assert 68 < start() < 71
    assert call("post", "/question/1/skip").status_code == 425
    rewind(sid, 80)
    assert start() == 0
    assert call("post", "/question/1/open").json()["expired"] is True
    assert call("post", "/question/1/skip?away=3").json() == {"text": "", "done": False}
    assert call("post", "/question/1/skip").status_code == 409
    assert signals(room) == [(None, 3, 1)]


def test_clock_runs_even_if_the_browser_never_reports_the_end_of_reading(room, monkeypatch):
    call, sid = two_questions(room, monkeypatch)
    call("post", "/question/1/open")
    rewind(sid, 90 + 60)
    call("post", "/question/1/start")
    with db.get_conn() as conn:
        assert conn.execute("SELECT restarts FROM answer_clocks").fetchone()[0] == 1


def test_no_answer_scores_zero_without_a_flag(room, monkeypatch):
    call, sid = two_questions(room, monkeypatch)
    call("post", "/question/1/open")
    monkeypatch.setattr(main.STTService, "transcribe", lambda *args: "")
    assert send(room, clip()).json() == {"text": "", "done": False}
    data = room[0].get(f"/api/v1/evaluations/{sid}").json()
    assert [e["s_interview"] for e in data["evaluations"]] == [0]
    assert not any(t["injection_flag"] for t in data["transcript"])
    assert signals(room) == [(None, 0, 0)]
    assert results(room) == {}


def test_thinking_time_is_reported_and_cut_before_scoring(room, monkeypatch, tmp_path):
    import numpy as np
    from backend.app.inference import confidence, interview_video as media
    call, sid = two_questions(room, monkeypatch)
    monkeypatch.setattr("backend.app.agents.confidence_worker.available", lambda: True)
    monkeypatch.setattr(media, "speech_start", lambda signal: 2.3)
    call("post", "/question/1/open")
    assert send(room, clip(4)).status_code == 200
    assert signals(room) == [(2.3, 0, 0)]
    (tid, state), = results(room).items()
    path = media.held_path(tid)
    assert state == ("pending", None)
    assert abs(len(np.fromfile(path.with_suffix(".pcm"), "<i2")) / 16000 - 2) < .1

    import av
    assert len(confidence.frames(str(path))) == 32
    with av.open(str(path), format="matroska") as video:
        times = [f.time for f in video.decode(video=0)]
    assert times[confidence.first_frame(str(path), times)] == 2
