# Luồng xử lý của NeuralRanker: từ file CV đến bảng xếp hạng

Tài liệu mô tả từng bước chạy của NeuralRanker, từ lúc nhận file PDF đến lúc trả về danh sách xếp hạng: hàm nào nhận gì, trả gì, và các khóa `resume_id`, `s_cv`, `doc_sim`, `ce_score`... được tạo ra ở đâu. Tổng quan về mô hình, cách cài đặt và cách gọi nằm ở [NEURAL_RANKER.md](NEURAL_RANKER.md).

Các ví dụ dùng hai loại số liệu, được ghi rõ ở từng chỗ:
- **Số thật**: kết quả chạy thật (mô hình `ce_doan_seed13`, DB tạm).
- **Số minh họa**: số tự đặt để dễ tính tay.

---

## 0. Tổng quan

```
file PDF ─► extract_text ─► remove_pii ─► clean_text ─► lưu DB (3 cột text)
 (parser/file_parser.py)  (parser/pii_remover.py) (parser/text_cleaner.py)   (main.py: upload_resume)

                    đọc lại từ DB, gom thành DataFrame (ID, Resume_anon, Category)
                                          │
                                          ▼
              NeuralRanker.rank_candidates(df, jd, top_k)        (rag/neural_ranker.py)
                 │
                 ├─ cv_chunks(text): chia mỗi CV thành các đoạn   (norm → split_fields → to_chunks)
                 │
                 ├─ số CV ≤ 30: bỏ Tầng 1 ───────────────┐
                 └─ số CV > 30: _stage1 (MiniLM) → Top-30 ┤
                                                          ▼
                                       _stage2 (Cross-Encoder) → ce_score → s_cv
                                                          ▼
                              danh sách dict đã xếp hạng (resume_id, s_cv, doc_sim, ...)
```

Có hai phần độc lập:

- **Phần A: từ file đến văn bản** (mục 1–2). Chạy một lần cho mỗi CV, lúc tải lên.
- **Phần B: từ văn bản đến xếp hạng** (mục 3–7). Chạy mỗi lần xếp hạng CV cho một JD.

---

## 1. Phần A: file PDF → văn bản thô

Điểm vào là endpoint `POST /api/v1/resumes`, hàm `upload_resume` trong [main.py](../../backend/app/main.py).

| Bước | Hàm | Việc làm | Vào → ra |
|---|---|---|---|
| 1 | `detect_format` | Kiểm tra đuôi file có được hỗ trợ không (`.txt .docx .pdf .html .htm`). Sai đuôi thì trả lỗi 415. | `"cv.pdf"` → `"pdf"` |
| 2 | `extract_text` | Chọn hàm đọc theo đuôi file. Mọi lỗi đều trả `""`, không ném lỗi. | đường dẫn → `str` |
| 3 | `extract_pdf` | Thử **PyMuPDF** (`page.get_text()` từng trang, nối bằng `\n`). Kết quả rỗng hoặc lỗi thì thử **pypdf**. Cả hai hỏng thì trả `""`. | đường dẫn → văn bản thô |

Nếu văn bản thô rỗng (ví dụ PDF là ảnh scan, không có lớp chữ), `upload_resume` trả lỗi 422 và dừng. Hệ thống **không có OCR**.

Các hàm trên nằm trong [file_parser.py](../../backend/app/parser/file_parser.py).

---

## 2. Phần A (tiếp): văn bản thô → ba phiên bản lưu vào DB

Trong `upload_resume`:

```python
anonymized = _pii.remove_pii(raw)
cleaned    = _cleaner.clean_text(anonymized)
```

Mỗi CV được lưu ba phiên bản trong bảng `resumes` (cột định nghĩa ở [schema.sql](../../backend/app/db/schema.sql)):

