-- ============================================================================
-- schema.sql — HR System / Smart Recruitment Ecosystem (TASK-1.2)
-- Dialect  : SQLite (dev). Tuong thich PostgreSQL: thay TEXT->UUID, JSON TEXT->JSONB
--            bang migration 002 o Phase 4 khi chot deploy.
-- Nguyen tac:
--   * UUID luu dang TEXT (36 chars) de portable SQLite<->Postgres.
--   * JSON luu dang TEXT (serialize boi app) — Postgres migration doi sang JSONB.
--   * KHONG co bang audio: audio chi ton tai trong RAM STT service (Privacy Guard).
--   * resumes.raw_text chua PII — chi HR/admin duoc doc; pipeline AI dung
--     anonymized_text / cleaned_text.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- jobs: tin tuyen dung (JD)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS jobs (
    job_id          TEXT PRIMARY KEY,                -- uuid
    title           TEXT NOT NULL,
    description     TEXT NOT NULL,
    required_skills TEXT,                            -- comma-separated hoac JSON array
    must_have_skills TEXT,                           -- B: ky nang bat buoc (uu tien hoi truoc)
    nice_to_have TEXT,                               -- B: ky nang them (uu tien hoi sau)
    company_context TEXT,                            -- B: van hoa/doi nhom/phu kien cong ty
    alpha_weight    REAL NOT NULL DEFAULT 0.5        -- trong so S_CV
                    CHECK (alpha_weight BETWEEN 0.0 AND 1.0),
    beta_weight     REAL NOT NULL DEFAULT 0.5        -- trong so S_Interview
                    CHECK (beta_weight BETWEEN 0.0 AND 1.0),
    status          TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open','closed','draft')),
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------------------
-- candidates: thong tin dinh danh ung vien (PII — restricted)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS candidates (
    candidate_id    TEXT PRIMARY KEY,                -- uuid
    full_name       TEXT,
    email           TEXT,
    phone           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_candidates_email ON candidates(email);

-- ---------------------------------------------------------------------------
-- resumes: ho so CV cua ung vien (1 ung vien -> nhieu CV / nhieu lan ung tuyen)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS resumes (
    resume_id           TEXT PRIMARY KEY,            -- uuid
    candidate_id        TEXT NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    job_id              TEXT REFERENCES jobs(job_id) ON DELETE SET NULL,  -- null = CV trong pool
    original_filename   TEXT,
    file_format         TEXT CHECK (file_format IN ('pdf','docx','txt','csv','html')),
    raw_text            TEXT,                        -- PII intact — RESTRICTED
    anonymized_text     TEXT,                        -- sau PII Removal
    cleaned_text        TEXT,                        -- sau TextCleaner
    injection_excerpt   TEXT,                        -- doan CV giong lenh cho AI, chi de HR xem; '' = khong thay
    sbert_embedding_ref TEXT,                        -- Qdrant point id
    embedding_vector   TEXT,                         -- cached dense vector (JSON list) — reuse screening, không encode lại
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_resumes_candidate ON resumes(candidate_id);
CREATE INDEX IF NOT EXISTS idx_resumes_job       ON resumes(job_id);

-- ---------------------------------------------------------------------------
-- screening_results: ket qua Module 1 — cham diem & xep hang CV theo JD
-- Luu ca 3 diem (tfidf / sbert / greedy) de phuc vu ablation & so sanh khoa hoc.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS screening_results (
    screening_id    TEXT PRIMARY KEY,                -- uuid
    job_id          TEXT NOT NULL REFERENCES jobs(job_id)      ON DELETE CASCADE,
    resume_id       TEXT NOT NULL REFERENCES resumes(resume_id) ON DELETE CASCADE,
    s_cv_tfidf      REAL,                            -- baseline 1
    s_cv_keyword    REAL,                            -- baseline 2 (keyword exact match)
    s_cv_sbert      REAL,                            -- cosine(doc_emb)
    s_cv_greedy     REAL,                            -- greedy one-to-one skill matching
    s_cv_final      REAL,                            -- diem chinh thuc dung cho fusion
    matched_skills  TEXT,                            -- JSON: [{cv_skill, jd_skill, similarity}]
    rank            INTEGER,
    ranker_name     TEXT NOT NULL DEFAULT 'greedy',  -- greedy | neural | fsegnn-pjf
    model_version   TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_screening_job   ON screening_results(job_id, rank);
CREATE INDEX IF NOT EXISTS idx_screening_resume ON screening_results(resume_id);

-- ---------------------------------------------------------------------------
-- interview_sessions: phien phong van ao (Module 2)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS interview_sessions (
    session_id      TEXT PRIMARY KEY,                -- uuid
    candidate_id    TEXT NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    job_id          TEXT NOT NULL REFERENCES jobs(job_id)             ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','active','completed','flagged','aborted')),
    mode            TEXT NOT NULL DEFAULT 'voice'
                    CHECK (mode IN ('voice','text','video')),
    state_json      TEXT,                            -- InterviewState snapshot (JSON) — resume sau restart (F)
    started_at      TEXT,
    ended_at        TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_sessions_candidate ON interview_sessions(candidate_id);
CREATE INDEX IF NOT EXISTS idx_sessions_job       ON interview_sessions(job_id);

-- ---------------------------------------------------------------------------
-- transcripts: tung luot hoi/dap trong phien phong van
-- injection_flag = verdict cua Inspector Agent cho luot do.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transcripts (
    transcript_id    TEXT PRIMARY KEY,               -- uuid
    session_id       TEXT NOT NULL REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    turn_index       INTEGER NOT NULL,
    speaker          TEXT NOT NULL CHECK (speaker IN ('agent','candidate')),
    content          TEXT NOT NULL,
    raw_content      TEXT,                           -- ban Whisper chep, khi content da sua tu nghe nham
    injection_flag   INTEGER NOT NULL DEFAULT 0,     -- 0/1 (SQLite bool)
    injection_reason TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (session_id, turn_index, speaker)
);
CREATE INDEX IF NOT EXISTS idx_transcripts_session ON transcripts(session_id, turn_index);

-- ---------------------------------------------------------------------------
-- audio_recordings: luu ban ghi am voice raw gan voi tung luot transcript
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audio_recordings (
    audio_id         TEXT PRIMARY KEY,               -- uuid
    session_id       TEXT NOT NULL REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    transcript_id    TEXT NOT NULL UNIQUE REFERENCES transcripts(transcript_id) ON DELETE CASCADE,
    mime_type        TEXT NOT NULL DEFAULT 'audio/webm',
    audio_blob       BLOB NOT NULL,
    size_bytes       INTEGER NOT NULL,
    duration_ms      INTEGER,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_audio_session ON audio_recordings(session_id);

-- ---------------------------------------------------------------------------
-- evaluations: cham diem cua Evaluator Agent (4 tieu chi) — per-turn + session agg
-- transcript_id NULL nghia la ban ghi tong hop session.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS evaluations (
    evaluation_id    TEXT PRIMARY KEY,               -- uuid
    transcript_id    TEXT REFERENCES transcripts(transcript_id) ON DELETE CASCADE,
    session_id       TEXT NOT NULL REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    relevance        REAL CHECK (relevance    BETWEEN 0.0 AND 1.0),
    completeness     REAL CHECK (completeness BETWEEN 0.0 AND 1.0),
    coherence        REAL CHECK (coherence    BETWEEN 0.0 AND 1.0),
    accuracy         REAL CHECK (accuracy     BETWEEN 0.0 AND 1.0),
    s_interview      REAL CHECK (s_interview  BETWEEN 0.0 AND 1.0),
    rationale        TEXT,                           -- JSON: explanation + evidence quotes
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_evaluations_session ON evaluations(session_id);

-- ---------------------------------------------------------------------------
-- fusion_results: ket qua dung hop S_Final + bay lech pha + HR override
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fusion_results (
    fusion_id            TEXT PRIMARY KEY,           -- uuid
    session_id           TEXT NOT NULL UNIQUE REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    s_cv                 REAL NOT NULL,
    s_interview          REAL NOT NULL,
    alpha                REAL NOT NULL,              -- snapshot gia tri tai thoi diem cham
    beta                 REAL NOT NULL,
    s_final              REAL NOT NULL,              -- alpha*s_cv + beta*s_interview
    delta_pct            REAL NOT NULL,              -- |s_cv - s_interview| * 100
    is_discrepancy_flag  INTEGER NOT NULL DEFAULT 0, -- delta_pct >= 35
    hr_s_cv              REAL,                       -- diem CV do HR sua, NULL = giu diem AI
    hr_s_interview       REAL,                       -- diem phong van do HR sua, NULL = giu diem AI
    hr_cv_reason         TEXT,                       -- ly do sua diem CV
    hr_interview_reason  TEXT,                       -- ly do sua diem phong van
    hr_override_score    REAL,                       -- diem tong tinh lai tu diem HR sua, NULL = chua sua
    hr_override_reason   TEXT,                       -- ly do chung cua ban cu
    hr_overridden_by     TEXT,                       -- actor id/email
    created_at           TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at           TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_fusion_flag ON fusion_results(is_discrepancy_flag);

-- ---------------------------------------------------------------------------
-- audit_logs: nhat ky minh bach — moi hanh dong nhay cam deu ghi lai
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id     TEXT PRIMARY KEY,                   -- uuid
    session_id   TEXT REFERENCES interview_sessions(session_id) ON DELETE SET NULL,
    actor        TEXT NOT NULL,                      -- 'hr:<email>' | 'system' | 'agent:<name>'
    action       TEXT NOT NULL,                      -- 'override_score','view_transcript','export',...
    payload      TEXT,                               -- JSON: {before, after, reason, ...}
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_logs(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_action  ON audit_logs(action);

CREATE TABLE IF NOT EXISTS video_confidence (
    transcript_id TEXT PRIMARY KEY REFERENCES transcripts(transcript_id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('pending','ready','unavailable')),
    score REAL CHECK(score BETWEEN 0 AND 3)
);

-- Thoi han giu video de HR xem lai. Ghi theo tung phien luc tao, doi chinh sach khong anh huong phien cu.
-- Phien khong co dong nao o day: video bi xoa ngay sau khi cham do tu tin.
CREATE TABLE IF NOT EXISTS video_retention (
    session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    days       INTEGER NOT NULL CHECK (days IN (7,14,21))
);
CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- Dang nhap va link phong van. DB cu: auth.ensure_tables tao them khi khoi dong.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id       TEXT PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','hr')),
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash TEXT PRIMARY KEY,                     -- sha256 cua cookie
    user_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_links (
    session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    token      TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_contacts (
    session_id TEXT PRIMARY KEY REFERENCES interview_sessions(session_id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    review_email INTEGER NOT NULL DEFAULT 0,
    review_phone INTEGER NOT NULL DEFAULT 0
);
