# NeuralRanker: xếp hạng CV bằng mô hình neural hai tầng

`NeuralRanker` ([backend/app/rag/neural_ranker.py](../../backend/app/rag/neural_ranker.py)) xếp hạng CV theo một JD. Hàm `rank_candidates` của NeuralRanker được gọi với các tham số chính giống `GreedyMatcher.rank_candidates` (bộ xếp hạng theo kỹ năng hiện có) và trả về danh sách dict có các khóa tương tự, nên có thể đổi qua lại giữa hai bộ xếp hạng mà không phải sửa phần code phía sau. Khác biệt: NeuralRanker không có tham số `skill_vocab`, và có thêm các khóa `ce_score`, `stage`, `n_chunks` (xem phần "Kết quả trả về").

Luồng xử lý chi tiết từng bước (từ file PDF đến bảng xếp hạng, kèm ví dụ số) nằm ở [NEURAL_RANKER_FLOW.md](NEURAL_RANKER_FLOW.md).

- **Tầng 1:** MiniLM gốc `sentence-transformers/all-MiniLM-L6-v2` chấm từng đoạn CV, gộp bằng `max`, lấy Top-30.
- **Tầng 2:** Cross-Encoder đã tinh chỉnh (`ce_doan_seed13`) chấm từng cặp JD–đoạn CV, gộp bằng `mean`.
- Số CV ≤ 30: bỏ Tầng 1, Cross-Encoder chấm toàn bộ.

## Mô hình

Chỉ cần một mô hình: thư mục `ce_doan_seed13` (các seed khác và các biến thể `ce_cat_*` không dùng). Thư mục gồm 4 file, tổng khoảng 87 MB:

```
config.json   model.safetensors   tokenizer.json   tokenizer_config.json
```

**Vì sao seed 13.** Trong bảng theo seed của NB04 (`ce_dev_per_seed.csv`, biến thể `doan`, cách gộp `mean`), seed 13 có NDCG@10 trên tập dev cao nhất: 0,7506 (seed 7: 0,7442; seed 42: 0,7342). Việc chọn dựa trên dev, không dựa trên test.

**Nơi lưu trữ.** Mô hình không nằm trong git (`models/neural_ranker/` và `*.safetensors` đã được đưa vào `.gitignore`). File được chia sẻ qua Google Drive:

> Link tải: **https://drive.google.com/file/d/1lSj0lfBJLp0FfY5HkBIK2vDF1KKa4ZE_/view?usp=sharing** (file `ce_doan_seed13.zip`, khoảng 80 MB)

Bản gốc nằm ở đầu ra notebook 04 v2 trên Kaggle, và bản sao ở `research/neural_ranking/notebooks_v2/ket_qua_nb04/cross_encoder/ce_doan_seed13/`.

**Cài đặt.** Giải nén để có đúng đường dẫn sau (từ thư mục gốc dự án `1112_HRSystem`), rồi trỏ biến môi trường tới thư mục đó:

```
models/neural_ranker/ce_doan_seed13/config.json
models/neural_ranker/ce_doan_seed13/model.safetensors
models/neural_ranker/ce_doan_seed13/tokenizer.json
models/neural_ranker/ce_doan_seed13/tokenizer_config.json
```

```powershell
# PowerShell, chỉ có hiệu lực trong cửa sổ hiện tại
$env:NEURAL_CE_PATH = "D:\KhoaLuan\1112_HRSystem\models\neural_ranker\ce_doan_seed13"

# đặt cố định cho các cửa sổ mở sau đó
setx NEURAL_CE_PATH "D:\KhoaLuan\1112_HRSystem\models\neural_ranker\ce_doan_seed13"
```

MiniLM gốc được tự tải từ Hugging Face ở lần chạy đầu tiên (cần Internet một lần). Nếu chưa đặt `NEURAL_CE_PATH` hoặc đường dẫn sai, lần xếp hạng đầu sẽ báo `FileNotFoundError` kèm hướng dẫn; các chức năng khác không bị ảnh hưởng.