| Cột DB | Tạo bởi | Nội dung | Giữ xuống dòng | Giữ chữ hoa |
|---|---|---|---|---|
| `raw_text` | `extract_text` | Nguyên văn trong file. Còn thông tin cá nhân, chỉ HR/admin được đọc | Có | Có |
| `anonymized_text` | `PIIRemover.remove_pii` | Như trên, nhưng email, số điện thoại, URL, ngày sinh, tên (sau `Name:`), địa chỉ, tên trường được thay bằng `[EMAIL]`, `[PHONE]`, `[URL]`, `[DATE_OF_BIRTH]`, `[NAME]`, `[LOCATION]`, `[COLLEGE]` | **Có** | **Có** |
| `cleaned_text` | `TextCleaner.clean_text` | Bỏ HTML, chuyển về ASCII, viết thường, bỏ stopword, đưa về dạng gốc của từ (lemmatize), nối thành một dòng | **Không** | **Không** |

Ví dụ: `"Skills\nPython, SQL, Airflow\nBuilt ETL pipelines."` → `cleaned_text` thành `"skill python sql airflow build etl pipeline"`.

**Vì sao NeuralRanker dùng `anonymized_text` mà không dùng `cleaned_text`.** `split_fields` chỉ nhận ra tiêu đề mục khi nó viết hoa chữ đầu và nằm đầu dòng. `cleaned_text` làm mất cả hai điều đó. Hơn nữa, danh sách stopword của `TextCleaner` ([text_cleaner.py](../../backend/app/parser/text_cleaner.py)) có `summary`, `experience`, `work`..., nên các tiêu đề này bị xóa hẳn. Kết quả thật khi đưa văn bản đã làm sạch vào `split_fields`:

```python
split_fields(norm("summary data engineer. skills python sql airflow. experience built etl pipeline"))
# → {'summary': '', 'skills': '', 'experience': '', 'education': '', 'other': 'summary data engineer. skills ...'}
```

Cả CV rơi vào trường `other`, và vì Cross-Encoder được huấn luyện trên văn bản gốc nên điểm cũng lệch. `raw_text` không được dùng vì còn thông tin cá nhân (xem chú thích trong schema.sql: pipeline AI dùng `anonymized_text` hoặc `cleaned_text`).

---

## 3. Phần B, bước 1: `rank_candidates` nhận dữ liệu và chia đoạn

Khi xếp hạng cần có:

- `resumes_df`: DataFrame, mỗi dòng một CV, với ba cột `ID`, văn bản CV (mặc định tên cột `Resume_str`), `Category`.
- `job_description`: một chuỗi (trong API là `"{title}\n{description}"`).

Việc đầu tiên `rank_candidates` làm:

```python
if resumes_df.empty or not job_description:  return []
n      = len(resumes_df)                                  # số CV
chunks = [cv_chunks(t) for t in resumes_df[text_column]]  # chia đoạn từng CV
ids    = resumes_df[id_column].tolist()                   # sẽ thành resume_id
cats   = resumes_df[category_column].tolist()             # sẽ thành category
```

`chunks` là danh sách các danh sách: `chunks[i]` là các đoạn của CV thứ `i`. Mọi bước sau làm việc trên `chunks` và dùng **chỉ số `i`** để nối lại `ids[i]`, `cats[i]`.

### 3.1 `cv_chunks` làm việc như thế nào

`cv_chunks(text)` gồm ba hàm nhỏ:

- **`norm(s)`**: đổi `\r` thành `\n`, gộp khoảng trắng thừa trong mỗi dòng, bỏ dòng trống. Giữ chữ hoa và xuống dòng.
- **`split_fields(text)`**: đi từng dòng; dòng bắt đầu bằng tiêu đề trong bảng `HEADERS` (`Summary`, `Skills`, `Experience`, `Education`...) thì chuyển sang trường tương ứng. Dòng chưa gặp tiêu đề nào thuộc `other`. Trả về dict 5 trường (`summary`, `skills`, `experience`, `education`, `other`).
- **`to_chunks(text, n=200)`**: tách câu theo `. ; ! ?`, gom các câu lại cho đến khi gần 200 từ thì cắt thành một đoạn. Câu dài hơn 200 từ bị cắt cứng mỗi 200 từ.

**Ví dụ (số thật).** Đầu vào, đã ẩn danh hóa nên còn xuống dòng và chữ hoa:

```
John Doe
Summary
Data engineer with 5 years of experience. Strong in Python.
Skills
Python, SQL, Airflow
Experience
Built ETL pipelines. Reduced runtime by 40%.
Education
BSc Computer Science
```

