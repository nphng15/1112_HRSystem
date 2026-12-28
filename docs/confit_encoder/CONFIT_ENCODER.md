# ConfitEncoder — encoder ConFit v2 cho CV và JD

`ConfitEncoder` ([backend/app/rag/confit_encoder.py](../../backend/app/rag/confit_encoder.py)) biến CV hoặc JD thành vector 768 chiều; tích vô hướng của hai vector dùng để xếp hạng CV theo JD. Module **chưa nối vào endpoint nào** và không thay `Embedder` đang dùng.

Điểm chỉ hỗ trợ HR xếp thứ tự CV, không dùng để tự động loại ứng viên hay ra quyết định tuyển dụng.

## Cấu hình

| Biến môi trường | Ý nghĩa |
|---|---|
| `HR_CONFIT_MODEL` | Repo id trên HuggingFace, hoặc thư mục model đã tải về |
| `HR_CONFIT_REVISION` | Commit hash đủ 40 ký tự, bắt buộc khi dùng repo id, vì model chạy kèm code (`trust_remote_code`) |
| `HF_TOKEN` | Chỉ cần nếu repo private; `huggingface_hub` tự đọc, code không đụng tới |

Bản đã kiểm tra: [`phong98753/confit-v2-jina-en-hr-golden`](https://huggingface.co/phong98753/confit-v2-jina-en-hr-golden), revision `85833a14e03a652c2e29e4ded0b2cccc77de599a`. Cách train, kết quả, hạn chế và tình trạng giấy phép dữ liệu nằm trong model card ở đó.

Cần `transformers` 4.x. Đã chạy với 4.31.0 và 4.57.6. Code mô hình của Jina import `transformers.onnx`, phần đã bị bỏ ở transformers 5.

Bộ nhớ và tốc độ, đo trên máy 8 nhân, không GPU: đỉnh khoảng 2,8 GB RAM; khoảng 4 giây cho CV 900 token, 21 giây cho JD dài 3.200 token. Module dựng bảng vị trí ALiBi cho 3.200 token thay vì 8.192 mặc định của Jina; vector không đổi, còn nạp theo mặc định thì đỉnh tới 7,3 GB.

## Dùng trong code

```python
from backend.app.rag.confit_encoder import ConfitEncoder, build_job_text

enc = ConfitEncoder()                       # model chỉ nạp ở lần mã hóa đầu
cv = enc.encode_cv(["CV 1 ...", "CV 2 ..."])  # (2, 768)
jd = enc.encode_jd(build_job_text(job_text, hypothetical_resume))  # (768,)
scores = cv @ jd
```

`hypothetical_resume` là CV giả định do LLM viết cho JD đó (HyRE). JD lúc huấn luyện và test luôn có phần này; chất lượng khi thiếu nó chưa được đo. Đưa vào văn bản gốc, không qua `TextCleaner`, vì model được huấn luyện trên văn bản gốc.

## Kiểm tra khớp

```bash
HR_CONFIT_MODEL=<repo id hoặc thư mục> HR_CONFIT_REVISION=<commit> python scripts/check_confit_parity.py --kltn <thư mục KLTN> --work <thư mục tạm ngoài git>
```

Script mã hóa lại 377 CV và 139 JD của lần test gốc, rồi so vector, điểm 312 cặp test và hai AUC đã báo cáo (0,942 với easy negative; 0,593 với hard negative). Lệch thì thoát mã 1. Script cần dữ liệu CV/JD ở máy, nên không chạy được chỉ với repo này.
