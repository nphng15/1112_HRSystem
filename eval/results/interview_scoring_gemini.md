# Cải tiến và đánh giá chức năng chấm điểm phỏng vấn

**Kết quả benchmark cuối mới nhất (200 câu trả lời Mohler):** xem [`interview_scoring_final200.md`](interview_scoring_final200.md). Các kết quả 126 câu và phân tích hiệu chỉnh bên dưới là giai đoạn thăm dò.

**Lưu ý:** các dòng trọng số 35/30/20/15 bên dưới chỉ lưu dấu vết bản cài đặt cũ trong thăm dò; công thức đó không có cơ sở, không được dùng làm baseline hay đề xuất trong benchmark cuối.

## 1. Mục tiêu

Ở phiên bản đầu, câu trả lời được chấm bằng `gemma3:4b` theo bốn tiêu chí với trọng số 35/30/20/15 chọn theo kinh nghiệm, chưa có thước đo để kiểm chứng. Nghiên cứu dùng một bộ dữ liệu có điểm của người chấm để chọn mô hình và cách tính điểm. Cấu hình được chọn sau đó tự chấm câu trả lời mới, không cần điểm của người.

## 2. Dữ liệu và thước đo

Bộ dữ liệu Mohler (Mohler và cộng sự, 2011) gồm 2.273 câu trả lời ngắn ngành Khoa học máy tính, mỗi câu có điểm của hai người chấm. Điểm chuẩn là trung bình hai người chấm, đưa về thang 0–1 (`score_avg / 5`). Mô hình không được xem đáp án mẫu hay điểm người chấm.

| Độ đo | Ý nghĩa | Vai trò |
|---|---|---|
| MAE ↓ | Điểm máy lệch điểm người bao nhiêu | Chính |
| QWK ↑ | Mức điểm của máy có khớp với người không | Chính |
| Spearman ↑ | Máy có phân biệt câu tốt và câu kém giống người không | Bổ trợ |
| Máy − người | Máy chấm chặt (âm) hay lỏng (dương) | Bổ trợ |

Khoảng tin cậy 95% trong ngoặc vuông, bootstrap 2.000 lần theo câu hỏi.

## 3. Các cải tiến

**3.1. Trung bình đều bốn tiêu chí**, thay cho trọng số tự đặt:

> Điểm = (Chính xác + Đầy đủ + Liên quan + Mạch lạc) / 4

*Cơ sở của bốn tiêu chí.* Bốn tiêu chí có từ thiết kế ban đầu của hệ thống và phù hợp với các tiêu chí đánh giá câu trả lời trong tài liệu. Cortes và cộng sự (2026) nêu chính xác, liên quan, rõ ràng và đầy đủ làm ví dụ về các tiêu chí chuyên gia dùng để chấm câu trả lời. Định nghĩa từng tiêu chí được đối chiếu như sau:

| Tiêu chí | Định nghĩa trong tài liệu | Nguồn |
|---|---|---|
| Chính xác (accuracy) | Correctness: có đủ các dữ kiện liên quan và không có lỗi | Wang và cộng sự (2024) |
| Mạch lạc (coherence) | Coherence: diễn đạt nhất quán và rõ ràng | Wang và cộng sự (2024) |
| Đầy đủ (completeness) | Completeness: bao quát mọi khía cạnh thiết yếu của câu hỏi | Cortes và cộng sự (2026) |
| Liên quan (relevance) | Relevance: đi thẳng vào chủ đề câu hỏi, không lan man | Cortes và cộng sự (2026) |

Cortes và cộng sự (2026) đánh giá câu trả lời ngành Khoa học máy tính. Wang và cộng sự (2024) đánh giá câu trả lời của mô hình ngôn ngữ bằng người chấm.

*Cơ sở của trung bình đều.* Lee và cộng sự (2024) lấy trung bình điểm các tiêu chí khi chấm bằng LLM. Kamoda và cộng sự (2025) tính điểm tổng của câu trả lời từ điểm từng khía cạnh, và khi GPT-4 chấm thì trọng số bằng nhau cho tương quan với người gần như tương đương trọng số học từ dữ liệu. Bobko và cộng sự (2007) cũng cho thấy trọng số bằng nhau phù hợp trong nhiều trường hợp.

Hai luật chặn của hệ thống được giữ lại: câu lạc đề tối đa 0,20; câu có Chính xác từ 0,25 trở xuống tối đa 0,35. Luật này ngăn câu trôi chảy nhưng sai kiến thức được điểm cao. Hai mức chặn là quyết định thiết kế.

