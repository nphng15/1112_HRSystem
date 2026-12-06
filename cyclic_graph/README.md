# Phỏng vấn thích ứng

**Luồng:** `must_have_skills → criteria + rubric → hỏi → inspect/evaluate → router → hỏi tiếp hoặc kết thúc`.

## Đã làm

- Tạo một criterion cho mỗi must-have; nếu trống thì dùng `jd_skills`. Mỗi criterion có rubric mẫu 1–3, trạng thái và evidence.
- `InterviewEngine` hỗ trợ nhiều stage, `min_turns`/`max_turns`, kiểm tra `exit_criteria` và chọn `STEP_DOWN`, `PROBE`, `REDIRECT`, `NEXT_CRITERION`, `VERIFY` hoặc đóng stage. `max_questions` giới hạn toàn phiên.
- Khi ứng viên nói rõ “I don't know”, “Em không biết” hoặc được evaluator chấm mức 1/3, hỏi dễ hơn một lần nếu còn lượt; giữ evidence để người review. Bộ nhận diện câu không biết chỉ bao phủ một số cách diễn đạt.
- LLM đánh giá theo rubric, tổng hợp nhiều lượt và kiểm tra điều kiện thoát; trích dẫn sai không được chấp nhận. Không có LLM thì điều kiện thoát dạng văn bản không tự được coi là đạt.

## Cấu hình stage

Truyền thêm `stages` khi gọi `POST /api/v1/interview/start`. Nếu không truyền, hệ thống dùng một stage mặc định để tương thích phiên cũ:

```json
{"stages":[
  {"id":"project_deep_dive","goal":"Explore a project and trade-offs","min_turns":2,"max_turns":5,"probing_style":"challenge_assumptions","allow_hints":false,"exit_criteria":"A bottleneck, a chosen solution, and a trade-off are explained.","criterion_skills":["Java"]},
  {"id":"system_design","goal":"Design a scalable service","min_turns":3,"max_turns":6,"probing_style":"constraint_escalation","allow_hints":false,"exit_criteria":"Data model, scaling and failure handling are covered.","criterion_skills":["Java"]}
]}
```

`criterion_skills` tùy chọn, phải khớp skill trong must-have (hoặc `required_skills` nếu không có must-have). `exit_criteria` dạng văn bản do LLM đánh giá, không phải luật chính xác; khi hết `max_turns` hoặc `max_questions`, stage vẫn đóng và ghi lý do dù chưa đạt điều kiện. Giới hạn toàn phiên có thể kết thúc trước khi qua hết các stage. Có tối đa ba câu `VERIFY` dự phòng mỗi stage; nếu hết câu hợp lệ, stage có thể đóng `policy_exhausted` trước `min_turns`.

## Kiến giải: vì sao chọn cách này?

FastAPI là lớp nhận request; [InterviewEngine](../backend/app/agents/graph.py) đã điều khiển từng lượt và lưu state, nên thêm router vào engine giúp nối được API hiện tại mà chưa cần thêm framework. Router là hàm riêng trong [interview_policy.py](../backend/app/agents/interview_policy.py), dễ điều chỉnh thứ tự nhánh. Rubric giúp chấm theo tiêu chí, nhưng mẫu hiện tại cần chuyên gia duyệt.

**Giới hạn:** LLM có thể tạo câu hỏi dựa trên JD/CV/level; khi offline hoặc output sai định dạng, hệ thống dùng template. Validator chỉ kiểm tra hình thức, skill và một số dấu hiệu gợi ý; không bảo đảm nội dung đúng, trung lập hay không bịa. Exit/rubric cần chuyên gia kiểm chứng. Điểm `s_interview` cũ vẫn đi vào API/fusion; khi chưa có điểm nó có thể là `0.0`. Chưa nên dùng đầu ra để tự động quyết định tuyển dụng. Chưa có checkpoint LangGraph, timeout hoặc xác thực idempotency theo question ID.

## Tài liệu

- [Graph đề xuất và nguồn nghiên cứu](graph.md) · [Prompt](prompts.md)
- [Kịch bản Java junior](example-java-junior-scenario.md) · [JSON mẫu](examples.json) · [Tài liệu tham khảo](references.md)
