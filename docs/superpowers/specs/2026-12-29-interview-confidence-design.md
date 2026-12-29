# Chấm độ tự tin theo từng lượt phỏng vấn

Mục tiêu: chạy E2 + eGeMAPS trên video của một câu trả lời để kiểm thử Module 2 trong HRSystem. Người dùng chọn triển khai trực tiếp trong repo, gồm camera và micro. Repo dịch vụ riêng giúp tách GPU nhưng cần API và vận hành riêng. Lệnh chạy video có sẵn chỉ phục vụ kiểm thử, chưa đáp ứng ghi hình trực tiếp.

## Luồng đề xuất

Giữ nhập chữ và thu âm hiện có. Chế độ video tùy chọn trên localhost/HTTPS thông báo mục đích, thời gian lưu và xin phép camera + micro. Xem trước trước khi ghi, hiển thị trạng thái, dừng để gửi hoặc hủy để bỏ; tắt các track khi dừng, lỗi hoặc rời trang. Từ chối quyền vẫn dùng chế độ cũ.

Backend nhận một clip mỗi lượt (tối đa 3 phút, 50 MiB, kiểm tra định dạng và giới hạn khi đọc/giải mã). Tách tiếng để dùng STT và luồng xử lý câu trả lời hiện có đúng một lần. Với chế độ video, chỉ lưu transcript và kết quả, không ghi media vào DB. Dữ liệu tạm trong thư mục riêng có giới hạn truy cập, xóa sau xử lý, lỗi, timeout và dọn phần sót khi khởi động. Chế độ chỉ thu âm giữ chính sách lưu hiện tại.

Inspector gắn tác vụ nền với session và ID câu trả lời, hàng đợi giới hạn, một worker GPU cho bản thử nghiệm chạy một backend. E2 dùng 32 khung, transcript, rubric và adapter epoch 3; eGeMAPS dùng 88 đặc trưng, Z-score train, MLP và Argmax. Trung bình hai mức, từ 1,5 là cao tương đối. Chỉ chạy khi bật cấu hình và đủ tài nguyên. Khi thiếu mô hình, quá tải, lỗi hay khởi động lại, báo không có kết quả cho lượt bị ảnh hưởng, không gán thấp hay chặn phỏng vấn. 

Báo cáo thử nghiệm hiển thị trạng thái và kết quả theo lượt, nêu rõ đây là biểu hiện trong video, chưa xác nhận trên dữ liệu vận hành. Không đưa vào điểm tuyển dụng, xếp hạng, phát hiện gian lận hoặc loại ứng viên. Phạm vi demo nội bộ với người đồng ý; không triển khai công khai.

## Kiểm tra và bàn giao

- [ ] Tách mã suy luận, xuất MLP và tham số chuẩn hóa; so sánh với dự đoán đã lưu. Hướng dẫn nạp trọng số ngoài Git.
- [ ] Kiểm thử ghi, hủy, quyền, upload, dọn tệp, lỗi model, liên kết đúng lượt và hồi quy chữ/âm thanh.
- [ ] Build frontend, test backend; ghi rõ nếu thiếu GPU hoặc thiết bị để thử thật.
- [ ] Push nhánh feature/interview-confidence, không đưa dữ liệu phỏng vấn, khóa hay trọng số lên Git; không merge main.

Người triển khai chọn tên API, thư viện giải mã, cấu trúc bảng và cách cập nhật trạng thái theo quy ước sẵn có.

## Cập nhật 29/12: chấm sau phỏng vấn

Người dùng chọn chấm sau khi phiên kết thúc thay vì ngay sau mỗi câu. Hàng đợi trong RAM được thay bằng trạng thái trong DB cộng video giữ tạm theo transcript_id, nên restart không mất kết quả. Thêm bước thử micro và camera trước câu trả lời đầu tiên. Cách vận hành hiện tại nằm trong docs/confidence.md.

Tiếp theo, người dùng chọn phỏng vấn có đủ camera và micro: thêm `mode='video'`, mỗi câu hỏi một video, bắt buộc và là mặc định. Phần quay video tùy chọn trong phiên Voice được bỏ. Điểm và cảnh báo chỉ hiện trong báo cáo.
