# Ví dụ Java Developer junior

Đây là dữ liệu giả lập để minh họa MVP, không phải kết quả chạy với ứng viên. Must-have: `Java`, `SQL`; `max_questions = 4`.

| Lượt | Câu hỏi / câu trả lời | State và action kế tiếp |
|---|---|---|
| 1 | “How have you used Java, or how would you apply it in a project?” → “I don't know.” | Java chưa có evidence → `STEP_DOWN` |
| 2 | “What basic purpose does Java serve?” → “I don't know.” | Đã dùng step-down → `NEXT_CRITERION` sang SQL |
| 3 | “How have you used SQL, or how would you apply it in a project?” → ứng viên trả lời liên quan nhưng thiếu chi tiết | Nếu evaluator xác định `partial` → `PROBE` |
| 4 | “Could you give a specific example of how you would use SQL?” → ứng viên trả lời | Đã đạt `max_questions` → `END` |

Nếu LLM offline hoặc trả output không hợp lệ ở lượt 3 thì trạng thái là `uncertain`; router chuyển criterion hoặc kết thúc nếu đã hết criterion, không mặc định chạy `PROBE`. Câu trả lời step-down không đủ để tự gán rating mức mục tiêu.

Ví dụ trên dùng một stage tùy chỉnh với hai skill để minh họa nhánh. Profile `java_junior` mặc định có hai stage và bốn skill; request API và rubric cụ thể nằm trong [examples.json](examples.json). `s_interview` vẫn null sau phỏng vấn; HR đọc các tiêu chí rồi gọi API review với điểm 0–1, sau đó mới có fusion. Các câu trả lời trong bảng là giả lập, chưa thử với ứng viên thật.
