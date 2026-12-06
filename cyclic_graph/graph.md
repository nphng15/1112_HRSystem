# Graph phỏng vấn: thiết kế đề xuất

![Sơ đồ graph đề xuất nền trắng](interview-graph.svg)

**Đây là sơ đồ đề xuất, không phải sơ đồ đã triển khai đầy đủ.** Code MVP dùng một vòng hỏi/đánh giá/router qua `InterviewEngine.answer`; chưa có stage theo JSON, validator câu hỏi hay LangGraph checkpoint. Xem [README](README.md) để phân biệt.

Luồng MVP: `must-have → criteria/rubric → hỏi → inspect → evaluate → router → hỏi tiếp/kết thúc`. Nếu không có LLM hoặc output không hợp lệ, criterion giữ `uncertain`, không tự gán rubric rating.

| Ưu tiên MVP | Điều kiện sau câu trả lời | Action |
|---|---|---|
| 1 | Đã đạt `max_questions` | `END` |
| 2 | Ứng viên nói không biết và chưa step-down | `STEP_DOWN` một lần cho criterion |
| 3 | Lạc đề và chưa redirect | `REDIRECT` một lần |
| 4 | Bằng chứng `partial` và chưa probe | `PROBE` một lần |
| 5 | Các trường hợp còn lại | `NEXT_CRITERION`; hết criterion thì `END` |

Nhánh step-down không tự tạo điểm mức mục tiêu. LLM trả rating phải kèm đoạn trích có trong câu trả lời; điều này không bảo đảm rating đúng. Xem [ví dụ Java](example-java-junior-scenario.md).

## Căn cứ và phần tự đề xuất

- [Campion, Palmer & Campion (1997)](https://doi.org/10.1111/j.1744-6570.1997.tb00709.x): tổng quan structured interview; tham khảo nguyên tắc xác định tiêu chí và cách chấm trước.
- [Levashina và cộng sự (2014)](https://doi.org/10.1111/peps.12052): thảo luận rubric, probe trung lập và tính nhất quán giữa ứng viên.
- [Patel và cộng sự (2025)](https://doi.org/10.1111/ijsa.12514): structured probing trong phỏng vấn video bất đồng bộ; không kiểm định graph LLM hay step-down.
- [Thakur và cộng sự (2025)](https://aclanthology.org/2025.gem-1.33/): LLM judge có hạn chế trong đánh giá câu trả lời của model khác; không xác nhận evaluator tuyển dụng chính xác.

Node, routing, ngưỡng và rubric trong folder là **đề xuất riêng**, chưa được những công trình trên kiểm chứng. Chi tiết nguồn ở [references.md](references.md).
