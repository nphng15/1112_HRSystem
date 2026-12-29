"""Thông tin liên hệ do ứng viên cung cấp cho từng phiên phỏng vấn."""
import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.app import auth, db

router = APIRouter(prefix="/api/v1")


class Contact(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(max_length=254)
    phone: str = Field(max_length=32)


class Decision(BaseModel):
    field: Literal["email", "phone"]
    accept: bool
    current: str


def _email_taken(conn, cid, email):
    return conn.execute(
        "SELECT 1 FROM candidates WHERE candidate_id<>? AND lower(trim(email))=lower(?)",
        (cid, email)).fetchone() is not None


def _phone(value):
    return re.sub(r"[ ()\-\.]", "", value)


@router.post("/candidate/{token}/contact")
def submit_contact(token: str, body: Contact):
    email, phone = body.email, _phone(body.phone)
    local, _, domain = email.partition("@")
    if (not re.fullmatch(r"[A-Za-z0-9_+.'%-]{1,64}", local)
            or local.startswith(".") or local.endswith(".") or ".." in local
            or not re.fullmatch(r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}", domain)
            or domain.lower() == "cv.local"):
        raise HTTPException(422, "Vui lòng kiểm tra lại địa chỉ email.")
    if not re.fullmatch(r"\+?[0-9]{8,15}", phone):
        raise HTTPException(422, "Số điện thoại cần có từ 8 đến 15 chữ số.")

    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        link = auth.resolve_link(token, conn=conn)
        if link["contact_submitted"]:
            raise HTTPException(409, "Bạn đã gửi thông tin liên hệ. Hãy tải lại trang.")
        sid, cid = link["session_id"], link["candidate_id"]
        row = conn.execute("SELECT email, phone FROM candidates WHERE candidate_id=?", (cid,)).fetchone()
        old_email = (row["email"] or "").strip()
        old_phone = (row["phone"] or "").strip()
        temporary = old_email.lower().endswith("@cv.local")
        review_email = _email_taken(conn, cid, email) or (
            bool(old_email) and not temporary and old_email.lower() != email.lower())
        review_phone = bool(old_phone) and _phone(old_phone) != phone
        if not review_email and (not old_email or temporary):
            conn.execute("UPDATE candidates SET email=? WHERE candidate_id=?", (email, cid))
        if not old_phone:
            conn.execute("UPDATE candidates SET phone=? WHERE candidate_id=?", (phone, cid))
        conn.execute(
            "INSERT INTO interview_contacts(session_id,email,phone,review_email,review_phone) VALUES(?,?,?,?,?)",
            (sid, email, phone, review_email, review_phone))
        db.insert_audit(conn, actor="candidate", action="contact_submitted", session_id=sid)
    return {"ok": True}


@router.patch("/interview/{session_id}/contact")
def review_contact(session_id: str, body: Decision):
    # field chỉ nhận hai tên cột trong Decision.
    field = body.field
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            f"SELECT c.candidate_id, c.{field} AS current, t.{field} AS proposed, t.review_{field} AS pending"
            " FROM interview_contacts t JOIN interview_sessions s USING(session_id)"
            " JOIN candidates c USING(candidate_id) WHERE t.session_id=?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Chưa có thông tin liên hệ cho phiên này.")
        if not row["pending"] or (row["current"] or "") != body.current:
            raise HTTPException(409, "Hồ sơ đã thay đổi. Hãy tải lại trang để kiểm tra.")
        if body.accept:
            if field == "email" and _email_taken(conn, row["candidate_id"], row["proposed"]):
                raise HTTPException(409, "Email đã thuộc hồ sơ khác. Hãy xác minh với ứng viên trước khi cập nhật.")
            conn.execute(f"UPDATE candidates SET {field}=? WHERE candidate_id=?",
                         (row["proposed"], row["candidate_id"]))
        conn.execute(f"UPDATE interview_contacts SET review_{field}=0 WHERE session_id=?", (session_id,))
        db.insert_audit(conn, actor=auth.actor(), action="contact_reviewed", session_id=session_id,
                        payload={"field": field, "accepted": body.accept})
    return {"ok": True}
