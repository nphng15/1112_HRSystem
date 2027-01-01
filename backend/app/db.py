import os
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from typing import Optional, List, Dict, Any, Iterator

DB_PATH = os.environ.get("HR_DB_PATH", os.path.join("data", "hr_system.db"))


def _new_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def get_conn(db_path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    db_path = db_path or os.environ.get("HR_DB_PATH", DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def _rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _json_loads(text: Optional[str]) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


# jobs
def create_job(conn: sqlite3.Connection, title: str, description: str,
               required_skills: str = "", alpha: float = 0.5,
               beta: float = 0.5, status: str = "open",
               must_have_skills: str = "", nice_to_have: str = "",
               company_context: str = "") -> str:
    job_id = _new_id()
    conn.execute(
        "INSERT INTO jobs (job_id, title, description, required_skills,"
        " must_have_skills, nice_to_have, company_context,"
        " alpha_weight, beta_weight, status) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (job_id, title, description, required_skills, must_have_skills,
         nice_to_have, company_context, alpha, beta, status),
    )
    return job_id


def get_job(conn: sqlite3.Connection, job_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    return _row_to_dict(row)


def list_jobs(conn: sqlite3.Connection, status: Optional[str] = None) -> List[Dict[str, Any]]:
    if status:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE status=? ORDER BY created_at DESC", (status,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
    return _rows_to_dicts(rows)


# candidates + resumes
def create_candidate(conn: sqlite3.Connection, full_name: str = "",
                     email: Optional[str] = "", phone: str = "") -> str:
    cid = _new_id()
    clean_email = (email or "").strip() or None
    conn.execute(
        "INSERT INTO candidates (candidate_id, full_name, email, phone) VALUES (?,?,?,?)",
        (cid, full_name, clean_email, phone),
    )
    return cid


def list_candidates(conn: sqlite3.Connection,
                    job_id: Optional[str] = None) -> List[Dict[str, Any]]:
    if job_id:
        _ensure_screening_provenance(conn)
        rows = conn.execute(
            """
            SELECT c.*,
                   sr.s_cv_final,
                   sr.rank,
                   sr.ranker_name
            FROM candidates c
            LEFT JOIN (
                SELECT r.candidate_id,
                       s.s_cv_final,
                       s.rank,
                       s.ranker_name,
                       ROW_NUMBER() OVER (
                           PARTITION BY r.candidate_id
                           ORDER BY s.created_at DESC, s.s_cv_final DESC
                       ) AS rn
                FROM screening_results s
                JOIN resumes r ON r.resume_id = s.resume_id
                WHERE s.job_id = ?
            ) sr ON sr.candidate_id = c.candidate_id AND sr.rn = 1
            ORDER BY (sr.s_cv_final IS NULL) ASC,
                     sr.s_cv_final DESC,
                     sr.rank ASC,
                     c.created_at DESC
            """,
            (job_id,),
        ).fetchall()
        return _rows_to_dicts(rows)
    rows = conn.execute(
        "SELECT * FROM candidates ORDER BY created_at DESC").fetchall()
    return _rows_to_dicts(rows)


def _ensure_audio_table(conn: sqlite3.Connection) -> None:
    """Tạo bảng audio_recordings cho DB cũ nếu chưa có (không mất dữ liệu)."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audio_recordings (
            audio_id       TEXT PRIMARY KEY,
            session_id     TEXT NOT NULL REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
            transcript_id  TEXT NOT NULL UNIQUE REFERENCES transcripts(transcript_id) ON DELETE CASCADE,
            mime_type      TEXT NOT NULL DEFAULT 'audio/webm',
            audio_blob     BLOB NOT NULL,
            size_bytes     INTEGER NOT NULL,
            duration_ms    INTEGER,
            created_at     TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audio_session ON audio_recordings(session_id)")


def clear_database(conn: sqlite3.Connection) -> Dict[str, int]:
    """Xóa sạch toàn bộ dữ liệu trong các bảng, giữ nguyên schema."""
    _ensure_audio_table(conn)
    tables = (
        "audit_logs",
        "fusion_results",
        "evaluations",
        "audio_recordings",
        "transcripts",
        "interview_sessions",
        "screening_results",
        "resumes",
        "candidates",
        "jobs",
    )
    deleted: Dict[str, int] = {}
    for t in tables:
        cur = conn.execute(f"DELETE FROM {t}")
        deleted[t] = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
    return deleted


def _ensure_injection_excerpt(conn: sqlite3.Connection) -> None:
    """Thêm cột cho DB cũ và quét một lần các CV đã có."""
    if "injection_excerpt" in {row["name"] for row in conn.execute("PRAGMA table_info(resumes)")}:
        return
    from backend.app.agents.inspector import cv_injection_excerpt
    conn.execute("ALTER TABLE resumes ADD COLUMN injection_excerpt TEXT")
    for row in conn.execute("SELECT resume_id, raw_text FROM resumes").fetchall():
        conn.execute("UPDATE resumes SET injection_excerpt=? WHERE resume_id=?",
                     (cv_injection_excerpt(row["raw_text"]), row["resume_id"]))


def create_resume(conn: sqlite3.Connection, candidate_id: str,
                  original_filename: str = "", file_format: str = "txt",
                  raw_text: str = "", anonymized_text: str = "",
                  cleaned_text: str = "", job_id: Optional[str] = None,
                  embedding_vector: Optional[str] = None,
                  injection_excerpt: str = "") -> str:
    _ensure_injection_excerpt(conn)
    rid = _new_id()
    conn.execute(
        "INSERT INTO resumes (resume_id, candidate_id, job_id, original_filename,"
        " file_format, raw_text, anonymized_text, cleaned_text, embedding_vector, injection_excerpt)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (rid, candidate_id, job_id, original_filename, file_format,
         raw_text, anonymized_text, cleaned_text, embedding_vector, injection_excerpt),
    )
    return rid


def update_resume_embedding(conn: sqlite3.Connection, resume_id: str,
                            vector_json: str) -> None:
    """Cache embedding của CV (JSON list) — reuse screening không encode lại."""
    conn.execute(
        "UPDATE resumes SET embedding_vector=? WHERE resume_id=?",
        (vector_json, resume_id),
    )


def get_resume_embedding(conn: sqlite3.Connection, resume_id: str
                         ) -> Optional[str]:
    row = conn.execute(
        "SELECT embedding_vector FROM resumes WHERE resume_id=?",
        (resume_id,)).fetchone()
    return row["embedding_vector"] if row else None


def get_resume(conn: sqlite3.Connection, resume_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM resumes WHERE resume_id=?", (resume_id,)).fetchone()
    return _row_to_dict(row)


def list_resumes_for_job(conn: sqlite3.Connection, job_id: Optional[str] = None
                         ) -> List[Dict[str, Any]]:
    if job_id:
        rows = conn.execute(
            "SELECT * FROM resumes WHERE job_id=? ORDER BY created_at", (job_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM resumes WHERE job_id IS NULL ORDER BY created_at"
        ).fetchall()
    return _rows_to_dicts(rows)


# screening_results
def upsert_screening_result(conn: sqlite3.Connection, job_id: str, resume_id: str,
                            s_cv_tfidf: float, s_cv_keyword: float,
                            s_cv_sbert: float, s_cv_greedy: float,
                            s_cv_final: float, matched_skills: Any,
                            rank: int, ranker_name: str = "greedy",
                            model_version: Optional[str] = None) -> str:
    _ensure_screening_provenance(conn)
    sid = _new_id()
    conn.execute(
        "INSERT INTO screening_results (screening_id, job_id, resume_id, s_cv_tfidf,"
        " s_cv_keyword, s_cv_sbert, s_cv_greedy, s_cv_final, matched_skills, rank, ranker_name, model_version)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, job_id, resume_id, s_cv_tfidf, s_cv_keyword, s_cv_sbert,
         s_cv_greedy, s_cv_final, _json_dumps(matched_skills), rank, ranker_name, model_version),
    )
    return sid


def _ensure_screening_provenance(conn: sqlite3.Connection) -> None:
    """Add provenance columns for existing SQLite databases without data loss."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(screening_results)")}
    if "ranker_name" not in columns:
        conn.execute("ALTER TABLE screening_results ADD COLUMN ranker_name TEXT NOT NULL DEFAULT 'greedy'")
    if "model_version" not in columns:
        conn.execute("ALTER TABLE screening_results ADD COLUMN model_version TEXT")