`split_fields(norm(...))` cho:

```python
{'summary':    'Data engineer with 5 years of experience. Strong in Python.',
 'skills':     'Python, SQL, Airflow',
 'experience': 'Built ETL pipelines. Reduced runtime by 40%.',
 'education':  'BSc Computer Science',
 'other':      'John Doe'}          # dòng đầu, trước mọi tiêu đề
```

`cv_chunks` duyệt theo thứ tự `summary, skills, experience, education, other`, bỏ trường rỗng, đưa mỗi trường qua `to_chunks`. CV này ngắn nên mỗi trường là một đoạn:

```python
chunks[0] = ['Data engineer with 5 years of experience. Strong in Python.',   # đoạn 0
             'Python, SQL, Airflow',                                          # đoạn 1
             'Built ETL pipelines. Reduced runtime by 40%.',                  # đoạn 2
             'BSc Computer Science',                                          # đoạn 3
             'John Doe']                                                      # đoạn 4 → n_chunks = 5
```

Một trường dài hơn 200 từ cho nhiều đoạn: chuỗi 450 từ ra 3 đoạn dài 200, 200, 50 từ.

### 3.2 JD được xử lý khác CV

- Tầng 1 (MiniLM): `jd_chunks(jd)` = `to_chunks(norm(jd).replace("\n", " "))`. JD không tách trường, chỉ chia đoạn 200 từ.
- Tầng 2 (Cross-Encoder): dùng **toàn văn JD** (`norm(jd)`), không chia đoạn.

Lý do khác nhau: MiniLM mã hóa JD và CV **riêng lẻ** thành vector, mỗi lần chỉ nhận một đoạn có độ dài giới hạn, nên JD được chia đoạn rồi lấy trung bình. Cross-Encoder đọc **cả cặp** `[JD] [đoạn CV]` trong một lần để so sánh chi tiết hai bên, nên cần toàn bộ JD. Cách xử lý này giống hệt lúc huấn luyện (NB01, NB04).

---

## 4. Phần B, bước 2: rẽ nhánh theo số CV

```python
if n <= self.top_k_stage1:          # top_k_stage1 = 30
    bi, cand = None, list(range(n))                              # bỏ Tầng 1, mọi CV vào Tầng 2
else:
    bi   = self._stage1(job_description, chunks)                 # điểm MiniLM cho TẤT CẢ CV
    cand = [int(i) for i in np.argsort(-bi, kind="stable")[:30]] # chỉ số 30 CV cao nhất
cand = [i for i in cand if chunks[i]]                            # bỏ CV không có đoạn nào
```

- `bi`: mảng điểm Tầng 1, độ dài `n`. **`None` nếu n ≤ 30**, đó là lý do `doc_sim` là `None` trong trường hợp này.
- `cand`: danh sách **chỉ số** các CV sẽ vào Tầng 2.

---

## 5. Tầng 1: `_stage1` (chỉ khi n > 30)

Mục đích: lọc nhanh, ví dụ từ 200 CV xuống 30, bằng mô hình nhẹ, vì Cross-Encoder chậm hơn nhiều.

1. `enc(jd_chunks(jd))` mã hóa mỗi đoạn JD thành một vector (đã chuẩn hóa độ dài 1). Lấy **trung bình** các vector rồi chuẩn hóa lại, được **một vector JD `q`**.
2. `flat` là danh sách **tất cả đoạn của tất cả CV, nối thành một hàng**. `enc(flat)` mã hóa một lượt, rồi `enc(flat) @ q` cho ra cosine giữa `q` và từng đoạn (vì hai vế đã chuẩn hóa nên tích vô hướng bằng cosine).
3. Cắt kết quả trở lại theo từng CV rồi lấy `max`: CV có **một đoạn** khớp JD nhất thì lấy điểm của đoạn đó. Kết quả `bi[k]` là điểm CV `k`, chính là **`doc_sim`**.

**`flat` là gì (số minh họa).** Giả sử 3 CV có 2, 3 và 1 đoạn:

