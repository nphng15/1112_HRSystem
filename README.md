# HƯỚNG DẪN MỞ PROJECT — HR System (Smart Recruitment)

Mở được end-to-end trong **3 lệnh** (backend + frontend + ollama).

> **Chạy bằng Docker trên máy mới:** `docker compose -f infra/compose.full.yaml up -d`, rồi mở http://localhost:3000. Yêu cầu và cách lấy mật khẩu: [DEPLOYMENT.md](DEPLOYMENT.md).

---

## ⚙️ Yêu cầu trước (chỉ làm 1 lần)

| Thứ | Kiểm tra | Nếu thiếu |
|---|---|---|
| Python ≥3.11 | `python --version` | tải python.org |
| Node ≥18 | `node --version` | tải nodejs.org |
| Ollama | `ollama --version` | tải ollama.com |
| Git | `git --version` | — |

### 1. Cài dependencies Python
```bash
cd D:\hc\KhoaLuan\HRSystem
pip install -r requirements.txt
python scripts\init_db.py        # tạo DB SQLite (9 bảng)
```

### 2. Nạp model Ollama (1 lần, ~2,5GB)
```bash
ollama serve                     # để chạy nền (terminal riêng)
ollama pull qwen3:4b-instruct-2507-q4_K_M
```

### 3. Cài dependencies Frontend
```bash
cd frontend
npm install
```

---

## 🚀 Chạy project (mỗi lần mở)

Cần **3 terminal** (hoặc 3 tab trong Windows Terminal / VS Code).

### Terminal 1 — Ollama (LLM cho multi-agent)
```bash
ollama serve
```
> Giữ chạy. Nếu không cần interview thật (chỉ test API/FE), có thể bỏ. Không có LLM thì hệ thống báo lỗi khi ứng viên gửi câu trả lời.

### Terminal 2 — Backend FastAPI
```bash
cd D:\hc\KhoaLuan\HRSystem
uvicorn backend.app.main:app --port 8000
```
- API: http://localhost:8000
- Swagger docs: http://localhost:8000/docs
- Health: http://localhost:8000/health → `{"ok":true,...}` (cần đăng nhập)

Lần chạy đầu, backend tạo tài khoản `admin` và in mật khẩu ra terminal một lần (hoặc đặt trước bằng biến `HR_ADMIN_PASSWORD`). Đăng nhập ở http://localhost:3000, tạo tài khoản HR trong trang **Tài khoản**. Ứng viên vào phỏng vấn bằng link riêng, HR sao chép ở trang **Interviews**. Chi tiết: [docs/access-control.md](docs/access-control.md).

### Terminal 3 — Frontend Next.js
```bash
cd D:\hc\KhoaLuan\HRSystem\frontend
npm run dev
```
- App: http://localhost:3000
- FE gọi `/api/*` → tự rewrite sang `:8000` (không cần CORS config)

---

## ✅ Kiểm tra nhanh

Mở trình duyệt:

| Chỗ | Đúng khi |
|---|---|
| http://localhost:3000/health (sau khi đăng nhập) | `{"ok":true,"embedder":"sbert","llm":"ollama","stt":"faster-whisper"}` |
| http://localhost:3000 | trang Tổng quan hiện, menu không báo "Máy chủ không phản hồi" |
| `/jobs` | tạo vị trí, thêm CV, bấm **Xếp hạng** ra bảng điểm |
| `/interviews` → Tạo phiên phỏng vấn | chọn job + candidate → có link riêng để gửi ứng viên |
| `/test` | chọn bước → **Chạy thử** báo "Chạy xong" kèm JSON |
| `/status` | latency từng service + counts DB |
| `/settings` | đổi LLM provider (ollama/openai/lmstudio/gemini) |

---

## 📁 Dữ liệu sẵn có (để demo ngay)

- **228 CV `.docx`** ở `kaggel datasets/irl resume/Resumes/` — upload bulk ở `/jobs` → Bulk Upload
- **DB** `data/hr_system.db` đã có jobs + screening cũ (nếu muốn sạch: `python scripts\init_db.py` rồi xóa file .db trước)

---

## 🆘 Lỗi thường gặp & cách sửa

| Triệu chứng | Nguyên nhân | Cách sửa |
|---|---|---|
| Sidebar `API offline` đỏ | backend chưa chạy | `uvicorn backend.app.main:app --port 8000` |
| Sidebar `API offline` đỏ (backend 200) | FE proxy lỗi | kiểm tra `.env.local` `NEXT_PUBLIC_API_URL=http://localhost:8000` |
| `llm=rule` thay vì `ollama` | Ollama chưa chạy / model chưa pull | `ollama serve` + `ollama pull qwen3:4b-instruct-2507-q4_K_M` |
| `stt=unavailable` | faster-whisper thiếu | `pip install faster-whisper` (voice vẫn text được) |
| `embedder=hashing` | sentence-transformers chưa cài | `pip install sentence-transformers` |
| Upload CV 415 | định dạng không hỗ trợ | chỉ `.pdf/.docx/.txt` (`.doc` legacy không) |
| Screening trả rỗng | chưa upload CV cho job | upload trước rồi Run Screening |
| Port 3000/8000 bận | process cũ chưa tắt | `taskkill //PID <pid> //F` (tìm `netstat -ano` trên cổng) |
| Build FE lỗi EPERM `.next` | `.next` bị khóa bởi dev server đang chạy | tắt `npm run dev` trước, hoặc `rm -rf .next` rồi build |

---

## 🐳 Chạy bằng Docker (thay cho 3 terminal)

```bash
cd infra
cp .env.example .env               # Windows cmd: copy .env.example .env
docker compose up -d --build       # mở http://localhost:3000
```

Cấu hình cho máy chủ, HTTPS, GPU, LLM qua API và máy không có mạng: [`DEPLOYMENT.md`](DEPLOYMENT.md)

---

## 📌 Các lệnh hữu ích khác

```bash
# chạy toàn bộ test (61 test)
python -m pytest tests/ -q

# smoke Module 2 với LLM thật
python scripts/smoke_module2_llm.py

# eval Module 1 trên 228 CV
python scripts/eval_irl_resumes.py

# validation s_cv vs baseline
python scripts/validate_scv.py

# câu chèn lệnh có làm tăng điểm không, cần LLM thật
python eval/run_ablation_inspector.py
```

---

**Mở xong** → vào **Xếp hạng CV** tạo vị trí → thêm CV → bấm **Xếp hạng** → vào **Phỏng vấn** tạo phiên, gửi link cho ứng viên → ứng viên trả lời xong thì mở **Báo cáo**.