def list_screening_for_job(conn: sqlite3.Connection, job_id: str,
                           top_k: Optional[int] = None) -> List[Dict[str, Any]]:
    _ensure_injection_excerpt(conn)
    sql = ("SELECT sr.*, r.original_filename, r.injection_excerpt, c.full_name, c.email"
           " FROM screening_results sr"
           " JOIN resumes r ON r.resume_id = sr.resume_id"
           " JOIN candidates c ON c.candidate_id = r.candidate_id"
           " WHERE sr.job_id=? ORDER BY sr.rank")
    params: tuple = (job_id,)
    if top_k:
        sql += " LIMIT ?"
        params = (job_id, top_k)
    rows = conn.execute(sql, params).fetchall()
    out = _rows_to_dicts(rows)
    for r in out:
        r["matched_skills"] = _json_loads(r.get("matched_skills"))
    return out


def get_screening_for_resume(conn: sqlite3.Connection, job_id: str,
                             resume_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM screening_results WHERE job_id=? AND resume_id=?",
        (job_id, resume_id),
    ).fetchone()
    d = _row_to_dict(row)
    if d:
        d["matched_skills"] = _json_loads(d.get("matched_skills"))
    return d


# interview_sessions + transcripts + evaluations
def create_session(conn: sqlite3.Connection, candidate_id: str, job_id: str,
                   mode: str = "text") -> str:
    sid = _new_id()
    conn.execute(
        "INSERT INTO interview_sessions (session_id, candidate_id, job_id, status, mode)"
        " VALUES (?,?,?,?,?)",
        (sid, candidate_id, job_id, "pending", mode),
    )
    return sid


