# Đề xuất cyclic graph cho phỏng vấn

**Trạng thái:** bản thiết kế để review, chưa triển khai và chưa kiểm chứng trên ứng viên thực tế. Phạm vi bao gồm nhiều role và level; ví dụ chỉ minh họa, không phải bộ rubric hoàn chỉnh.

## Đọc theo thứ tự

1. [Thiết kế graph, state và luồng](graph.md).
2. [Prompt cho evaluator và interviewer](prompts.md).
3. [Cấu hình và transcript mẫu Java Developer junior](examples.json).
4. [Nguồn nghiên cứu và giới hạn](references.md).
5. [Kịch bản phỏng vấn Java Developer junior](example-java-junior-scenario.md).

## Để trao đổi với teammate

- Graph là logic điều khiển; prompt là hướng dẫn cho node gọi LLM. Router đề xuất chạy bằng luật xác định, không giao quyết định chuyển nhánh cho prompt.
- `next_stage` có nghĩa đóng stage và chuyển sang stage kế; không có nghĩa pass tuyển dụng. Điểm/rubric chỉ là bằng chứng hỗ trợ người đánh giá.
- Cấu hình và các ví dụ là giả định để thảo luận, bao gồm giới hạn lượt, rubric và tên action; không phải các giá trị đã được nghiên cứu xác nhận.
- Đây là workflow có cấu trúc một phần và thích ứng, không phải quy trình nguyên bản của một bài báo. Khác biệt về câu hỏi và số lượt có thể làm giảm tính so sánh; phải kiểm chứng trước khi triển khai thực tế.
- Sơ đồ trong graph.md dùng ảnh SVG nền trắng; giữ file SVG cùng folder khi chia sẻ.

## Đối chiếu hệ thống hiện có

Workspace có `backend/app/agents/prompts.py`, `interviewer.py`, `evaluator.py` và `state.py`. Các file trong folder này **không thay đổi** code đó.

Prompt hiện tại dùng `INTERVIEWER_PROMPT`, `EVALUATOR_PROMPT`, `INSPECTOR_PROMPT`. Evaluator hiện yêu cầu bốn điểm 0–1 (`relevance`, `completeness`, `coherence`, `accuracy`); thiết kế mới đề xuất output theo criterion kèm evidence và do đó **không tương thích trực tiếp** với parser cũ. Interviewer hiện chưa nhận action, stage và criterion như hợp đồng mới. Cần adapter hoặc sửa các thành phần gọi prompt/parser khi triển khai; không tự suy ra ngưỡng pass từ các điểm cũ.

Inspector hiện có xử lý nhiều loại flag. Tài liệu này không viết lại inspector hay giả định một câu trả lời lạc đề là gian lận; cần teammate quyết định cách kết nối sau khi xem đầy đủ luồng và policy hiện tại.

## Các quyết định cần team chốt trước khi tích hợp

- Định nghĩa `pass`: điều kiện hoàn thành stage hay quyết định tuyển dụng; ai có quyền ra quyết định cuối cùng.
- Rubric, câu hỏi gốc, các câu probe/fallback được chuyên gia duyệt cho từng job và level.
- Level taxonomy, ngôn ngữ phỏng vấn, ngân sách thời gian/lượt, và có áp dụng step-down với mọi role hay không.
- Schema/adapter với evaluator cũ, cơ chế lưu state, xử lý transcript giọng nói và xử lý sự cố.
- Chính sách lưu dữ liệu, người xem được transcript, kiểm tra chất lượng và review của con người.
