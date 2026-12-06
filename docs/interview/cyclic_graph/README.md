# Phỏng vấn thích ứng — đọc trước khi review

Luồng: `must-have → criteria/rubric → stage → hỏi → đánh giá → router → hỏi tiếp / chuyển stage / kết thúc`.

## Pipeline đã đổi thế nào?

Trước: `hỏi → inspector → chấm bốn điểm → lấy trung bình s_interview → hỏi tiếp đến max_questions`.

Sau: tạo criteria/rubric và stage trước khi hỏi; mỗi answer được đánh giá theo criterion, gắn evidence, tổng hợp nhiều lượt và xét exit criteria. Router chọn nhánh thay cho việc luôn hỏi câu kế tiếp. Điểm cuối do HR nhập, fusion chờ review. [graph.py](../../../backend/app/agents/graph.py) điều phối, [interview_policy.py](../../../backend/app/agents/interview_policy.py) quyết định nhánh, [main.py](../../../backend/app/main.py) nối API và lưu state. Đây là thay đổi ở luồng chạy thật, không chỉ thay prompt.

- Python `InterviewEngine` chạy độc lập, FastAPI gọi theo từng lượt. State, deadline và receipt xử lý question ID lưu trong SQLite.
- Profile `java_junior`: `java_fundamentals`, `project_api`; `senior_backend`: `project_deep_dive`, `system_design`. Stage cho phép cấu hình goal, min/max turns, exit criteria, probe mặc định 2/criterion.
- Rubric mẫu 1–5 theo skill/level ở [profiles.py](../../../backend/app/agents/profiles.py); cần chuyên gia duyệt.
- Không biết hoặc rating 1: step-down một lần. Vẫn không biết thì chuyển criterion, giữ evidence. LLM lỗi: dùng câu dự phòng nếu có, rating thiếu căn cứ giữ null. Hết lượt/câu phù hợp: đóng stage, ghi lý do và tiếp tục.
- `s_interview=null` đến khi người đánh giá nhập điểm; AI không cộng rating thành điểm cuối. Fusion trả `awaiting_review`, `fusion=null` trong thời gian chờ.

## API

1. `POST /api/v1/interview/criteria/propose`: `{must_have_skills:["Java"],seniority:"junior"}` trả nháp, không sửa job/phiên. Người review có thể đưa skill đã duyệt vào `approved_additional_skills` khi start.
2. `POST /api/v1/interview/start`: candidate/job ID, `profile:"java_junior"`, `max_questions:10`, `timeout_seconds:1800`; tùy chọn `stages`. Stage dùng skill từ must-have thật; nếu thiếu thì dùng skill minh họa profile.
3. `POST /api/v1/interview/{id}/answer`: gửi `text`, `question_id` từ start/câu kế. Cùng ID + cùng text trả kết quả cũ; khác text hoặc ID không hợp lệ trả 409. Audio dùng query `question_id`. Client cũ thiếu ID không có bảo đảm chống trùng.
4. `GET /api/v1/interview/{id}/transcript` trả cả stages, rubric và evidence để review. `POST /api/v1/interview/{id}/review`: `{score:0.75,actor:"hr:name",reason:"Reviewed evidence"}` sau khi kết thúc. Điểm 0–1 do người đánh giá quyết định, không suy ra từ rubric. Có audit; 0 hợp lệ khác null. Review lại xóa fusion cũ.
5. `POST /api/v1/fusion/{id}` chỉ tính sau review. HR override cũ ghi đè điểm fusion, không thay review điểm phỏng vấn.

## Kiến giải và giới hạn

Giữ engine Python để kiểm thử không cần web server, nối được API cũ. Router kiểm soát giới hạn; LLM sinh câu hỏi/đánh giá/đề xuất criteria. Receipt được lưu qua restart và kiểm tra dưới lock phiên trong một backend process; lỗi lưu DB phục hồi RAM để retry. Nhiều backend worker cần distributed lock riêng, chưa triển khai.

Timeout kiểm tra lúc request và sau đánh giá; không có scheduler tự đóng phiên khi không có request. Validator chỉ kiểm tra cơ bản, không chứng minh ngữ nghĩa/trung lập. Exit criteria dạng văn bản là nhận định LLM. Chưa thử LLM thật/ứng viên, chưa có LangGraph checkpoint. API review/approve cần đặt sau phân quyền của triển khai; trường actor không phải xác thực (ứng dụng hiện chưa có auth).

[Graph và nguồn](graph.md) · [Prompt](prompts.md) · [Java junior](example-java-junior-scenario.md) · [JSON API mẫu](examples.json) · [Tham khảo](references.md)