def get_session(conn: sqlite3.Connection, session_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT s.*, c.full_name, j.title AS job_title FROM interview_sessions s"
        " JOIN candidates c ON c.candidate_id = s.candidate_id"
        " JOIN jobs j ON j.job_id = s.job_id WHERE s.session_id=?", (session_id,)
    ).fetchone()
    return _row_to_dict(row)


def save_session_state(conn: sqlite3.Connection, session_id: str,
                       state: Dict[str, Any]) -> None:
    """F — persist InterviewState (JSON) để resume phiên sau khi restart."""
    conn.execute(
        "UPDATE interview_sessions SET state_json=? WHERE session_id=?",
        (_json_dumps(state), session_id),
    )


def load_session_state(conn: sqlite3.Connection, session_id: str
                       ) -> Optional[Dict[str, Any]]:
    """F — đọc lại InterviewState đã lưu; None nếu chưa có."""
    row = conn.execute(
        "SELECT state_json FROM interview_sessions WHERE session_id=?",
        (session_id,)).fetchone()
    if not row or not row["state_json"]:
        return None
    return _json_loads(row["state_json"])


def update_session_status(conn: sqlite3.Connection, session_id: str, status: str,
                          set_started: bool = False, set_ended: bool = False) -> None:
    sql = "UPDATE interview_sessions SET status=?"
    params: list = [status]
    if set_started:
        sql += ", started_at=datetime('now')"
    if set_ended:
        sql += ", ended_at=datetime('now')"
    sql += " WHERE session_id=?"
    params.append(session_id)
    conn.execute(sql, tuple(params))


