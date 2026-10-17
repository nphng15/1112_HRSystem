# BÁO CÁO MÔ TẢ & EDA CHI TIẾT 2 TẬP DỮ LIỆU ĐÃ CHỌN

Dưới đây là bản mô tả chi tiết chuẩn hóa theo mẫu cho 2 tập dữ liệu được lựa chọn cho đề tài:
1. **Dataset 1:** `Resume Dataset` (Hồ sơ ứng viên đa ngành)
2. **Dataset 2:** `Data Science Job Postings & Skills (2024)` (Tin tuyển dụng & Kỹ năng ngành Dữ liệu)

---

# **Mẫu Mô Tả Dataset 📊 — DATASET 1**

**Tên Dataset**: Resume Dataset (Kaggle)

**Mô Tả Chung 📝**:
Dataset này chứa các dữ liệu liên quan đến hồ sơ ứng viên (Curriculum Vitae / Resume) thực tế thuộc 24 nhóm ngành nghề chuyên môn khác nhau (như Information Technology, HR, Engineering, Finance, Sales, v.v.). Dữ liệu được thu thập từ nền tảng tuyển dụng trực tuyến LiveCareer thông qua Kaggle và được sử dụng để phục vụ nghiên cứu trích xuất thông tin, xử lý ngôn ngữ tự nhiên (NLP), phân loại ứng viên và xây dựng hệ thống đối sánh ngữ nghĩa (Semantic Matching) giữa hồ sơ và tin tuyển dụng.

**Số Lượng Dữ Liệu 🔢**:

- Tổng số bản ghi: 2,484 bản ghi (tương ứng 2,484 hồ sơ ứng viên độc bản, kèm 2,484 file định dạng PDF gốc).
- Tổng số trường (features/attributes): 4 trường chính trong file tổng hợp `Resume.csv`.

**Cấu Trúc Dataset 🧩**:
Dưới đây là mô tả chi tiết của các trường trong dataset:

| Tên Trường | Mô Tả | Loại Dữ Liệu | Giá Trị Mẫu |
| --- | --- | --- | --- |
| `ID` | Mã định danh duy nhất cho từng hồ sơ ứng viên | Integer | `16852973` |
| `Resume_str` | Toàn bộ nội dung văn bản thuần (plain text) của hồ sơ đã qua trích xuất từ PDF | String (Text) | `"HR ADMINISTRATOR/MARKETING ASSOCIATE HR ADMINISTRATOR Summary Dedicated Customer Service Manager with 15+ years of experience..."` |
| `Resume_html` | Cấu trúc văn bản định dạng HTML gốc lưu trữ các khối thông tin, style và phân đoạn của hồ sơ | String (HTML Text) | `"<div class=\"fontsize fontface vmargins hmargins linespacing pagesize\" id=\"document\">..."` |
| `Category` | Nhóm ngành nghề / Chuyên môn nghề nghiệp được gán nhãn cho hồ sơ (24 nhóm) | String (Categorical) | `"INFORMATION-TECHNOLOGY"`, `"HR"`, `"ENGINEERING"`, `"FINANCE"` |

# **Các Loại Dữ Liệu 📁**:

- **Số liệu**: Trường mã định danh hồ sơ `ID` (dạng số nguyên nguyên bản từ hệ thống LiveCareer).
- **Chuỗi**: Trường nội dung văn bản thuần `Resume_str` và mã nguồn định dạng `Resume_html`.
- **Thời gian**: Không có cột timestamp độc lập; thời gian làm việc và học vấn được nhúng trực tiếp trong nội dung văn bản `Resume_str`.
- **Danh mục**: Trường `Category` đại diện cho 24 phân lớp ngành nghề (`INFORMATION-TECHNOLOGY`, `BUSINESS-DEVELOPMENT`, `HR`, `TEACHER`, `FINANCE`, `ENGINEERING`, `SALES`, `HEALTHCARE`, v.v.).

# **Mục Đích Sử Dụng 🎯**:
Dataset này được sử dụng cho các mục đích:

- Huấn luyện và kiểm thử mô hình nhúng văn bản ngữ nghĩa (Sentence-BERT / SBERT) trích xuất dense vector biểu diễn năng lực ứng viên 💡.
- Xây dựng mô hình phân loại ứng viên tự động theo chuyên môn nghề nghiệp 🏷️.
- Làm tập dữ liệu đầu vào cho quy trình tiền xử lý, gọt bỏ HTML dư thừa, loại bỏ stopwords và lemmatization 🧹.
- Thử nghiệm và đánh giá hệ thống đối sánh đối chứng Baseline (TF-IDF + Cosine Similarity) và đối sánh ngữ nghĩa Top-K 📈.

