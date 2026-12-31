# Ghi chú nội bộ: những phần chưa đạt khi chấm điểm phỏng vấn

Ghi lại để tra cứu và chuẩn bị trả lời câu hỏi. Phần cải tiến nằm ở `interview_scoring_gemini.md`. F1@K không ghi ở đây, xem `f1k_gemini_pilot.md`.

## A. Phiên bản ban đầu

| # | Vấn đề | Bằng chứng | Xử lý |
|---|---|---|---|
| 1 | Bản đầu chọn trọng số theo kinh nghiệm, không có căn cứ | Đây là lỗi thiết kế ban đầu; không dùng công thức này làm baseline hay cách chấm đề xuất trong kết quả cuối | Dùng trung bình đều 4 tiêu chí |
| 2 | Mức đồng thuận với người thấp | 200 câu đầu tiên: Spearman 0,355, MAE 0,211, QWK 0,263. MAE còn kém hơn luôn đoán trung vị (0,178) | Đổi model |
| 3 | Gemma 4B chấp nhận kiến thức bị nói ngược | Transcript giả lập: 5/8 câu sai được từ 0,625 điểm trở lên. Ví dụ "stack là FIFO, queue là LIFO" được 0,75 | Gemini: 0/8 câu |
| 4 | Gemma chấm oan câu đúng nhưng lời nói bị nhận dạng lỗi | Câu về deadlock được 0,375, Gemini cho 0,875 | Đổi model |
| 5 | Chấm chặt tay | Thấp hơn người 0,114–0,160 điểm tùy tập | Gemini + 4 tiêu chí còn lệch −0,092. Hiệu chỉnh chỉ dùng để phân tích |

## B. Những thứ đã thử nhưng không như mong đợi

| # | Đã thử | Kết quả |
|---|---|---|
| 6 | Chỉ tính Chính xác và Đầy đủ | Thăm dò trên 126 câu không tốt bằng tính đủ bốn tiêu chí; phương án này đã bỏ |
| 6c | Chia đều 4 tiêu chí nhưng không có luật chặn (Gemini, 126 câu) | QWK 0,516, thấp hơn khi có luật chặn (0,565); MAE 0,146 so với 0,150. Không có luật chặn thì câu trôi chảy nhưng sai vẫn được cộng điểm |
| 7 | Hiệu chỉnh bằng hồi quy tuyến tính thay cho khớp trung bình và độ lệch chuẩn | MAE tương đương (0,116 so với 0,119), QWK thấp hơn (0,556 so với 0,630) |
| 8 | Thêm bước kiểm tra kiến thức riêng với Gemma | Bắt được 17/18 câu sai nhưng báo oan 5/18 câu đúng, không đưa vào |
| 9 | Đem tham số hiệu chỉnh của Mohler vào phỏng vấn | Không phù hợp: câu nói ngược từ 0,25 lên 0,50; "không biết" từ 0 lên 0,28. Người chấm Mohler rất rộng tay (trung bình 0,86) |

## C. Kết quả cuối và các giới hạn còn lại

- Gemini và Gemma đã cùng chấm 200 câu trả lời mới ở cấp answer-ID. Báo cáo: `interview_scoring_final200.md`.
- Kết quả cuối chỉ so các model với cùng công thức hệ thống 4 tiêu chí; không dùng trọng số cũ làm baseline.
- 200 câu này thuộc 72 câu hỏi; 67 câu hỏi cũng xuất hiện trong tập ban đầu. Đây là holdout theo câu trả lời, không phải holdout theo câu hỏi; không nên gọi là xác nhận độc lập theo prompt.
- QWK Gemini 4 tiêu chí là 0,529; người-người là 0,445 trên tập này. Vì máy được so với trung bình hai người, không kết luận máy vượt người.
- Stress test Qwen3 4B trên 36 cặp câu đúng/sai: 36/36 câu đúng đạt ngưỡng, nhưng 2/36 câu sai được ≥0,60. Model bỏ qua lỗi ổn định của quicksort/merge sort (điểm 1,0) và đảo trade-off của database index (điểm 0,812). Bộ test do tác giả soạn, chỉ chẩn đoán; không phải ước lượng tỷ lệ lỗi thực tế.
- Chưa có dữ liệu phỏng vấn thật được người chấm; Mohler là câu trả lời ngắn tiếng Anh và không đo tiêu chí riêng.
## D. Hệ thống đang chạy

- Đã dùng công thức chia đều 4 tiêu chí, model mặc định là `qwen3:4b-instruct-2507-q4_K_M` (thay `gemma3:4b`), không hiệu chỉnh. Số tương ứng trên 200 câu cuối: MAE 0,182, QWK 0,402.
- Đã thử trọn luồng với Qwen: nạp CV, xếp hạng, phỏng vấn dạng chữ, chấm, tổng hợp điểm, xuất báo cáo. Chưa thử phỏng vấn video với Qwen.
- Phỏng vấn giả lập mới với Gemini và công thức 4 tiêu chí: 22/22 câu đạt ngưỡng đã đặt; transcript do tác giả soạn nên chỉ là kiểm tra chẩn đoán.
- Đã sửa: trước đây khi LLM lỗi hoặc hết hạn mức, Evaluator âm thầm chấm theo luật (đếm từ, khớp từ khóa). Nay hệ thống báo lỗi, không lưu câu đó và cho ứng viên gửi lại.
- Hai mức chặn điểm (lạc đề tối đa 0,20; accuracy từ 0,25 trở xuống tối đa 0,35) có từ code cũ và không có nguồn. Với 4 tiêu chí, chúng giúp QWK từ 0,516 lên 0,565 nên được giữ.
