# Ví dụ Java Developer junior

Đây là dữ liệu giả lập để minh họa MVP, không phải kết quả chạy với ứng viên. Must-have: `Java`, `SQL`; `max_questions = 4`.

| Lượt | Câu hỏi / câu trả lời | State và action kế tiếp |
|---|---|---|
| 1 | “How have you used Java, or how would you apply it in a project?” → “I don't know.” | Java chưa có evidence → `STEP_DOWN` |
| 2 | “What basic purpose does Java serve?” → “I don't know.” | Đã dùng step-down → `NEXT_CRITERION` sang SQL |
| 3 | “How have you used SQL, or how would you apply it in a project?” → ứng viên trả lời liên quan nhưng thiếu chi tiết | Nếu evaluator xác định `partial` → `PROBE` |
| 4 | “Could you give a specific example of how you would use SQL?” → ứng viên trả lời | Đã đạt `max_questions` → `END` |

Nếu LLM offline hoặc trả output không hợp lệ ở lượt 3 thì trạng thái là `uncertain`; router chuyển criterion hoặc kết thúc nếu đã hết criterion, không mặc định chạy `PROBE`. Câu trả lời step-down không đủ để tự gán rating mức mục tiêu.

Code hỗ trợ stage qua `stages` trong API; [examples.json](examples.json) là kịch bản thiết kế với stage và trace, không phải transcript được thực thi tự động. Schema trong file ví dụ không phải body API; xem cấu hình gọi API ở [README](README.md). Các rubric và câu hỏi chưa được kiểm chứng.