**Cách Thu Thập Dữ Liệu 📡**:
Dữ liệu trong dataset này được thu thập bằng kỹ thuật Web Scraping từ thư viện hồ sơ công khai của cổng dịch vụ tạo CV LiveCareer trên Kaggle. Dữ liệu bao gồm cả file PDF gốc được phân loại thành 24 thư mục con theo tên ngành và một file CSV tổng hợp đã được trích xuất sẵn nội dung.

**Giới Hạn Dữ Liệu 🚧**:

- **Kích thước**: File `Resume.csv` có dung lượng xấp xỉ **53.67 MB**; toàn bộ thư mục kèm 2,484 file PDF có tổng dung lượng khoảng **438 MB**.
- **Khoảng Thời Gian**: Dữ liệu phản ánh lịch sử công tác của ứng viên từ giai đoạn 1995 đến khoảng 2020.
- **Độ Chính Xác**: Dữ liệu có độ toàn vẹn cao (100% bản ghi không bị khuyết thiếu trường nào - 0 null values). Tuy nhiên, cột `Resume_str` có thể chứa khoảng trắng dư thừa do chuyển đổi từ PDF và cột `Resume_html` chứa nhiều thẻ CSS/HTML định dạng cần được bóc tách trước khi đưa vào mô hình học sâu.

**Lưu Ý ⚠️**:

- **Hiện trạng ẩn danh hóa**: Tác giả bộ dữ liệu trên Kaggle **đã chủ động ẩn danh hóa hầu hết thông tin nhạy cảm** (Tên công ty được thay bằng `"Company Name"`, Địa điểm thay bằng `"City , State"`, Họ tên ở tiêu đề được thay bằng Tên chức danh). Tỷ lệ còn sót Email chỉ **0.76%** và Số điện thoại chỉ **2.90%**.
- Dataset này được cấp phép cho mục đích học tập, nghiên cứu khoa học và phát triển học thuật.

---

# **Mẫu Mô Tả Dataset 📊 — DATASET 2**

**Tên Dataset**: Data Science Job Postings & Skills (2024) (Kaggle)

**Mô Tả Chung 📝**:
Dataset này chứa thông tin toàn diện về các tin tuyển dụng thực tế và danh sách kỹ năng chuyên môn chi tiết thuộc nhóm ngành Khoa học Dữ liệu (Data Science), Trí tuệ Nhân tạo (AI), Kỹ sư Dữ liệu (Data Engineering) và Phân tích Dữ liệu (Data Analytics). Dữ liệu được thu thập trực tiếp từ nền tảng tuyển dụng LinkedIn trong năm 2024 và được sử dụng để phân tích xu hướng tuyển dụng, xây dựng từ điển kỹ năng (Skill Taxonomy) và đóng vai trò bản mô tả công việc (Job Descriptions - JD) phục vụ bài toán đối sánh ứng viên.

**Số Lượng Dữ Liệu 🔢**:

- Tổng số bản ghi: 12,217 bản ghi (liên kết hoàn chỉnh qua khóa ngoại `job_link` giữa 3 file thành phần).
- Tổng số trường (features/attributes): 17 trường (bao gồm 15 trường trong `job_postings.csv`, 1 trường kỹ năng bóc tách sẵn trong `job_skills.csv` và 1 trường tóm tắt JD trong `job_summary.csv`).

**Cấu Trúc Dataset 🧩**:
Dưới đây là mô tả chi tiết của các trường sau khi kết hợp 3 bảng dữ liệu qua `job_link`:

| Tên Trường | Mô Tả | Loại Dữ Liệu | Giá Trị Mẫu |
| --- | --- | --- | --- |
| `job_link` | Đường dẫn liên kết duy nhất của tin tuyển dụng trên LinkedIn (Khóa chính) | String (URL) | `"https://www.linkedin.com/jobs/view/senior-machine-learning-engineer-at-jobs-for-humanity-3803138851"` |
| `job_title` | Chức danh / Vị trí công việc tuyển dụng | String | `"Senior Machine Learning Engineer"`, `"Data Scientist"`, `"Data Analyst"` |
| `company` | Tên doanh nghiệp / Công ty đăng tin tuyển dụng | String | `"Jobs for Humanity"`, `"Capital One"`, `"Amazon"`, `"Google"` |
| `job_location` | Địa điểm làm việc (Thành phố, Bang / Quốc gia) | String | `"New Haven, CT"`, `"New York, NY"`, `"United States"` |
| `first_seen` | Ngày tin tuyển dụng được phát hiện / cào về lần đầu tiên | Datetime (Date) | `"2024-01-14"` |
| `search_city` | Thành phố được dùng làm từ khóa tìm kiếm khi thu thập | String | `"East Haven"`, `"Austin"`, `"Seattle"` |
| `search_country` | Quốc gia mục tiêu khi thu thập dữ liệu | String | `"United States"` |
| `search_position` | Vị trí ngành nghề dùng trong truy vấn thu thập | String | `"Agricultural-Research Engineer"`, `"Data Scientist"` |
| `job_level` | Cấp bậc công việc theo chuẩn LinkedIn | String (Categorical) | `"Mid senior"`, `"Entry level"`, `"Associate"`, `"Director"` |
| `job_type` | Hình thức làm việc (Onsite / Remote / Hybrid) | String (Categorical) | `"Onsite"`, `"Remote"`, `"Hybrid"` |
| `last_processed_time` | Mốc thời gian hoàn tất quy trình xử lý NLP của pipeline thu thập | Datetime | `"2024-01-21 08:08:48.031964+00"` |
| `last_status` | Trạng thái xử lý dữ liệu cuối cùng của bản ghi | String | `"Finished NER"` |
| `got_summary` | Cờ nhị phân xác nhận đã trích xuất thành công bản tóm tắt JD | Boolean (t/f) | `"t"` |
| `got_ner` | Cờ nhị phân xác nhận đã nhận dạng thực thể kỹ năng thành công | Boolean (t/f) | `"t"` |
| `is_being_worked` | Trạng thái khóa tác vụ xử lý đồng thời | Boolean (t/f) | `"f"` |
| `job_skills` | Danh sách các kỹ năng kỹ thuật & công cụ được trích xuất sẵn (từ `job_skills.csv`) | String (Comma-separated) | `"Machine Learning, Python, Scala, Java, Data Engineering, Distributed Computing, PyTorch, Spark, SQL"` |
| `job_summary` | Bản mô tả tóm tắt nội dung chi tiết của vị trí tuyển dụng (từ `job_summary.csv`) | String (Text) | `"Company Description: Jobs for Humanity is partnering with Capital One... Responsibilities include developing predictive models..."` |

