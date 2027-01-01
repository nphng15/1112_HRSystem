# KIẾN TRÚC HỆ THỐNG — SMART RECRUITMENT ECOSYSTEM
## Đề tài: Xây Dựng Hệ Sinh Thái Tuyển Dụng Thông Minh Dựa Trên Đối Sánh Ngữ Nghĩa Và Kiến Trúc Đa Tác Nhân

**Task:** TASK-1.2 — System Architecture & Database Design
**Trạng thái:** Phase 1 baseline (cập nhật khi các phase sau thay đổi thiết kế)

---

## 1. KIẾN TRÚC TỔNG THỂ (3 TẦNG + 2 MODULE AI)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          TẦNG 1 — FRONTEND WEB APPLICATION (Next.js)                   │
│   ┌────────────────────────────────────────┐  ┌────────────────────────────────────┐   │
│   │  HR Dashboard                          │  │ Candidate Virtual Interview Room   │   │
│   │  - Top-K list, S_CV / S_Interview /    │  │ - Web Audio API capture            │   │
│   │    S_Final charts                      │  │ - Question display (Interviewer)   │   │
│   │  - α/β weight config panel             │  │ - Voice / Text answer input        │   │
│   │  - DISCREPANCY ALERT + Fallback UI     │  │                                    │   │
│   │  - Transcript reader + Score override  │  │                                    │   │
│   └────────────────────────────────────────┘  └────────────────────────────────────┘   │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │ REST API / SSE / WebSocket
┌───────────────────────────────────────────▼────────────────────────────────────────────┐
│                        TẦNG 2 — BACKEND API & DATA FUSION (FastAPI)                    │
│                                                                                        │
│  /api/v1/resumes          Upload & parse CV (PDF/DOCX/TXT -> parser pipeline)          │
│  /api/v1/jobs             CRUD Job Descriptions                                        │
│  /api/v1/screening/top-k  Module 1 screening & ranking                                 │
│  /api/v1/interview/...    Interview session lifecycle + STT stream (WebSocket)         │
│  /api/v1/evaluations      HR Dashboard results & JSON explainability                   │
│                                                                                        │
│  ┌──────────────────────────────────────────────────────────────────────────────────┐  │
│  │ DATA FUSION LAYER                                                                │  │
│  │  - Weighted Fusion:   S_Final = α·S_CV + β·S_Interview   (α + β = 1)             │  │
│  │  - Discrepancy Trap:  |S_CV − S_Interview| ≥ 35%  →  is_discrepancy_flag +       │  │
│  │                       Fallback UI trigger                                        │  │
│  │  - JSON Explainability Generator (component scores + evidence citations)         │  │
│  └──────────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                        │
│  Persistence: SQLite (dev) → PostgreSQL (prod) │ Vector store: Qdrant                  │
└──────────────────────┬───────────────────────────────┬───────────────────────────────────┘
                       │                               │
┌──────────────────────▼─────────────────┐ ┌───────────▼───────────────────────────────────┐
│   TẦNG 3a — MODULE 1: SEMANTIC MATCHING│ │  TẦNG 3b — MODULE 2: MULTI-AGENT INTERVIEW     │
│                                        │ │                                               │
│  Parser Pipeline:                      │ │  Audio Pipeline:                              │
│   1. Extract text (PDF/DOCX/TXT)       │ │   - Faster-Whisper STT (INT8, CPU)            │
│   2. PII Removal (GDPR/Fairness)   ✅  │ │   - Memory-only buffer → Auto-Purge           │
│   3. TextCleaner (HTML, stopwords, ✅  │ │     (NO audio persisted on disk/DB)           │
│      lemmatization)                    │ │                                               │
│                                        │ │  LangGraph Multi-Agent Core:                  │
│  Matching:                             │ │   1. Interviewer Agent — dynamic questions    │
│   - SBERT embeddings (all-MiniLM-L6-v2)│ │      from CV + JD context                     │
│   - Cosine similarity (doc-level)      │ │   2. Inspector Agent — real-time transcript    │
│   - Greedy One-to-One skill matching   │ │      audit, anti-prompt-injection             │
│     (transferable skills)              │ │   3. Evaluator Agent — 4-criteria scoring:    │
│                                        │ │      Relevance/Completeness/Coherence/Accuracy│
│  Baselines (đối chứng):                │ │                                               │
│   - TF-IDF + Cosine                ✅  │ │  Agents giao tiếp qua Shared State            │
│   - Keyword Exact Matching             │ │  (LangGraph), không P2P                       │
│                                        │ │                                               │
│  Output: Top-K ranked candidates       │ │  Output: S_Interview + scored transcript      │
└────────────────────────────────────────┘ └───────────────────────────────────────────────┘
```

(✅ = đã implement trong Phase 1–2)

---

## 2. DATA FLOW DIAGRAM (DFD)

### 2.1. Luồng Screening (Module 1)

```
[HR] ──upload──> [POST /api/v1/resumes] ──> [Parser Pipeline]
                                                  │  extract → PII removal → clean
                                                  ▼
                                        [resumes + cleaned_text] ──> [SBERT embedder]
                                                  │                        │
                                                  ▼                        ▼
