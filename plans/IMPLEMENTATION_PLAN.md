# KẾ HOẠCH TRIỂN KHAI CHI TIẾT (IMPLEMENTATION PLAN)
## Đề tài: Xây Dựng Hệ Sinh Thái Tuyển Dụng Thông Minh Dựa Trên Đối Sánh Ngữ Nghĩa Và Kiến Trúc Đa Tác Nhân
**English Title:** Developing a Smart Recruitment Ecosystem Based on Semantic Matching and Multi-Agent Architecture  
**Cán bộ hướng dẫn:** ThS. Đỗ Duy Thanh  
**Sinh viên thực hiện:** Trần Nam Phong (23521172) & Tri An Nguyễn  
**Thời gian thực hiện:** Từ 09/2026 đến 12/2026 (16 tuần / 6 giai đoạn)

---

## I. TỔNG QUAN HỆ THỐNG VÀ KIẾN TRÚC CỐT LÕI

Hệ thống được thiết kế theo kiến trúc 3 Module chuyên biệt kết hợp tầng Backend FastAPI và Frontend ReactJS/Next.js:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                FRONTEND WEB APPLICATION                                │
│   ┌────────────────────────────────────────┐  ┌────────────────────────────────────┐   │
│   │   HR Dashboard (Top-K, Fusion, Trap)   │  │ Candidate Room (Voice/Text I/O)    │   │
│   └────────────────────────────────────────┘  └────────────────────────────────────┘   │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │ REST API / SSE / WebSocket
┌───────────────────────────────────────────▼────────────────────────────────────────────┐
│                                BACKEND API & DATA FUSION                               │
│  - Weighted Fusion: S_Final = α * S_CV + β * S_Interview (α + β = 1)                   │
│  - Discrepancy Trap: |S_CV - S_Interview| >= 35% -> Warning Flag & Fallback UI           │
│  - JSON Explainability Generator (Bản diễn giải minh bạch, loại bỏ "hộp đen")        │
└──────────────────────────────┬──────────────────────────┬──────────────────────────────┘
                               │                          │