def insert_transcript(conn: sqlite3.Connection, session_id: str, turn_index: int,
                      speaker: str, content: str,
                      injection_flag: bool = False,
                      injection_reason: str = "", raw_content: str = "") -> str:
    """`raw_content`: bản Whisper chép, chỉ lưu khi `content` đã được sửa từ nghe nhầm."""
    tid = _new_id()
    conn.execute(
        "INSERT INTO transcripts (transcript_id, session_id, turn_index, speaker,"
        " content, injection_flag, injection_reason) VALUES (?,?,?,?,?,?,?)",
        (tid, session_id, turn_index, speaker, content,
         1 if injection_flag else 0, injection_reason),
    )
    if raw_content:
        if "raw_content" not in {row["name"] for row in conn.execute("PRAGMA table_info(transcripts)")}:
            conn.execute("ALTER TABLE transcripts ADD COLUMN raw_content TEXT")
        conn.execute("UPDATE transcripts SET raw_content=? WHERE transcript_id=?", (raw_content, tid))
    return tid


def _ensure_hr_scores(conn: sqlite3.Connection) -> None:
    """Thêm cột điểm thành phần do HR sửa và lý do cho DB cũ."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(fusion_results)")}
    for name, kind in (("hr_s_cv", "REAL"), ("hr_s_interview", "REAL"),
                       ("hr_cv_reason", "TEXT"), ("hr_interview_reason", "TEXT")):
        if name not in columns:
            conn.execute(f"ALTER TABLE fusion_results ADD COLUMN {name} {kind}")


def list_sessions(conn: sqlite3.Connection,
                  job_id: Optional[str] = None) -> List[Dict[str, Any]]:
    _ensure_hr_scores(conn)
    sql = (
        "SELECT s.session_id, s.status, s.mode, s.started_at, s.ended_at, s.created_at,"
        " c.candidate_id, c.full_name, c.email, c.phone, j.job_id, j.title AS job_title,"
        " t.email AS submitted_email, t.phone AS submitted_phone, t.review_email, t.review_phone,"
        " f.s_cv, f.s_interview, f.alpha, f.beta, f.s_final, f.hr_override_score,"
        " f.hr_s_cv, f.hr_s_interview,"
        " f.delta_pct, f.is_discrepancy_flag,"
        " l.token AS link_token, l.expires_at AS link_expires_at"
        " FROM interview_sessions s"
        " JOIN candidates c ON c.candidate_id = s.candidate_id"
        " JOIN jobs j ON j.job_id = s.job_id"
        " LEFT JOIN fusion_results f ON f.session_id = s.session_id"
        " LEFT JOIN interview_contacts t ON t.session_id = s.session_id"
        " LEFT JOIN interview_links l ON l.session_id = s.session_id AND s.status<>'completed'"
        " AND l.expires_at > datetime('now')"
    )
    params: tuple = ()
    if job_id:
        sql += " WHERE s.job_id=?"
        params = (job_id,)
    sql += " ORDER BY s.created_at DESC"
    rows = conn.execute(sql, params).fetchall()
    out = _rows_to_dicts(rows)
    for r in out:
        r["is_discrepancy_flag"] = bool(r.get("is_discrepancy_flag"))
        r["review_email"] = bool(r["review_email"])
        r["review_phone"] = bool(r["review_phone"])
    return out


def insert_audio_recording(
    conn: sqlite3.Connection,
    session_id: str,
    transcript_id: str,
    audio_blob: bytes,
    mime_type: str = "audio/webm",
    duration_ms: Optional[int] = None,
) -> str:
    _ensure_audio_table(conn)
    aid = _new_id()
    conn.execute(
        "INSERT INTO audio_recordings (audio_id, session_id, transcript_id,"
        " mime_type, audio_blob, size_bytes, duration_ms) VALUES (?,?,?,?,?,?,?)",
        (aid, session_id, transcript_id, mime_type or "audio/webm",
         sqlite3.Binary(audio_blob), len(audio_blob), duration_ms),
    )
    return aid


def get_audio_recording(conn: sqlite3.Connection, audio_id: str) -> Optional[Dict[str, Any]]:
    _ensure_audio_table(conn)
    row = conn.execute(
        "SELECT audio_id, session_id, transcript_id, mime_type, audio_blob,"
        " size_bytes, duration_ms, created_at FROM audio_recordings WHERE audio_id=?",
        (audio_id,),
    ).fetchone()
    return _row_to_dict(row)


def list_transcripts(conn: sqlite3.Connection, session_id: str) -> List[Dict[str, Any]]:
    _ensure_audio_table(conn)
    rows = conn.execute(
        "SELECT t.*, a.audio_id, a.mime_type AS audio_mime, a.size_bytes AS audio_size_bytes"
        " FROM transcripts t"
        " LEFT JOIN audio_recordings a ON a.transcript_id = t.transcript_id"
        " WHERE t.session_id=? ORDER BY t.turn_index",
        (session_id,),
    ).fetchall()
    out = _rows_to_dicts(rows)
    for r in out:
        r["injection_flag"] = bool(r.get("injection_flag"))
    return out


def insert_evaluation(conn: sqlite3.Connection, session_id: str,
                      transcript_id: Optional[str], scores: Dict[str, Any]) -> str:
    eid = _new_id()
    conn.execute(
        "INSERT INTO evaluations (evaluation_id, transcript_id, session_id, relevance,"
        " completeness, coherence, accuracy, s_interview, rationale)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (eid, transcript_id, session_id,
         scores.get("relevance"), scores.get("completeness"),
         scores.get("coherence"), scores.get("accuracy"),
         scores.get("s_interview"), _json_dumps(scores.get("rationale"))),
    )
    return eid


def list_evaluations(conn: sqlite3.Connection, session_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM evaluations WHERE session_id=? ORDER BY created_at",
        (session_id,),
    ).fetchall()
    out = _rows_to_dicts(rows)
    for r in out:
        r["rationale"] = _json_loads(r.get("rationale"))
    return out


# fusion_results
def upsert_fusion_result(conn: sqlite3.Connection, session_id: str,
                         s_cv: float, s_interview: float, alpha: float,
                         beta: float, s_final: float, delta_pct: float,
                         is_discrepancy: bool) -> str:
    """INSERT ... ON CONFLICT(session_id) DO UPDATE — idempotent cho re-fuse."""
    fid = _new_id()
    conn.execute(
        "INSERT INTO fusion_results (fusion_id, session_id, s_cv, s_interview, alpha,"
        " beta, s_final, delta_pct, is_discrepancy_flag) VALUES (?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(session_id) DO UPDATE SET"
        " s_cv=excluded.s_cv, s_interview=excluded.s_interview, alpha=excluded.alpha,"
        " beta=excluded.beta, s_final=excluded.s_final, delta_pct=excluded.delta_pct,"
        " is_discrepancy_flag=excluded.is_discrepancy_flag,"
        " updated_at=datetime('now')",
        (fid, session_id, s_cv, s_interview, alpha, beta, s_final, delta_pct,
         1 if is_discrepancy else 0),
    )
    return fid


def get_fusion_for_session(conn: sqlite3.Connection, session_id: str
                           ) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM fusion_results WHERE session_id=?", (session_id,)
    ).fetchone()
    d = _row_to_dict(row)
    if d:
        d["is_discrepancy_flag"] = bool(d.get("is_discrepancy_flag"))
    return d


def apply_hr_override(conn: sqlite3.Connection, session_id: str,
                      s_cv: Optional[float], s_interview: Optional[float],
                      s_final: float, cv_reason: Optional[str], interview_reason: Optional[str],
                      actor: str) -> None:
    """Lưu điểm HR sửa cạnh điểm của AI. None nghĩa là giữ điểm AI; `s_final` đã tính lại theo điểm mới."""
    _ensure_hr_scores(conn)
    conn.execute(
        "UPDATE fusion_results SET hr_s_cv=?, hr_s_interview=?, hr_override_score=?, hr_cv_reason=?,"
        " hr_interview_reason=?, hr_override_reason=NULL, hr_overridden_by=?, updated_at=datetime('now') WHERE session_id=?",
        (s_cv, s_interview, s_final, cv_reason, interview_reason, actor, session_id),
    )


def insert_audit(conn: sqlite3.Connection, actor: str, action: str,
                 session_id: Optional[str] = None, payload: Any = None) -> str:
    aid = _new_id()
    conn.execute(
        "INSERT INTO audit_logs (audit_id, session_id, actor, action, payload)"
        " VALUES (?,?,?,?,?)",
        (aid, session_id, actor, action, _json_dumps(payload)),
    )
    return aid


def list_audit_for_session(conn: sqlite3.Connection, session_id: str
                           ) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM audit_logs WHERE session_id=? ORDER BY created_at",
        (session_id,),
    ).fetchall()
    out = _rows_to_dicts(rows)
    for r in out:
        r["payload"] = _json_loads(r.get("payload"))
    return out


def ensure_confidence(conn):
    # Upgrade pre-video databases without running the entire schema.
    conn.execute("""CREATE TABLE IF NOT EXISTS video_confidence (
    transcript_id TEXT PRIMARY KEY REFERENCES transcripts(transcript_id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('pending','ready','unavailable')),
    score REAL CHECK(score BETWEEN 0 AND 3)
);""")


VIDEO_DAYS = (7, 14, 21)


def ensure_video_retention(conn) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS video_retention (
    session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    days       INTEGER NOT NULL CHECK (days IN (7,14,21))
);""")
    conn.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")