[HR] ──JD──> [POST /api/v1/screening/top-k] ──> [Greedy Matching] <── [Qdrant vector store]
                                                  │
                                                  ▼
                                        [screening_results: S_CV + matched_skills]
                                                  │
                                                  ▼
                                          [HR Dashboard Top-K]
```

**Nguyên tắc bảo mật:** raw CV chứa PII chỉ lưu ở `resumes.raw_text` (phục vụ HR xem lại và audit); mọi input vào embedding/matching đều đi qua `resumes.anonymized_text` / `cleaned_text`.

### 2.2. Luồng Interview (Module 2)

```
[Candidate] ──audio chunk──> [WS /api/v1/interview/stream] ──> [STT service]
                                        │                         │ (RAM only)
                                        │                    purge buffer
                                        │                         ▼
                                        │                    transcript turn
                                        │                         │
                                        │         ┌───────────────┼────────────────┐
                                        │         ▼               ▼                ▼
                                        │   [Inspector]     [Interviewer]    [Evaluator]
                                        │   injection       next question    4-criteria
                                        │   check           generation       scoring
                                        │         │               │                │
                                        │         └───────> Shared State <─────────┘
                                        │                         │
                                        ▼                         ▼
                              [transcripts table]      [evaluations table → S_Interview]
```

### 2.3. Luồng Fusion & Explainability (Tầng 2)

```
[S_CV] + [S_Interview] ──> [fusion.py: S_Final = α·S_CV + β·S_Interview]
                                   │
                                   ▼
                    |Δ| = |S_CV − S_Interview| ≥ 35% ?
                     ├── YES → is_discrepancy_flag → Fallback UI (HR đọc transcript, override)
                     └── NO  → kết quả cuối
                                   │
                                   ▼
                    [EvaluationExplainabilityJSON: điểm thành phần + trích dẫn
                     CV + trích dẫn transcript + căn cứ của Evaluator]
