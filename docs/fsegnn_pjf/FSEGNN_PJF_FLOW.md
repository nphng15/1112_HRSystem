# Luồng FSEGNN-PJF: từ CV/JD đến bảng xếp hạng

Tài liệu này mô tả luồng inference của `FSEGNNPJFRanker`, được viết để khớp notebook train `fsegnn_pjf.ipynb` và checkpoint `fsegnn_pjf.pt`.

## 1. Tổng quan

```text
POST /screening/top-k/{job_id}, ranker="fsegnn-pjf"
        |
        v
_do_screening() tạo DataFrame CV (Resume_anon)
        |
        v
FSEGNNPJFRanker.rank_candidates(df, JD, top_k=min(request, 30))
        |
        +-- MiniLM chunk retrieval, chọn Top-30 khi pool > 30
        +-- nạp lazy checkpoint: state_dict + vocab + PMIs + embedding
        +-- tokenize CV/JD, tối đa 384 token mỗi văn bản
        +-- tạo PMI adjacency riêng cho graph CV và JD
        +-- Differential Transformer + GAT
        +-- matcher + KAN -> logits [no fit, fit]
        +-- softmax(logits)[fit] = s_cv
        |
        v
sắp xếp giảm dần theo s_cv, trả/lưu Top-30
        |
        v
screening_results.s_cv_final -> fusion/interview
```

## 2. Dữ liệu vào

`_do_screening` lấy `anonymized_text` vào cột `Resume_anon`, ghép `job.title` và `job.description` thành JD. Văn bản ẩn PII giảm nguy cơ đưa thông tin nhạy cảm vào model, đồng thời vẫn giữ nội dung CV để classifier sử dụng.

CV chỉ được giữ nếu `Resume_str` (cleaned text hoặc fallback anon text) không rỗng, theo quy tắc chung của screening. FSEGNN-PJF thực tế đọc `Resume_anon`.

## 3. Tokenization và vocabulary

Hàm `tokenize` dùng regex của notebook:

```python
re.findall(r"[a-z]+(?:'[a-z]+)?|\d+", text.lower())[:384]
```

Mỗi token được đổi sang ID qua `checkpoint["vocab"]`; token chưa thấy dùng ID `1` (`<UNK>`), padding dùng ID `0` (`<PAD>`). Không được thay tokenizer, vocabulary hay giới hạn 384 token riêng ở backend vì chúng thay đổi không gian input mà checkpoint đã học.

## 4. PMI graph

Checkpoint mang hai bảng PMI độc lập:

| Graph | `pmis` index | Nguồn lúc train |
|---|---:|---|
| CV/resume | `0` | đồng xuất hiện token trong CV của train fold |
| JD | `1` | đồng xuất hiện token trong JD của train fold |

Mỗi token là một node. Cạnh `i -> j` có trọng số PMI dương tra từ bảng tương ứng; cạnh không có PMI bằng 0. GAT thêm self-loop ở thời điểm forward để mọi token hợp lệ có cạnh.

## 5. Model forward

Mỗi phía CV và JD qua cùng kiến trúc nhưng được mã hóa độc lập:

1. Lookup Word2Vec embedding trong checkpoint (128 chiều) và dropout.
2. Hai `DiffBlock` tạo semantic token vectors.
3. Skill attention gộp semantic vectors thành `semantic` vector.
4. Hai GAT layer đọc PMI graph, max-pooling thành `graph` vector.
5. Ghép semantic + graph thành representation 256 chiều cho CV và JD.
6. Tạo cosine, dot-product, bilinear và absolute-difference interaction features.
7. KAN trả logits 2 lớp.

`softmax(logits)[1]` là `P(fit)` và chính là `s_cv` dùng để sắp thứ tự giảm dần.

## 6. Top-K và persistence

Khi pool có hơn 30 CV, MiniLM dùng đúng chunking, cosine-max và model `all-MiniLM-L6-v2` của `NeuralRanker._stage1` để chọn 30 CV. FSEGNN-PJF chỉ inference các candidate này và rerank theo `P(fit)`. Khi pool có 30 CV trở xuống, FSEGNN chấm tất cả và `doc_sim` là `None`.

Tại endpoint screening, backend luôn gọi `top_k=min(body.top_k, 30)`, cùng giới hạn của `NeuralRanker`. Vì vậy 200 CV có chi phí FSEGNN theo 30 CV, thay vì 200 CV.

Mỗi kết quả được ghi:

```text
s_cv_final  = P(fit)
s_cv_sbert  = NULL
s_cv_greedy = NULL
matched_skills = []
rank = vị trí 1..30
```

Sau đó fusion đọc `s_cv_final` như các ranker khác. `screening_results` lưu thêm `ranker_name` và `model_version`; với SQLite DB đã tồn tại, backend tự thêm hai cột ở lần ghi screening kế tiếp mà không xóa dữ liệu cũ.

## 7. Lỗi và vận hành

| Tình huống | Kết quả |
|---|---|
| thiếu `FSEGNN_PJF_MODEL_PATH` và không có path mặc định | worker báo `FileNotFoundError`, server vẫn chạy |
| checkpoint thiếu `state_dict`, `vocab`, `pmis`, `embedding` | worker báo `ValueError` |
| thiếu PyTorch | worker báo hướng dẫn cài requirements |
| checkpoint không khớp kiến trúc notebook | `load_state_dict` thất bại rõ ràng |

Model chỉ nạp khi có screening chọn `fsegnn-pjf`; chọn `greedy` hoặc `neural` không đọc checkpoint.

## 8. Kiểm thử trước khi bật production

1. Đặt `FSEGNN_PJF_MODEL_PATH` đến checkpoint thật.
2. Chạy `python -m pytest tests/test_fsegnn_pjf_ranker.py -q`.
3. Tạo một job và ít nhất hai CV, gọi API với `ranker="fsegnn-pjf"`.
4. Kiểm tra polling trả `status="done"`, `ranker="fsegnn-pjf"`, tối đa 30 kết quả và mọi `s_cv` nằm trong 0--1.
5. Đánh giá NDCG@10, MRR, Recall@k và calibration/fusion trên golden dataset trước khi đưa vào mặc định.
