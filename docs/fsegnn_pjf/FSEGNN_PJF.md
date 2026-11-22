# FSEGNN-PJF: xếp hạng CV bằng FSE-GNN-PJF

`FSEGNNPJFRanker` ([backend/app/rag/fsegnn_pjf_ranker.py](../../backend/app/rag/fsegnn_pjf_ranker.py)) xếp hạng CV theo JD bằng mô hình phân loại phù hợp CV--JD. Hàm `rank_candidates` có cùng các tham số chính và trả về các khóa cốt lõi giống `GreedyMatcher` và `NeuralRanker`, nên phần lưu screening và fusion phía sau không cần đổi.

Luồng từ CV/JD đến bảng xếp hạng nằm trong [FSEGNN_PJF_FLOW.md](FSEGNN_PJF_FLOW.md).

- **Tầng 1:** MiniLM `all-MiniLM-L6-v2` chấm theo đoạn CV, lấy Top-30 như NeuralRanker.
- **Tầng 2:** FSEGNN-PJF (Differential Transformer, GAT, matcher, KAN) rerank Top-30.
- **Graph encoder:** GAT đọc đồ thị đồng xuất hiện token, với cạnh có trọng số PMI.
- **Matcher:** cosine, dot-product, bilinear và interaction features được KAN phân loại `fit` / `no fit`.
- **Điểm xếp hạng:** xác suất softmax của lớp `fit`.

## Mô hình

Checkpoint đã huấn luyện là `fsegnn_pjf.pt`. Khác với Cross-Encoder Hugging Face, checkpoint PyTorch này chứa cả `state_dict`, `vocab`, `pmis` và ma trận Word2Vec embedding. Bốn artifact đó bắt buộc phải đi cùng nhau vì vocabulary và PMI quyết định ID token và cạnh graph lúc inference.

Checkpoint được tạo bởi notebook `fsegnn_pjf.ipynb` với các cấu hình inference cố định:

| Cấu hình | Giá trị |
|---|---:|
| embedding dimension | 128 |
| Differential Transformer layers / heads | 2 / 8 |
| GAT heads | 8 |
| KAN output classes | 2 (`no fit`, `fit`) |
| token tối đa mỗi CV/JD | 384 |
| batch FSEGNN inference | 4 CV |
| MiniLM candidate cap | 30 CV |

**Nơi lưu.** Không commit checkpoint vào Git. Đặt file tại vị trí local, mặc định là:

```text
fsegnn_pjf/fsegnn_pjf.pt
```

hoặc trỏ biến môi trường tới file đó:

```powershell
$env:FSEGNN_PJF_MODEL_PATH = "D:\University\1112_HRSystem\fsegnn_pjf\fsegnn_pjf.pt"
setx FSEGNN_PJF_MODEL_PATH "D:\University\1112_HRSystem\fsegnn_pjf\fsegnn_pjf.pt"
```

Checkpoint dùng `torch.load(..., weights_only=False)` vì nó chứa artifact NumPy/Python ngoài tensor. Chỉ sử dụng checkpoint đáng tin cậy.

## Dùng trong code

```python
from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker

ranker = FSEGNNPJFRanker()  # chỉ nạp checkpoint tại lần rank đầu
top = ranker.rank_candidates(resumes_df, job_description, top_k=10)
```

`resumes_df` cần các cột `ID`, `Resume_str`, `Category`. Adapter lower-case text, token hóa bằng regex giống hệt notebook train và cắt mỗi văn bản ở 384 token. Nó không dùng `job_skills`; model học từ toàn văn JD.

## Dùng qua API

Trong `POST /api/v1/screening/top-k/{job_id}`, chọn ranker bằng body hoặc biến môi trường:

| Cách | Ví dụ |
|---|---|
| `ranker` trong request | `{"top_k": 10, "ranker": "fsegnn-pjf"}` |
| `HR_RANKER` nếu request không có `ranker` | `set HR_RANKER=fsegnn-pjf` |

Giá trị hợp lệ là `greedy`, `neural`, `fsegnn-pjf`; mặc định vẫn là `greedy`.

Giống `neural`, API **giới hạn và lưu tối đa Top-30**: `top_k=min(request.top_k, 30)`. Việc này làm nhất quán với luồng screening/fusion hiện tại; response trạng thái sẽ có `count` bằng số kết quả thực tế, không phải giá trị `top_k` lớn hơn 30 mà client đã yêu cầu.

Với `fsegnn-pjf`, khối cache embedding của `GreedyMatcher` được bỏ qua. MiniLM stage 1 tự tải từ Hugging Face ở lần chạy đầu; FSEGNN chỉ nạp checkpoint ở lần rerank đầu tiên. Kết quả được lưu như sau:

| Trường DB | Giá trị FSEGNN-PJF |
|---|---|
| `s_cv_final` | xác suất lớp `fit` |
| `s_cv_sbert` | cosine MiniLM khi pool > 30; `NULL` nếu FSEGNN chấm toàn bộ pool |
| `s_cv_greedy` | `NULL` |
| `matched_skills` | `[]` |

## Kết quả trả về

| Khóa | Ý nghĩa |
|---|---|
| `resume_id`, `category`, `rank` | giống các ranker khác |
| `s_cv` | xác suất softmax lớp `fit`, 0--1 |
| `doc_sim`, `skill_coverage` | `None`; model không trả hai metric đó |
| `matched_skills` | `[]`; model không có cặp kỹ năng giải thích trực tiếp |
| `model` | chuỗi `fsegnn-pjf` |

## Ghi chú khi review và merge

1. `s_cv` là xác suất classifier, không cùng ý nghĩa với độ phủ skill của `GreedyMatcher` hay sigmoid Cross-Encoder của `NeuralRanker`. Cần đánh giá lại `alpha`/`beta` của fusion trước khi bật mặc định.
2. Model được train trên nhãn nhị phân `fit` và `no fit`. Điểm là xác suất theo phân phối dataset train, không phải khẳng định tuyển dụng; không dùng ngưỡng cứng nếu chưa hiệu chỉnh trên dữ liệu HR thực tế.
3. Không có giải thích per-skill. UI hiện sẽ hiển thị các ô SBERT/Greedy là `0` hoặc rỗng, còn `S_CV Final` là điểm đúng.
4. Khi số CV vượt 30, MiniLM lọc Top-30 theo đoạn trước; FSEGNN chỉ chấm và rerank các CV này, cùng chiến lược hai tầng của `NeuralRanker`.

## Docker

Compose mount `../fsegnn_pjf` vào `/models/fsegnn_pjf` ở chế độ read-only và đặt `FSEGNN_PJF_MODEL_PATH=/models/fsegnn_pjf/fsegnn_pjf.pt`. CPU-only PyTorch đã có trong Dockerfile; không cần `torch-geometric` vì notebook triển khai GAT bằng PyTorch thuần.

## Kiểm tra đã thêm

- `tests/test_fsegnn_pjf_ranker.py`: tokenizer/cắt 384 token, contract output và smoke test checkpoint khi đặt `FSEGNN_PJF_MODEL_PATH`.
- Cần chạy benchmark golden dataset và kiểm tra fusion với checkpoint thật trước khi chọn nó làm mặc định.
