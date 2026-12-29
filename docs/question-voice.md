# Giọng đọc câu hỏi

Phiên Video và Voice đọc mỗi câu hỏi thành tiếng bằng [Piper](https://github.com/OHF-Voice/piper1-gpl), chạy trên CPU của backend. Câu hỏi không được gửi ra ngoài. Chữ vẫn hiện trên màn hình, ứng viên có thể nghe lại hoặc dừng đọc.

Nút ghi chỉ bật khi AI đọc xong, để giọng AI không lọt vào video và làm lệch điểm độ tự tin.

## Cài đặt

    pip install -r requirements.txt
    python -m piper_tts.download_voices --download-dir ~/.hrsystem/tts en_US-ljspeech-medium vi_VN-vais1000-medium

Hai giọng chiếm khoảng 125 MB và chỉ cần Internet lúc tải. Đặt `HR_TTS_DIR` nếu để ở thư mục khác. Câu hỏi có dấu tiếng Việt dùng giọng Việt, còn lại dùng giọng Anh.

Thiếu Piper hoặc thiếu file giọng thì phiên vẫn chạy bằng chữ; backend ghi log "Question voice unavailable". Trong Docker, cần gắn thư mục giọng vào container và đặt `HR_TTS_DIR`.

## Giấy phép

| Thành phần | Giấy phép |
|---|---|
| piper-tts 1.9.3 | GPL-3.0-or-later |
| en_US-ljspeech-medium | Dữ liệu LJ Speech, public domain |
| vi_VN-vais1000-medium | Dữ liệu VAIS-1000, CC BY 4.0, cần ghi nguồn |

Piper được nạp trực tiếp trong backend, nên cần xem lại điều kiện GPL trước khi phân phối phần mềm ra ngoài phạm vi khóa luận.