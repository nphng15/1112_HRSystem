# Giọng đọc câu hỏi

Phiên Video và Voice đọc mỗi câu hỏi thành tiếng bằng [Piper](https://github.com/OHF-Voice/piper1-gpl), chạy trên CPU của backend. Câu hỏi không được gửi ra ngoài. Chữ vẫn hiện trên màn hình. Phiên Voice nghe lại được; phiên Video đọc một lần, vì đọc xong là đồng hồ trả lời chạy.

Việc ghi chỉ bắt đầu khi AI đọc xong, để giọng AI không lọt vào video và làm lệch điểm độ tự tin.

## Cài đặt

    pip install -r requirements.txt
    python -m piper_tts.download_voices --download-dir ~/.hrsystem/tts en_US-ljspeech-medium

File giọng khoảng 60 MB và chỉ cần Internet lúc tải. Đặt `HR_TTS_DIR` nếu để ở thư mục khác. Phỏng vấn chỉ dùng tiếng Anh: câu hỏi đọc bằng giọng Anh, câu trả lời được Whisper chép lời theo tiếng Anh.

Thiếu Piper hoặc thiếu file giọng thì phiên vẫn chạy bằng chữ; backend ghi log "Question voice unavailable". Docker image của backend đã có sẵn giọng này ở `/opt/tts`.

## Giấy phép

| Thành phần | Giấy phép |
|---|---|
| piper-tts 1.9.3 | GPL-3.0-or-later |
| en_US-ljspeech-medium | Dữ liệu LJ Speech, public domain |

Piper được nạp trực tiếp trong backend, nên cần xem lại điều kiện GPL trước khi phân phối phần mềm ra ngoài phạm vi khóa luận.