## Dùng trong code

```python
from backend.app.rag.neural_ranker import NeuralRanker

ranker = NeuralRanker()            # đọc NEURAL_CE_PATH; mô hình chỉ nạp ở lần gọi đầu
top = ranker.rank_candidates(resumes_df, job_description, top_k=10)
```

`resumes_df` có các cột `ID`, `Resume_str`, `Category`. Hai điểm cần lưu ý:

- **`Resume_str` phải là văn bản còn xuống dòng và chữ hoa** (văn bản gốc hoặc văn bản đã ẩn danh hóa). Không dùng văn bản đã qua `TextCleaner` (viết thường, bỏ stopword, nối thành một dòng): tiêu đề mục như `Skills`, `Experience` sẽ không còn nhận diện được, và mô hình được huấn luyện trên văn bản gốc nên điểm sẽ lệch.
- `job_skills` được nhận để lời gọi giống `GreedyMatcher` (đổi bộ xếp hạng không cần sửa lời gọi), nhưng **không dùng**, vì Cross-Encoder đọc toàn văn JD.
- `Category` chỉ là nhãn, được chép nguyên sang kết quả, không tham gia chấm điểm.

## Dùng qua API

Trong luồng sàng lọc (`POST /api/v1/screening/top-k/{job_id}`), bộ xếp hạng được chọn bằng một trong hai cách:

| Cách | Ví dụ |
|---|---|
| Tham số `ranker` trong body của request | `{"top_k": 10, "ranker": "neural"}` |
| Biến môi trường `HR_RANKER` (dùng khi request không có `ranker`) | `set HR_RANKER=neural` rồi chạy server |

Giá trị hợp lệ là `"greedy"` (mặc định, giữ nguyên hành vi trước đây) và `"neural"`. Giá trị khác làm lượt sàng lọc báo lỗi. Giao diện hiện chưa có ô chọn, nên để dùng `neural` trên giao diện thì đặt `HR_RANKER=neural` trước khi chạy server.

Với `neural`:
- `top_k` được giới hạn tối đa 30.
- Bước mã hóa embedding cho mọi CV (dùng cho `greedy`) được bỏ qua, vì NeuralRanker tự mã hóa.
- Kết quả lưu vào `screening_results` như `greedy`: `s_cv` → `s_cv_final`, `doc_sim` → `s_cv_sbert`, `skill_coverage` → `s_cv_greedy`.

Chi tiết thay đổi và lý do ở mục 8 của [NEURAL_RANKER_FLOW.md](NEURAL_RANKER_FLOW.md).

## Kết quả trả về

Danh sách dict đã xếp hạng, mỗi dict ứng với một CV:

| Khóa | Ý nghĩa |
|---|---|
| `resume_id`, `category`, `rank` | giống `GreedyMatcher` |
| `s_cv` | điểm 0–1 (sigmoid của logit Cross-Encoder); `None` nếu CV không qua Tầng 1 |
| `doc_sim` | cosine MiniLM ở Tầng 1; `None` khi bỏ Tầng 1 (số CV ≤ 30) |
| `ce_score` | logit Cross-Encoder đã gộp `mean` |
| `stage` | `"ce"`: CV đã được Cross-Encoder chấm (kể cả khi bỏ Tầng 1). `"bi"`: CV không qua Tầng 1, chỉ có điểm MiniLM |
| `n_chunks` | số đoạn của CV |
| `skill_coverage`, `matched_skills` | `None`, `[]` (không dùng kỹ năng) |

Khi `top_k` lớn hơn 30 và số CV lớn hơn 30, các CV không qua Tầng 1 được nối vào cuối danh sách, xếp theo điểm MiniLM, với `s_cv` = `None` và `stage` = `"bi"`.

**Điểm chỉ dùng để xếp hạng và tham khảo.** Không dùng ngưỡng cố định để kết luận phù hợp hay không: điểm phụ thuộc mạnh vào từng JD (NB07). Thang điểm này cũng khác `s_cv` của `GreedyMatcher` (độ phủ kỹ năng), nên không so sánh trực tiếp giá trị giữa hai bộ xếp hạng; so sánh bằng các chỉ số thứ hạng (NDCG, MRR, Recall@k).