┌──────────────────────────────▼─────────────┐  ┌─────────▼──────────────────────────────┐
│  MODULE 1: SEMANTIC MATCHING               │  │ MODULE 2: MULTI-AGENT INTERVIEW & AUDIO│
│  - PII Removal (GDPR/Fairness)             │  │ - Faster-Whisper / WhisperX STT        │
│  - Preprocessing: Clean, Stopwords, Lemma  │  │ - Buffer Auto-Purge (Privacy Guard)    │
│  - SBERT (all-MiniLM-L6-v2) Embeddings     │  │ - LangChain/LangGraph Multi-Agent Core:│
│  - Cosine + Greedy One-to-One Matching     │  │   * Interviewer Agent (Dynamic Qs)     │
│  - Baseline: TF-IDF + Cosine / Keyword     │  │   * Inspector Agent (Anti-Prompt Inj)  │
│  - Output: Top-K Ranked Candidates         │  │   * Evaluator Agent (4-Criteria Score) │
└────────────────────────────────────────────┘  └────────────────────────────────────────┘
```

---

## II. LỘ TRÌNH THỰC HIỆN THEO GIAI ĐOẠN (16 TUẦN)

| Giai đoạn | Thời gian | Trọng tâm công việc | Đầu ra mong đợi (Deliverables) |
|---|---|---|---|
| **Giai đoạn 1** | Tuần 1 - 2 | Khảo sát thị trường, thiết kế kiến trúc hệ thống, thu thập & chuẩn hóa Dataset. | Document kiến trúc, sơ đồ Data Pipeline, ERD Database, Dataset Kaggle sẵn sàng. |
| **Giai đoạn 2** | Tuần 3 - 5 | Phát triển Module 1: Preprocessing, PII Removal, SBERT Matching, Greedy Matching & TF-IDF Baseline. | Module 1 API complete, Baseline TF-IDF runner, Top-K matching function. |
| **Giai đoạn 3** | Tuần 6 - 8 | Phát triển Module 2: Real-time Audio STT (Faster-Whisper), Privacy Buffer Purge & Multi-Agent Core (Interviewer, Inspector, Evaluator). | Audio Stream STT Pipeline, 3 System Prompts, LangChain/LangGraph Core, Anti-Prompt Injection verified. |
| **Giai đoạn 4** | Tuần 9 - 10 | Backend API (FastAPI), Thuật toán Dung hợp điểm có trọng số (Weighted Fusion), Bẫy lệch pha ($\ge 35\%$), Cấu trúc JSON giải trình. | RESTful API Backend hoàn chỉnh, Database sync, Logic Bẫy lệch pha & JSON Explainability complete. |
| **Giai đoạn 5** | Tuần 11 - 12 | Frontend Web App (Next.js/ReactJS): HR Dashboard, Virtual Interview Room, Fallback UI cho HR ghi đè. | Web App End-to-End hoàn chỉnh, kết nối API mượt mà, Fallback UI override thành công. |
| **Giai đoạn 6** | Tuần 13 - 16 | Scientific Evaluation (Precision@10, Recall@10), Ablation Study (Inspector Agent), Viết báo cáo & đóng gói. | Quyển báo cáo Khóa luận tốt nghiệp, Bảng số liệu thực nghiệm, Slide bảo vệ & Source Code Dockerized. |

---

## III. MA TRẬN CÔNG VIỆC CHI TIẾT (DETAILED TASK MATRIX)

### 1. Giai đoạn 1: Survey, Architecture Design & Data Preparation (Tuần 1 - Tuần 2)

#### `TASK-1.1`: Literature Review & Survey
- **Phụ trách:** @Tri An Nguyễn & @Trần Nam Phong
- **Nội dung chi tiết:**
  - Tổng quan nghiên cứu về AI Hiring với LLM, Multi-Agent Frameworks cho Resume Screening & Interviewing.
  - Phân tích các hạn chế của Keyword-based ATS hiện nay (thiếu khả năng nhận diện transferable skills).
  - Khảo sát các tiêu chuẩn đạo đức (GDPR, AI Ethics, Fairness, Anti-Bias) trong AI Tuyển dụng.
- **Đầu ra:** Chương 1 & Chương 2 nháp cho quyển báo cáo.

#### `TASK-1.2`: System Architecture & Database Design
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Thiết kế sơ đồ kiến trúc 3 tầng: Core AI Modules, Backend FastAPI, Frontend ReactJS/Next.js.
  - Thiết kế Data Flow Diagram (DFD) và Entity-Relationship Diagram (ERD) cho CSDL (Candidates, Jobs, Resumes, Interview Sessions, Transcripts, Scores, Audit Logs).
- **Đầu ra:** Diagram & Schema file (`docs/architecture.md`, DB Migration Scripts).

#### `TASK-1.3`: Dataset Exploration & Preprocessing Pipeline Setup
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Thu thập tập dữ liệu Kaggle: *Resume Dataset* & *Data Science Job Posting*.
  - Xây dựng cấu trúc lưu trữ dữ liệu tại `data/kaggel datasets/`.
  - Viết script EDA (Exploratory Data Analysis) phân tích phân bố kỹ năng, độ dài văn bản, định dạng hồ sơ.
- **Đầu ra:** Dataset cleaned & Script EDA tại `data/gendata.py` / `data/scripts/`.

---

### 2. Giai đoạn 2: Module 1 — Semantic Resume Matching & Baseline (Tuần 3 - Tuần 5)

#### `TASK-2.1`: Text Extraction & Preprocessing Module
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Xây dựng parser hỗ trợ PDF, DOCX, TXT (`backend/app/parser/`).
  - Thực hiện chuẩn hóa văn bản: Chuyển lowercase, loại bỏ ký tự đặc biệt, loại bỏ stop-words, thực hiện lemmatization (NLTK/SpaCy).
- **Đầu ra:** Schema `ParsedChunk` & Module `backend/app/parser/text_cleaner.py`.

#### `TASK-2.2`: PII Removal & Anonymization Engine
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Xây dựng module ẩn danh hóa thông tin cá nhân (PII Removal) tuân thủ GDPR/Fairness.
  - Loại bỏ các trường định danh: Họ tên, Email, Số điện thoại, Địa chỉ, Ngày sinh, Giới tính, Trường đại học (nếu có yêu cầu anti-bias).
- **Đầu ra:** Module `backend/app/parser/pii_remover.py` cùng bộ Unit Test kiểm chứng.

#### `TASK-2.3`: SBERT Vector Embedding & Cosine Similarity Engine
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Tích hợp mô hình `Sentence-BERT` (`all-MiniLM-L6-v2` hoặc `bge-m3`) để tạo vector nhúng dày đặc (dense vector embeddings) cho hồ sơ và bản mô tả công việc (JD).
  - Tính toán độ tương đồng toán học qua Cosine Similarity.
- **Đầu ra:** Module `backend/app/rag/embedder.py` & API endpoint tính điểm vector.

#### `TASK-2.4`: Greedy One-to-One Matching Algorithm for Skill Transferability
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Cài đặt thuật toán ghép cặp tối ưu Greedy One-to-One Matching kết hợp Matrix Cosine Similarity giữa danh sách kỹ năng ứng viên và yêu cầu JD.
  - Nhận diện các kỹ năng tương đương / chuyển đổi (transferable skills, e.g., MapReduce/Hadoop ↔ Data Analyst).
  - Xây dựng hàm ranking xuất danh sách **Top-K ứng viên** có độ tương đồng cao nhất.
- **Đầu ra:** Module `backend/app/rag/greedy_matching.py` xuất ra danh sách Top-K.

#### `TASK-2.5`: Baseline Model Development (TF-IDF & Keyword Matching)
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Xây dựng pipeline đối chứng 1: TF-IDF + Cosine Similarity.
  - Xây dựng pipeline đối chứng 2: Keyword Exact Matching truyền thống.
  - Đóng gói pipeline sẵn sàng cho khâu Scientific Evaluation ở Giai đoạn 6.
- **Đầu ra:** Module `backend/app/rag/baseline_matching.py`.

---

### 3. Giai đoạn 3: Module 2 — Audio Pipeline & Multi-Agent Interview Core (Tuần 6 - Tuần 8)

#### `TASK-3.1`: Real-time Speech-to-Text (STT) Pipeline with Faster-Whisper
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Tích hợp mô hình `Faster-Whisper` / `WhisperX` xử lý nhận dạng giọng nói sang văn bản theo thời gian thực (Low latency STT).
  - Hỗ trợ xử lý luồng âm thanh từ Candidate Room.
- **Đầu ra:** Service `backend/app/inference/stt_service.py` xử lý audio chunk thành text transcript.

#### `TASK-3.2`: Privacy Guard & Audio Buffer Auto-Purge
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Cài đặt cơ chế tự động xóa sạch (auto-purge) buffer âm thanh ngay sau khi hoàn tất chép lời.
  - Đảm bảo tuân thủ quyền riêng tư: **Không lưu trữ bất kỳ file audio nào trên ổ cứng/database**.
- **Đầu ra:** Memory-only audio handler kèm Security Audit Test.

#### `TASK-3.3`: Multi-Agent System Prompt Architecture & LangChain/LangGraph Core
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Thiết kế kiến trúc Đa tác nhân (Multi-Agent Architecture) sử dụng LangChain / LangGraph gồm 3 Agents:
    1. **Interviewer Agent**: Truy xuất bộ nhớ ngữ cảnh (CV + JD), sinh câu hỏi phỏng vấn chuyên môn động theo thời gian thực.
    2. **Inspector Agent**: Chạy ngầm real-time, kiểm duyệt transcript, ngăn chặn Prompt Injection, thao túng hệ thống, trả lời lảng tránh hoặc gian lận.
    3. **Evaluator / Reviewer Agent**: Chấm điểm từng câu trả lời theo 4 tiêu chí chuẩn hóa: Độ liên quan (Relevance), Tính đầy đủ (Completeness), Tính mạch lạc (Coherence), Độ chính xác (Accuracy).
- **Đầu ra:** `backend/app/agents/interviewer.py`, `inspector.py`, `evaluator.py`, `graph.py`.

#### `TASK-3.4`: Anti-Prompt Injection & Dialogue Flow Testing
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Xây dựng bộ testcase Prompt Injection (System override, jailbreak text, prompt leak, off-topic evasion).
  - Kiểm thử khả năng bắt lỗi và chặn đứng gian lận của **Inspector Agent**.
- **Đầu ra:** Bộ Test Suite Anti-Prompt Injection và Báo cáo tỷ lệ chặn.

---

### 4. Giai đoạn 4: Backend API, Data Fusion & Explainability (Tuần 9 - Tuần 10)

#### `TASK-4.1`: RESTful Backend API (FastAPI) Implementation
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Xây dựng hệ thống API RESTful toàn diện với FastAPI:
    - Endpoints Quản lý JD, Upload & Parse CV (`/api/v1/resumes`).
    - Endpoints Module 1 Screening & Ranking (`/api/v1/screening/top-k`).
    - Endpoints Session Phỏng vấn Virtual Room & STT Stream (`/api/v1/interview/stream`).
    - Endpoints Dashboard HR & Results (`/api/v1/evaluations`).
- **Đầu ra:** Backend FastAPI tích hợp hoàn chỉnh tại `backend/app/main.py` & `backend/app/api/`.

#### `TASK-4.2`: Weighted Data Fusion Algorithm Engine
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Cài đặt công thức dung hợp điểm số có trọng số:
    $$S_{\text{Final}} = \alpha \cdot S_{\text{CV}} + \beta \cdot S_{\text{Interview}} \quad \text{với } \alpha + \beta = 1, \; 0 \le \alpha, \beta \le 1$$
  - Cho phép HR cấu hình linh hoạt hệ số $\alpha, \beta$ theo đặc thù từng vị trí tuyển dụng.
- **Đầu ra:** Module `backend/app/rag/fusion.py`.

#### `TASK-4.3`: Discrepancy Trap (Cơ chế Bẫy Lệch Pha $\ge 35\%$)
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Cài đặt logic kiểm tra độ chênh lệch điểm số chuẩn hóa:
    $$\Delta = |S_{\text{CV}} - S_{\text{Interview}}| \ge 35\%$$
  - Khi vượt ngưỡng $35\%$, tự động kích hoạt cờ cảnh báo (`is_discrepancy_flag = True`) và chuyển trạng thái sang chế độ **Fallback UI** cho HR can thiệp.
- **Đầu ra:** Discrepancy Detector Logic & Warning Trigger API.

#### `TASK-4.4`: JSON Explainability & Audit Trail Engine
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Xây dựng cấu trúc xuất dữ liệu JSON giải trình chi tiết (Explainable Output Schema).
  - Bao gồm: Điểm thành phần từng tiêu chí, trích dẫn bằng chứng từ CV, trích dẫn đoạn transcript phỏng vấn tương ứng, căn cứ chấm điểm của Evaluator Agent.
  - Loại bỏ tính "hộp đen" (Black-box AI), đảm bảo minh bạch tuyệt đối.
- **Đầu ra:** Pydantic Schema `EvaluationExplainabilityJSON`.

---

### 5. Giai đoạn 5: Frontend Web Application & Fallback UI (Tuần 11 - Tuần 12)

#### `TASK-5.1`: Candidate Virtual Interview Room Interface
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Xây dựng giao diện Phòng phỏng vấn ảo cho ứng viên (Next.js/ReactJS).
  - Tích hợp Web Audio API bắt giọng nói real-time, giao diện tương tác câu hỏi từ Interviewer Agent.
- **Đầu ra:** Page `frontend/app/interview/[session_id]/page.tsx`.

#### `TASK-5.2`: HR Management Dashboard & Config Panel
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Giao diện Dashboard dành cho HR: Xem danh sách Top-K ứng viên, biểu đồ phân tích điểm $S_{\text{CV}}, S_{\text{Interview}}, S_{\text{Final}}$.
  - Panel cấu hình trọng số $\alpha, \beta$ động.
  - Hiển thị Cảnh báo Bẫy lệch pha đỏ (`DISCREPANCY ALERT`) khi $\Delta \ge 35\%$.
- **Đầu ra:** Page `frontend/app/dashboard/page.tsx`.

#### `TASK-5.3`: Human-in-the-Loop Fallback UI (HR Transcript Reader & Score Override)
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Giao diện Fallback UI cho phép HR xem toàn bộ transcript phỏng vấn kèm đánh giá của Inspector Agent.
  - Chức năng cho phép HR ghi đè điểm số AI (`Manual Score Override`) và lưu nhật ký thay đổi (`Audit Log`).
- **Đầu ra:** Fallback Modal & Override Component trong HR Dashboard.

#### `TASK-5.4`: End-to-End API Integration & User Experience Optimization
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Kết nối toàn bộ Backend API với Frontend UI.
  - Tối ưu hóa UI/UX: Loading states, WebSocket/SSE connection status, error alerts, responsive layout.
- **Đầu ra:** Web App vận hành End-to-End không lỗi.

---

### 6. Giai đoạn 6: Scientific Evaluation, Thesis Writing & Packaging (Tuần 13 - Tuần 16)

#### `TASK-6.1`: Baseline Comparison Experiments (SBERT vs. TF-IDF vs. Keyword)
- **Phụ trách:** @Tri An Nguyễn
- **Nội dung chi tiết:**
  - Thực hiện chạy thử nghiệm trên tập dữ liệu Kaggle (*Resume Dataset* & *Data Science Job Posting*).
  - Tính toán và so sánh các chỉ số hiệu năng: **Precision@10**, **Recall@10**, **F1-Score**, **MAP**.
  - Trích xuất bảng số liệu và biểu đồ so sánh.
- **Đầu ra:** Tập số liệu thực nghiệm & file đồ thị kết quả (`eval/results/baseline_comparison.csv`).

#### `TASK-6.2`: Anti-Fraud & Prompt Injection Ablation Study
- **Phụ trách:** @Tri An Nguyễn & @Trần Nam Phong
- **Nội dung chi tiết:**
  - Tiến hành thử nghiệm Ablation Study: Bật vs. Tắt **Inspector Agent**.
  - Đánh giá tỷ lệ phát hiện và ngăn chặn thành công các hành vi thao túng/gian lận/Prompt Injection.
- **Đầu ra:** Bảng kết quả Ablation Study và báo cáo hiệu quả độc lập của Inspector Agent.

#### `TASK-6.3`: Comprehensive Error Analysis
- **Phụ trách:** @Tri An Nguyễn & @Trần Nam Phong
- **Nội dung chi tiết:**
  - Phân tích các trường hợp thất bại (Edge cases, False Positives, False Negatives).
  - Xác định các hạn chế tồn tại của hệ thống và đề xuất hướng phát triển tương lai.
- **Đầu ra:** Chương Phân tích lỗi (Error Analysis) trong quyển báo cáo.

#### `TASK-6.4`: Thesis Writing & Presentation Preparation
- **Phụ trách:** @Tri An Nguyễn & @Trần Nam Phong
- **Nội dung chi tiết:**
  - Hoàn thiện toàn văn Quyển báo cáo Khóa luận Tốt nghiệp theo đúng chuẩn trình bày của Trường Đại học Công nghệ Thông tin (UIT - ĐHQG-HCM).
  - Thiết kế Slide báo cáo bảo vệ khóa luận (sử dụng template UIT).
- **Đầu ra:** File PDF quyển Khóa luận Tốt nghiệp hoàn chỉnh & Slide thuyết trình.

#### `TASK-6.5`: System Optimization & MLOps Docker Packaging
- **Phụ trách:** @Trần Nam Phong
- **Nội dung chi tiết:**
  - Đóng gói toàn bộ hệ thống bằng Docker Compose (`infra/docker-compose.yml`): FastAPI Backend, Next.js Frontend, Faster-Whisper, Qdrant Vector DB.
  - Viết tài liệu hướng dẫn cài đặt và triển khai chi tiết (`README.md` & `DEPLOYMENT.md`).
- **Đầu ra:** Docker Image & Lệnh triển khai 1-click (`docker compose up --build`).

---

## IV. BẢNG PHÂN CÔNG TRÁCH NHIỆM (RACI MATRIX)

- **R (Responsible):** Người thực thi trực tiếp.
- **A (Accountable):** Người chịu trách nhiệm nghiệm thu cuối cùng.
- **C (Consulted):** Người đóng góp ý kiến, tham vấn kỹ thuật.
- **I (Informed):** Người nhận thông báo tiến độ.

| Task ID | Tên công việc | Tri An Nguyễn | Trần Nam Phong | ThS. Đỗ Duy Thanh (GVHD) |
|---|---|---|---|---|
| `TASK-1.1` | Literature Review & Survey | **R / A** | **R** | C / I |
| `TASK-1.2` | System Architecture & ERD | C | **R / A** | C / I |
| `TASK-1.3` | Dataset Exploration & Preprocessing | **R / A** | C | I |
| `TASK-2.1` | Text Clean & Preprocessing | **R / A** | C | I |
| `TASK-2.2` | PII Removal (GDPR) | **R / A** | C | C |
| `TASK-2.3` | SBERT Embedding & Cosine Sim | **R / A** | C | I |
| `TASK-2.4` | Greedy Matching (Transferable Skills) | **R / A** | C | C |
| `TASK-2.5` | TF-IDF & Keyword Baseline | **R / A** | I | I |
| `TASK-3.1` | Real-time Faster-Whisper STT | C | **R / A** | I |
| `TASK-3.2` | Privacy Guard Audio Buffer Purge | C | **R / A** | C |
| `TASK-3.3` | LangChain Multi-Agent Core (3 Agents)| **R / A** | C | C |
| `TASK-3.4` | Anti-Prompt Injection Testing | **R / A** | **R** | I |
| `TASK-4.1` | RESTful FastAPI Backend API | C | **R / A** | I |
| `TASK-4.2` | Weighted Data Fusion Algorithm | C | **R / A** | C |
| `TASK-4.3` | Discrepancy Trap Logic ($\ge 35\%$) | C | **R / A** | C |
| `TASK-4.4` | JSON Explainability Generator | C | **R / A** | C |
| `TASK-5.1` | Candidate Virtual Interview Room UI | I | **R / A** | I |
| `TASK-5.2` | HR Dashboard & Weighted Fusion UI | I | **R / A** | I |
| `TASK-5.3` | Fallback UI & Score Override | I | **R / A** | C |
| `TASK-5.4` | E2E Integration & UX Polish | C | **R / A** | I |
| `TASK-6.1` | Baseline Scientific Evaluation | **R / A** | **R** | C |
| `TASK-6.2` | Ablation Study (Inspector Agent) | **R / A** | **R** | C |
| `TASK-6.3` | Error Analysis Report | **R / A** | **R / A** | C |
| `TASK-6.4` | Thesis Writing & Slide UIT | **R / A** | **R / A** | A |
| `TASK-6.5` | Docker Packaging & Deployment | C | **R / A** | I |

---

## V. ĐÁNH GIÁ RỦI RO VÀ GIẢI PHÁP DỰ PHÒNG (RISK MANAGEMENT)

1. **Rủi ro độ trễ nhận dạng giọng nói STT cao (High Audio Latency):**
   - *Giải pháp:* Sử dụng `Faster-Whisper` bản nexe/quantized (INT8/FP16) kết hợp VAD (Voice Activity Detection) để chỉ chuyển văn bản khi ứng viên ngắt câu.
2. **Rủi ro Agent sinh phản hồi chậm hoặc bị lặp câu (Hallucination/Loop):**
   - *Giải pháp:* Giới hạn `max_tokens` của LLM, thiết lập guardrails bằng Pydantic Structured Output cho Evaluator Agent, và cài đặt cờ `visited` trong LangGraph.
3. **Rủi ro lệch pha quá lớn giữa CV và Phỏng vấn:**
   - *Giải pháp:* Cơ chế **Bẫy lệch pha 35%** sẽ tự động gắn cờ cảnh báo để HR xem toàn văn bản transcript phỏng vấn và chủ động ghi đè điểm qua Fallback UI.
4. **Rủi ro rò rỉ dữ liệu cá nhân (PII):**
   - *Giải pháp:* Mọi CV khi tải lên hệ thống bắt buộc phải đi qua pipeline PII Removal trước khi đưa vào mô hình nhúng SBERT và Vector Database.
