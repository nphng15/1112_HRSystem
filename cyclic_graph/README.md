# Phỏng vấn thích ứng — bản MVP

**Luồng:** `must_have_skills → criteria + rubric → hỏi → inspect/evaluate → router → hỏi tiếp hoặc kết thúc`.

## Đã làm

- Tạo một criterion cho mỗi must-have; nếu trống thì dùng `jd_skills`. Mỗi criterion có rubric mẫu 1–3, trạng thái và evidence.
- `InterviewEngine` chọn nhánh `STEP_DOWN`, `PROBE`, `REDIRECT`, `NEXT_CRITERION` hoặc `END`. Mỗi nhánh hỏi lại được giới hạn một lần cho từng criterion; `max_questions` giới hạn toàn phiên.
- Khi ứng viên nói rõ “I don't know” hoặc “Em không biết”, hỏi dễ hơn một lần, không gắn cờ né tránh. Bộ nhận diện chỉ bao phủ một số cách diễn đạt.
- LLM đánh giá theo rubric; output sai hoặc thiếu trích dẫn thì để `uncertain`, không gán rating rubric.

## Kiến giải: vì sao chọn cách này?

FastAPI là lớp nhận request; [InterviewEngine](../backend/app/agents/graph.py) đã điều khiển từng lượt và lưu state, nên thêm router vào engine giúp nối được API hiện tại mà chưa cần thêm framework. Router là hàm riêng trong [interview_policy.py](../backend/app/agents/interview_policy.py), dễ điều chỉnh thứ tự nhánh. Rubric giúp chấm theo tiêu chí, nhưng mẫu hiện tại cần chuyên gia duyệt.

**Giới hạn:** Câu hỏi đang dùng template cố định, chưa cá nhân hóa theo CV/level. Graph và ví dụ stage trong tài liệu là thiết kế đề xuất, chưa phải hành vi đầy đủ của MVP. Điểm `s_interview` cũ vẫn đi vào API/fusion; khi chưa có điểm nó có thể là `0.0`. Chưa nên dùng đầu ra để tự động quyết định tuyển dụng; cần kiểm thử LLM, rubric và tích hợp trước.

## Tài liệu

- [Graph đề xuất và nguồn nghiên cứu](graph.md) · [Prompt](prompts.md)
- [Kịch bản Java junior](example-java-junior-scenario.md) · [JSON mẫu](examples.json) · [Tài liệu tham khảo](references.md)
