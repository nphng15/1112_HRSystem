# Inspector: thử nghiệm độ tự tin theo câu trả lời

Chỉ dùng nội bộ với người tham gia đồng ý. Điểm mô tả biểu hiện trong video theo nhãn RecruitView, chưa được xác nhận cho ứng viên thực tế. Không dùng cho quyết định tuyển dụng. Kiểm tra giấy phép openSMILE và dữ liệu trước khi sử dụng ngoài nghiên cứu.

## Chuẩn bị model

Trên máy nghiên cứu có ConfidenceSFT, ScriptGPT5.4/rubric.json, PhoenixNest-Video và kaggle/conf-sft/out-e2-v2/e2/epoch3, từ gốc HRSystem:

    python scripts/export_confidence.py /path/to/KLTN ~/.local/share/hrsystem/confidence-e2-v1

Lệnh cần PyTorch, NumPy, SciPy và mã nguồn nghiên cứu tin cậy. Nó dựng lại MLP và Z-score từ train, so sánh mức với val và test trước khi xuất. Sao chép riêng thư mục kết quả qua kênh nội bộ đến máy GPU. Không đưa trọng số, video, transcript hoặc dữ liệu nghiên cứu vào Git.

## Chạy thử

E2 cần môi trường Python riêng: nó dùng transformers 5.20.2, còn ranker ConFit v2 trong backend cần transformers dưới 5. Backend gọi môi trường này qua CONFIDENCE_PYTHON. Bản dưới đây trùng với lần train E2, đổi cu130 theo driver của máy:

    python -m venv ~/.hrsystem/confidence-env
    ~/.hrsystem/confidence-env/bin/pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
    ~/.hrsystem/confidence-env/bin/pip install -r requirements-confidence.txt
    pip install -r requirements.txt   # môi trường của backend
    export CONFIDENCE_PYTHON="$HOME/.hrsystem/confidence-env/bin/python"
    export CONFIDENCE_DIR="$HOME/.local/share/hrsystem/confidence-e2-v1"
    export CONFIDENCE_BASE=/path/to/local/Qwen3-VL-2B-Instruct
    python -m uvicorn backend.app.main:app --workers 1

Cần FFmpeg và ffprobe trên PATH, DB đã khởi tạo và faster-whisper hoạt động. Nếu bỏ CONFIDENCE_BASE, Qwen/Qwen3-VL-2B-Instruct cần có trong cache Hugging Face. Thiếu CONFIDENCE_DIR sẽ tắt chấm điểm. Khởi chạy frontend như README, dùng Chrome trên localhost hoặc HTTPS.

Phiên tạo từ giao diện luôn dùng camera và micro, ứng viên vào bằng link riêng. Mọi câu phải trả lời bằng camera và micro: mỗi câu có 2 phút, tối đa 50 MiB, WebM, không xem lại được, xem [luồng trả lời](timed-interview.md). Màn hình phỏng vấn không hiện điểm hay cảnh báo của Inspector; HR xem trong báo cáo. API của ứng viên không trả những dữ liệu này, xem [phân quyền](access-control.md).

Phiên Voice và Text cũ vẫn mở được nhưng không có trên màn hình tạo phiên và không chấm độ tự tin. DB tạo trước khi có chế độ Video được nâng cấp tự động khi mở phiên Video đầu tiên; nên sao lưu DB trước. Transcript và kết quả tồn tại trong DB.

Khi vào phòng Video, ứng viên đọc thông báo ghi hình, đồng ý rồi thử camera và micro; đoạn thử không gửi lên server. Mức giọng nói phù hợp là từ -33 đến -22 dBFS, bằng khoảng của 90% clip train RecruitView. Bước thử và lúc quay video đều tắt tự chỉnh âm lượng của trình duyệt, vì eGeMAPS nhạy với âm lượng.

### Luồng chấm

1. Trong phỏng vấn, mỗi video được chép lời, Inspector kiểm tra prompt injection, rồi video được giữ trong HR_VIDEO_TEMP/held-<transcript_id>. Mặc định là ~/.hrsystem/video-temp.
   Đoạn im lặng lúc ứng viên suy nghĩ ở đầu video được bỏ ở cả tiếng lẫn hình, chỉ chừa 0,3 giây, vì camera ghi ngay khi AI đọc xong.
2. Khi phiên chuyển sang completed, backend yêu cầu Ollama và Whisper nhả VRAM, rồi InspectorAgent.assess_confidence chấm lần lượt từng video, timeout 300 giây mỗi video. Whisper và Ollama tự nạp lại khi có người dùng tiếp.
3. Kết quả được lưu, video ở lại để HR xem trong trang Báo cáo cho tới khi hết thời hạn lưu.

### Thời hạn lưu video

Admin chọn 7, 14 hoặc 21 ngày trong Cấu hình mô hình, mặc định 7. Số ngày được ghi vào từng phiên lúc tạo (bảng `video_retention`), nên đổi chính sách không ảnh hưởng phiên đã tạo. Hạn tính riêng cho từng video, từ lúc máy chủ nhận được. Hết hạn thì API từ chối ngay; tệp bị xóa ở lượt dọn kế tiếp (mỗi 10 phút, chỉ khi backend đang chạy, và ngay khi backend khởi động lại). Điểm và bản chép lời không bị xóa theo video. Phiên tạo trước khi có chính sách vẫn xóa video sau khi chấm, hoặc sau 24 giờ nếu bỏ dở.

Mỗi câu trả lời dài 2 phút chiếm khoảng 20 MB, cần tính dung lượng đĩa theo số ứng viên và số ngày lưu.

Restart không làm mất video đang chờ: backend chấm tiếp khi khởi động lại. Nguyên nhân lỗi nằm trong log backend, dòng "Confidence unavailable". Nếu một phiên khác đang phỏng vấn trong lúc chấm, Whisper và Ollama sẽ nạp lại và có thể làm E2 thiếu VRAM trên card nhỏ.

 Nếu gửi video bị lỗi, giao diện giữ clip để gửi lại và server từ chối câu trả lời trùng. Next.js proxy chờ tối đa 10 phút; nếu đặt thêm reverse proxy, tăng timeout tương ứng. Docker image có FFmpeg nên phỏng vấn video chạy được, nhưng chưa có GPU và môi trường của E2 nên không chấm được độ tự tin. Chạy một backend duy nhất với thư mục tạm riêng, không bật reload.

Kiểm tra bằng một video thử có lời nói: xem transcript, chờ điểm trong báo cáo, đối chiếu ID của lượt và mở lại video trong báo cáo. Báo cáo chia hai mức: dưới 1,5 là Thấp, từ 1,5 là Cao, không hiện số. Trên 317 clip test, cách chia này đúng 67,2%, so với 56,5% nếu luôn đoán nhóm đông hơn. Điểm 1–2 kém chắc chắn hơn điểm ở hai đầu. Câu trả lời dài thường bị chấm thấp hơn: nhãn RecruitView có sẵn xu hướng này (Spearman -0,32 với thời lượng trên test) và mô hình thể hiện mạnh hơn (-0,63), chủ yếu ở E2. Hệ thống chưa điều chỉnh điểm theo độ dài. Chiều của nhãn RecruitView chưa được xác minh; giao diện chỉ hiện mức Cao hoặc Thấp. Chấm độc lập với điểm phỏng vấn và cảnh báo gian lận. Khi tắt model, kiểm tra lại luồng trả lời và trạng thái không có kết quả.