def get_video_policy(conn) -> int:
    """Số ngày giữ video áp dụng cho phiên tạo từ bây giờ."""
    ensure_video_retention(conn)
    row = conn.execute("SELECT value FROM app_settings WHERE key='video_days'").fetchone()
    return int(row[0]) if row else VIDEO_DAYS[0]


def set_video_policy(conn, days: int) -> None:
    ensure_video_retention(conn)
    conn.execute("INSERT OR REPLACE INTO app_settings VALUES ('video_days', ?)", (str(days),))


def get_session_video_days(conn, session_id: str) -> Optional[int]:
    """None: phiên tạo trước khi có chính sách, video bị xóa ngay sau khi chấm."""
    ensure_video_retention(conn)
    row = conn.execute("SELECT days FROM video_retention WHERE session_id=?", (session_id,)).fetchone()
    return row[0] if row else None


def ensure_video_mode() -> None:
    """Let databases created before video interviews store mode='video'.

    SQLite cannot change a CHECK in place, so the table is copied in one transaction
    following sqlite.org/lang_altertable.html#otheralter. Foreign keys are off so that
    dropping the old table does not cascade into transcripts and evaluations.
    """
    find = "SELECT sql FROM sqlite_master WHERE type='table' AND name='interview_sessions'"
    conn = sqlite3.connect(os.environ.get("HR_DB_PATH", DB_PATH), isolation_level=None)
    try:
        if "'video'" in conn.execute(find).fetchone()[0]:
            return
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute(find).fetchone()[0]
        if "'video'" not in old:  # another request may have finished the upgrade
            new = re.sub(r"\(\s*'voice'\s*,\s*'text'\s*\)", "('voice','text','video')", old)
            if new == old:
                raise RuntimeError("unexpected interview_sessions schema")
            indexes = [r[0] for r in conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
                " AND tbl_name='interview_sessions'")]
            conn.execute(new.replace("interview_sessions", "interview_sessions_new", 1))
            conn.execute("INSERT INTO interview_sessions_new SELECT * FROM interview_sessions")
            conn.execute("DROP TABLE interview_sessions")
            conn.execute("ALTER TABLE interview_sessions_new RENAME TO interview_sessions")
            for sql in indexes:
                conn.execute(sql)
        conn.execute("COMMIT")
    finally:
        conn.close()  # rolls back an unfinished upgrade
