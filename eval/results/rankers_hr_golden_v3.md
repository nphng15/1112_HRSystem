# So sánh các bộ xếp hạng CV trên tập test hr_golden v3

Trên bài toán xếp hạng, `confit-v2` cao hơn cả `greedy`, `neural` và `fsegnn-pjf` ở NDCG@10, MRR và Recall@10. Ở việc tách CV trái ngành, `confit-v2` không hơn `greedy`. Giữa `neural` và `fsegnn-pjf` chưa thấy khác biệt ở ba metric này. Cả bốn đều yếu khi phân biệt CV cùng ngành đạt và chưa đạt.

## Kết quả

Trong ngoặc là khoảng tin cậy 95%, bootstrap 2.000 lần theo JD.

| Metric | greedy | neural | fsegnn-pjf | confit-v2 |
|---|---|---|---|---|
| NDCG@10 | 0,201 [0,141; 0,263] | 0,135 [0,086; 0,187] | 0,125 [0,079; 0,175] | 0,311 [0,244; 0,376] |
| MRR | 0,176 [0,125; 0,227] | 0,117 [0,080; 0,160] | 0,105 [0,069; 0,147] | 0,254 [0,194; 0,316] |
| Recall@10 | 0,376 [0,279; 0,473] | 0,280 [0,194; 0,376] | 0,258 [0,172; 0,344] | 0,570 [0,462; 0,667] |
| NDCG@5 | 0,164 [0,102; 0,224] | 0,104 [0,055; 0,154] | 0,094 [0,049; 0,141] | 0,246 [0,175; 0,318] |
| Recall@5 | 0,258 [0,172; 0,344] | 0,183 [0,108; 0,258] | 0,161 [0,086; 0,237] | 0,366 [0,269; 0,462] |
| Xếp đúng trong cùng JD, easy | 0,968 [0,925; 1,000] | 0,860 [0,785; 0,925] | 0,731 [0,634; 0,817] | 0,968 [0,925; 1,000] |
| Xếp đúng trong cùng JD, hard | 0,619 [0,511; 0,725] | 0,489 [0,384; 0,600] | 0,531 [0,429; 0,631] | 0,575 [0,464; 0,685] |
| AUC gộp, easy | 0,977 [0,952; 0,995] | 0,806 [0,749; 0,857] | 0,720 [0,644; 0,787] | 0,942 [0,909; 0,969] |
| AUC gộp, hard | 0,617 [0,549; 0,690] | 0,465 [0,414; 0,519] | 0,514 [0,450; 0,579] | 0,593 [0,518; 0,665] |

Chênh lệch theo cặp; khoảng không chứa 0 là có khác biệt trên tập này:

| Metric | confit-v2 - greedy | confit-v2 - neural | confit-v2 - fsegnn-pjf |
|---|---|---|---|
| NDCG@10 | 0,110 [0,041; 0,183] | 0,177 [0,107; 0,242] | 0,186 [0,107; 0,261] |
| MRR | 0,078 [0,017; 0,145] | 0,137 [0,075; 0,197] | 0,149 [0,078; 0,218] |
| Recall@10 | 0,194 [0,075; 0,312] | 0,290 [0,172; 0,409] | 0,312 [0,194; 0,430] |
| NDCG@5 | 0,082 [0,007; 0,156] | 0,142 [0,072; 0,212] | 0,151 [0,070; 0,232] |
| Recall@5 | 0,108 [0,000; 0,215] | 0,183 [0,075; 0,280] | 0,204 [0,086; 0,312] |
| Xếp đúng trong cùng JD, easy | 0,000 [-0,032; 0,032] | 0,108 [0,032; 0,183] | 0,237 [0,140; 0,344] |
| Xếp đúng trong cùng JD, hard | -0,044 [-0,183; 0,099] | 0,086 [-0,045; 0,221] | 0,044 [-0,113; 0,214] |
| AUC gộp, easy | -0,035 [-0,064; -0,005] | 0,137 [0,079; 0,195] | 0,222 [0,148; 0,305] |
| AUC gộp, hard | -0,024 [-0,103; 0,059] | 0,128 [0,049; 0,204] | 0,079 [-0,012; 0,170] |

