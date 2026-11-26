# Báo cáo kiểm thử FSEGNN-PJF — 2026-11-26

## Phạm vi và môi trường

- Image: `infra-backend`, CPU.
- Python 3.12.16, PyTorch 2.15.0+cpu, pytest 9.2.0, sentence-transformers 6.3.0.
- Checkpoint thật: `fsegnn_pjf.pt`, version `fsegnn-pjf-fold-2-384-v1`; fold 2 là best fold theo validation Macro-F1 `0,7077` trong lần chạy 5-fold.
- SHA256 và cấu hình artifact: [CHECKPOINT_MANIFEST.json](CHECKPOINT_MANIFEST.json).

## Functional/integration tests

Lệnh chạy:

```powershell
docker run --rm `
  -e FSEGNN_PJF_MODEL_PATH=/app/fsegnn_pjf/fsegnn_pjf.pt `
  -v "D:\University\1112_HRSystem:/app" -w /app infra-backend `
  python -m pytest tests/test_fsegnn_pjf_ranker.py tests/test_screening_provenance.py -vv --durations=0
```

Kết quả chi tiết ban đầu: **6 passed trong 36,96 giây**, không skip và không fail. Sau khi cập nhật provenance sang best fold 2, suite được chạy lại và đạt **6 passed trong 82,47 giây**; tensor trọng số so với checkpoint gốc thay đổi `0` tensor. Chênh lệch thời gian là runtime/cold-load, không phải thay đổi kiến trúc hoặc trọng số.

| Test | Thời gian | Điều được xác nhận |
|---|---:|---|
| tokenizer và giới hạn token | <0,01 s | regex và giới hạn mặc định 384 token |
| adjacency policy | <0,01 s | cạnh xa hơn window 2 vẫn tồn tại nếu cặp token có PMI, khớp notebook train |
| contract MiniLM Top-30 | <0,01 s | chỉ 30 ứng viên được chuyển sang FSEGNN |
| inference checkpoint thật, 2 CV | 3,12 s | checkpoint nạp được, điểm nằm trong [0,1], model version đúng |
| MiniLM thật + FSEGNN thật, 31 CV | 32,45 s | MiniLM lọc 30 CV rồi FSEGNN rerank thành công trên CPU |
| migration provenance DB | <0,01 s | DB cũ được thêm `ranker_name` và `model_version` |

Các test này chứng minh tính đúng của wiring, artifact và contract; chúng không tự chứng minh chất lượng ranking trên dữ liệu thực tế.

## Full repository regression

Lần kiểm tra cuối sau khi cập nhật provenance sang best fold 2: `python -m pytest -q` với checkpoint FSEGNN thật cho kết quả **68 passed, 2 skipped trong 128,96 giây**. Hai test bị skip thuộc NeuralRanker vì container không có thư mục `NEURAL_CE_PATH`; không có test FSEGNN nào bị skip.

Lần chạy full suite đầu tiên phát hiện hai lỗi test/runtime có sẵn: `get_conn` giữ DB path tại thời điểm import và test screening vẫn chờ response đồng bộ sau khi endpoint đổi sang queued + polling. `get_conn` nay đọc `HR_DB_PATH` lúc mở connection, test API poll `run_id`, và nhóm `tests/test_fusion_and_api.py` chạy **11 passed trong 39,84 giây**.

## Smoke inference

Một JD `Data engineer with Python SQL ETL` được chấm với hai CV. Cold run trên CPU mất **3,8720 giây**:

| CV | `P(fit)` | Rank |
|---|---:|---:|
| Python/SQL/ETL data pipelines | 0,7032884 | 1 |
| restaurant chef/menu | 0,0160804 | 2 |

Đây là sanity check hai mẫu, không phải accuracy hay benchmark chất lượng.

## Golden benchmark hiện có

Lệnh benchmark:

```powershell
python scripts/benchmark_fsegnn_pjf.py --seed 42
```

Dataset `eval/golden_dataset_merged_v2.csv` có 1.300 cặp, 519 JD, 500 nhãn 0 và 800 nhãn 1. Có 500 JD chứa cả positive và negative; mỗi pool trong nhóm này chỉ có đúng 2 CV. Kết quả trên đủ 500 JD:

| Độ đo | Kết quả |
|---|---:|
| Top-1 accuracy | 0,7800 |
| MRR | 0,8900 |
| NDCG@10 | 0,9188045 |
| Recall@30 nếu tính cơ học trên pool 2 CV | 1,0000 — **không có ý nghĩa đánh giá MiniLM** |
| MiniLM Recall@30 | `null` — không có pool đủ điều kiện |
| Thời gian | 148,6598 s |

Con số cơ học Recall@30 bằng 1 vì mỗi pool chỉ có 2 CV và cả hai đều được trả về. Script hiện chỉ điền `minilm_recall_at_30` cho các pool thật sự có hơn 30 candidate; với golden hiện tại nó trả `null` và `minilm_recall_at_30_is_informative=false`. Không có JD nào vừa có hơn 30 candidate vừa có cả positive và negative, nên **MiniLM Recall@30 chưa đo được trên golden dataset hiện tại**. Cần một tập đánh giá với hơn 30 CV được gán nhãn cho cùng một JD trước khi dùng Recall@30 để kết luận về tầng retrieval.

### Metric nào thực sự được đánh giá?

Trong benchmark 500 JD này, `len(pool)=2 <= 30`, nên `FSEGNNPJFRanker` bỏ qua `_stage1`: MiniLM không được gọi và FSEGNN chấm trực tiếp cả hai CV. Vì vậy:

- Top-1 accuracy `0,7800`, MRR `0,8900` và NDCG@10 `0,9188045` là metric của FSEGNN trên các pool hai ứng viên.
- Các số trên không đo chất lượng retrieval của MiniLM và chưa đại diện cho thứ hạng trong pool tuyển dụng lớn.
- Recall@30 `1,0000` là kết quả cơ học vì 2 CV luôn nằm trong Top-30; không được dùng làm MiniLM Recall@30.
- Muốn đo tầng MiniLM, mỗi JD cần hơn 30 CV ứng viên với ground truth positive/negative. Khi đó MiniLM Recall@30 được tính bằng tỷ lệ CV relevant còn nằm trong 30 candidate chuyển sang FSEGNN.

Integration test 31 CV chỉ xác nhận MiniLM thật sự lọc 30 CV và FSEGNN rerank thành công; dữ liệu test đó không có nhãn relevance nên cũng không tạo ra Recall@30 chất lượng.

Output cũ trong notebook không được dùng để báo cáo accuracy hoặc macro-F1 vì không thuộc cấu hình source 384-token hiện tại. Báo cáo này chỉ giữ các số đã chạy lại bằng checkpoint và code hiện tại.
