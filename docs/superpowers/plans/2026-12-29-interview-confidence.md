# Interview confidence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ghi video từng lượt và hiển thị đánh giá độ tự tin thử nghiệm của Inspector.

**Architecture:** Next.js gửi một clip đến FastAPI. STT cung cấp transcript cho _process_answer; một worker riêng ghi kết quả vào SQLite theo session_id và transcript_id.

**Tech Stack:** MediaRecorder, FastAPI, SQLite, FFmpeg, openSMILE, PyTorch, PEFT.

**Spec:** docs/superpowers/specs/2026-12-29-interview-confidence-design.md

## Global Constraints

Demo nội bộ, localhost/HTTPS, tự nguyện, tối đa 180 giây và 50 MiB. Giữ nguyên chế độ chữ và audio. Không lưu media video vào DB. Không dùng điểm này để tuyển chọn, tính điểm tổng hoặc báo gian lận. Chỉ push source lên feature/interview-confidence.

## Review Focus

1. Thiếu model hoặc CUDA: vẫn nhận câu trả lời.
2. Video không có âm thanh hoặc khai sai thời lượng: từ chối và dọn tệp.
3. Hàng đợi đầy, worker treo hoặc restart: chuyển unavailable, xóa tệp.
4. Trả kết quả muộn: gắn đúng lượt, đúng phiên.
5. Từ chối quyền hoặc rời trang khi chờ camera: dừng mọi track, không gửi.

### Task 1: Suy luận độc lập

- [ ] Viết tests/test_confidence.py: test_threshold: assert fuse(1, 2) == 1.5; test_missing_assets: assert available() is False khi thiếu cấu hình. Chạy python -m pytest tests/test_confidence.py, xác nhận thiếu module.
- [ ] Tạo backend/app/inference/confidence.py với available() -> bool, fuse(e2: int, audio: int) -> float và score(path: str, transcript: str) -> float. Dùng 32 khung, rubric, adapter epoch 3 và Argmax MLP 88 đặc trưng. Tạo scripts/export_confidence.py để xuất bộ tham số từ ConfidenceSFT ngoài Git và so mức với dự đoán lưu sẵn.
- [ ] Chạy lại pytest, kiểm tra khớp mức validation và test, ghi hướng dẫn cấu hình trong docs/confidence.md. Commit feat: add confidence inference.

### Task 2: Ghi nhận và xử lý một lượt

- [ ] Viết tests/test_interview_video.py, chạy python -m pytest tests/test_interview_video.py trước khi thêm route. test_invalid_media: assert status_code in (413, 422) với 50 MiB + 1, 181 giây hoặc thiếu tiếng. test_video_turn: assert calls == 1 và audio_bytes is None. test_cleanup: assert not path.exists() khi lỗi STT, timeout, đầy queue, restart. test_isolation: assert đúng ID cho hai phiên khi hoàn thành đảo thứ tự.
- [ ] Tạo backend/app/inference/interview_video.py xử lý stream giới hạn, FFmpeg và tệp riêng. Trong backend/app/main.py thêm POST /api/v1/interview/{session_id}/video trả text, transcript_id và answer_result; chạy STT trước khi gọi _process_answer dưới lock, bỏ qua lượt im lặng.
- [ ] Thêm backend/app/agents/confidence_worker.py với enqueue(session_id: str, transcript_id: str, path: str, text: str) -> None, giới hạn hàng đợi và timeout, dọn tệp cả khi lỗi. backend/app/db.py và backend/app/db/schema.sql khởi tạo bảng cho DB mới và cũ. GET /api/v1/interview/{session_id}/confidence trả danh sách transcript_id, status (pending, ready, unavailable), score nullable. Từ 1,5 là cao tương đối.
- [ ] Chạy python -m pytest tests/test_interview_video.py tests/test_fusion_and_api.py và kiểm tra chữ, audio, điểm tổng không đổi. Commit feat: process video answers.

### Task 3: Ghi hình và xem kết quả

- [ ] Thử giao diện hiện tại, xác nhận thiếu nút ghi hình. Kiểm tra sau sửa bằng trình duyệt với media giả: từ chối, hủy, rời trang khi chờ quyền đều không upload và không còn track; gửi thành công đúng một lần.
- [ ] Thêm frontend/components/VideoAnswer.tsx và nối frontend/app/interviews/[session_id]/page.tsx: thông báo xử lý, xin phép, preview, ghi, dừng, gửi, hủy, khóa gửi trùng. frontend/lib/api.ts gọi hai route ở Task 2.
- [ ] Trong frontend/app/interviews/[session_id]/report/page.tsx hiển thị kết quả từng transcript, cập nhật khi pending, ngừng khi xong. Kiểm tra unavailable không hiển thị thấp.
- [ ] Chạy npm ci và npm run build tại frontend, thử trình duyệt, commit feat: capture interview video and display confidence. Kiểm tra diff, xác nhận không có media, bí mật hoặc trọng số, push nhánh và đối chiếu SHA. Báo riêng các kiểm tra cần thiết bị thật.
