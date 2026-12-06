# Prompt và cách dùng trong MVP

Code là nguồn chính: [`prompts.py`](../backend/app/agents/prompts.py) chứa `CRITERION_EVALUATOR_PROMPT`; [`interview_policy.py`](../backend/app/agents/interview_policy.py) tạo rubric; [`interviewer.py`](../backend/app/agents/interviewer.py) hiện dùng template cố định theo action. Prompt interviewer cũ vẫn nằm trong code nhưng nhánh MVP có criteria không gọi prompt đó.

Evaluator nhận câu hỏi, câu trả lời, skill và rubric qua user message; trả JSON có `status`, `rating`, `evidence`, `reason`. Status được phép: `sufficient`, `partial`, `off_topic`, `uncertain`. Rating chỉ nhận 1–3 khi `sufficient`; evidence phải trích nguyên văn câu trả lời. Output sai hoặc LLM không sẵn sàng → `uncertain`, rating `null`.

**Kiến giải:** Router xử lý bằng code để giới hạn số lần hỏi; LLM chỉ đề xuất đánh giá. Kiểm tra trích dẫn giúp phát hiện evidence bịa, nhưng không chứng minh rating chính xác. Rubric mẫu cần chuyên gia duyệt; thông tin ứng viên là dữ liệu, không phải chỉ dẫn cho LLM.

Ví dụ câu hỏi Java khi ứng viên không biết: `What basic purpose does Java serve?`. Các template hiện chưa được cá nhân hóa theo level hoặc CV và chưa có validator câu hỏi.