# **Các Loại Dữ Liệu 📁**:

- **Số liệu**: Không có cột chỉ số thuần số; quy mô được biểu thị qua độ dài văn bản và số lượng token kỹ năng.
- **Chuỗi**: Các trường văn bản dài như `job_summary`, `job_skills`, `company`, `job_link`, `search_city`.
- **Thời gian**: Trường lưu vết ngày tháng như `first_seen` (`YYYY-MM-DD`) và mốc thời gian chi tiết `last_processed_time`.
- **Danh mục**: Các trường phân loại chuẩn như `job_level` (Mid senior, Entry level...), `job_type` (Onsite, Remote, Hybrid), `job_title`.

# **Mục Đích Sử Dụng 🎯**:
Dataset này được sử dụng cho các mục đích:

- Cung cấp tập dữ liệu Bản mô tả công việc (Job Descriptions) thực tế để xây dựng hệ thống đối sánh ứng viên 💡.
- Tận dụng trường `job_skills` để xây dựng Từ điển Kỹ năng chuẩn hóa (Skill Taxonomy Dictionary) và ma trận ánh xạ kỹ năng tương đương (Transferable Skills) 🏷️.
- Làm dữ liệu truy vấn đầu vào để kiểm chứng thuật toán TF-IDF + Cosine Similarity (Baseline) và Greedy Matching (Module 1) 📈.
- Phân tích xu hướng nhu cầu công nghệ, framework, công cụ phổ biến nhất của thị trường việc làm IT/Data năm 2024 📊.

**Cách Thu Thập Dữ Liệu 📡**:
Dữ liệu trong dataset này được thu thập tự động thông qua LinkedIn Jobs API / Web Crawler tại thị trường Hoa Kỳ vào đầu năm 2024. Pipeline xử lý đã áp dụng kỹ thuật Named Entity Recognition (NER) và tóm tắt văn bản để phân tách thành các tập tin độc lập phục vụ lưu trữ tối ưu.

**Giới Hạn Dữ Liệu 🚧**:

- **Kích thước**: Tổng dung lượng cả 3 file CSV thành phần là khoảng **61.50 MB** (`job_postings.csv`: 3.81 MB, `job_skills.csv`: 6.52 MB, `job_summary.csv`: 51.17 MB).
- **Khoảng Thời Gian**: Dữ liệu được thu thập trong khoảng thời gian từ **12/01/2024** đến **17/01/2024** (dữ liệu tuyển dụng hiện đại nhất).
- **Độ Chính Xác**: Dữ liệu có chất lượng cao (cột `job_location` chỉ khuyết thiếu 1 bản ghi duy nhất trên 12,217 bản ghi; các cột `job_title`, `job_skills`, `job_summary` hoàn chỉnh 100%).

**Lưu Ý ⚠️**:

- Tập dữ liệu tập trung chính vào thị trường việc làm tại Hoa Kỳ (United States), văn bản sử dụng 100% tiếng Anh tiêu chuẩn, rất tương thích với mô hình ngôn ngữ Sentence-BERT (`all-MiniLM-L6-v2`) và các thư viện NLTK/SpaCy.
- Dữ liệu không chứa thông tin cá nhân của người tìm việc; tên các nhà tuyển dụng và doanh nghiệp đều là thông tin công khai hợp pháp trên LinkedIn.
