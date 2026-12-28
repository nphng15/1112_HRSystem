# FSEGNN-PJF: xếp hạng CV bằng FSE-GNN-PJF

`FSEGNNPJFRanker` ([backend/app/rag/fsegnn_pjf_ranker.py](../../backend/app/rag/fsegnn_pjf_ranker.py)) xếp hạng CV theo JD bằng mô hình phân loại phù hợp CV--JD. Hàm `rank_candidates` có cùng các tham số chính và trả về các khóa cốt lõi giống `GreedyMatcher` và `NeuralRanker`, nên phần lưu screening và fusion phía sau không cần đổi.

Luồng từ CV/JD đến bảng xếp hạng nằm trong [FSEGNN_PJF_FLOW.md](FSEGNN_PJF_FLOW.md).
Đối chiếu từng feedback của PR nằm trong [REVIEW_RESPONSE.md](REVIEW_RESPONSE.md).

Đây là bản triển khai dựa trên kiến trúc FSEGNN-PJF và có mở rộng cho hệ thống, chưa phải reproduction đầy đủ của paper. Dataset/nhãn, contract OOV, cách dựng adjacency cho từng sample và tầng MiniLM Top-30 là các điểm cần đọc cùng tài liệu này khi so sánh kết quả.

## Mức độ reproduction so với paper

Không nên mô tả toàn pipeline này là full reproduction. Code tái hiện các khối chính của kiến trúc theo paper, nhưng protocol dữ liệu, graph và huấn luyện không đủ giống để tái lập các con số trong paper:

| Thành phần | Trạng thái | Giải thích |
|---|---|---|
| Differential Attention/Transformer | Tái hiện khối kiến trúc | Có differential attention, RMS normalization, 2 layers, 8 heads và FFN 2048; residual/pre-norm wrapper là quyết định của notebook |
| Semantic attention, GAT, matcher và Cubic KAN | Tái hiện khối kiến trúc | Có self-attention pooling, 2-layer GAT, cosine/dot/bilinear/interaction và cubic B-spline KAN; backend nạp đúng state dict của notebook |
| Dataset và nhãn | Không reproduction | Paper dùng 4.278 mẫu tuyển dụng riêng và báo cáo Accuracy/Precision/Recall/F1/AUC; nhóm dùng dataset/label split khác, 5-fold selection và ranking benchmark, nên không so trực tiếp các con số |
| Đơn vị đầu vào | Khác paper | Paper mô tả chuỗi skill và node từ; notebook token hóa phẳng toàn văn bằng regex, cắt 384 token và dùng từng vị trí token làm node |
| Word2Vec | Khác paper | Paper nói dùng pretrained Word2Vec; notebook tự fit skip-gram riêng trên training portion của mỗi fold |
| PMI và sample adjacency | Khớp notebook, khác paper | Cùng dùng window 2 để thống kê, nhưng notebook đếm directed event rồi tra PMI trên mọi cặp vị trí; paper mô tả graph vô hướng với cạnh trong sliding window |
| Dùng PMI trong GAT | Khác cách diễn đạt paper | Ma trận lưu giá trị PMI nhưng GAT hiện dùng `adj > 0` làm edge mask; độ lớn PMI không đi vào attention coefficient |
| OOV `<UNK>` | Khớp notebook, khác mô tả paper | Token ngoài vocabulary cùng map về `<UNK>` |
| Training protocol | Reproduction một phần | Khớp AdamW, learning rate 0,0005 và các kích thước chính; notebook dùng batch 4 thay vì 128 của paper, đồng thời bổ sung dropout, scheduler, clipping, early stopping và chọn best trong 5 folds |
| MiniLM Top-30 | Mở rộng sản phẩm | Không thuộc paper; chỉ dùng khi pool >30 để giảm chi phí FSEGNN |
| Chọn best fold 2 | Quy trình thực nghiệm của nhóm | Chọn theo validation Macro-F1 cao nhất trong lần chạy 5-fold |

Vì vậy tên chính xác là **implementation dựa trên FSEGNN-PJF, có mở rộng MiniLM retrieval**, không phải full reproduction. Chỉ có thể tuyên bố full reproduction nếu tái lập cả dataset, preprocessing, graph construction, training protocol và evaluation protocol của paper.

