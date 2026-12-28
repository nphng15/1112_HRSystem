"""Inspector side task: keep scores isolated from interview and hiring decisions."""
from concurrent.futures import ThreadPoolExecutor
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time

from backend.app import db
from backend.app.inference import interview_video as media
from backend.app.inference.confidence import available

ROOT = Path(__file__).resolve().parents[3]
TIMEOUT = 300
log = logging.getLogger(__name__)

pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="confidence")
slots = threading.BoundedSemaphore(3)
active = set()  # transcript IDs whose result is still owed by this process
_guard = threading.Lock()
_process = None
_stopping = False


def start():
    global pool, slots, _stopping
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="confidence")
    slots = threading.BoundedSemaphore(3)
    _stopping = False
    try:
        recover()
    except sqlite3.Error:
        # The interview itself must still start when the database is not ready.
        log.exception("Could not recover confidence results")


def stop():
    """Drop queued jobs and kill the running model instead of waiting for it."""
    global _stopping
    with _guard:
        _stopping = True
        if _process is not None:
            _process.kill()
    pool.shutdown(wait=True, cancel_futures=True)


def recover():
    for folder in media.temp_root().glob("turn-*"):
        media.cleanup(folder / "answer.webm")
    with db.get_conn() as conn:
        db.ensure_confidence(conn)
        conn.execute("UPDATE video_confidence SET status='unavailable' WHERE status='pending'")


def record(session_id, transcript_id, status, score=None, attempts=2):
    """Each attempt already waits five seconds for SQLite's write lock."""
    for left in reversed(range(attempts)):
        try:
            with db.get_conn() as conn:
                db.ensure_confidence(conn)
                conn.execute("""
                    INSERT OR REPLACE INTO video_confidence(transcript_id,status,score)
                    SELECT transcript_id,?,? FROM transcripts
                    WHERE transcript_id=? AND session_id=? AND speaker='candidate'
                """, (status, score, transcript_id, session_id))
            return
        except sqlite3.OperationalError:
            if not left or _stopping:
                raise
            time.sleep(.5)


def finish(session_id, transcript_id, score=None, attempts=24):
    try:
        record(session_id, transcript_id, "unavailable" if score is None else "ready",
               score, attempts)
    except Exception:
        log.exception("Could not save a confidence result")
    finally:
        active.discard(transcript_id)


def command(path):
    return [sys.executable, "-m", "backend.app.inference.confidence", path]


def run_model(path, text):
    """A fresh process makes the GPU deadline enforceable. No transcript in argv."""
    global _process
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")]))
    with _guard:
        if _stopping:
            raise RuntimeError("server is stopping")
        process = _process = subprocess.Popen(
            command(path), env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = process.communicate(text.encode("utf-8"), timeout=TIMEOUT)
    except BaseException:
        process.kill()
        process.communicate()
        raise
    finally:
        with _guard:
            _process = None
    if process.returncode:
        # The last traceback line names the cause without echoing the prompt.
        lines = err.decode("utf-8", "replace").strip().splitlines() or ["no output"]
        raise RuntimeError(f"exit {process.returncode}: {lines[-1][:300]}")
    value = float(out.strip().splitlines()[-1])
    if value not in (0, .5, 1, 1.5, 2, 2.5, 3):
        raise ValueError("score out of range")
    return value


def run_job(session_id, transcript_id, path, text):
    score = None
    try:
        score = run_model(path, text)
    except subprocess.TimeoutExpired:
        log.warning("Confidence unavailable: model exceeded %s seconds", TIMEOUT)
    except Exception as exc:
        log.warning("Confidence unavailable: %s: %s", type(exc).__name__, exc)
    finally:
        media.cleanup(path)
        finish(session_id, transcript_id, score)


def enqueue(session_id: str, transcript_id: str, path: str, text: str) -> None:
    """Takes ownership of the clip and never raises. May wait for SQLite."""
    gate = slots
    if not available() or not gate.acquire(blocking=False):
        media.cleanup(path)
        finish(session_id, transcript_id, attempts=2)
        return
    active.add(transcript_id)
    try:
        try:
            record(session_id, transcript_id, "pending")
        except sqlite3.Error:
            log.warning("Could not save the pending state; scoring continues")
        job = pool.submit(run_job, session_id, transcript_id, path, text)
    except Exception:
        log.exception("Failed to queue confidence assessment")
        gate.release()
        media.cleanup(path)
        finish(session_id, transcript_id, attempts=2)
        return

    def done(job):
        gate.release()
        if job.cancelled():
            media.cleanup(path)
            finish(session_id, transcript_id, attempts=1)

    job.add_done_callback(done)