```
chunks_per_cv = [ [a1, a2],  [b1, b2, b3],  [c1] ]
flat          = [ a1, a2, b1, b2, b3, c1 ]          # nối phẳng: 6 đoạn trong một danh sách
enc(flat)     = ma trận 6 hàng (mỗi hàng là vector của một đoạn)
sims          = enc(flat) @ q = [0.62, 0.71,  0.30, 0.25, 0.18,  0.58]   # mỗi đoạn một số
```

`flat` chỉ để **mã hóa một lượt** cho nhanh (gọi mô hình một lần cho 6 đoạn thay vì ba lần). Sau đó phải **cắt lại theo CV**: CV `a` có 2 đoạn nên lấy `sims[0:2]`, CV `b` lấy `sims[2:5]`, CV `c` lấy `sims[5:6]`. Vòng `for` trong code dùng biến `i` làm vị trí bắt đầu, `len(cs)` làm độ dài mỗi lát, và cộng `i += len(cs)` sau mỗi CV. Lấy `max` mỗi lát được `bi = [0.71, 0.30, 0.58]`.

`np.argsort(-bi)[:30]` lấy 30 chỉ số có `bi` cao nhất làm `cand`. Các CV còn lại không vào Tầng 2. CV không có đoạn nào nhận `bi = -inf` (xếp cuối).

---

## 6. Tầng 2: `_stage2` (Cross-Encoder)

Chỉ nhận các CV trong `cand`.

1. `jd_text = norm(jd)`: toàn văn JD.
2. `pairs`: mỗi đoạn CV ghép với JD thành một cặp `(jd_text, đoạn)`. CV 5 đoạn cho 5 cặp.
3. Đưa theo lô 64 cặp vào tokenizer rồi mô hình. Tokenizer ghép `[CLS] JD [SEP] đoạn [SEP]`. Mô hình trả một số thực (**logit**) cho mỗi cặp: càng cao càng khớp, có thể âm.
4. Cắt `flat` trở lại theo CV (cùng cách như Tầng 1), lấy **trung bình (`mean`)** logit của CV đó, gọi là **`ce_score`**.

**Cắt `longest_first`.** Một cặp dài hơn 512 token thì tokenizer bỏ bớt token ở cuối của **bên đang dài hơn**, lặp lại cho đến khi vừa. Ví dụ JD 400 token, đoạn CV 300 token: cả hai bị cắt dần còn khoảng 255 và 254 token. Nếu JD chỉ 100 token thì chỉ đoạn CV bị cắt (còn khoảng 409). Hệ quả: JD rất dài sẽ mất phần đuôi.

**Ví dụ (số minh họa).** CV `R001` có 5 đoạn:

| Đoạn | Logit |
|---|---|
| 0 (summary) | 3.1 |
| 1 (skills) | 2.4 |
| 2 (experience) | 1.0 |
| 3 (education) | −0.5 |
| 4 (other: tên) | −2.0 |

`ce_score = (3.1 + 2.4 + 1.0 − 0.5 − 2.0) / 5 = 0.80`.

Tầng 1 lấy `max` (chỉ cần một đoạn tốt để qua vòng lọc), Tầng 2 lấy `mean` (mọi đoạn đều được tính). `mean` là cách gộp tốt nhất trong NB04 (`best.json`).

---

## 7. Phần B, bước 3: tạo kết quả

```python
ranked = [row(i, float(s)) for i, s in sorted(zip(cand, ce), key=lambda x: (-x[1], x[0]))]
```

Sắp xếp các cặp `(chỉ số CV, ce_score)` theo `ce_score` giảm dần (đồng điểm thì chỉ số nhỏ trước), rồi `row()` tạo từng dict:

| Khóa | Lấy từ |
|---|---|
| `resume_id` | `ids[i]` (cột `ID`) |
| `category` | `cats[i]` (cột `Category`; trong API là tên file gốc) |
| `ce_score` | logit đã `mean` ở Tầng 2 |
| `s_cv` | `1 / (1 + exp(-ce_score))` (sigmoid, đưa logit về 0–1) |
| `doc_sim` | `bi[i]` nếu có Tầng 1, ngược lại `None` |
| `stage` | gán một lần khi tạo dict. `"ce"`: CV đã được Cross-Encoder chấm (gồm cả CV qua Tầng 1 và trường hợp n ≤ 30 bỏ Tầng 1). `"bi"`: CV không qua Tầng 1, chỉ có điểm MiniLM (chỉ xảy ra khi `top_k` > 30) |
| `n_chunks` | `len(chunks[i])` |
| `skill_coverage`, `matched_skills` | luôn `None`, `[]` (giữ để kết quả có cùng các khóa với `GreedyMatcher`) |
| `rank` | gán sau cùng: 1, 2, 3... |

