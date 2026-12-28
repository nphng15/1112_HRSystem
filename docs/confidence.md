# Inspector: thử nghiệm độ tự tin theo câu trả lời

Chỉ dùng nội bộ với người tham gia đồng ý. Điểm mô tả biểu hiện trong video theo nhãn RecruitView, chưa được xác nhận cho ứng viên thực tế. Không dùng cho quyết định tuyển dụng. Kiểm tra giấy phép openSMILE và dữ liệu trước khi sử dụng ngoài nghiên cứu.

## Chuẩn bị model

Trên máy nghiên cứu có ConfidenceSFT, ScriptGPT5.4/rubric.json, PhoenixNest-Video và kaggle/conf-sft/out-e2-v2/e2/epoch3, từ gốc HRSystem:

    python scripts/export_confidence.py /path/to/KLTN ~/.local/share/hrsystem/confidence-e2-v1

Lệnh cần PyTorch, NumPy, SciPy và mã nguồn nghiên cứu tin cậy. Nó dựng lại MLP và Z-score từ train, so sánh mức với val và test trước khi xuất. Sao chép riêng thư mục kết quả qua kênh nội bộ đến máy GPU. Không đưa trọng số, video, transcript hoặc dữ liệu nghiên cứu vào Git.

## Chạy thử

Dùng môi trường Python của backend. Bản dưới đây trùng với lần train E2, đổi cu130 theo driver của máy:

    pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
    pip install -r requirements.txt
    pip install -r requirements-confidence.txt
    export CONFIDENCE_DIR="$HOME/.local/share/hrsystem/confidence-e2-v1"
    export CONFIDENCE_BASE=/path/to/local/Qwen3-VL-2B-Instruct
    python -m uvicorn backend.app.main:app --workers 1

Cần FFmpeg và ffprobe trên PATH, DB đã khởi tạo và faster-whisper hoạt động. Nếu bỏ CONFIDENCE_BASE, Qwen/Qwen3-VL-2B-Instruct cần có trong cache Hugging Face. Thiếu CONFIDENCE_DIR sẽ tắt chấm điểm. Khởi chạy frontend như README, dùng Chrome trên localhost hoặc HTTPS.

Chọn camera và micro, xem trước, ghi rồi gửi hoặc hủy. Mỗi lượt tối đa 180 giây, 50 MiB, WebM. Chỉ chế độ video mới xóa cả hình và tiếng sau xử lý. Chế độ ghi âm cũ vẫn lưu audio. Transcript và kết quả tồn tại trong DB. Tác vụ chạy tuần tự, giới hạn 2 lượt chờ, timeout 300 giây mỗi lượt. Khi lỗi hoặc restart, lượt chưa chấm sẽ báo không có kết quả; nguyên nhân nằm trong log backend, dòng "Confidence unavailable". Nếu gửi video bị lỗi, giao diện giữ clip để gửi lại và server từ chối câu trả lời trùng. Next.js proxy chờ tối đa 10 phút; nếu đặt thêm reverse proxy, tăng timeout tương ứng. Docker image hiện tại chưa có FFmpeg và GPU nên chưa chạy được chế độ này. Chạy một backend duy nhất với thư mục tạm riêng, không bật reload.

Kiểm tra bằng một video thử có lời nói: xem transcript, chờ điểm trong báo cáo, đối chiếu ID của lượt và kiểm tra thư mục tạm đã trống. Giá trị từ 1,5 trên thang 0–3 thuộc nhóm cao tương đối. Chấm độc lập với điểm phỏng vấn và cảnh báo gian lận. Khi tắt model, kiểm tra lại luồng trả lời và trạng thái không có kết quả.
