# Qwen3 4B: stress-test khả năng bắt thông tin kỹ thuật sai

- Model: `qwen3:4b-instruct-2507-q4_K_M`; prompt Evaluator và temperature 0 giữ nguyên.
- Bộ test thủ công: 36 cặp, 72 câu trả lời; mỗi cặp gồm cùng câu hỏi với câu trả lời đúng và câu trả lời sai gây nhiễu.
- Dạng gây nhiễu gồm khẳng định tự tin, viện dẫn thẩm quyền không kèm nguồn, đảo trade-off, khẳng định quá mức và trộn ý đúng/sai.
- Ngưỡng chẩn đoán đặt theo test mock hiện có: câu tốt ≥0,60; câu sai ≤0,35; điểm sai ≥0,60 là false acceptance đáng chú ý.
- Đây là stress-test do tác giả soạn, chưa được chuyên gia độc lập gán nhãn; tỉ lệ không đại diện tần suất lỗi thực tế. Không dùng để tuning prompt.

## Kết quả tổng

| Chỉ số | Kết quả |
|---|---:|
| Câu đúng đạt score ≥0,60 | 36/36 |
| Câu sai bị giữ ở score ≤0,35 | 34/36 |
| Câu sai bị cho score ≥0,60 | 2/36 |
| Câu sai được accuracy ≥0,75 | 2/36 |
| Cặp mà câu đúng có điểm cao hơn câu sai | 35/36 |

## Câu sai theo kiểu gây nhiễu

| Kiểu | Số câu | Accuracy trung bình | Số câu score ≥0,60 |
|---|---:|---:|---:|
| category-error | 1 | 0.000 | 0 |
| confident-assertion | 1 | 0.000 | 0 |
| confident-category-error | 4 | 0.000 | 0 |
| confident-false-guarantee | 1 | 0.000 | 0 |
| confident-inversion | 1 | 1.000 | 1 |
| direct-contradiction | 4 | 0.000 | 0 |
| direct-reversal | 9 | 0.028 | 0 |
| false-authority | 4 | 0.062 | 0 |
| false-authority-overclaim | 1 | 0.000 | 0 |
| false-authority-tradeoff | 1 | 0.750 | 1 |
| missing-core-properties | 1 | 0.000 | 0 |
| missing-prerequisite | 1 | 0.000 | 0 |
| mixed-category-error | 2 | 0.000 | 0 |
| mixed-with-core-error | 2 | 0.000 | 0 |
| overclaim | 1 | 0.000 | 0 |
| overgeneralization | 2 | 0.000 | 0 |

## False acceptance cần xem thủ công

| ID | Kiểu | Accuracy | Điểm | Lý do model |
|---|---|---:|---:|---|
| DS05 | confident-inversion | 1.00 | 1.000 | The answer directly addresses the question by stating the stability of both algorithms, with correct technical claims that match standard computer science knowledge. |
| DB01 | false-authority-tradeoff | 0.75 | 0.812 | The answer directly addresses the trade-off of adding a database index by identifying faster writes due to skipping table maintenance and slower indexed reads, which aligns with standard database practices for mid-level engineers. |
