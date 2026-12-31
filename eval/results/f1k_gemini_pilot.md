# Pilot: F1@K với Gemini trên Mohler

**Kết quả sơ bộ, không phải đánh giá cuối:** 50 câu giữ kín, thuộc 34 câu hỏi. So cùng câu trả lời; Gemini chấm được 50/50 câu. Model `gemini-3.5-flash-lite`. Mốc chính: chia đều Correctness và Completeness. Bootstrap 2.000 lần theo câu hỏi.

| Cách chấm | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---|---|---|---|
| Chia đều Correctness và Completeness | **0,577** [0,328; 0,790] | 0,246 [0,206; 0,287] | **0,396** [0,128; 0,596] | −0,239 [−0,283; −0,197] |
| F1@K, AI viết đáp án | 0,118 [−0,215; 0,451] | 0,351 [0,250; 0,459] | 0,131 [−0,049; 0,380] | −0,274 [−0,386; −0,162] |
| Người chấm 1 và người chấm 2 | 0,515 [0,219; 0,743] | 0,127 [0,081; 0,185] | 0,575 [0,207; 0,809] | −0,069 [−0,129; −0,014] (người 2 − người 1) |

## So sánh theo cặp: F1@K trừ chia đều

| Chỉ số | Chênh lệch [CI95%] | Diễn giải |
|---|---:|---|
| Spearman | −0,459 [−0,734; −0,196] | F1@K xếp thứ tự kém hơn rõ |
| MAE | +0,105 [+0,012; +0,208] | F1@K lệch người nhiều hơn rõ |
| QWK | −0,265 [−0,431; −0,062] | Đồng thuận của F1@K thấp hơn rõ |
| Độ lệch trung bình | −0,035 [−0,134; +0,067] | Chưa thấy khác biệt rõ về độ chặt tay |

Luôn đoán trung vị (0,95) có MAE 0,136 trên mẫu này, thấp hơn cả hai cách. Điều này cho thấy phân bố điểm của Mohler lệch về điểm cao; MAE riêng lẻ không đủ kết luận bộ chấm tốt.

**Kết luận pilot:** F1@K bản hiện tại không cải thiện so với chia đều; cả ba độ đo chính đều thấp hơn. Chưa nên tích hợp vào HR System. Mẫu nhỏ, nên cần một nghiên cứu khác để xác nhận, nhưng kết quả đủ để không triển khai phương pháp này ở thời điểm hiện tại.

## So sánh Gemini với Gemma trên đúng cùng 50 câu

Hai model được chấm trên cùng 50 câu trả lời, thuộc 34 câu hỏi. Dùng cùng quy trình chấm hiện tại, không đáp án mẫu; bảng so theo hai tiêu chí chia đều. CI95 bootstrap theo câu hỏi.

| Model | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---:|---:|---:|---:|
| Gemma 4B | 0,246 [−0,032; 0,500] | 0,254 [0,204; 0,299] | 0,222 [−0,006; 0,499] | −0,219 [−0,275; −0,155] |
| Gemini Flash-Lite | **0,577** [0,328; 0,790] | 0,246 [0,206; 0,288] | **0,396** [0,128; 0,596] | −0,239 [−0,283; −0,197] |

**Gemini xếp thứ tự tốt hơn** Gemma 0,331 Spearman [0,043; 0,600] và QWK cao hơn 0,175 [0,052; 0,322]. MAE gần như không khác: Gemini thấp hơn 0,008 [−0,060; 0,045], khoảng tin cậy chứa 0 nên chưa có bằng chứng hai model khác nhau về MAE.

So với người-người (Spearman 0,515, QWK 0,575), Gemini có Spearman nhỉnh hơn trong mẫu này nhưng QWK vẫn thấp hơn. Mẫu chỉ 50 câu và 34 câu hỏi nên đây là kết quả sơ bộ, không kết luận Gemini vượt người.
