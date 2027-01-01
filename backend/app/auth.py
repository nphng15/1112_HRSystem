"""Đăng nhập, phân quyền và link phỏng vấn của ứng viên.

Mọi đường dẫn đều cần đăng nhập, trừ PUBLIC và /api/v1/candidate/* (mã trong link là chìa khóa,
xem `resolve_link`). Route mới tự động được bảo vệ. Quy tắc: docs/access-control.md.
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import time
from contextvars import ContextVar
from http.cookies import SimpleCookie
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from backend.app import db as dbx

log = logging.getLogger("uvicorn.error")

COOKIE = "hr_session"
SESSION_HOURS = 12
LINK_DAYS = 7
MAX_FAILURES, LOCK_SECONDS = 5, 60

PUBLIC = {"/livez", "/api/v1/auth/login", "/api/v1/auth/demo"}  # auth/demo tự khóa khi không bật HR_DEMO
CANDIDATE = "/api/v1/candidate/"
ADMIN = ("/api/v1/users", "/api/v1/db", "/api/v1/llm", "/api/v1/status", "/api/v1/test")

Role = Literal["admin", "hr"]

# Tên ghi vào audit log của request đang chạy, ví dụ 'hr:lan'.
_actor: ContextVar[str] = ContextVar("actor", default="system")


def actor() -> str:
    return _actor.get()


# ------------------------------------------------------------------ mật khẩu
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


# Băm cả khi tài khoản không tồn tại, để thời gian trả lời không lộ tên đăng nhập có thật.
_NO_USER = hash_password(secrets.token_hex(16))


# ------------------------------------------------------------------ DB
def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id       TEXT PRIMARY KEY,
        username      TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role          TEXT NOT NULL CHECK (role IN ('admin','hr')),
        active        INTEGER NOT NULL DEFAULT 1,
        created_at    TEXT NOT NULL DEFAULT (datetime('now')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS user_sessions (
        token_hash TEXT PRIMARY KEY,
        user_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS interview_links (
        session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
        token      TEXT NOT NULL UNIQUE,
        expires_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS interview_contacts (
        session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
        email TEXT NOT NULL,
        phone TEXT NOT NULL,
        review_email INTEGER NOT NULL DEFAULT 0,
        review_phone INTEGER NOT NULL DEFAULT 0
    );""")


def startup() -> None:
    """Tạo bảng còn thiếu và tài khoản admin đầu tiên. Lỗi DB không chặn backend khởi động."""
    if demo_enabled():
        log.warning("HR_DEMO=1: ai mở được trang cũng đổi được vai trò, kể cả Admin, không cần mật khẩu.")
    try:
        with dbx.get_conn() as conn:
            ensure_tables(conn)
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                return
            password = os.environ.get("HR_ADMIN_PASSWORD") or secrets.token_urlsafe(12)
            _insert_user(conn, "admin", password, "admin")
    except sqlite3.Error:
        log.exception("Không tạo được bảng tài khoản")
        return
    if os.environ.get("HR_ADMIN_PASSWORD"):
        log.warning("Đã tạo tài khoản admin với mật khẩu trong HR_ADMIN_PASSWORD.")
    else:
        log.warning("Đã tạo tài khoản admin, mật khẩu: %s  (chỉ hiện một lần, hãy đổi sau khi đăng nhập)", password)


def _insert_user(conn, username: str, password: str, role: str) -> str:
    uid = dbx._new_id()
    conn.execute("INSERT INTO users (user_id, username, password_hash, role) VALUES (?,?,?,?)",
                 (uid, username, hash_password(password), role))
    return uid


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def user_for(token: str) -> Optional[Dict[str, Any]]:
    """Người dùng của cookie; None nếu hết hạn, đã đăng xuất hoặc tài khoản bị khóa."""
    if not token:
        return None
    with dbx.get_conn() as conn:
        row = conn.execute(
            "SELECT u.user_id, u.username, u.role FROM user_sessions s JOIN users u USING (user_id)"
            " WHERE s.token_hash=? AND s.expires_at > datetime('now') AND u.active=1",
            (_digest(token),)).fetchone()
    return dict(row) if row else None


# ------------------------------------------------------------------ chặn truy cập
def _cookie(scope) -> str:
    raw = b"; ".join(v for k, v in scope["headers"] if k == b"cookie").decode("latin-1")
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(raw)
    except Exception:
        return ""
    return jar[COOKIE].value if COOKIE in jar else ""


def _admin_only(method: str, path: str) -> bool:
    return path.startswith(ADMIN) or (method != "GET" and path.startswith(("/api/v1/ranker", "/api/v1/video-policy")))


