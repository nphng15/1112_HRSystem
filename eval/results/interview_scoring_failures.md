# Ghi chú nội bộ: những phần chưa đạt khi chấm điểm phỏng vấn

Ghi lại để tra cứu và chuẩn bị trả lời câu hỏi. Phần cải tiến nằm ở `interview_scoring_gemini.md`. F1@K không ghi ở đây, xem `f1k_gemini_pilot.md`.

## A. Phiên bản ban đầu

| # | Vấn đề | Bằng chứng | Xử lý |
|---|---|---|---|
| 1 | Trọng số 35/30/20/15 chọn theo kinh nghiệm, chưa kiểm chứng | Thử 5.000 bộ trọng số ngẫu nhiên, Spearman chỉ dao động 0,349–0,355: tỉ lệ gần như không ảnh hưởng thứ hạng. 4 tiêu chí tương quan 0,76–0,90 | Chuyển sang trung bình đều, cuối cùng dùng cả 4 tiêu chí |
| 2 | Mức đồng thuận với người thấp | 200 câu đầu tiên: Spearman 0,355, MAE 0,211, QWK 0,263. MAE còn kém hơn luôn đoán trung vị (0,178) | Đổi model |
| 3 | Gemma 4B chấp nhận kiến thức bị nói ngược | Transcript giả lập: 5/8 câu sai được từ 0,625 điểm trở lên. Ví dụ "stack là FIFO, queue là LIFO" được 0,75 | Gemini: 0/8 câu |
| 4 | Gemma chấm oan câu đúng nhưng lời nói bị nhận dạng lỗi | Câu về deadlock được 0,375, Gemini cho 0,875 | Đổi model |
| 5 | Chấm chặt tay | Thấp hơn người 0,114–0,160 điểm tùy tập | Gemini + 4 tiêu chí còn lệch −0,092. Hiệu chỉnh chỉ dùng để phân tích |

## B. Những thứ đã thử nhưng không như mong đợi

| # | Đã thử | Kết quả |
|---|---|---|
| 6 | Chia đều hai tiêu chí Chính xác và Đầy đủ (Gemma, 200 câu) | Không chính xác hơn: MAE +0,025 [+0,018; +0,033], QWK −0,033 [−0,060; −0,006]. Lợi ích là bỏ tỉ lệ không có cơ sở |
| 6b | Chia đều hai tiêu chí với Gemini, chưa hiệu chỉnh (126 câu) | Kém công thức cũ: MAE 0,214 so với 0,163, QWK 0,464 so với 0,560. Có hiệu chỉnh thì hai công thức gần như ngang nhau. **Đã bỏ, chuyển sang 4 tiêu chí** |
| 6c | Chia đều 4 tiêu chí nhưng không có luật chặn (Gemini, 126 câu) | QWK 0,516, thấp hơn khi có luật chặn (0,565); MAE 0,146 so với 0,150. Không có luật chặn thì câu trôi chảy nhưng sai vẫn được cộng điểm |
| 7 | Hiệu chỉnh bằng hồi quy tuyến tính thay cho khớp trung bình và độ lệch chuẩn | MAE tương đương (0,116 so với 0,119), QWK thấp hơn (0,556 so với 0,630) |
| 8 | Thêm bước kiểm tra kiến thức riêng với Gemma | Bắt được 17/18 câu sai nhưng báo oan 5/18 câu đúng, không đưa vào |
| 9 | Đem tham số hiệu chỉnh của Mohler vào phỏng vấn | Không phù hợp: câu nói ngược từ 0,25 lên 0,50; "không biết" từ 0 lên 0,28. Người chấm Mohler rất rộng tay (trung bình 0,86) |

## C. Kết quả cuối và các giới hạn còn lại

- Gemini và Gemma đã cùng chấm 200 câu trả lời mới ở cấp answer-ID. Báo cáo: `interview_scoring_final200.md`.
- So với Gemma 35/30/20/15, Gemini dùng công thức hệ thống giảm MAE 0,064 và tăng QWK 0,260. CI 95% theo câu hỏi không chứa 0.
- So Gemini 4 tiêu chí với Gemini 35/30/20/15: MAE tốt hơn 0,009, nhưng QWK thấp hơn 0,033. Không thể kết luận 4 tiêu chí tốt hơn trên mọi độ đo.
- 200 câu này thuộc 72 câu hỏi; 67 câu hỏi cũng xuất hiện trong tập ban đầu. Đây là holdout theo câu trả lời, không phải holdout theo câu hỏi; không nên gọi là xác nhận độc lập theo prompt.
- QWK Gemini 4 tiêu chí là 0,529; người-người là 0,445 trên tập này. Vì máy được so với trung bình hai người, không kết luận máy vượt người.
- Chưa có dữ liệu phỏng vấn thật được người chấm; Mohler là câu trả lời ngắn tiếng Anh và không đo tiêu chí riêng.
## D. Hệ thống đang chạy

- Đã dùng công thức chia đều 4 tiêu chí, **vẫn dùng Gemma** vì cấu hình Gemini chưa được bật trong backend, không hiệu chỉnh. Số tương ứng: MAE 0,250, QWK 0,126.
- Phỏng vấn giả lập mới với Gemini và công thức 4 tiêu chí: 22/22 câu đạt ngưỡng đã đặt; transcript do tác giả soạn nên chỉ là kiểm tra chẩn đoán.
- Khi LLM lỗi hoặc hết hạn mức, Evaluator âm thầm chấm theo luật có sẵn (đếm từ, khớp từ khóa); giao diện không báo.
- Hai mức chặn điểm (lạc đề tối đa 0,20; accuracy từ 0,25 trở xuống tối đa 0,35) có từ code cũ và không có nguồn. Với 4 tiêu chí, chúng giúp QWK từ 0,516 lên 0,565 nên được giữ.
