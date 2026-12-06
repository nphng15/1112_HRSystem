# Graph phỏng vấn: thiết kế đề xuất

![Sơ đồ graph đề xuất nền trắng](interview-graph.svg)

Sơ đồ thể hiện thiết kế mục tiêu. Code đã hỗ trợ stage, đánh giá điều kiện thoát, vòng hỏi/đánh giá/router và validator cơ bản; đã có timeout tại request và receipt theo question ID; chưa có LangGraph checkpoint hoặc kiểm chứng ngữ nghĩa đầy đủ. Xem [README](README.md).

Luồng MVP: `must-have → criteria/rubric → hỏi → inspect → evaluate → router → hỏi tiếp/kết thúc`. Nếu không có LLM hoặc output không hợp lệ, criterion giữ `uncertain`, không tự gán rubric rating.

| Ưu tiên MVP | Điều kiện sau câu trả lời | Action |
|---|---|---|
| 1 | Đã đạt `max_questions` | `END` |
| 2 | Đạt `max_turns` của stage | Đóng stage và chuyển stage kế |
| 3 | Rating 1/5 và chưa step-down | `STEP_DOWN` một lần; giữ bằng chứng |
| 4 | Đạt `min_turns`, đủ criterion và `exit_criteria` | Đóng stage và chuyển stage kế |
| 5 | Không biết, lạc đề, hoặc bằng chứng thiếu/mâu thuẫn | `STEP_DOWN`, `REDIRECT`, `PROBE` theo hạn mức |
| 6 | Còn criterion khác | `NEXT_CRITERION` |
| 7 | Chưa đủ `min_turns` | `VERIFY` tối đa ba lần; nếu hết lựa chọn thì đóng stage |

Nhánh step-down không tự tạo điểm mức mục tiêu. LLM trả rating phải kèm đoạn trích có trong câu trả lời; điều này không bảo đảm rating đúng. Xem [ví dụ Java](example-java-junior-scenario.md).

## Căn cứ và phần tự đề xuất

- [Campion, Palmer & Campion (1997)](https://doi.org/10.1111/j.1744-6570.1997.tb00709.x): tổng quan structured interview; tham khảo nguyên tắc xác định tiêu chí và cách chấm trước.
- [Levashina và cộng sự (2014)](https://doi.org/10.1111/peps.12052): thảo luận rubric, probe trung lập và tính nhất quán giữa ứng viên.
- [Patel và cộng sự (2025)](https://doi.org/10.1111/ijsa.12514): structured probing trong phỏng vấn video bất đồng bộ; không kiểm định graph LLM hay step-down.
- [Thakur và cộng sự (2025)](https://aclanthology.org/2025.gem-1.33/): LLM judge có hạn chế trong đánh giá câu trả lời của model khác; không xác nhận evaluator tuyển dụng chính xác.

Node, routing, ngưỡng và rubric trong folder là **đề xuất riêng**, chưa được những công trình trên kiểm chứng. Chi tiết nguồn ở [references.md](references.md).