- **Tầng 1:** MiniLM `all-MiniLM-L6-v2` chấm theo đoạn CV, lấy Top-30 như NeuralRanker.
- **Tầng 2:** FSEGNN-PJF (Differential Transformer, GAT, matcher, KAN) rerank Top-30.
- **Graph encoder:** PMI dương quyết định cạnh trong đồ thị token-position; GAT hiện dùng edge mask, không nhân attention với độ lớn PMI.
- **Matcher:** cosine, dot-product, bilinear và interaction features được KAN phân loại `fit` / `no fit`.
- **Điểm xếp hạng:** xác suất softmax của lớp `fit`.

## Mô hình

Checkpoint `fsegnn_pjf.pt` được xuất từ notebook `fsegnn_pjf.ipynb` trong workspace; đây là artifact local của nhóm, không phải model tải từ Hugging Face. Checkpoint chứa `state_dict`, `vocab`, `pmis`, embedding và metadata provenance. Metadata được bổ sung sau lần train bằng cách đối chiếu notebook/config và bảng kết quả 5-fold của nhóm; không có tensor trọng số nào bị đổi (`0` tensor thay đổi). Vì checkpoint gốc chưa tự mang đủ provenance, SHA256 gốc được giữ riêng trong manifest để audit. Backend từ chối checkpoint thiếu metadata nhằm tránh gán nhầm cấu hình hoặc fold. SHA256 của checkpoint gốc và artifact sau metadata, kích thước và recipe đầy đủ nằm trong [CHECKPOINT_MANIFEST.json](CHECKPOINT_MANIFEST.json).

Checkpoint được tạo bởi notebook `fsegnn_pjf.ipynb` với các cấu hình inference cố định:

| Cấu hình | Giá trị |
|---|---:|
| embedding dimension | 128 |
| Differential Transformer layers / heads | 2 / 8 |
| GAT heads | 8 |
| KAN output classes | 2 (`no fit`, `fit`) |
| token tối đa mỗi CV/JD | 384 (đọc từ metadata checkpoint) |
| batch FSEGNN inference | 4 CV |
| MiniLM candidate cap | 30 CV |

**Nơi lưu.** Không commit checkpoint vào Git. Đặt file tại vị trí local, mặc định là:

