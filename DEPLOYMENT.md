# Triển khai HR System bằng Docker

## Chạy đầy đủ trên máy mới có GPU NVIDIA

Không cần build. Image lấy từ Docker Hub, trọng số lấy từ GitHub Releases và Hugging Face.

Máy cần có Docker với Compose v2.24 trở lên và quyền dùng GPU trong container. Linux cần NVIDIA Container Toolkit, Windows cần Docker Desktop chạy WSL2 và driver NVIDIA. Kiểm tra GPU trước:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

Rồi chạy:

```bash
git clone https://github.com/nphng15/1112_HRSystem.git
cd 1112_HRSystem
docker compose -f infra/compose.full.yaml up -d
docker compose -f infra/compose.full.yaml logs backend | grep "tài khoản admin"   # mật khẩu admin
```

Mở http://localhost:3000. Lần đầu phải tải nhiều GB nên lệnh `up` chờ khá lâu; các lần sau dùng lại dữ liệu đã tải. Xem tiến độ bằng `docker compose -f infra/compose.full.yaml logs -f models ollama-pull`.

| Phần | Cách chạy |
|---|---|
| Xếp hạng CV | ConFit v2 mặc định, có sẵn Greedy + SBERT, Neural Ranker, FSE-GNN-PJF |
| Câu hỏi và chấm điểm | Ollama `qwen3:4b-instruct-2507-q4_K_M` trên GPU |
| Đọc câu hỏi, chép lời | Piper và Whisper `base` trên CPU |
| Điểm độ tự tin | E2 + eGeMAPS trên GPU, chạy sau khi phỏng vấn kết thúc |