## Ghi chú cho người review và merge

1. **Thang điểm `s_cv` thay đổi khi dùng `neural`.** `s_cv` của `GreedyMatcher` là `w_doc * doc_sim + w_skill * độ phủ kỹ năng`; `s_cv` của NeuralRanker là sigmoid của logit Cross-Encoder. Công thức fusion không đổi (`S_Final = alpha * s_cv + beta * s_interview`, với `alpha`, `beta` lấy từ từng job), nhưng giá trị `s_cv` đưa vào đã được tính theo cách khác, nên phân bố điểm có thể khác. Nếu `alpha`, `beta` mặc định (0,5 / 0,5) được chọn khi dùng `GreedyMatcher`, cần xem lại chúng còn phù hợp không, và cờ lệch điểm (`is_discrepancy_flag`, so `s_cv` với `s_interview`) cũng có thể xuất hiện khác trước. Trong lần chạy thử 6 CV, khoảng điểm của hai bộ gần nhau (0,06–0,90 so với 0,09–0,98) nhưng chưa đủ dữ liệu để kết luận. Do đó mặc định vẫn là `greedy`, `neural` chỉ bật khi chọn.
2. **Khối mã hóa embedding trong `_do_screening` dư thừa ngay cả với `GreedyMatcher`.** Khối này mã hóa mọi CV bằng `_embedder` rồi lưu vào `resumes.embedding_vector` và kho vector, nhưng `GreedyMatcher.rank_candidates` không nhận embedding đó mà tự mã hóa lại từng CV (`greedy_matching.py`, dòng gọi `self.embedder.encode(clean_cv)`). Hiện không có đoạn code nào đọc lại `embedding_vector`. PR này **chỉ bỏ qua khối đó khi `ranker="neural"`** và giữ nguyên khi `greedy`, để không đổi hành vi của phần không thuộc PR. Người phụ trách `GreedyMatcher` có thể cân nhắc bỏ hẳn khối này, hoặc cho `rank_candidates` dùng lại embedding đã lưu.
3. **Hai điểm có sẵn từ trước, không do PR này gây ra:**
   - `tests/test_fusion_and_api.py::test_screening_topk` không đạt, vì kiểm tra `count` ngay trong phản hồi trong khi endpoint đã chạy nền.
   - Mỗi lần xếp hạng thêm dòng mới vào `screening_results` thay vì ghi đè, nên chạy nhiều lần trên một job thì danh sách đọc từ DB có các dòng trùng.
4. **Phạm vi thay đổi trong `main.py`:** chỉ các hunk liên quan đến `NeuralRanker` / `ranker` / `Resume_anon` / khối embedding. Thay đổi CORS (cổng 3001) trong cùng file không thuộc PR.

## Thời gian chạy

Đo trên CPU 6 luồng, mô hình đã nạp:

| Trường hợp | Thời gian |
|---|---|
| 1 JD × 30 CV (Tầng 2 chấm hết) | 16 giây |
| 1 JD × 200 CV (Tầng 1 + Tầng 2 trên Top-30) | 77 giây |

## Kiểm tra đã làm

- `research/neural_ranking/neural_ranker_check.py`: đoạn CV/JD khớp 100% đầu ra NB01 (0/643 CV và 0/351 JD lệch); NDCG@10 theo cách A khớp NB04 seed 13: dev 0,7503 (NB04: 0,7506), test 0,8044 (NB04: 0,8044).
- `tests/test_neural_ranker.py`: chia đoạn, hình dạng kết quả, thứ tự, nhánh Tầng 1 (cần `NEURAL_CE_PATH`; tự bỏ qua nếu chưa có mô hình).
- Chạy thử đầu-cuối qua API (DB tạm, mô hình thật): xem mục 9 của [NEURAL_RANKER_FLOW.md](NEURAL_RANKER_FLOW.md).
