# Benchmark cuối: cấu hình chấm phỏng vấn trên 200 câu Mohler mới

## Thiết lập

- Bộ dữ liệu: Mohler, câu trả lời ngắn về Khoa học máy tính, điểm chuẩn là trung bình hai người chấm (`score_avg / 5`).
- Gemini: `gemini-3.5-flash-lite`; Gemma: `gemma3:4b`.
- Cùng 200 câu trả lời, chấm bằng prompt của Evaluator, không có đáp án mẫu.
- Cấu hình đề xuất được khóa: chia đều bốn tiêu chí, giữ hai luật chặn của hệ thống, không hiệu chỉnh.
- Khoảng tin cậy 95%: bootstrap 2.000 lần theo câu hỏi.

## Kết quả

| Model / công thức | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---:|---:|---:|---:|
| Gemma, 35/30/20/15 (ban đầu) | 0,375 [0,224; 0,495] | 0,220 [0,192; 0,255] | 0,269 [0,124; 0,417] | −0,131 [−0,176; −0,090] |
| Gemma, công thức hệ thống (4 tiêu chí) | 0,376 [0,225; 0,494] | 0,215 [0,187; 0,249] | 0,244 [0,097; 0,390] | −0,120 [−0,165; −0,080] |
| Gemini, 35/30/20/15 | 0,632 [0,521; 0,725] | 0,165 [0,149; 0,184] | **0,562** [0,459; 0,644] | −0,099 [−0,124; −0,072] |
| **Gemini, công thức hệ thống (4 tiêu chí)** | **0,631** [0,525; 0,719] | **0,156** [0,140; 0,174] | 0,529 [0,427; 0,613] | −0,080 [−0,105; −0,054] |
| Người chấm 1 và người chấm 2 | 0,578 [0,452; 0,688] | 0,177 [0,141; 0,215] | 0,445 [0,314; 0,568] | −0,138 [−0,178; −0,096] (người 2 − người 1) |

### So sánh theo cặp

| Thay đổi | Spearman | MAE | QWK |
|---|---:|---:|---:|
| Gemma → Gemini, công thức hệ thống | +0,255 [+0,129; +0,405] | −0,058 [−0,098; −0,028] | +0,285 [+0,137; +0,439] |
| Công thức cũ → 4 tiêu chí, Gemini | −0,001 [−0,008; +0,008] | −0,009 [−0,013; −0,005] | −0,033 [−0,057; −0,012] |
| Tổng: Gemma cũ → Gemini, 4 tiêu chí | +0,256 [+0,130; +0,406] | −0,064 [−0,103; −0,033] | +0,260 [+0,114; +0,411] |

**Diễn giải:** đổi Gemma sang Gemini cải thiện cả ba độ đo. Đổi công thức sang trung bình đều bốn tiêu chí giảm MAE nhẹ, Spearman hầu như không đổi, nhưng QWK giảm 0,033. Vì vậy không nên khẳng định công thức 4 tiêu chí tốt hơn công thức cũ về mọi mặt; ưu điểm của nó là không cần trọng số tự đặt và MAE thấp hơn một chút. Cải thiện tổng thể chủ yếu đến từ lựa chọn model.

## Phỏng vấn giả lập với Gemini và công thức 4 tiêu chí

Ba transcript soạn sẵn (mỗi loại 8 câu), chạy qua Inspector và Evaluator thật. Ngưỡng đặt trước trong script: câu tốt ≥0,60; câu kém ≤0,35; hai câu trả lời pha trộn không đặt ngưỡng.

| Transcript | Điểm trung bình |
|---|---:|
| Trả lời đúng, văn nói | 0,984 |
| Nói ngược hoặc sai kiến thức | 0,350 |
| Các trường hợp khó/pha trộn | 0,430 |

Đạt ngưỡng mong đợi 22/22 câu. Đây là kiểm tra giả lập do tác giả soạn, không phải đánh giá trên người thật.

## Giới hạn quan trọng của mẫu

- 200 câu trả lời này là các **answer ID** chưa dùng trong những lần chạy trước, thuộc 72 câu hỏi.
- Nhưng câu hỏi không mới hoàn toàn: 67/72 câu hỏi xuất hiện trong mẫu ban đầu; 53/58 câu hỏi xuất hiện trong tập fit hiệu chỉnh; 19/21 câu hỏi trong tập pilot; và 18/20 câu hỏi dev F1@K cũng trùng.
- Vì vậy đây là **holdout theo câu trả lời, không phải holdout theo câu hỏi**. Bootstrap theo câu hỏi xử lý sự phụ thuộc khi tính CI, nhưng không xóa được khả năng lựa chọn công thức sau khi đã thấy câu trả lời khác của cùng câu hỏi.
- Không nên gọi đây là phép xác nhận độc lập theo prompt/câu hỏi mới. Muốn có holdout câu hỏi thực sự, Mohler không còn đủ nhiều câu hỏi chưa từng thấy cho một mẫu 200 câu.
- Bộ dữ liệu là câu trả lời viết ngắn bằng tiếng Anh, không phải phỏng vấn tuyển dụng thực.
- QWK của Gemini (0,529) cao hơn QWK người-người trên tập này (0,445), nhưng máy được so với trung bình hai người, nên không thể kết luận máy vượt người.

## Kết luận

Trên 200 câu trả lời Mohler chưa dùng ở cấp answer-ID, Gemini với công thức bốn tiêu chí có MAE 0,156 và QWK 0,529; so với phiên bản ban đầu Gemma/35-30-20-15, chênh lệch theo cặp là MAE −0,064 và QWK +0,260, với CI 95% không chứa 0. Đây là cải thiện trên benchmark Mohler, chưa chứng minh chất lượng tương đương trên phỏng vấn thật hay câu hỏi hoàn toàn mới.

Hiệu chỉnh theo điểm người không được áp dụng trong cấu hình này. Hệ thống chấm tự động bằng bốn tiêu chí và hai luật chặn, không cần điểm người cho ứng viên mới.