Muốn đổi mật khẩu admin ban đầu, cổng hoặc địa chỉ truy cập thì đặt `HR_ADMIN_PASSWORD`, `HTTP_PORT`, `HTTPS_PORT`, `BIND_ADDRESS`, `SITE_ADDRESS` trong `infra/.env`, ý nghĩa như trong `.env.example`. Ứng viên mở trang từ máy khác thì phải có HTTPS mới dùng được camera và micro, xem [Máy chủ trong mạng nội bộ](#máy-chủ-trong-mạng-nội-bộ).

Nếu bước kiểm tra GPU báo lỗi, chạy bản CPU. Bản này không có điểm độ tự tin:

```bash
docker compose -f infra/compose.full.yaml -f infra/compose.cpu.yaml up -d
```

Dữ liệu nằm trong các volume `hrsystem-full_*`, tách với bản chạy từ `docker-compose.yml`. Tài khoản và hồ sơ ở máy cũ không tự chuyển sang; cách sao lưu ở phần [Vận hành](#vận-hành).

## Tự build từ mã nguồn

Cần Docker Engine hoặc Docker Desktop có Compose v2.24 trở lên.

```bash
cd infra
cp .env.example .env        # Windows cmd: copy .env.example .env
docker compose up -d --build
```

Mở http://localhost:3000. API docs ở http://localhost:3000/docs.

Cấu hình mặc định chưa chạy LLM. Xếp hạng CV vẫn dùng được, nhưng **phỏng vấn cần LLM**: không có LLM thì hệ thống báo lỗi và không nhận câu trả lời. Chọn một cấu hình LLM bên dưới.

## Các thành phần

| Service | Vai trò | Dữ liệu lưu lại |
|---|---|---|
| `gateway` | Caddy, cổng duy nhất mở ra ngoài. `/api` vào backend, còn lại vào frontend | `caddy_data`: chứng chỉ |
| `backend` | FastAPI, xếp hạng CV, phỏng vấn, Whisper; chạy CPU | `hr_data`: SQLite, `hf_cache`: model |
| `frontend` | Next.js | không |
| `ollama`, `ollama-pull` | LLM và bước tải model, chỉ bật khi `COMPOSE_PROFILES=llm` | `ollama_models` |

Chỉ chạy **một** container backend: phiên phỏng vấn đang mở nằm trong RAM và dữ liệu nằm trong SQLite. Khởi động lại backend làm mất phiên đang mở; dữ liệu đã lưu vẫn còn.

## Cấu hình theo môi trường

Mọi khác biệt nằm trong `infra/.env`. Sửa xong chạy lại `docker compose up -d`.

### Máy đủ mạnh, chạy Ollama trong container

```ini
COMPOSE_PROFILES=llm
```

Lần đầu Docker tải image Ollama và model `qwen3:4b-instruct-2507-q4_K_M` (vài GB). Theo dõi bằng `docker compose logs -f ollama-pull`.

### Máy cá nhân, dùng Ollama có sẵn

```ini
COMPOSE_PROFILES=
HR_OLLAMA_URL=http://host.docker.internal:11434
```

Trên Linux, Ollama mặc định chỉ nghe `127.0.0.1` nên container không gọi được. Chạy Ollama với `OLLAMA_HOST=0.0.0.0` và chặn cổng 11434 từ bên ngoài bằng tường lửa.

### Máy yếu, dùng LLM qua API

```ini
COMPOSE_PROFILES=
HR_LLM_PROVIDER=gemini
HR_LLM_MODEL=<tên model>
HR_LLM_API_KEY=<khóa>
```

Với `openai` và `openrouter`, điền thêm `HR_LLM_BASE_URL` (`https://api.openai.com/v1` hoặc `https://openrouter.ai/api/v1`). Khi đó nội dung phỏng vấn được gửi tới nhà cung cấp.

### Máy chủ trong mạng nội bộ

```ini
BIND_ADDRESS=0.0.0.0
HTTP_PORT=80
HTTPS_PORT=443
SITE_ADDRESS=192.168.1.10
```

Trình duyệt chỉ cho dùng micro khi trang chạy HTTPS hoặc `localhost`. Với địa chỉ IP, Caddy dùng chứng chỉ nội bộ nên trình duyệt cảnh báo cho tới khi máy khách tin cậy chứng chỉ gốc. Lấy chứng chỉ gốc:

```bash
docker compose cp gateway:/data/caddy/pki/authorities/local/root.crt .
```

### Máy chủ có tên miền

Cấu hình như trên, đặt `SITE_ADDRESS=hr.example.com`. Tên miền phải trỏ về máy chủ, cổng 80 và 443 phải mở. Caddy tự xin và gia hạn chứng chỉ.

> Đặt `HR_ADMIN_PASSWORD` trước lần chạy đầu. Nếu để trống, lấy mật khẩu admin sinh sẵn bằng `docker compose logs backend | grep "tài khoản admin"`. Khi đưa ra Internet phải dùng HTTPS để cookie và link phỏng vấn không bị đọc trộm. Xem [phân quyền](docs/access-control.md).

### Máy chủ có GPU NVIDIA

Cài NVIDIA Container Toolkit, rồi:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

File này chỉ cấp GPU cho Ollama. Backend vẫn chạy CPU.

## Bộ xếp hạng dùng checkpoint

Checkpoint không nằm trong Git hay image. `greedy` chạy được ngay; `neural` và `fsegnn-pjf` cần chép file vào `infra/checkpoints/`:

```
infra/checkpoints/fsegnn_pjf.pt        # HR_RANKER=fsegnn-pjf
infra/checkpoints/ce_doan_seed13/      # HR_RANKER=neural
```

`confit-v2` không cần chép file: lần xếp hạng đầu, backend tải model khoảng 550 MB từ HuggingFace vào `hf_cache` nên cần Internet, và dùng tới khoảng 3 GB RAM.

## Chuyển sang máy khác không cần mã nguồn

Máy đích chỉ cần thư mục `infra/`.

**Qua registry:** đặt `IMAGE_PREFIX` và `IMAGE_TAG` trong `.env`, rồi:

```bash
docker compose build && docker compose push backend frontend   # máy build
docker compose pull && docker compose up -d --no-build         # máy đích
```

**Không có mạng:** SBERT và Whisper đã nằm trong image backend.

```bash
docker save hrsystem/backend hrsystem/frontend caddy:2-alpine | gzip > hrsystem.tar.gz
docker load -i hrsystem.tar.gz && docker compose up -d --no-build
```

Nếu dùng Ollama trong container, lưu thêm image `ollama/ollama` và chép volume `ollama_models`.

Image chỉ chạy trên kiến trúc CPU của máy build. Build trên máy x86 cho máy ARM: `DOCKER_DEFAULT_PLATFORM=linux/arm64 docker compose build`.

## Vận hành

```bash
docker compose ps                   # trạng thái
docker compose logs -f backend      # log
docker compose down                 # dừng, giữ dữ liệu
docker compose down -v              # dừng và XÓA toàn bộ dữ liệu
```

Sao lưu cơ sở dữ liệu khi đang chạy:

```bash
docker compose exec backend python -c "import sqlite3; s=sqlite3.connect('/app/data/hr_system.db'); d=sqlite3.connect('/tmp/backup.db'); s.backup(d); d.close()"
docker compose cp backend:/tmp/backup.db ./hr_backup.db
```

Đăng nhập rồi mở `http://localhost:3000/health` để biết backend đang dùng thành phần nào:

| Kết quả | Ý nghĩa |
|---|---|
| `"llm":"rule"` | Không gọi được LLM nên không chấm được phỏng vấn. Kiểm tra `ollama-pull` đã xong hoặc `HR_OLLAMA_URL` |
| `"embedder":"hashing"` | Không nạp được SBERT, điểm xếp hạng kém chính xác hơn |
| `"stt":"unavailable"` | Không nạp được Whisper, chỉ trả lời được bằng chữ |

Khi đổi `HR_WHISPER_MODEL`, backend tải model mới vào `hf_cache` ở lần dùng đầu nên cần Internet.

## Cập nhật thư viện Python

`infra/constraints.txt` khóa phiên bản để mọi máy build ra cùng bộ thư viện. Khi sửa `requirements.txt`, làm rỗng file này, build lại rồi xuất lại:

```bash
docker compose run --rm --no-deps -T backend pip freeze > constraints.new
```

Bỏ hậu tố `+cpu` ở các dòng torch, rồi thay `constraints.txt` bằng file mới.

## Chạy không dùng Docker

Xem [README.md](README.md).