Tải checkpoint `fsegnn_pjf.pt` từ [Google Drive](https://drive.google.com/file/d/1ZNV2QmopDSrIQ3YSU5cL1hAEihx0yxci/view?usp=sharing). Sau khi tải hoặc mount Drive, đặt file theo đường dẫn dưới đây hoặc cấu hình `FSEGNN_PJF_MODEL_PATH`. Các file `fsegnn_pjf/*.pt`, bao gồm bản gốc local, được `.gitignore` loại khỏi source control.

```text
fsegnn_pjf/fsegnn_pjf.pt
```

hoặc trỏ biến môi trường tới file đó:

```powershell
$env:FSEGNN_PJF_MODEL_PATH = "D:\University\1112_HRSystem\fsegnn_pjf\fsegnn_pjf.pt"
setx FSEGNN_PJF_MODEL_PATH "D:\University\1112_HRSystem\fsegnn_pjf\fsegnn_pjf.pt"
```

Checkpoint dùng `torch.load(..., weights_only=False)` vì nó chứa artifact NumPy/Python ngoài tensor. Chỉ sử dụng checkpoint đáng tin cậy. Metadata lưu model version, fold, giới hạn token, cửa sổ PMI/Word2Vec, chính sách dựng graph và kích thước train/validation; ghi SHA256 của file đã phát hành vào manifest cùng artifact khi chuyển môi trường.

### Checkpoint thuộc fold nào?

Dataset train dùng cột `cv_fold` đã chia sẵn thành 5 folds. Notebook train đủ 5 folds, lưu best checkpoint theo validation Macro-F1 của từng fold rồi chọn fold có Macro-F1 cao nhất để triển khai. **Fold 2 là best fold** với Macro-F1 `0,7077`: `cv_fold=2` làm validation, còn folds 1, 3, 4 và 5 làm training.

| Fold | Train | Validation | Best Macro-F1 |
|---:|---:|---:|---:|
| 1 | 4.981 | 1.260 | 0,6968 |
| **2** | **4.995** | **1.246** | **0,7077** |
| 3 | 5.003 | 1.238 | 0,6322 |
| 4 | 4.982 | 1.259 | 0,6672 |
| 5 | 5.003 | 1.238 | 0,6914 |
| Trung bình ± độ lệch chuẩn | — | — | 0,6790 ± 0,0269 |

Checkpoint triển khai là best checkpoint bên trong fold 2; hệ thống dùng một checkpoint này, không trung bình dự đoán của 5 model.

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
| `doc_sim` | cosine MiniLM khi pool >30; `None` khi FSEGNN chấm toàn bộ pool |
| `skill_coverage` | `None`; model không tính độ phủ skill |
| `matched_skills` | `[]`; model không có cặp kỹ năng giải thích trực tiếp |
| `model` | chuỗi `fsegnn-pjf` |

## Ghi chú khi review và merge

1. `s_cv` là xác suất classifier, không cùng ý nghĩa với độ phủ skill của `GreedyMatcher` hay sigmoid Cross-Encoder của `NeuralRanker`. Cần đánh giá lại `alpha`/`beta` của fusion trước khi bật mặc định.
2. Model được train trên nhãn nhị phân `fit` và `no fit`. Điểm là xác suất theo phân phối dataset train, không phải khẳng định tuyển dụng; không dùng ngưỡng cứng nếu chưa hiệu chỉnh trên dữ liệu HR thực tế.
3. Không có giải thích per-skill. UI hiện sẽ hiển thị các ô SBERT/Greedy là `0` hoặc rỗng, còn `S_CV Final` là điểm đúng.
4. Khi số CV vượt 30, MiniLM lọc Top-30 theo đoạn trước; đây là tầng retrieval do nhóm thêm cho pipeline sản phẩm, không thuộc FSEGNN-PJF trong paper. Recall@30 của bước này giới hạn khả năng thu hồi của toàn pipeline.
5. Cấu hình train notebook hiện dùng 384 token. Không suy ra cấu hình của checkpoint từ output notebook cũ; chỉ metadata của checkpoint được xuất lại mới là provenance có thể kiểm tra.

## Docker

Compose mount `../fsegnn_pjf` vào `/models/fsegnn_pjf` ở chế độ read-only và đặt `FSEGNN_PJF_MODEL_PATH=/models/fsegnn_pjf/fsegnn_pjf.pt`. CPU-only PyTorch đã có trong Dockerfile; không cần `torch-geometric` vì notebook triển khai GAT bằng PyTorch thuần.

## Kiểm tra đã thêm

- `tests/test_fsegnn_pjf_ranker.py`: tokenizer/cắt 384 token, adjacency policy, MiniLM Top-30, contract output và smoke test checkpoint thật.
- `scripts/benchmark_fsegnn_pjf.py`: benchmark MRR/NDCG và kiểm tra dataset có đủ điều kiện đo MiniLM Recall@30 hay không.
- [FSEGNN_PJF_TEST_REPORT.md](FSEGNN_PJF_TEST_REPORT.md): lệnh, môi trường, timing, điểm smoke, benchmark và giới hạn của từng kết quả.
- Golden benchmark hiện tại đã đo MRR/NDCG trên 500 pool hai CV. Vì mỗi pool chỉ có 2 CV (≤30), code bỏ qua MiniLM và đưa cả hai CV thẳng vào FSEGNN; vì vậy các số Top-1/MRR/NDCG chỉ đánh giá FSEGNN trên bài toán xếp hạng hai ứng viên. Recall@30 tính ra 1,0 chỉ vì mọi pool đều nhỏ hơn 30, không phải bằng chứng MiniLM thu hồi tốt. Dataset chưa đủ điều kiện đo **MiniLM Recall@30**; cần mỗi JD có hơn 30 CV được gán positive/negative và kiểm tra calibration/fusion trước khi chọn ranker làm mặc định.
