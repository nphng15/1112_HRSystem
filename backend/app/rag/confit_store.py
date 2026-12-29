"""Lưu vector CV và CV giả định (HyRE) của ConFit v2 trong DB của hệ thống, để lần xếp hạng sau không tính lại.

Hai bảng tham chiếu `resumes` / `jobs` với ON DELETE CASCADE: xóa CV hoặc job thì dữ liệu suy ra từ nó cũng mất theo.
Không dùng cột `resumes.embedding_vector`: cột đó thuộc về MiniLM (384 chiều) của ranker greedy.

Mỗi lần đọc/ghi mở kết nối riêng và commit ngay. Mã hóa trên CPU mất nhiều phút; giữ một transaction suốt thời gian
đó sẽ khóa DB với các request khác.
"""
from __future__ import annotations

import hashlib
from typing import Optional

import numpy as np

from backend.app import db as dbx

_DDL = (
    """CREATE TABLE IF NOT EXISTS confit_cv_vectors (
        resume_id TEXT NOT NULL REFERENCES resumes(resume_id) ON DELETE CASCADE,
        model     TEXT NOT NULL,
        text_sha  TEXT NOT NULL,
        vector    BLOB NOT NULL,
        PRIMARY KEY (resume_id, model))""",
    """CREATE TABLE IF NOT EXISTS confit_hyre (
        job_id   TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
        llm      TEXT NOT NULL,
        text_sha TEXT NOT NULL,
        resume   TEXT NOT NULL,
        PRIMARY KEY (job_id, llm))""",
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ConfitStore:
    """Khóa gồm cả mã băm của văn bản nguồn: sửa CV/JD hoặc đổi model thì bản lưu cũ không được dùng lại."""

    def _run(self, sql: str, params: tuple):
        with dbx.get_conn() as conn:
            for ddl in _DDL:
                conn.execute(ddl)
            return conn.execute(sql, params).fetchone()

    def get_vector(self, resume_id: str, model: str, text: str) -> Optional[np.ndarray]:
        row = self._run("SELECT vector FROM confit_cv_vectors WHERE resume_id=? AND model=? AND text_sha=?",
                        (resume_id, model, _sha(text)))
        return np.frombuffer(row["vector"], dtype="<f4") if row else None

    def put_vector(self, resume_id: str, model: str, text: str, vector: np.ndarray) -> None:
        self._run("INSERT OR REPLACE INTO confit_cv_vectors (resume_id, model, text_sha, vector) VALUES (?,?,?,?)",
                  (resume_id, model, _sha(text), np.asarray(vector, dtype="<f4").tobytes()))

    def get_hyre(self, job_id: str, llm: str, job_text: str) -> Optional[str]:
        row = self._run("SELECT resume FROM confit_hyre WHERE job_id=? AND llm=? AND text_sha=?",
                        (job_id, llm, _sha(job_text)))
        return row["resume"] if row else None

    def put_hyre(self, job_id: str, llm: str, job_text: str, resume: str) -> None:
        self._run("INSERT OR REPLACE INTO confit_hyre (job_id, llm, text_sha, resume) VALUES (?,?,?,?)",
                  (job_id, llm, _sha(job_text), resume))