**3.2. Thay mô hình ngôn ngữ.** `gemma3:4b` được thay bằng `gemini-3.5-flash-lite`, giữ nguyên prompt và temperature 0. Lựa chọn dựa trên kết quả ở mục 4.

## 4. Kết quả

### 4.1. Kết quả chính: 126 câu, 21 câu hỏi

Mọi cấu hình đều tự chấm, không hiệu chỉnh theo người.

| Mô hình | Công thức | MAE ↓ | QWK ↑ | Spearman ↑ | Máy − người |
|---|---|---:|---:|---:|---:|
| Gemma (ban đầu) | 35/30/20/15 | 0,257 | 0,113 | 0,302 | −0,160 |
| Gemma | Trung bình đều 4 tiêu chí | 0,250 | 0,126 | 0,302 | −0,149 |
| Gemini | 35/30/20/15 | 0,163 | 0,560 | 0,649 | −0,110 |
| **Gemini** | **Trung bình đều 4 tiêu chí** | **0,150** | **0,565** | **0,661** | **−0,092** |
| Người chấm 1 và người chấm 2 | | 0,148 | 0,594 | 0,619 | −0,092 |

| Thay đổi | Giữ nguyên | MAE | QWK | Spearman |
|---|---|---:|---:|---:|
| Gemma → Gemini | Trung bình đều 4 tiêu chí | −0,100 [−0,163; −0,044] | +0,439 [+0,209; +0,656] | +0,359 [+0,134; +0,600] |
| 35/30/20/15 → trung bình đều | Gemini | −0,013 [−0,018; −0,009] | +0,005 [−0,014; +0,024] | +0,012 [−0,005; +0,041] |
| **Tổng so với ban đầu** | | **−0,107** [−0,172; −0,051] | **+0,452** [+0,225; +0,663] | **+0,359** [+0,134; +0,601] |

### 4.2. Vì sao dùng bốn tiêu chí

Phương án chỉ tính Chính xác và Đầy đủ cũng được thử, với lập luận rằng hai tiêu chí này đo trực tiếp kiến thức. Kết quả với Gemini kém hơn:

| Công thức | MAE ↓ | QWK ↑ | Spearman ↑ | Máy − người |
|---|---:|---:|---:|---:|
| Trung bình đều 2 tiêu chí | 0,214 | 0,464 | 0,616 | −0,183 |
| **Trung bình đều 4 tiêu chí** | **0,150** | **0,565** | **0,661** | **−0,092** |
| Chênh lệch | −0,064 [−0,082; −0,045] | +0,101 [+0,033; +0,169] | +0,045 [+0,004; +0,104] | |

Vì vậy hệ thống tính cả bốn tiêu chí.

### 4.3. Phân tích sai lệch bằng hiệu chỉnh

Hiệu chỉnh được dùng để tìm nguồn sai lệch, **không chạy trong hệ thống**. Điểm máy (phương án hai tiêu chí) được biến đổi tuyến tính để khớp trung bình và độ lệch chuẩn của điểm người:

> Điểm hiệu chỉnh = (Điểm − TB máy) × SD người / SD máy + TB người

Phép biến đổi cùng dạng với Attali và Burstein (2006) và Scarlatos và cộng sự (2025). Quy trình ước lượng tham số trên một tập, cố định rồi áp dụng cho tập khác tương tự Hong và cộng sự (2026). Tham số ước lượng trên 200 câu, 58 câu hỏi khác, trước khi chấm 126 câu này.

| Gemini, 2 tiêu chí | MAE ↓ | QWK ↑ | Spearman ↑ | Máy − người |
|---|---:|---:|---:|---:|
| Không hiệu chỉnh | 0,214 | 0,464 | 0,616 | −0,183 |
| Có hiệu chỉnh | 0,111 | 0,690 | 0,614 | +0,002 |

Khoảng một nửa sai lệch mang tính hệ thống: mô hình chấm chặt hơn người chấm nhưng vẫn phân biệt câu tốt và câu kém ở mức gần với sự đồng thuận giữa hai người chấm. Phần còn lại là khác biệt thật trong đánh giá.

Hệ thống không áp dụng hiệu chỉnh vì mức độ chặt hay lỏng của người chấm khác nhau giữa các tổ chức và vị trí tuyển dụng, và chưa có dữ liệu phỏng vấn được người chấm để ước lượng tham số phù hợp.

### 4.4. Phỏng vấn giả lập

Ba transcript soạn sẵn trả lời cùng 8 câu hỏi, chạy qua đúng luồng kiểm duyệt và chấm điểm. Bảng này đo khi hệ thống dùng công thức hai tiêu chí, cho cả hai mô hình.

