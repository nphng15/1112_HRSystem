"""Inspector side task: keep scores isolated from interview and hiring decisions."""
from concurrent.futures import ThreadPoolExecutor
import logging
import subprocess
import sys
import threading

from backend.app import db
from backend.app.inference import interview_video as media
from backend.app.inference.confidence import available

pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="confidence")
slots = threading.BoundedSemaphore(3)
log = logging.getLogger(__name__)


def recover():
    for folder in media.temp_root().glob("turn-*"):
        media.cleanup(folder / "answer.webm")
    with db.get_conn() as conn:
        db.ensure_confidence(conn)
        conn.execute("UPDATE video_confidence SET status='unavailable' WHERE status='pending'")


def record(session_id, transcript_id, status, score=None):
    with db.get_conn() as conn:
        db.ensure_confidence(conn)
        conn.execute("""
            INSERT OR REPLACE INTO video_confidence(transcript_id,status,score)
            SELECT transcript_id,?,? FROM transcripts
            WHERE transcript_id=? AND session_id=? AND speaker='candidate'
        """, (status, score, transcript_id, session_id))


def run_job(session_id, transcript_id, path, text):
    score = None
    try:
        # A fresh process makes the GPU deadline enforceable. No transcript in argv.
        result = subprocess.run(
            [sys.executable, "-m", "backend.app.inference.confidence", path],
            input=text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=300, check=True)
        value = float(result.stdout.strip().splitlines()[-1])
        if value in (0, .5, 1, 1.5, 2, 2.5, 3):
            score = value
    except (ValueError, IndexError, OSError, subprocess.SubprocessError) as exc:
        log.warning("Confidence unavailable: %s", type(exc).__name__)
    finally:
        media.cleanup(path)
        record(session_id, transcript_id, "unavailable" if score is None else "ready", score)


def enqueue(session_id: str, transcript_id: str, path: str, text: str) -> None:
    submitted = False
    try:
        if not available() or not slots.acquire(blocking=False):
            record(session_id, transcript_id, "unavailable")
            return
        try:
            record(session_id, transcript_id, "pending")
            job = pool.submit(run_job, session_id, transcript_id, path, text)
            submitted = True
            job.add_done_callback(lambda _: slots.release())
        except Exception:
            slots.release()
            raise
    except Exception:
        log.exception("Failed to queue confidence assessment")
    finally:
        if not submitted:
            media.cleanup(path)
