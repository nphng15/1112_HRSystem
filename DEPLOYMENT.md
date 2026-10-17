# DEPLOYMENT — Smart Recruitment Ecosystem

## Yêu cầu
- Docker Desktop ≥ 4.x (Windows/Mac/Linux)
- 4GB RAM trống (SBERT model ~500MB + faster-whisper ~1GB + Ollama model ~2GB)
- (Optional) Ollama đã cài host — hoặc dùng profile `llm` trong compose

## Chạy nhanh — Docker Compose

```bash
cd infra
docker compose up --build          # backend :8000 + frontend :3000
```

- FE: http://localhost:3000
- API: http://localhost:8000/docs
- DB SQLite persist trong volume `hr_data`

### Chạy kèm Ollama SLM trong compose

```bash
docker compose --profile llm up -d ollama    # container ollama
docker exec hr-ollama ollama pull qwen2.5:3b # nạp model (1.9GB)
docker compose up --build
```

Nếu Ollama chạy trên host (ngoài container): giữ mặc định `OLLAMA_HOST=http://localhost:11434` — backend gọi host qua `host.docker.internal` (đã map sẵn trên Windows/Mac). Trên Linux thêm `extra_hosts: ["host.docker.internal:host-gateway"]` vào service backend.

## Chạy tay (dev, không docker)

```bash
# 1. deps
pip install -r requirements.txt
python scripts/init_db.py

# 2. Ollama (terminal riêng)
ollama serve
ollama pull qwen2.5:3b

# 3. backend
uvicorn backend.app.main:app --port 8000 --reload

# 4. frontend
cd frontend && npm install && npm run dev
```

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `HR_DB_PATH` | `data/hr_system.db` | đường DB SQLite |
| `HR_CORS_ORIGINS` | `http://localhost:3000` | CORS origins |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama endpoint |
| `HR_OLLAMA_MODEL` | `qwen2.5:3b` | model SLM |
| `HR_WHISPER_MODEL` | `base` | faster-whisper size |
| `HR_EMBED_MODEL` | `all-MiniLM-L6-v2` | SBERT model |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | FE → BE |

## Kiểm tra sau deploy

```bash
curl http://localhost:8000/health
# {"ok":true,"embedder":"sbert","llm":"ollama","stt":"faster-whisper","db":"..."}
```

- `embedder="hashing"` → SBERT chưa tải (offline first-run) — vẫn chạy, điểm thấp hơn.
- `llm="rule"` → Ollama offline — interviewer/inspector/evaluator fallback rule.
- `stt="unavailable"` → faster-whisper/model chưa sẵn — voice bị 501, text vẫn dùng được.

## Troubleshooting

| Lỗi | Nguyên nhân | Fix |
|---|---|---|
| backend crash lúc start | `data/` thiếu quyền ghi | `docker volume rm` + rebuild |
| FE không gọi được API | `NEXT_PUBLIC_API_URL` sai | sửa trong compose → rebuild |
| Ollama `rule` mãi | model chưa pull | `ollama pull qwen2.5:3b` |
| STT 501 | faster-whisper thiếu | `pip install faster-whisper` hoặc voice→text fallback |
| upload docx fail | python-docx thiếu system lib | Dockerfile đã có build-essential |
