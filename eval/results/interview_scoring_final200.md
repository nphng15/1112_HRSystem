# Benchmark cuối: các model chấm cùng công thức hệ thống trên 200 câu Mohler

## Thiết lập

- Bộ dữ liệu Mohler; điểm chuẩn là trung bình hai người chấm (`score_avg / 5`).
- Models: Gemma 3 4B, Qwen3 4B Instruct 2507 Q4_K_M (local), Gemini 3.5 Flash-Lite.
- Cùng 200 câu trả lời, cùng prompt, không có đáp án mẫu.
- **Chỉ dùng công thức hệ thống đã chốt:** chia đều Accuracy, Completeness, Relevance và Coherence; giữ hai luật chặn. Không dùng hiệu chỉnh.
- Trọng số 35/30/20/15 không có cơ sở nên không đưa vào phép so sánh cuối.
- CI 95%: bootstrap 2.000 lần theo câu hỏi.

## Kết quả benchmark

| Model, cùng công thức 4 tiêu chí | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---:|---:|---:|---:|
| Gemma 3 4B | 0,376 [0,225; 0,494] | 0,215 [0,187; 0,249] | 0,244 [0,097; 0,390] | −0,120 [−0,165; −0,080] |
| Qwen3 4B Instruct | 0,576 [0,473; 0,667] | 0,182 [0,154; 0,212] | 0,402 [0,262; 0,530] | −0,060 [−0,097; −0,027] |
| Gemini 3.5 Flash-Lite | 0,631 [0,525; 0,719] | **0,156** [0,140; 0,174] | **0,529** [0,427; 0,613] | −0,080 [−0,105; −0,054] |
| Người chấm 1 và người chấm 2 | 0,578 [0,452; 0,688] | 0,177 [0,141; 0,215] | 0,445 [0,314; 0,568] | −0,138 [−0,178; −0,096] (người 2 − người 1) |

### Chênh lệch theo cặp

| So sánh | Spearman | MAE | QWK |
|---|---:|---:|---:|
| Qwen3 − Gemma | +0,200 [+0,068; +0,345] | −0,033 [−0,069; 0,000] | +0,158 [+0,005; +0,292] |
| Gemini − Gemma | +0,255 [+0,129; +0,405] | −0,058 [−0,098; −0,028] | +0,285 [+0,137; +0,439] |
| Gemini − Qwen3 | +0,055 [−0,049; +0,162] | −0,025 [−0,055; +0,001] | +0,127 [+0,002; +0,268] |

**Diễn giải:** Qwen3 cải thiện rõ Spearman và QWK so với Gemma; MAE có xu hướng giảm nhưng CI chạm 0. Gemini có QWK cao hơn Qwen3; chênh lệch Spearman và MAE giữa hai model chưa rõ theo CI này. Đây là kết quả trên benchmark cụ thể, không phải xếp hạng phổ quát của các model.

## Mô phỏng phỏng vấn và kiểm tra kiến thức

Ba transcript soạn sẵn (mỗi loại 8 lượt) chạy qua luồng `InterviewEngine`, Inspector và Evaluator. Câu hỏi cố định để so model; ngưỡng đã đặt là câu tốt ≥0,60 và câu kém ≤0,35.

| Transcript | Gemma 3 4B | Qwen3 4B | Gemini 3.5 |
|---|---:|---:|---:|
| Trả lời đúng, văn nói | 0,781 | 1,000 | 0,984 |
| Nói ngược hoặc sai kiến thức | 0,638 | 0,233 | 0,350 |
| Tình huống khó/pha trộn | 0,344 | 0,383 | 0,430 |
| Câu sai bị chấm cao hơn ngưỡng thấp | 6/8 | 1/8 | 0/8 |
| Đạt ngưỡng kỳ vọng trong mock | 15/22 | 21/22 | 22/22 |

Qwen3 bắt được câu đảo ngược linked list/array, nhưng cho **0,812** với câu sai về trade-off của database index. Trong stress-test mở rộng 36 cặp, Qwen cho điểm ≥0,60 cho **2/36** câu sai: thêm câu khẳng định quicksort stable và merge sort unstable (điểm 1,0). Chi tiết: [`qwen3_knowledge_stress.md`](qwen3_knowledge_stress.md).

Đây là stress-test thủ công, không được chuyên gia độc lập gán nhãn; tỷ lệ lỗi không đại diện cho tần suất trong phỏng vấn thực.

## Giới hạn

- 200 câu trả lời là answer-ID chưa dùng trước đây, nhưng thuộc 72 câu hỏi. 67/72 câu hỏi đã xuất hiện trong tập trước. Đây là holdout theo **câu trả lời**, không phải theo **câu hỏi**.
- Bootstrap theo câu hỏi xử lý cụm khi tính CI, nhưng không biến mẫu này thành kiểm định độc lập theo prompt.
- Mohler là câu trả lời viết ngắn bằng tiếng Anh, không phải phỏng vấn tuyển dụng thực; chỉ có điểm tổng, không có nhãn riêng từng tiêu chí.
- Transcript mô phỏng do tác giả soạn, dùng để dò lỗi chứ không thay thế đánh giá ứng viên thật.
- Không nên so máy trực tiếp với người-người để kết luận máy vượt người: máy được so với điểm trung bình hai người, ổn định hơn từng người.
- Benchmark không cho phép tự động quyết định đậu/rớt. Qwen local là ứng viên cần cân nhắc về riêng tư/chi phí, nhưng lỗi false-accept trong stress-test cần được giảm và đánh giá độc lập trước khi dùng live.

## Kết luận

Với cùng công thức 4 tiêu chí trên 200 câu Mohler, Qwen3 cải thiện so với Gemma về Spearman và QWK; Gemini có QWK cao hơn Qwen3. Stress-test đồng thời cho thấy cả model local Qwen vẫn có thể chấm điểm cao cho một câu sai nghiêm trọng. Vì vậy, kết quả ủng hộ Qwen như ứng viên local để tiếp tục đánh giá, **chưa đủ để khẳng định model an toàn cho chấm tuyển dụng tự động**.
