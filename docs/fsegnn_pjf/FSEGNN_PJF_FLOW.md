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
        +-- nạp lazy checkpoint: state_dict + vocab + PMIs + embedding + metadata
        +-- tokenize CV/JD theo max_tokens trong metadata (checkpoint train hiện tại: 384)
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

Mỗi token được đổi sang ID qua `checkpoint["vocab"]`; token chưa thấy dùng ID `1` (`<UNK>`), padding dùng ID `0` (`<PAD>`). Giới hạn token lấy từ `checkpoint["metadata"]["max_tokens"]`, không hard-code riêng ở backend.

Notebook và backend cùng map mọi token ngoài vocabulary về một node `<UNK>`. Đây là lựa chọn tương thích checkpoint; paper mô tả giữ các từ có Word2Vec nhưng không định nghĩa cùng contract OOV này.

## 4. PMI graph

Checkpoint mang hai bảng PMI độc lập:

| Graph | `pmis` index | Nguồn lúc train |
|---|---:|---|
| CV/resume | `0` | đồng xuất hiện token trong CV của train fold |
| JD | `1` | đồng xuất hiện token trong JD của train fold |

PMI được fit riêng trên CV và JD của train fold: cửa sổ đồng xuất hiện ±2, PMI dùng unigram count trên tổng token và joint count trên tổng directed co-occurrence event, chỉ giữ PMI dương. Khi dựng graph cho sample, notebook dùng vị trí token làm node và tra PMI cho mọi cặp vị trí khác nhau; không giới hạn cạnh theo khoảng cách 2. Backend giữ đúng chính sách này để tương thích checkpoint. Paper mô tả graph từ vô hướng và cạnh được dựng trong sliding window, nên đây không phải graph construction giống hệt paper. Ma trận adjacency lưu giá trị PMI, nhưng GAT hiện chuyển nó thành edge mask bằng `adj > 0`; độ lớn PMI không được dùng trong attention coefficient. GAT thêm self-loop ở thời điểm forward.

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

Khi pool có hơn 30 CV, MiniLM dùng đúng chunking, cosine-max và model `all-MiniLM-L6-v2` của `NeuralRanker._stage1` để chọn 30 CV. Đây là tầng nhóm bổ sung, không thuộc paper gốc; Recall@30 của MiniLM đặt trần cho toàn pipeline. FSEGNN-PJF inference các candidate này và rerank theo `P(fit)`. Khi pool có 30 CV trở xuống, FSEGNN chấm tất cả và `doc_sim` là `None`.

Tại endpoint screening, backend luôn gọi `top_k=min(body.top_k, 30)`, cùng giới hạn của `NeuralRanker`. Vì vậy 200 CV có chi phí FSEGNN theo 30 CV, thay vì 200 CV.

Mỗi kết quả được ghi:

```text
s_cv_final  = P(fit)
s_cv_sbert  = cosine MiniLM nếu pool > 30, ngược lại NULL
s_cv_greedy = NULL
matched_skills = []
rank = vị trí 1..30
```

Sau đó fusion đọc `s_cv_final` như các ranker khác. `screening_results` lưu thêm `ranker_name` và `model_version`; với SQLite DB đã tồn tại, backend tự thêm hai cột ở lần ghi screening kế tiếp mà không xóa dữ liệu cũ.

## 7. Lỗi và vận hành

| Tình huống | Kết quả |
|---|---|
| thiếu `FSEGNN_PJF_MODEL_PATH` và không có path mặc định | worker báo `FileNotFoundError`, server vẫn chạy |
| checkpoint thiếu `state_dict`, `vocab`, `pmis`, `embedding` hoặc metadata | worker báo `ValueError`; export lại từ notebook hiện tại |
| thiếu PyTorch | worker báo hướng dẫn cài requirements |
| checkpoint không khớp kiến trúc notebook | `load_state_dict` thất bại rõ ràng |

Model chỉ nạp khi có screening chọn `fsegnn-pjf`; chọn `greedy` hoặc `neural` không đọc checkpoint.

`_adj` và GAT hiện dùng ma trận dày nên chi phí vẫn tăng theo bình phương số token. Kết quả CPU hiện tại: inference hai CV mất 3,12 giây trong pytest; luồng MiniLM thật + rerank 30 CV mất 32,45 giây. Đây là số đo integration trên image Docker, không phải SLA production; xem [FSEGNN_PJF_TEST_REPORT.md](FSEGNN_PJF_TEST_REPORT.md).

## 8. Kiểm thử trước khi bật production

1. Đặt `FSEGNN_PJF_MODEL_PATH` đến checkpoint thật.
2. Chạy `python -m pytest tests/test_fsegnn_pjf_ranker.py -q`.
3. Tạo một job và ít nhất hai CV, gọi API với `ranker="fsegnn-pjf"`.
4. Kiểm tra polling trả `status="done"`, `ranker="fsegnn-pjf"`, tối đa 30 kết quả và mọi `s_cv` nằm trong 0--1.
5. Chạy `python scripts/benchmark_fsegnn_pjf.py --seed 42`; chỉ báo cáo MiniLM Recall@30 khi dataset có hơn 30 candidate và có cả positive/negative cho cùng JD.
6. Đánh giá calibration/fusion trên golden dataset trước khi đưa ranker vào mặc định.
