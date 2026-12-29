"""Đồng hồ của từng câu hỏi và các dấu hiệu để HR tham khảo.

Ứng viên bấm mở câu hỏi (`open_question`), nghe đọc xong thì 2 phút bắt đầu (`start`). Giờ do máy chủ
giữ, nên tải lại trang không có thêm thời gian. Gọi `start` khi đồng hồ đã chạy nghĩa là lần ghi trước
bị hỏng: được làm lại từ đầu một lần và HR nhìn thấy, sau đó chỉ còn giờ thừa.
"""
import time

ANSWER_SECONDS = 120
READ_SECONDS = 90  # quá lâu mà trình duyệt chưa báo đọc xong thì đồng hồ tự chạy


def ensure_table(conn) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS answer_clocks (
        session_id      TEXT NOT NULL REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
        question        INTEGER NOT NULL,
        started_at      REAL NOT NULL,
        restarts        INTEGER NOT NULL DEFAULT 0,
        transcript_id   TEXT REFERENCES transcripts(transcript_id) ON DELETE SET NULL,
        silence_seconds REAL,
        away            INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (session_id, question))""")


def _row(conn, session_id: str, question: int):
    ensure_table(conn)
    return conn.execute("SELECT started_at, restarts FROM answer_clocks WHERE session_id=? AND question=?",
                        (session_id, question)).fetchone()


def is_open(conn, session_id: str, question: int) -> bool:
    return _row(conn, session_id, question) is not None


def open_question(conn, session_id: str, question: int) -> None:
    ensure_table(conn)
    conn.execute("INSERT OR IGNORE INTO answer_clocks (session_id, question, started_at) VALUES (?,?,?)",
                 (session_id, question, time.time() + READ_SECONDS))


def start(conn, session_id: str, question: int) -> float:
    """AI đọc xong: chạy đồng hồ, trả số giây còn lại. Câu hỏi phải được mở trước."""
    now = time.time()
    conn.execute("UPDATE answer_clocks SET started_at=?, restarts=restarts + (started_at <= ?)"
                 " WHERE session_id=? AND question=? AND (started_at > ? OR restarts=0)",
                 (now, now, session_id, question, now))
    return max(0.0, ANSWER_SECONDS - (now - _row(conn, session_id, question)[0]))


def expired(conn, session_id: str, question: int) -> bool:
    """Hết giờ và đã dùng lần ghi lại duy nhất."""
    row = _row(conn, session_id, question)
    return bool(row and row[1] and time.time() - row[0] >= ANSWER_SECONDS - 3)


def finish(conn, session_id: str, question: int, transcript_id: str, silence, away: int) -> None:
    """`silence`: số giây im lặng trước khi nói, None nếu không nghe thấy tiếng nói."""
    ensure_table(conn)
    conn.execute("UPDATE answer_clocks SET transcript_id=?, silence_seconds=?, away=? WHERE session_id=? AND question=?",
                 (transcript_id, None if silence is None else round(silence, 1), away, session_id, question))


def signals(conn, session_id: str) -> list:
    ensure_table(conn)
    return [dict(r) for r in conn.execute(
        "SELECT transcript_id, silence_seconds, away, restarts FROM answer_clocks"
        " WHERE session_id=? AND transcript_id IS NOT NULL ORDER BY question", (session_id,))]