class AccessControl:
    """ASGI middleware: kiểm tra quyền trước khi đọc thân request, kể cả file tải lên."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in PUBLIC or scope["path"].startswith(CANDIDATE):
            return await self.app(scope, receive, send)
        user = await run_in_threadpool(user_for, _cookie(scope))
        if not user:
            return await JSONResponse({"detail": "Bạn cần đăng nhập."}, 401)(scope, receive, send)
        if user["role"] != "admin" and _admin_only(scope["method"], scope["path"]):
            return await JSONResponse({"detail": "Chức năng này chỉ dành cho quản trị viên."}, 403)(scope, receive, send)
        scope.setdefault("state", {})["user"] = user
        _actor.set(f"{user['role']}:{user['username']}")
        await self.app(scope, receive, send)


# ------------------------------------------------------------------ API tài khoản
router = APIRouter(prefix="/api/v1")
_failures: Dict[str, List[float]] = {}  # username -> [số lần sai, thời điểm sai gần nhất]


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class UserIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: Role = "hr"


class UserPatch(BaseModel):
    role: Optional[Role] = None
    active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class PasswordIn(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=8, max_length=128)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    name, now = body.username.strip().lower(), time.monotonic()
    for key in [k for k, (_, at) in list(_failures.items()) if now - at > LOCK_SECONDS]:
        _failures.pop(key, None)
    if _failures.get(name, [0])[0] >= MAX_FAILURES:
        raise HTTPException(429, "Sai mật khẩu quá nhiều lần. Vui lòng thử lại sau 1 phút.")
    with dbx.get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=? AND active=1", (name,)).fetchone()
    if not check_password(body.password, row["password_hash"] if row else _NO_USER) or not row:
        _failures[name] = [_failures.get(name, [0])[0] + 1, now]
        raise HTTPException(401, "Tên đăng nhập hoặc mật khẩu không đúng.")
    _failures.pop(name, None)
    _sign_in(row, request, response)
    return {"username": row["username"], "role": row["role"]}


def _sign_in(user, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    with dbx.get_conn() as conn:
        conn.execute("DELETE FROM user_sessions WHERE expires_at <= datetime('now')")
        conn.execute("INSERT INTO user_sessions VALUES (?,?,datetime('now',?))",
                     (_digest(token), user["user_id"], f"+{SESSION_HOURS} hours"))
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True,
                        samesite="lax", secure=https)


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    with dbx.get_conn() as conn:
        conn.execute("DELETE FROM user_sessions WHERE token_hash=?", (_digest(_cookie(request.scope)),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request):
    return request.state.user


@router.post("/auth/password")
def change_password(body: PasswordIn, request: Request):
    """Đổi mật khẩu của mình; các thiết bị khác phải đăng nhập lại."""
    uid = request.state.user["user_id"]
    with dbx.get_conn() as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE user_id=?", (uid,)).fetchone()[0]
        if not check_password(body.current, stored):
            raise HTTPException(400, "Mật khẩu hiện tại không đúng.")
        conn.execute("UPDATE users SET password_hash=? WHERE user_id=?", (hash_password(body.new), uid))
        conn.execute("DELETE FROM user_sessions WHERE user_id=? AND token_hash<>?",
                     (uid, _digest(_cookie(request.scope))))
        dbx.insert_audit(conn, actor(), "change_password")
    return {"ok": True}


@router.get("/users")
def list_users():
    with dbx.get_conn() as conn:
        rows = conn.execute("SELECT user_id, username, role, active, created_at FROM users ORDER BY created_at")
        return [{**dict(r), "active": bool(r["active"])} for r in rows]


@router.post("/users", status_code=201)
def create_user(body: UserIn):
    name = body.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._@-]{2,64}", name):
        raise HTTPException(422, "Tên đăng nhập dài 2-64 ký tự, chỉ gồm chữ không dấu, số và . _ @ -")
    with dbx.get_conn() as conn:
        try:
            uid = _insert_user(conn, name, body.password, body.role)
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Tên đăng nhập đã có người dùng.")
        dbx.insert_audit(conn, actor(), "create_user", payload={"username": name, "role": body.role})
    return {"user_id": uid, "username": name, "role": body.role, "active": True}


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserPatch, request: Request):
    """Đổi quyền, khóa/mở hoặc đặt lại mật khẩu. Người bị khóa hay đặt lại mật khẩu mất phiên ngay."""
    changes = body.model_dump(exclude_none=True)
    # Không tự sửa mình ở đây, nên hệ thống luôn còn ít nhất một admin đang hoạt động.
    if user_id == request.state.user["user_id"]:
        raise HTTPException(400, "Không thể tự đổi quyền hoặc khóa tài khoản của mình.")
    with dbx.get_conn() as conn:
        row = conn.execute("SELECT username FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy tài khoản.")
        if "role" in changes:
            conn.execute("UPDATE users SET role=? WHERE user_id=?", (changes["role"], user_id))
        if "active" in changes:
            conn.execute("UPDATE users SET active=? WHERE user_id=?", (int(changes["active"]), user_id))
        if "password" in changes:
            conn.execute("UPDATE users SET password_hash=? WHERE user_id=?",
                         (hash_password(changes["password"]), user_id))
        if "password" in changes or changes.get("active") is False:
            conn.execute("DELETE FROM user_sessions WHERE user_id=?", (user_id,))
        logged = {k: v for k, v in changes.items() if k != "password"}
        if "password" in changes:
            logged["password_reset"] = True
        dbx.insert_audit(conn, actor(), "update_user", payload={"username": row["username"], **logged})
    return {"ok": True}


# ------------------------------------------------------------------ chế độ demo
def demo_enabled() -> bool:
    return os.environ.get("HR_DEMO") == "1"


class DemoIn(BaseModel):
    role: Literal["admin", "hr", "candidate"]


@router.get("/auth/demo")
def demo_status():
    return {"enabled": demo_enabled()}


@router.post("/auth/demo")
def demo_switch(body: DemoIn, request: Request, response: Response):
    """Đổi vai trò không cần mật khẩu. Chỉ chạy khi HR_DEMO=1; không bật trên máy có dữ liệu thật."""
    if not demo_enabled():
        raise HTTPException(404, "Chế độ demo đang tắt.")
    with dbx.get_conn() as conn:
        if body.role == "candidate":
            row = conn.execute(
                "SELECT l.token FROM interview_links l JOIN interview_sessions s USING (session_id)"
                " WHERE s.status<>'completed' AND l.expires_at > datetime('now')"
                " ORDER BY s.created_at DESC, s.rowid DESC LIMIT 1").fetchone()
            if not row:
                raise HTTPException(409, "Chưa có phiên phỏng vấn đang mở. Chọn vai trò quản trị viên hoặc HR để tạo phiên.")
        else:
            row = conn.execute("SELECT * FROM users WHERE role=? AND active=1 ORDER BY created_at, rowid LIMIT 1",
                               (body.role,)).fetchone()
            if not row:
                name = f"{body.role}-demo"
                conn.execute("DELETE FROM users WHERE username=?", (name,))  # bản cũ đã bị khóa hoặc đổi quyền
                uid = _insert_user(conn, name, secrets.token_urlsafe(16), body.role)
                row = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    # Bỏ phiên cũ, để khi xem như ứng viên thì trình duyệt không còn quyền của HR.
    logout(request, response)
    if body.role == "candidate":
        return {"path": f"/phong-van/{row['token']}"}
    _sign_in(row, request, response)
    return {"path": None}


# ------------------------------------------------------------------ link phỏng vấn
def create_link(conn: sqlite3.Connection, session_id: str) -> Dict[str, str]:
    """Link mới của phiên; link cũ (nếu có) hết tác dụng."""
    conn.execute("INSERT OR REPLACE INTO interview_links VALUES (?,?,datetime('now',?))",
                 (session_id, secrets.token_urlsafe(32), f"+{LINK_DAYS} days"))
    return dict(conn.execute("SELECT token, expires_at FROM interview_links WHERE session_id=?",
                             (session_id,)).fetchone())


def resolve_link(token: str, *, conn=None) -> Dict[str, Any]:
    """Phiên của link. 404 nếu sai hoặc đã thu hồi, 410 nếu hết hạn hoặc đã phỏng vấn xong."""
    if conn is None:
        with dbx.get_conn() as connection:
            return resolve_link(token, conn=connection)
    row = conn.execute(
            "SELECT s.session_id, s.status, c.candidate_id, c.full_name, j.title AS job_title,"
            " EXISTS(SELECT 1 FROM interview_contacts WHERE session_id=s.session_id) AS contact_submitted,"
            " l.expires_at <= datetime('now') AS expired FROM interview_links l"
            " JOIN interview_sessions s USING (session_id)"
            " JOIN candidates c ON c.candidate_id=s.candidate_id"
            " JOIN jobs j ON j.job_id=s.job_id WHERE l.token=?", (token,)).fetchone()
    if not row:
        raise HTTPException(404, "Liên kết phỏng vấn không đúng hoặc đã bị thu hồi.")
    if row["status"] == "completed":
        raise HTTPException(410, "Bạn đã hoàn thành buổi phỏng vấn này. Cảm ơn bạn.")
    if row["expired"]:
        raise HTTPException(410, "Liên kết phỏng vấn đã hết hạn. Liên hệ nhà tuyển dụng để nhận liên kết mới.")
    return dict(row)


def ready_session(token: str) -> str:
    link = resolve_link(token)
    if not link["contact_submitted"]:
        raise HTTPException(409, "Vui lòng nhập thông tin liên hệ trước khi phỏng vấn.")
    return link["session_id"]
