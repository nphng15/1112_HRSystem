# HR System — Frontend (Next.js)

Giao diện cho Smart Recruitment Ecosystem — theo mockup dark-theme.

## Stack
- Next.js 14 (App Router) + React 18 + TypeScript
- Tailwind CSS (custom palette `ink/panel/edge/accent/cyan`)
- Recharts (dự trữ cho biểu đồ dashboard)
- Web Audio API (MediaRecorder) cho voice answer

## Chạy

```bash
# backend trước (port 8000)
cd .. && uvicorn backend.app.main:app --port 8000

# frontend (port 3000)
npm install
npm run dev          # http://localhost:3000
```

`/api/*` được rewrite sang `NEXT_PUBLIC_API_URL` (`.env.local`) — FE gọi same-origin, không CORS.

## Trang

| Route | Chức năng |
|---|---|
| `/` | HR Dashboard — KPI, session list, ScoreBar, Δ ALERT |
| `/jobs` | Tạo JD, upload CV (PII→clean), run screening Top-K |
| `/interviews` | List phiên + modal Start Interview |
| `/interviews/[id]` | **Virtual Interview Room** — chat bubbles (agent/candidate), mic, flag đỏ, progress Q |
| `/interviews/[id]/report` | Fusion score + HR override + Explainability + transcript + audit |

## Ghi chú
- Voice answer dùng MediaRecorder → `POST /interview/{id}/audio`; nếu STT offline → báo fallback text.
- Session state phỏng vấn giữ trong RAM backend — restart BE sẽ mất phiên đang mở.
- `GET /health` hiển thị dot trạng thái + backend embedder/llm/stt ở sidebar.