Sigmoid của vài giá trị: logit 1.5 → 0.82; 0.80 → 0.69; 0 → 0.50; −1.2 → 0.23; −2.0 → 0.12. Cuối cùng cắt `ranked[:top_k]` và đánh `rank` từ 1.

`s_cv` chỉ là logit được nén vào khoảng 0–1 cho dễ nhìn, **không phải xác suất CV phù hợp**, và không nên đặt ngưỡng cố định (ví dụ 0.5), vì điểm phụ thuộc mạnh vào từng JD.

### 7.1 Hai trường hợp đầy đủ

**Trường hợp 1: 6 CV (≤ 30), `top_k = 10` (số thật).** JD "Data Engineer" (Python, SQL, Spark, ETL, Airflow). Tầng 1 không chạy, `doc_sim = None`, mọi dòng `stage = "ce"`:

| rank | CV | `ce_score` | `s_cv` |
|---|---|---|---|
| 1 | Hoang_Minh.txt | 3.790 | 0.978 |
| 2 | Pdf_Data_Eng.pdf | 1.095 | 0.749 |
| 3 | Do_Quang.txt (data scientist) | 0.567 | 0.638 |
| 4 | Bui_Lan.txt (backend Java) | −1.233 | 0.226 |
| 5 | Pdf_Chef.pdf | −1.391 | 0.199 |
| 6 | Vu_Mai.txt | −2.260 | 0.094 |

**Trường hợp 2: 200 CV (> 30), `top_k = 10` (số minh họa).**

| Bước | Diễn ra |
|---|---|
| Chia đoạn | 200 danh sách đoạn (giả sử tổng 900 đoạn) |
| Rẽ nhánh | n = 200 > 30, chạy `_stage1` |
| Tầng 1 | Mã hóa 900 đoạn CV và các đoạn JD bằng MiniLM, `bi` có 200 giá trị, chọn 30 chỉ số cao nhất làm `cand` |
| Tầng 2 | Khoảng 150 cặp (30 CV × ~5 đoạn) vào Cross-Encoder, thay vì 900 cặp |
| Kết quả | 10 CV đầu của 30 CV đã qua Cross-Encoder, mỗi dòng có cả `doc_sim` và `s_cv`, `stage = "ce"` |

Nếu `top_k = 40`: 30 CV đầu như trên, rồi thêm 10 CV còn lại xếp theo `bi` với `stage = "bi"`, `s_cv = None`. Thứ hạng 31 trở đi chỉ dựa trên MiniLM, không so sánh được với 30 dòng phía trên (hai thang điểm khác nhau).

---

## 8. Nối NeuralRanker vào API

### 8.1 `GreedyMatcher` đang được nối như thế nào

Chỉ có một chỗ gọi bộ xếp hạng: `_do_screening` trong [main.py](../../backend/app/main.py), chạy nền khi bấm xếp hạng (`POST /api/v1/screening/top-k/{job_id}`).

| Bước | Mô tả |
|---|---|
| Tạo đối tượng dùng chung | `_greedy = GreedyMatcher(embedder=_embedder)` đặt ngoài mọi hàm, nên chạy **một lần khi server khởi động**; các request sau dùng lại. Cần vậy vì nạp mô hình tốn vài giây và hàng trăm MB RAM, không thể nạp lại mỗi request |
| Lấy CV từ DB | `dbx.list_resumes_for_job(...)`: CV của job, không có thì lấy CV trong pool |
| Dựng DataFrame | `ID` = `resume_id`, `Resume_str` = `cleaned_text`, `Category` = tên file gốc |
| JD | `f"{title}\n{description}"`; kỹ năng JD lấy từ `required_skills` |
| Gọi | `_greedy.rank_candidates(df, job_description=..., job_skills=..., top_k=...)` |
| Lưu kết quả | `upsert_screening_result(...)`: `s_cv_sbert = doc_sim`, `s_cv_greedy = skill_coverage`, **`s_cv_final = s_cv`**, `matched_skills`, `rank` |

