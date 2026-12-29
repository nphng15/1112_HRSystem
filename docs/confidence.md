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

Phiên tạo từ giao diện luôn dùng camera và micro. Mọi câu phải trả lời bằng camera và micro: camera tự mở ở mỗi câu, ứng viên ghi, xem lại, quay lại nếu muốn rồi gửi. Mỗi câu tối đa 180 giây, 50 MiB, WebM. Màn hình phỏng vấn không hiện điểm hay cảnh báo của Inspector; HR xem trong báo cáo. Đây chỉ là ẩn trên giao diện: hệ thống chưa có đăng nhập nên người biết đường dẫn báo cáo hoặc API vẫn xem được.

Phiên Voice và Text cũ vẫn mở được nhưng không có trên màn hình tạo phiên và không chấm độ tự tin. DB tạo trước khi có chế độ Video được nâng cấp tự động khi mở phiên Video đầu tiên; nên sao lưu DB trước. Transcript và kết quả tồn tại trong DB.

Khi vào phòng Video, ứng viên đọc thông báo ghi hình, đồng ý rồi thử camera và micro; đoạn thử không gửi lên server. Mức giọng nói phù hợp là từ -33 đến -22 dBFS, bằng khoảng của 90% clip train RecruitView. Bước thử và lúc quay video đều tắt tự chỉnh âm lượng của trình duyệt, vì eGeMAPS nhạy với âm lượng.

### Luồng chấm

1. Trong phỏng vấn, mỗi video được chép lời, Inspector kiểm tra prompt injection, rồi video được giữ trong HR_VIDEO_TEMP/held-<transcript_id>. Mặc định là ~/.hrsystem/video-temp.
2. Khi phiên chuyển sang completed, backend yêu cầu Ollama và Whisper nhả VRAM, rồi InspectorAgent.assess_confidence chấm lần lượt từng video, timeout 300 giây mỗi video. Whisper và Ollama tự nạp lại khi có người dùng tiếp.
3. Kết quả được lưu trước, sau đó video bị xóa.

Restart không làm mất video đang chờ: backend chấm tiếp khi khởi động lại. Video của phiên bỏ dở bị xóa sau 24 giờ (kiểm tra mỗi 10 phút, chỉ khi backend đang chạy) và lượt đó báo không có kết quả. Nguyên nhân lỗi nằm trong log backend, dòng "Confidence unavailable". Nếu một phiên khác đang phỏng vấn trong lúc chấm, Whisper và Ollama sẽ nạp lại và có thể làm E2 thiếu VRAM trên card nhỏ.

 Nếu gửi video bị lỗi, giao diện giữ clip để gửi lại và server từ chối câu trả lời trùng. Next.js proxy chờ tối đa 10 phút; nếu đặt thêm reverse proxy, tăng timeout tương ứng. Docker image hiện tại chưa có FFmpeg và GPU nên chưa chạy được chế độ này. Chạy một backend duy nhất với thư mục tạm riêng, không bật reload.

Kiểm tra bằng một video thử có lời nói: xem transcript, chờ điểm trong báo cáo, đối chiếu ID của lượt và kiểm tra thư mục tạm đã trống. Báo cáo chia thang 0–3 thành Thấp (0–0,5), Trung bình (1–2) và Cao (2,5–3). Trên 317 clip test, 67% nhóm Thấp thật sự nằm nửa dưới của nhãn, 80% nhóm Cao thật sự nằm nửa trên; nhóm Trung bình vẫn lẫn 41% clip có nhãn ở mức 0 hoặc 3. Chiều của nhãn RecruitView chưa được xác minh nên báo cáo ghi rõ điều này cạnh điểm. Chấm độc lập với điểm phỏng vấn và cảnh báo gian lận. Khi tắt model, kiểm tra lại luồng trả lời và trạng thái không có kết quả.
