# Kết quả đánh giá chấm điểm phỏng vấn trên Mohler

- **Bộ chấm:** `EvaluatorAgent`, model `gemma3:4b` (Ollama, Q4_K_M), temperature 0, commit `cb1f298`
- **Dữ liệu:** [nkazi/MohlerASAG](https://huggingface.co/datasets/nkazi/MohlerASAG) (`raw`, `open_ended`, CC BY 4.0), 200/2.273 câu lấy ngẫu nhiên (seed 42), thuộc 73 câu hỏi
- **Số câu không chấm được:** 0
- **Thang điểm:** 0–1. Điểm người là `score_avg / 5`, điểm máy là `s_interview`
- **Trong ngoặc vuông:** khoảng tin cậy 95%, bootstrap 2.000 lần theo câu hỏi

## Kết quả chính

Giống lúc phỏng vấn thật: bộ chấm không có đáp án mẫu.

| | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---|---|---|---|
| **Evaluator (`gemma3:4b`)** | **0,355** [0,205; 0,500] | **0,211** [0,180; 0,244] | **0,263** [0,103; 0,423] | **−0,114** [−0,153; −0,077] |
| Độ dài câu trả lời | 0,041 [−0,119; 0,199] | – | – | – |
| Luôn đoán trung vị (0,900) | – | 0,178 [0,154; 0,206] | – | – |
| Người chấm 1 và người chấm 2 | 0,640 [0,512; 0,750] | 0,160 [0,127; 0,194] | 0,479 [0,360; 0,604] | −0,118 [−0,158; −0,079] (người 2 − người 1) |

## Kết quả phụ: có đưa đáp án mẫu

| | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |
|---|---|---|---|---|
| Evaluator + đáp án mẫu | 0,594 [0,494; 0,685] | 0,207 [0,185; 0,229] | 0,348 [0,245; 0,460] | −0,149 [−0,181; −0,116] |

## Ý nghĩa các độ đo

- **Spearman:** máy có xếp câu tốt trên câu yếu giống người không. Càng gần 1 càng tốt.
- **MAE:** trung bình máy lệch người bao nhiêu điểm. Càng nhỏ càng tốt.
- **QWK:** mức đồng thuận trên thang 0–5, lệch càng xa bị phạt càng nặng. Càng gần 1 càng tốt.
- **Máy − người:** số âm nghĩa là máy chấm chặt hơn người.

## Nhận xét

- Evaluator còn cách xa mức đồng thuận giữa hai người chấm, ở cả Spearman và QWK.
- MAE của Evaluator chưa tốt hơn việc luôn đoán 0,9, vì 61% câu được người chấm ở mức cao nhất.
- Evaluator chấm chặt hơn người trung bình 0,114 điểm.
- Khi có đáp án mẫu, Spearman tăng rõ rệt (0,355 → 0,594). Hệ thống hiện chưa có đáp án mẫu lúc phỏng vấn thật.

## Giới hạn

- Mohler là bài viết ngắn của sinh viên về cấu trúc dữ liệu và lập trình, không phải câu trả lời phỏng vấn nói.
- Mohler không có điểm riêng cho từng tiêu chí, nên chỉ kiểm chứng được điểm tổng.
- Mẫu 200 câu nên khoảng tin cậy còn rộng.