### 8.2 Thay đổi để dùng được NeuralRanker

Tất cả nằm trong `main.py`, không sửa `GreedyMatcher`, parser, DB hay giao diện:

1. **Tạo đối tượng dùng chung** cạnh `_greedy`: `_neural = NeuralRanker()`. Lúc tạo chỉ ghi nhớ cấu hình (đường dẫn `NEURAL_CE_PATH`, ngưỡng 30); mô hình chỉ nạp ở lần xếp hạng đầu tiên, nên server vẫn khởi động nhanh.
2. **Thêm lựa chọn bộ xếp hạng** vào `ScreeningRunIn`: trường `ranker` (`"greedy"` hoặc `"neural"`). Nếu không truyền thì đọc biến môi trường `HR_RANKER`, mặc định `"greedy"`. Giá trị khác hai giá trị trên làm lượt chạy báo lỗi.
3. **Thêm cột `Resume_anon`** (lấy từ `anonymized_text`) vào DataFrame. `Resume_str` giữ nguyên là `cleaned_text` cho `GreedyMatcher` và hai baseline TF-IDF, keyword.
4. **Rẽ nhánh khi gọi**: `neural` gọi `_neural.rank_candidates(..., text_column="Resume_anon", top_k=min(top_k, 30))`; `greedy` gọi như cũ.
5. **Bọc khối mã hóa embedding** bằng `if ranker != "neural":`. Khối này mã hóa mọi CV bằng `_embedder`, lưu vào cột `embedding_vector` và kho vector. NeuralRanker tự mã hóa nên không dùng đến, và hiện không có đoạn code nào đọc lại `embedding_vector`. Nội dung khối giữ nguyên.
6. **Không lưu dòng có `s_cv = None`** vào `screening_results`.

Đoạn lưu kết quả giữ nguyên: với NeuralRanker, `doc_sim` vào `s_cv_sbert`, `skill_coverage` (là `None`) vào `s_cv_greedy`, `s_cv` vào `s_cv_final`.

### 8.3 Vì sao `top_k` bị giới hạn 30 và bỏ dòng `s_cv = None`

Với n > 30 và `top_k` > 30, các CV từ hạng 31 có `s_cv = None`. Nếu lưu, cột `s_cv_final` sẽ là `NULL`, và `run_fusion` thực hiện `float(scr["s_cv_final"])`, tức `float(None)`, gây lỗi khi ứng viên đó được phỏng vấn. Giới hạn `top_k ≤ 30` khiến mọi dòng đều có `s_cv`; việc bỏ dòng `None` là lớp bảo vệ thứ hai.

### 8.4 Phạm vi ảnh hưởng

| Phần | Ảnh hưởng | Lý do |
|---|---|---|
| `GreedyMatcher`, baseline TF-IDF, keyword | Không | Vẫn nhận `Resume_str` = `cleaned_text` như cũ |
| Tải CV lên (`/resumes`, `/resumes/bulk`) | Không | Đã lưu sẵn cả 3 phiên bản văn bản |
| DB / schema | Không | Dùng lại các cột của `screening_results` |
| Phỏng vấn (dùng `cleaned_text`) | Không | Không đi qua xếp hạng |
| Fusion (đọc `s_cv_final`) | Không (với cách làm trên) | `s_cv_final` luôn có giá trị. `build_explainability` đọc `s_cv_sbert` và `s_cv_greedy` bằng `.get()`, nhận `None` bình thường |
| Giao diện | Chỉ khác cách hiển thị | Ô "SBERT Doc" và "Greedy Skill" hiện `0.000` với NeuralRanker (code `?? 0`); điểm `S_CV Final` hiển thị đúng |

### 8.5 Thang điểm khác nhau

`s_cv` của `GreedyMatcher` là `w_doc * doc_sim + w_skill * độ phủ kỹ năng`. `s_cv` của NeuralRanker là sigmoid của logit. Hai giá trị cùng nằm trong khoảng 0–1 nhưng **không cùng ý nghĩa**, nên:

