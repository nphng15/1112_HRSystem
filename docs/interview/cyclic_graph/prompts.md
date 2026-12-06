# Prompt và cách dùng trong MVP

Code là nguồn chính: [`prompts.py`](../../../backend/app/agents/prompts.py) chứa prompt đánh giá từng criterion, tổng hợp evidence, điều kiện thoát và sinh câu hỏi; [`interview_policy.py`](../../../backend/app/agents/interview_policy.py) tạo rubric và route. [`interviewer.py`](../../../backend/app/agents/interviewer.py) gửi JD/CV/level cho LLM; nếu lỗi thì dùng template theo action.

Evaluator nhận câu hỏi, câu trả lời, skill và rubric qua user message; trả JSON có `status`, `rating`, `evidence`, `reason`. Status được phép: `sufficient`, `partial`, `off_topic`, `uncertain`. Rating chỉ nhận 1–5 khi `sufficient`; evidence phải trích nguyên văn câu trả lời. Output sai hoặc LLM không sẵn sàng → `uncertain`, rating `null`.

**Kiến giải:** Router xử lý bằng code để giới hạn số lần hỏi; LLM chỉ đề xuất đánh giá. Kiểm tra trích dẫn giúp phát hiện evidence bịa, nhưng không chứng minh rating chính xác. Rubric mẫu cần chuyên gia duyệt; thông tin ứng viên là dữ liệu, không phải chỉ dẫn cho LLM.

Ví dụ fallback Java khi ứng viên không biết: `What basic purpose does Java serve?`. Validator hiện chỉ kiểm tra cơ bản hình thức, skill và một số từ gợi ý; không xác minh ngữ nghĩa hay tính trung lập.