| Metric | neural - greedy | fsegnn-pjf - greedy | fsegnn-pjf - neural |
|---|---|---|---|
| NDCG@10 | -0,067 [-0,132; 0,002] | -0,076 [-0,151; -0,006] | -0,009 [-0,064; 0,049] |
| MRR | -0,059 [-0,112; -0,004] | -0,071 [-0,136; -0,011] | -0,012 [-0,050; 0,029] |
| Recall@10 | -0,097 [-0,204; 0,022] | -0,118 [-0,237; 0,000] | -0,022 [-0,129; 0,097] |
| NDCG@5 | -0,060 [-0,127; 0,009] | -0,069 [-0,148; 0,007] | -0,009 [-0,065; 0,045] |
| Recall@5 | -0,075 [-0,183; 0,032] | -0,097 [-0,215; 0,022] | -0,022 [-0,118; 0,075] |
| Xếp đúng trong cùng JD, easy | -0,108 [-0,183; -0,043] | -0,237 [-0,344; -0,140] | -0,129 [-0,226; -0,032] |
| Xếp đúng trong cùng JD, hard | -0,131 [-0,282; 0,022] | -0,089 [-0,216; 0,038] | 0,042 [-0,111; 0,191] |
| AUC gộp, easy | -0,171 [-0,228; -0,115] | -0,257 [-0,336; -0,183] | -0,086 [-0,164; -0,012] |
| AUC gộp, hard | -0,152 [-0,225; -0,075] | -0,103 [-0,189; -0,016] | 0,049 [-0,027; 0,120] |

## Cách đo

- **Dữ liệu:** 93 JD, mỗi JD xếp hạng khoảng 175 CV, có đúng 1 CV được gán nhãn phù hợp. Xếp ngẫu nhiên cho Recall@10 khoảng 0,057 và MRR khoảng 0,033.
- **Easy / hard:** 93 CV trái ngành và 126 CV cùng ngành nhưng chưa đạt, đều có nhãn thật.
- **Metric:** NDCG, Recall, MRR lấy từ `eval/metrics.py`. Nhãn là nhị phân, không phải thang 0–3 như protocol. Không báo cáo Precision@10 vì mỗi JD chỉ có 1 CV đúng nên tối đa là 0,1.
- **Cách gọi:** mọi bộ chạy qua `rank_candidates` của backend, cùng văn bản CV gốc, thứ tự CV được xáo theo từng JD.
- **Đối chiếu:** số của `confit-v2` trùng với code đánh giá gốc của ConFit v2 (NDCG@10 0,3113; Recall@10 0,5699; MRR 0,2535).

## Hạn chế khi diễn giải

1. **`confit-v2` có lợi thế về dữ liệu.** Nó được huấn luyện trên dữ liệu cùng nguồn với tập test (JD và cặp test không nằm trong tập train). `greedy` không huấn luyện. Dữ liệu huấn luyện của `neural` và `fsegnn-pjf` chưa được đối chiếu với tập test, nên chưa biết có JD nào trùng hay không. Kết quả cho biết bộ nào hợp với dữ liệu này, chưa chứng minh kiến trúc nào tốt hơn.
2. **`confit-v2` được nhận nhiều thông tin hơn:** JD kèm CV giả định do GPT-6 Luna viết. Với LLM khác hoặc không có HyRE, kết quả chưa được đo.
3. **CV chưa gán nhãn bị tính là sai.** Chúng chiếm phần lớn mỗi danh sách, nên số tuyệt đối có thể thấp hơn thực tế.
4. **`neural` và `fsegnn-pjf` mất điểm từ bước lọc:** cả hai dùng chung danh sách Top 30 của MiniLM, và chỉ 60% CV đúng lọt vào đó. `fsegnn-pjf` không trả về CV ngoài Top 30, nên các CV đúng bị loại nhận MRR bằng 0 (chênh tối đa khoảng 0,013).
5. **CV là văn bản gốc,** chưa qua bước ẩn thông tin cá nhân như khi chạy thật.
6. **Checkpoint `fsegnn-pjf` được bổ sung metadata tại máy.** File gốc (SHA256 `42f7e2a9…`) không có metadata nên backend từ chối. Metadata được thêm từ `docs/fsegnn_pjf/CHECKPOINT_MANIFEST.json`; trọng số, từ điển, embedding và PMI giống hệt file gốc. Nên chấm lại khi có file triển khai chính thức (`65895cbd…`).
7. **Độ trễ chưa được đo.** Script lưu lại phần tính lặp nên thời gian chạy của nó không phải độ trễ thật.

## Chạy lại

```bash
NEURAL_CE_PATH=backend/app/models/ce_doan_seed13 FSEGNN_PJF_MODEL_PATH=fsegnn_pjf/fsegnn_pjf.pt python eval/run_eval_rankers.py --data <recruiting_data_v2> --hard-neg <hard_negatives_to_add.csv> --work <thư mục ngoài git> --models greedy neural fsegnn-pjf confit-v2 --confit-embeddings <test_embeddings.pkl> --out eval/results/rankers_hr_golden_v3.json
```

Dữ liệu chứa văn bản CV nên không nằm trong repo. Bỏ `--confit-embeddings` thì script tự mã hóa bằng model trên HuggingFace.