- So sánh hai bộ xếp hạng bằng chỉ số thứ hạng (NDCG, MRR, Recall@k), vì các chỉ số này chỉ phụ thuộc thứ tự. Quy đổi thang điểm không làm đổi thứ tự trong một JD nên không giúp ích ở bước so sánh.
- Fusion (`alpha * s_cv + beta * s_interview`) dùng trực tiếp `s_cv`, nên khi chuyển sang `neural` cần cân nhắc xem phân bố điểm có còn phù hợp với `alpha`, `beta` đang đặt không.

---

## 9. Kết quả chạy thử qua API

Chạy thật bằng mô hình `ce_doan_seed13`, DB tạm (không đụng `data/hr_system.db`), CPU, mô hình đã nạp. Dữ liệu: 6 CV (4 file txt trong `demo_cv/`, 2 file PDF tạo bằng PyMuPDF) và 40 CV tổng hợp (10 CV Data Engineer, 30 CV nghề khác).

| Kiểm tra | Kết quả |
|---|---|
| Tải 2 file PDF lên rồi xếp hạng | Đọc được văn bản, chia đoạn và chấm điểm bình thường (xem bảng ở mục 7.1) |
| 6 CV, `ranker` không truyền | Dùng `greedy` (mặc định), kết quả như trước khi sửa |
| 6 CV, `ranker="neural"`, chạy 2 lần | Hai lần cho **thứ hạng và điểm giống hệt nhau** (ổn định). Mỗi lần khoảng 1–2 giây |
| 40 CV, `neural`, `top_k=10` | Nhánh có Tầng 1: 10 dòng, `doc_sim` có giá trị (0.75–0.77), `stage="ce"`, cả 10 là CV Data Engineer. Lần đầu 7 giây (gồm nạp MiniLM) |
| 40 CV, `neural`, `top_k=50` | Trả đúng 30 dòng (bị giới hạn), không có dòng `stage="bi"` |
| 40 CV, `greedy` | Chạy bình thường, 10/10 đầu là CV Data Engineer, khoảng 3 giây |
| `ranker="abc"` | Lượt chạy báo lỗi `ValueError: ranker không hợp lệ`, server không bị ảnh hưởng |
| Fusion sau khi xếp hạng bằng `neural` | `POST /fusion/{session}` thành công (200), `s_cv` lấy đúng từ `s_cv_final` |
| Số dòng `s_cv_final` bị `NULL` trong DB | 0 |
| Bộ test `pytest tests/` | 63 đạt, 1 không đạt: `test_screening_topk` (xem ghi chú dưới) |

Ghi chú:
- `test_screening_topk` kiểm tra `body["count"]` ngay trong phản hồi của `POST /screening/top-k/...`, trong khi endpoint này đã chuyển sang chạy nền (trả `run_id`) từ trước khi có NeuralRanker. Lỗi này **không liên quan** đến thay đổi ở mục 8.2 (phần `run_screening` không bị sửa).
- Mỗi lần chạy xếp hạng **thêm dòng mới** vào `screening_results` (không ghi đè). Chạy hai bộ xếp hạng liên tiếp trên cùng một job thì danh sách đọc từ DB sẽ gồm cả hai bộ kết quả. Khi so sánh hai bộ xếp hạng nên dùng hai job riêng hoặc DB mới. Đây là hành vi đã có sẵn từ trước.
- Chưa kiểm thử bằng thao tác thật trên giao diện web (mới kiểm tra qua các API mà giao diện gọi, và đọc code hiển thị kết quả).

---

## 10. Các trường hợp biên

| Tình huống | Hành vi |
|---|---|
| DataFrame rỗng hoặc JD rỗng | Trả `[]` ngay |
| CV có văn bản rỗng, không có đoạn nào | Bị loại ở `cand = [i for i in cand if chunks[i]]`, không xuất hiện trong kết quả (có thể ra ít hơn `top_k` dòng) |
| Chưa đặt `NEURAL_CE_PATH` hoặc sai đường dẫn | `_load_ce` ném `FileNotFoundError` ở lần chấm đầu tiên (nạp lười). Trong API, lượt chạy đó có `status="error"` |
| CV không có tiêu đề mục nào nhận ra được | Cả CV vào trường `other`, vẫn chia đoạn và chấm được, chỉ mất thông tin về trường |
| `job_skills` | Nhận để lời gọi giống `GreedyMatcher`, nhưng không dùng |
| GPU | Tự dùng nếu `torch.cuda.is_available()`, ngược lại dùng CPU |

