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

## Cấu hình và khác biệt so với bài báo

Các thiết lập dưới đây lấy từ code huấn luyện và đánh giá (`research/neural_ranking/notebooks_v2/build_nb04.py`, `build_nb05.py`, `build_nb13.py`, `v2_utils.py`, `notebooks/train_utils.py`) và đã được đối chiếu với `neural_ranker.py`: các giá trị khớp nhau. Nhiều thiết lập là **lựa chọn của nhóm**, không phải giá trị mặc định hay kết luận rút ra từ bài báo.

| Hạng mục | Giá trị | Ghi chú |
|---|---|---|
| `max_seq_length` của MiniLM (Tầng 1) | 512 | `MAX_SEQ = 512` trong NB05 và NB13; `neural_ranker.py` dùng cùng giá trị. Mặc định của `all-MiniLM-L6-v2` là 256 (đo trực tiếp bằng `SentenceTransformer`; `max_position_embeddings` là 512). Chọn 512 là quyết định của nhóm, chưa có ablation 256 và 512 |
| Cách gộp vector JD (Tầng 1) | Chia JD thành đoạn 200 từ, mã hóa từng đoạn, **lấy trung bình** rồi chuẩn hóa (`encode_queries` trong `v2_utils.py`) | Quyết định của nhóm, chưa có ablation so với mã hóa toàn JD hoặc lấy `max` theo đoạn |
| Cách gộp điểm theo CV (Tầng 1) | `max` theo đoạn CV | NB05 ghi "đọc CV theo đoạn và lấy đoạn khớp nhất, đúng cách đã chọn ở notebook 03". File `best.json` của NB03 không có trong thư mục `notebooks_v2` ở bản làm việc, nên giá trị `max` được lấy từ mô tả này và từ mặc định `"max"` trong NB13 |
| Cross-Encoder: số nhãn | `num_labels = 1` (một logit mỗi cặp) | `load_cross_encoder` trong `train_utils.py`; `neural_ranker.py` nạp cùng cách. Checkpoint `ce_doan_seed13` có lớp `classifier` đầu ra 1 (`weight` kích thước [1, 384]) và `id2label` chỉ có `LABEL_0` |
| Cross-Encoder: hàm mất mát | `binary_cross_entropy_with_logits` với nhãn mềm | `train_cross_encoder`; 2 epoch, batch 32, learning rate 2e-5 (NB04) |
| Cắt chuỗi lúc huấn luyện và suy luận | `truncation="longest_first"`, `max_length=512` | Giống nhau ở `train_cross_encoder`, `ce_predict` và `_stage2`. Cặp (JD, đoạn CV) dài quá 512 token thì bỏ bớt token ở cuối của bên đang dài hơn, nên JD rất dài có thể mất phần đuôi |
| Gộp điểm Cross-Encoder theo CV | `mean` theo đoạn | `best.json` của NB04 (`variant = doan`, `how = mean`) |
| Nhãn mềm | No Fit = 0, Potential Fit = 0,5, Good Fit = 1 (`SOFT` trong `build_nb01.py`) | **Lựa chọn của nhóm**: cho mô hình biết mức trung gian nằm giữa hai đầu. Không dẫn công trình nào làm căn cứ cho giá trị 0,5 |
| Văn bản đầu vào lúc chạy thật | `anonymized_text` (đã thay email, số điện thoại, tên, địa chỉ, tên trường... bằng `[EMAIL]`, `[PHONE]`, `[NAME]`, `[LOCATION]`, `[COLLEGE]`...) | Mô hình được huấn luyện và đánh giá trên **văn bản gốc, chưa ẩn thông tin cá nhân**. Chưa đo ảnh hưởng của sự khác biệt này đến chất lượng xếp hạng |

**Đầu vào của hai bộ xếp hạng không giống nhau.** `greedy` đọc `cleaned_text` (viết thường, bỏ stopword, một dòng), còn `neural` đọc `anonymized_text` (còn xuống dòng và chữ hoa, đã ẩn thông tin cá nhân). Khi so sánh hai bộ xếp hạng, báo cáo cần ghi rõ điều này.

**Trạng thái.** NeuralRanker là bộ xếp hạng thử nghiệm: `greedy` vẫn là mặc định. Chưa nên bật `neural` làm mặc định, hoặc dùng kết quả để kết luận `neural` tốt hơn `greedy`, trước khi hoàn thành các mục trong phần "Việc tiếp theo".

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

## Việc tiếp theo

Số liệu tham chiếu của Tầng 1 (NB05, `ket_qua_nb05/pipeline/tang1_dev.csv`, tập dev, trung bình 3 seed, Tầng 1 là `MiniLM gốc`): Recall@30 = 0,246 (chỉ tính Good Fit); recall_fit@30 = 0,213 (tính Good Fit và Potential Fit).

1. **Đo golden với văn bản gốc và văn bản đã ẩn PII**, để biết việc đưa `anonymized_text` vào mô hình (đã huấn luyện trên văn bản gốc) làm thay đổi NDCG, MRR, Recall@k bao nhiêu. Cần làm trước khi dùng kết quả để báo cáo hoặc bật `neural` mặc định.
2. **Ablation `max_seq_length` 256 và 512** cho MiniLM ở Tầng 1.
3. **Ablation cách gộp vector JD ở Tầng 1:** trung bình các đoạn (đang dùng), mã hóa toàn JD, và `max` theo đoạn.
4. **Gộp `_stage1` với PR #7.** Nhánh `feature/fsegnn-pjf-ranking` có một bản `_stage1` riêng, ghi chú là cùng cách truy hồi MiniLM theo đoạn với `NeuralRanker._stage1`. Nên giữ một bản dùng chung để hai nơi không lệch nhau khi một bên đổi.
5. **Thử cách chia ngân sách token cố định cho cặp (JD, đoạn CV)** (ví dụ 256 token mỗi bên) thay cho `longest_first`, vì `longest_first` có thể cắt cả JD lẫn đoạn CV.
