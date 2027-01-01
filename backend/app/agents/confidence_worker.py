"""Inspector side task: score interview videos once their interview has ended.

SQLite says which answers are owed a result and the clip waits in held-<transcript_id>.
After scoring the clip stays for HR to review until the session's retention period ends.
Nothing lives only in memory, so a restart resumes where it stopped. Scores stay
isolated from interview and hiring decisions.
"""
import logging
import sqlite3
import subprocess
import threading
import time

from backend.app import db
from backend.app.agents.inspector import InspectorAgent
from backend.app.inference import confidence, interview_video as media
from backend.app.inference.confidence import available

HOLD_SECONDS = 24 * 3600  # without a retention period, an unfinished interview keeps its videos this long
SWEEP_SECONDS = 600
RETRY_SECONDS = 30
log = logging.getLogger(__name__)

_guard = threading.Lock()  # a clip and its database row change together
_wake = threading.Event()
_stopping = threading.Event()
_thread = None


def free_gpu():
    """Replaced by the API: release the interview models before E2 is loaded."""


def start():
    global _thread
    for folder in media.temp_root().glob("turn-*"):
        media.cleanup(folder / "answer.webm")  # uploads cut off by the last shutdown
    _stopping.clear()
    _thread = threading.Thread(target=_loop, name="confidence", daemon=True)
    _thread.start()


def stop():
    """Kill the running model. Its clip stays and is scored after the next start."""
    _stopping.set()
    _wake.set()
    while _thread is not None and _thread.is_alive():
        confidence.kill()
        _thread.join(.1)


def wake():
    _wake.set()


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
            if not left or _stopping.is_set():
                raise
            time.sleep(.5)


def hold(session_id, transcript_id, path, score=True) -> None:
    """Takes ownership of the clip and never raises. May wait for SQLite.

    `score=False`: nothing was transcribed, so the clip is only kept for review.
    """
    try:
        with _guard:
            path = media.hold(path, transcript_id)
            if score:
                record(session_id, transcript_id, "pending" if available() else "unavailable")
    except Exception:
        log.exception("Could not keep a video for confidence scoring")
    wake()  # the sweep drops the clip at once if nobody may keep it


def _kept(clip, days, waiting) -> bool:
    if days:
        return time.time() < media.expires_at(clip, days)
    return waiting and time.time() - clip.stat().st_mtime <= HOLD_SECONDS


def _next_job():
    """Drop videos past their deadline, then return the oldest one that is due."""
    due, drop = None, []
    with _guard:
        held = media.held()
        with db.get_conn() as conn:
            db.ensure_confidence(conn)
            db.ensure_video_retention(conn)
            days = dict(conn.execute("SELECT t.transcript_id, r.days FROM transcripts t"
                                     " JOIN video_retention r ON r.session_id=t.session_id").fetchall())
            rows = conn.execute("""
                SELECT v.transcript_id, t.session_id, t.content, s.status
                FROM video_confidence v
                JOIN transcripts t ON t.transcript_id=v.transcript_id
                JOIN interview_sessions s ON s.session_id=t.session_id
                WHERE v.status='pending' ORDER BY s.ended_at, t.turn_index
            """).fetchall()
            waiting = {row["transcript_id"] for row in rows}
            for row in rows:
                tid = row["transcript_id"]
                clip = held.get(tid)
                kept = clip and _kept(clip, days.get(tid), True)
                if clip and row["status"] == "completed" and (kept or tid not in days):
                    due = due or (row["session_id"], tid, clip, row["content"])
                elif not kept:
                    conn.execute("UPDATE video_confidence SET status='unavailable'"
                                 " WHERE transcript_id=?", (tid,))
                    if clip:
                        drop.append(clip)
        drop += [clip for tid, clip in held.items()
                 if tid not in waiting and not _kept(clip, days.get(tid), False)]
        for clip in drop:
            media.cleanup(clip)
    return due


def _score(session_id, transcript_id, clip, text):
    try:
        free_gpu()
    except Exception:
        log.warning("Could not release the interview models", exc_info=True)
    value = None
    try:
        value = InspectorAgent.assess_confidence(str(clip), text)
    except Exception as exc:
        if _stopping.is_set():
            return
        if isinstance(exc, subprocess.TimeoutExpired):
            log.warning("Confidence unavailable: model exceeded %s seconds", confidence.TIMEOUT)
        else:
            log.warning("Confidence unavailable: %s: %s", type(exc).__name__, exc)
    try:
        record(session_id, transcript_id, "unavailable" if value is None else "ready",
               value, attempts=24)
    except Exception:
        if _stopping.is_set():
            return
        log.exception("Could not save a confidence result")
        media.cleanup(clip)  # otherwise it would be scored again forever


def _loop():
    while not _stopping.is_set():
        pause = SWEEP_SECONDS
        try:
            job = _next_job()
            if job:
                _score(*job)
                continue
        except Exception:
            # The interview itself must still work when the database is not ready.
            log.warning("Could not look for interview videos", exc_info=True)
            pause = RETRY_SECONDS
        _wake.wait(pause)
        _wake.clear()