```

---

## 3. ENTITY-RELATIONSHIP DIAGRAM (ERD)

```mermaid
erDiagram
    JOBS ||--o{ SCREENING_RESULTS : "ranked by"
    CANDIDATES ||--o{ RESUMES : "owns"
    RESUMES ||--o{ SCREENING_RESULTS : "scored in"
    CANDIDATES ||--o{ INTERVIEW_SESSIONS : "attends"
    JOBS ||--o{ INTERVIEW_SESSIONS : "for"
    INTERVIEW_SESSIONS ||--o{ TRANSCRIPTS : "contains"
    TRANSCRIPTS ||--o{ EVALUATIONS : "scored by"
    INTERVIEW_SESSIONS ||--o| FUSION_RESULTS : "fused in"
    INTERVIEW_SESSIONS ||--o{ AUDIT_LOGS : "audited in"

    JOBS {
        uuid job_id PK
        text title
        text description
        text required_skills
        float alpha_weight "default 0.5"
        float beta_weight "default 0.5"
        timestamp created_at
    }
    CANDIDATES {
        uuid candidate_id PK
        text full_name
        text email
        text phone
        timestamp created_at
    }
    RESUMES {
        uuid resume_id PK
        uuid candidate_id FK
        uuid job_id FK "nullable: pool CV"
        text original_filename
        text file_format "pdf|docx|txt|csv"
        text raw_text "PII intact (restricted)"
        text anonymized_text
        text cleaned_text
        float sbert_embedding_ref "Qdrant point id"
        timestamp created_at
    }
    SCREENING_RESULTS {
        uuid screening_id PK
        uuid job_id FK
        uuid resume_id FK
        float s_cv_tfidf
        float s_cv_sbert
        float s_cv_greedy
        float s_cv_final "score dung cho fusion"
        json matched_skills "[{cv_skill, jd_skill, sim}]"
        int rank
        timestamp created_at
    }
    INTERVIEW_SESSIONS {
        uuid session_id PK
        uuid candidate_id FK
        uuid job_id FK
        text status "pending|active|completed|flagged"
        text mode "voice|text"
        timestamp started_at
        timestamp ended_at
    }
    TRANSCRIPTS {
        uuid transcript_id PK
        uuid session_id FK
        int turn_index
        text speaker "agent|candidate"
        text content
        boolean injection_flag "Inspector verdict"
        text injection_reason
        timestamp created_at
    }
    EVALUATIONS {
        uuid evaluation_id PK
        uuid transcript_id FK "nullable: per-turn"
        uuid session_id FK
        float relevance
        float completeness
        float coherence
        float accuracy
        float s_interview "weighted turn score → session agg"
        json rationale "Evaluator explanation"
        timestamp created_at
    }
    FUSION_RESULTS {
        uuid fusion_id PK
        uuid session_id FK
        float s_cv
        float s_interview
        float alpha
        float beta
        float s_final
        float delta_pct "|s_cv - s_interview|"
        boolean is_discrepancy_flag "delta >= 35"
        float hr_s_cv "nullable, diem CV do HR sua"
        float hr_s_interview "nullable, diem phong van do HR sua"
        text hr_cv_reason
        text hr_interview_reason
        float hr_override_score "nullable, diem tong tinh lai"
        text hr_override_reason
        timestamp created_at
    }
    AUDIT_LOGS {
        uuid audit_id PK
        uuid session_id FK "nullable"
        text actor "hr|system|agent"
        text action "override|export|view_transcript|..."
        json payload
        timestamp created_at
    }
```

---

## 4. THIẾT KẾ BẢNG — QUYẾT ĐỊNH QUAN TRỌNG

| Quyết định | Lý do |
|---|---|
| `candidates` tách khỏi `resumes` | 1 ứng viên có thể ứng tuyển nhiều JD; PII tập trung 1 bảng để RBAC/audit dễ |
| `resumes.raw_text` vs `anonymized_text`/`cleaned_text` | Raw giữ để HR đối chiếu và audit; pipeline AI chỉ đọc bản ẩn danh (GDPR/Fairness) |
| `sbert_embedding_ref` là point id trong Qdrant | Vector không lưu trong relational DB — Qdrant là store chuyên trách, swap local→cloud qua config |
| `screening_results` giữ 3 điểm (tfidf/sbert/greedy) | Phục vụ ablation & so sánh khoa học (TASK-6.1) mà không phải chạy lại |
| `transcripts.injection_flag` | Inspector Agent ghi verdict vào từng turn — Fallback UI và ablation study đọc từ đây |
| `evaluations` gắn `transcript_id` (turn-level) + `session_id` | Evaluator chấm per-turn, `s_interview` của session = trung bình có trọng số các turn |
| `alpha/beta` ở **cả** `jobs` và `fusion_results` | `jobs` lưu cấu hình HR muốn; `fusion_results` snapshot giá trị thực tế dùng — đảm bảo audit/reproducibility |
| `audit_logs.payload` dạng JSONB | Linh hoạt ghi override trước/sau, ai sửa, lúc nào — phục vụ minh bạch & đối soát |
| KHÔNG có bảng audio | Privacy Guard: audio chỉ tồn tại trong RAM của STT service, purge ngay sau transcribe (TASK-3.2) |

---

## 5. DB MIGRATION

- File DDL: [`backend/app/db/schema.sql`](../backend/app/db/schema.sql) — SQL chuẩn, tương thích SQLite (dev) và PostgreSQL (prod, qua `psycopg`; kiểu `uuid`/`jsonb` dùng tương thích cả hai qua `TEXT`/`JSON` fallback — xem ghi chú trong file).
- Khởi tạo dev DB: `python scripts/init_db.py` → tạo `data/hr_system.db`.
- Hướng nâng cấp: khi sang Postgres, giữ nguyên schema; chỉ đổi connection string + thay `TEXT` → `UUID`, `TEXT` (JSON) → `JSONB` bằng migration `002_postgres_types.sql` (viết ở Phase 4 khi chốt deploy).
