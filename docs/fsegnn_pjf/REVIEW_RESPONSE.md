# Phản hồi review FSEGNN-PJF

## Phạm vi triển khai

Đây là implementation dựa trên kiến trúc FSEGNN-PJF và được mở rộng cho pipeline sản phẩm; chưa phải reproduction đầy đủ của paper. MiniLM Top-30 là tầng retrieval nhóm bổ sung. Dataset/nhãn, OOV contract và sample adjacency cũng cần được xem là các quyết định implementation.

## 1. Adjacency và window 2

Notebook train và backend đang khớp nhau:

- Window ±2 được dùng khi đếm co-occurrence để fit bảng PMI trên training fold.
- Khi dựng adjacency cho một CV/JD, mọi cặp vị trí khác nhau được tra trong bảng PMI; nếu cặp token có PMI dương thì có cạnh, kể cả hai vị trí cách nhau hơn 2.
- GAT dùng `adj > 0` làm edge mask; độ lớn PMI không đi trực tiếp vào attention coefficient.

Vì checkpoint được train theo chính sách này, backend giữ nguyên để không tạo train/inference mismatch. Metadata ghi `graph_policy=all_positions_with_known_pmi`, docs ghi rõ khác biệt với paper (graph từ vô hướng, cạnh trong sliding window), và unit test khóa contract này. Nếu muốn adjacency đúng mô tả paper hoặc dùng PMI magnitude làm edge weight thì phải đổi notebook, train checkpoint mới và đổi backend cùng lúc.

## 2. Giới hạn token

Checkpoint dùng `max_tokens=384`. Giá trị nằm trong metadata và backend đọc trực tiếp khi tokenize; không còn phụ thuộc vào model version hard-code. Output 256-token cũ trong notebook không được dùng làm bằng chứng hoặc metric cho artifact hiện tại.

## 3. Checkpoint thuộc fold nào và PMI được fit ở đâu?

Notebook train đủ 5 folds và chọn theo best validation Macro-F1. **Fold 2 là best fold**, đạt `0,7077` (fold 1: `0,6968`; fold 3: `0,6322`; fold 4: `0,6672`; fold 5: `0,6914`; trung bình `0,6790 ± 0,0269`). Checkpoint triển khai dùng `cv_fold=2` làm validation và folds 1, 3, 4, 5 làm training. Hệ thống dùng riêng checkpoint fold 2, không ensemble 5 model.

`pmis[0]` và `pmis[1]` đều được fit trên training portion của fold này, tách riêng resume/JD. Unigram probability dùng token occurrence; joint probability dùng directed co-occurrence event trong window ±2; chỉ PMI dương được giữ. Word2Vec là skip-gram, 128 chiều, window 2, `min_count=1`, seed 42, 5 epochs, fit trên training fold.

## 4. MiniLM Top-30

MiniLM không thuộc paper gốc. Nó chỉ làm retrieval khi pool có hơn 30 CV; FSEGNN rerank 30 candidate bằng `P(fit)`. Nếu pool có tối đa 30 CV, FSEGNN chấm toàn bộ và MiniLM không tham gia.

Golden dataset hiện không có JD nào vừa có hơn 30 candidate vừa có cả positive và negative, nên chưa thể báo cáo MiniLM Recall@30 có ý nghĩa. Script benchmark trả `minilm_recall_at_30=null` và `minilm_recall_at_30_is_informative=false` thay vì dùng con số 1,0 để kết luận.

Trong 500 JD có cả hai nhãn, mỗi JD chỉ có 2 CV. Do `pool <= 30`, MiniLM không chạy; Top-1 `0,7800`, MRR `0,8900` và NDCG@10 `0,9188045` chỉ đánh giá FSEGNN trên pool hai ứng viên. Integration test 31 CV kiểm tra luồng MiniLM → FSEGNN hoạt động, nhưng không có ground truth relevance nên không đo được Recall@30.

## 5. Benchmark, provenance và hiệu năng

- Manifest ghi SHA256 artifact hiện tại, SHA256 toàn bộ checkpoint gốc trước khi thêm metadata, fold, tokenizer, graph và Word2Vec recipe; so sánh state dict cho thấy `0` tensor trọng số thay đổi.
- Benchmark đủ 500 JD có cả positive/negative, mỗi pool 2 CV: top-1 0,7800; MRR 0,8900; NDCG@10 0,9188045; 148,6598 giây trên CPU.
- Recall@30 trên các pool này bằng 1,0 nhưng không có ý nghĩa cho MiniLM vì pool chỉ có 2 CV.
- Integration: 31 CV với MiniLM thật + FSEGNN thật mất 32,45 giây trên CPU.
- Full repository: 68 passed, 2 NeuralRanker tests skipped do thiếu `NEURAL_CE_PATH`; không có FSEGNN test bị skip.

`_adj`/GAT vẫn dùng ma trận dày O(n²). Latency đã được ghi để theo dõi; chưa vector hóa vì ranker vẫn experimental và `greedy` vẫn là mặc định.

## 6. OOV

Notebook và backend map token ngoài vocabulary về cùng `<UNK>`, nên inference khớp checkpoint. Đây là khác biệt implementation so với mô tả paper chỉ giữ từ có Word2Vec và đã được ghi rõ trong flow docs.

## Trạng thái merge

Có thể merge dưới dạng experimental ranker với `greedy` tiếp tục là mặc định. Chưa nên gọi đây là reproduction đầy đủ, bật FSEGNN làm mặc định hoặc kết luận hiệu quả MiniLM Top-30 cho đến khi có candidate pool lớn được gán nhãn và đánh giá calibration/fusion.

Đối chiếu paper cho thấy phần triển khai khớp các khối ý tưởng chính và nhiều hyperparameter (Word2Vec dimension 128, window 2, GAT hidden 128, 2 differential layers, 8 heads, FFN 2048, lambda 0,8, AdamW, learning rate 0,0005), nhưng không tái lập dataset 4.278 mẫu, graph construction, pretrained Word2Vec, batch size 128 hay evaluation protocol của paper. Cách gọi chính xác là **implementation based on FSEGNN-PJF with MiniLM retrieval extension**, không phải paper reproduction.