| | Gemma | Gemini |
|---|---:|---:|
| Ứng viên trả lời đúng | 0,703 | **0,953** |
| Ứng viên nói ngược hoặc sai kiến thức | 0,559 | **0,203** |
| Ứng viên gặp các tình huống khó | 0,297 | 0,328 |
| Số câu chấm đúng mức mong đợi | 16/22 | **22/22** |

Gemini cho cả 8 câu sai điểm Chính xác bằng 0, nên với công thức bốn tiêu chí các câu này vẫn bị chặn ở mức tối đa 0,35.

## 5. Nhận xét

- Cấu hình cải tiến gần với điểm người chấm hơn rõ rệt so với phiên bản đầu, không cần hiệu chỉnh theo người.
- Phần lớn mức cải thiện đến từ việc thay mô hình. Trung bình đều giúp MAE giảm nhẹ; QWK và Spearman chưa khác biệt rõ. Lợi ích chính là không phải tự đặt tỉ lệ.
- MAE và QWK ở mức gần với hai người chấm. Máy được so với trung bình hai người nên không thể kết luận máy tốt hơn người.

## 6. Giới hạn

- **Công thức bốn tiêu chí được chọn sau khi đã xem kết quả của 126 câu này**, nên cần đo lại trên các câu Mohler chưa dùng.
- Tập đo dự kiến 200 câu, báo cáo trên 126 câu đầu của mẫu ngẫu nhiên do giới hạn truy cập API.
- Kết quả đo trên câu trả lời viết ngắn bằng tiếng Anh, chưa đánh giá trên phỏng vấn thật.
- QWK 0,565 chưa đạt mốc 0,70 thường dùng cho chấm tự động. Điểm số mang tính hỗ trợ, quyết định cuối cùng thuộc về nhà tuyển dụng.
- Hệ thống đã dùng công thức bốn tiêu chí. Gemini cần cấu hình khóa API; khi chưa cấu hình, hệ thống chạy Gemma và kết quả tương ứng là dòng "Gemma, trung bình đều 4 tiêu chí".

## Chạy lại

```bash
python eval/run_eval_calibration.py report --data data/mohler/raw-oe-00001.parquet --n 126
```

## Tài liệu tham khảo

- Attali, Y., & Burstein, J. (2006). Automated essay scoring with e-rater V.2. *Journal of Technology, Learning, and Assessment*, 4(3).
- Bobko, P., Roth, P. L., & Buster, M. A. (2007). The usefulness of unit weights in creating composite scores. *Organizational Research Methods*, 10(4), 689–709. https://doi.org/10.1177/1094428106294734
- Cortes, E. G., Vieira, R., & Barone, D. A. C. (2026). Beyond accuracy: completeness and relevance metrics for evaluating the quality of long answers. *Language Resources and Evaluation*, 60, 58. https://doi.org/10.1007/s10579-026-09936-6
- Hong, Y., Yao, H., Shen, B., Xu, W., Wei, H., & Dong, Y. (2026). From rubrics to reliable scores: Evidence-grounded text evaluation with LLM judges. *EMNLP 2026*. https://aclanthology.org/2026.emnlp-main.566/
- Kamoda, G., Asai, A., Brassard, A., & Sakaguchi, K. (2025). Quantifying the influence of evaluation aspects on long-form response assessment. *COLING 2025*, 8787–8808. https://aclanthology.org/2025.coling-main.588/
- Lee, S., Cai, Y., Meng, D., Wang, Z., & Wu, Y. (2024). Unleashing large language models' proficiency in zero-shot essay scoring. *Findings of EMNLP 2024*. https://aclanthology.org/2024.findings-emnlp.10/
- Mohler, M., Bunescu, R., & Mihalcea, R. (2011). Learning to grade short answer questions using semantic similarity measures and dependency graph alignments. *ACL-HLT 2011*.
- Scarlatos, A., Fernandez, N., Ormerod, C., Lottridge, S., & Lan, A. (2025). SMART: Simulated students aligned with item response theory for question difficulty prediction. *EMNLP 2025*. https://aclanthology.org/2025.emnlp-main.1274/
- Wang, Z., Dong, Y., Zeng, J., Adams, V., Sreedhar, M. N., Egert, D., Delalleau, O., Scowcroft, J., Kant, N., Swope, A., & Kuchaiev, O. (2024). HelpSteer: Multi-attribute helpfulness dataset for SteerLM. *NAACL 2024*, 3371–3384. https://aclanthology.org/2024.naacl-long.185/