---

## 11. Giải thích một số thuật ngữ

**API và endpoint.** API là cách hai chương trình nói chuyện với nhau qua mạng; ở đây là giao diện web (frontend) gọi sang phần xử lý (backend). Endpoint là một cặp "hành động + địa chỉ", ví dụ `POST /api/v1/resumes`: `POST` là gửi dữ liệu lên, `GET` là lấy dữ liệu về. Trong code, dòng `@app.post("/api/v1/resumes")` đặt ngay trên hàm `upload_resume` có nghĩa: khi có yêu cầu POST tới địa chỉ này thì chạy hàm bên dưới. Dữ liệu qua lại ở dạng JSON, kèm mã trạng thái (201: đã tạo, 404: không thấy, 415: sai loại file, 422: không đọc được nội dung). Khi server chạy, trang `/docs` (ví dụ `http://localhost:8000/docs`) liệt kê mọi endpoint của FastAPI và cho phép thử trực tiếp.

**dict.** Viết tắt của *dictionary*, kiểu dữ liệu của Python lưu cặp `khóa: giá trị`, ví dụ `{"resume_id": "a", "rank": 1, "s_cv": 0.818}`. Lấy giá trị bằng `d["s_cv"]`. "Danh sách dict" là một list gồm nhiều dict như vậy, mỗi dict là một CV. Trong JSON, dict tương ứng với "object".

**Logit và sigmoid.** Logit là số thực mô hình trả về, có thể âm hoặc dương, càng cao càng khớp. Sigmoid `1 / (1 + e^(-x))` đưa logit về khoảng 0–1 để dễ nhìn.

**Đối tượng dùng chung.** Đối tượng tạo một lần ở mức module (ngoài hàm) trong `main.py`, mọi request dùng lại. Dùng cho thứ tốn kém khi tạo, như mô hình AI.

---

## 12. Bảng tra: hàm nào làm gì

| Hàm | File | Nhận | Trả |
|---|---|---|---|
| `extract_text` / `extract_pdf` | `parser/file_parser.py` | đường dẫn file | văn bản thô |
| `PIIRemover.remove_pii` | `parser/pii_remover.py` | văn bản | văn bản đã che thông tin cá nhân |
| `TextCleaner.clean_text` | `parser/text_cleaner.py` | văn bản | văn bản viết thường, một dòng (**không dành cho NeuralRanker**) |
| `norm` | `rag/neural_ranker.py` | văn bản | văn bản gọn khoảng trắng, bỏ dòng trống |
| `split_fields` | `rag/neural_ranker.py` | văn bản đã `norm` | dict 5 trường |
| `to_chunks` | `rag/neural_ranker.py` | văn bản một trường | danh sách đoạn ≤ 200 từ |
| `cv_chunks` / `jd_chunks` | `rag/neural_ranker.py` | văn bản CV / JD | danh sách đoạn |
| `NeuralRanker._stage1` | `rag/neural_ranker.py` | JD, `chunks` | mảng `bi` (`doc_sim`), độ dài n |
| `NeuralRanker._stage2` | `rag/neural_ranker.py` | JD, `chunks` của các CV được chọn | mảng `ce_score` |
| `NeuralRanker.rank_candidates` | `rag/neural_ranker.py` | DataFrame, JD, `top_k` | danh sách dict đã xếp hạng |
| `_do_screening` | `main.py` | `run_id`, `job_id`, `ScreeningRunIn` | chạy nền, lưu `screening_results` |

Test nhỏ để chạy thử luồng: [tests/test_neural_ranker.py](../../tests/test_neural_ranker.py) (3 CV giả; test thứ hai đặt `top_k_stage1=2` để ép đi nhánh có Tầng 1).
