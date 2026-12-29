# Trả lời có giới hạn thời gian

Phiên Video cho mỗi câu 2 phút, để ứng viên khó có đủ thời gian hỏi ChatGPT rồi đọc theo. Cách này giảm khả năng gian lận và cho HR thêm dấu hiệu tham khảo, không chặn được người dùng thiết bị thứ hai.

## Luồng của ứng viên

1. Bấm **Bắt đầu câu 1**. Camera mở trước, sau đó câu hỏi mới hiện ra và AI đọc.
2. AI đọc xong, hoặc ứng viên bấm **Trả lời ngay**: đồng hồ 2 phút chạy và camera tự ghi.
3. Bấm **Gửi câu trả lời**, hoặc hết giờ thì hệ thống tự gửi. Không xem lại, không quay lại.
4. Màn hình chờ hiện trong lúc hệ thống chép lời, chấm và soạn câu mới.
5. Có câu mới thì hiện nút **Câu hỏi tiếp theo**. Ứng viên được nghỉ tùy ý trước khi bấm, vì máy chủ chưa gửi nội dung câu hỏi.

## Khi có lỗi

| Tình huống | Cách xử lý |
|---|---|
| Camera không mở được | Báo lỗi trước khi hiện câu hỏi, không mất thời gian trả lời |
| Mất mạng lúc gửi | Giữ video trong trang, có nút Gửi lại |
| Tải lại trang, camera ngắt, video hỏng | Được trả lời lại từ đầu một lần, báo cáo ghi "đã ghi lại từ đầu". Sau đó đồng hồ không dừng nữa |
| Hết giờ mà không có video | Tính là không trả lời, 0 điểm, sang câu tiếp theo |
| Im lặng đến hết giờ | 0 điểm, không gắn cờ gian lận |

Đồng hồ do máy chủ giữ trong bảng `answer_clocks` (`backend/app/answer_clock.py`). Nếu trình duyệt không báo đã đọc xong, đồng hồ tự chạy sau 90 giây kể từ lúc mở câu hỏi. Máy chủ từ chối video dài hơn 130 giây, nhưng không từ chối video gửi trễ vì mất mạng.

## Dấu hiệu cho HR

Báo cáo ghi dưới mỗi câu trả lời: thời gian im lặng trước khi nói, số lần rời trang khi đang nghe hoặc trả lời, và có ghi lại hay không. Các dấu hiệu này không ảnh hưởng đến điểm. Số lần rời trang do trình duyệt báo và bắt đầu lại từ 0 khi tải lại trang. Trang phòng phỏng vấn báo cho ứng viên biết việc ghi nhận này trước khi họ đồng ý.