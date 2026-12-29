# Phân quyền và link phỏng vấn

## Mục đích

Trước đây ai mở được trang đều xem được CV, báo cáo và xóa được dữ liệu. Thay đổi này bắt buộc phía công ty đăng nhập, và cho ứng viên tự phỏng vấn bằng link riêng mà không cần tài khoản.

## Ai làm được gì

| | Admin | HR | Ứng viên (có link) |
|---|---|---|---|
| Vị trí, CV, xếp hạng, phiên phỏng vấn, báo cáo, sửa điểm | Có | Có, mọi vị trí | Không |
| Tạo, sao chép, thu hồi link phỏng vấn | Có | Có | Không |
| Tài khoản, cấu hình LLM, model xếp hạng mặc định, trang Status và Test, xóa dữ liệu | Có | Không | Không |
| Trả lời câu hỏi của đúng một phiên | Không | Không | Có |

HR vẫn chọn được model cho từng lần xếp hạng; chỉ model mặc định của hệ thống là của Admin.

## Các cách đã cân nhắc

1. **Admin + HR (đã chọn).** Tách được việc quản trị khỏi tuyển dụng mà không phải thêm người phụ trách vào từng vị trí.
2. Chỉ HR: nhanh hơn, nhưng tài khoản nào cũng xóa được dữ liệu.
3. Admin + HR theo vị trí: chặt nhất, nhưng phải gán người phụ trách và kiểm tra ở mọi màn hình. Có thể thêm sau.

## Cách hoạt động

- `backend/app/auth.py` chặn mọi đường dẫn theo mặc định. Chỉ `/livez`, trang đăng nhập và `/api/v1/candidate/*` không cần đăng nhập. Route mới thêm vào tự động được bảo vệ.
- Mật khẩu băm bằng scrypt. Phiên đăng nhập là cookie `HttpOnly`, `SameSite=Lax`, hết hạn sau 12 giờ; DB chỉ giữ mã băm của cookie. Sai mật khẩu 5 lần thì tài khoản bị khóa 1 phút.
- Khóa tài khoản hoặc đặt lại mật khẩu có hiệu lực ngay với các phiên đang đăng nhập.
- Link có dạng `/phong-van/<mã ngẫu nhiên 256 bit>`, gắn với đúng một phiên và hết hạn sau 7 ngày. Tạo link mới thì link cũ hết tác dụng. Phỏng vấn xong thì link đóng.
- Link còn hạn 7 ngày nhưng video chờ chấm chỉ được giữ 24 giờ. Nếu ứng viên bỏ dở quá một ngày rồi quay lại, các câu cũ vẫn có điểm nội dung nhưng không có điểm tự tin.
- API của ứng viên chỉ trả tên, vị trí, câu hỏi và lời đã nói. Điểm và cờ của Inspector không rời khỏi máy chủ.
- Điểm tổng được tính ở máy chủ ngay khi ứng viên trả lời xong câu cuối.

DB lưu nguyên mã của link để HR sao chép lại được. Ai đọc được DB thì cũng đã đọc được CV, nên việc này không mở thêm dữ liệu nhạy cảm nào.

## Tài khoản đầu tiên

Khi DB chưa có tài khoản nào, backend tạo `admin`. Mật khẩu lấy từ biến `HR_ADMIN_PASSWORD`; nếu để trống, backend sinh ngẫu nhiên và ghi một lần vào log. Đăng nhập xong nên đổi mật khẩu.

## Chế độ demo

Chạy backend với `HR_DEMO=1` để hiện thanh đổi vai trò Admin / HR / Ứng viên ở đầu mọi trang. Nút Ứng viên mở link của phiên mới nhất chưa phỏng vấn xong và bỏ đăng nhập HR. Ai mở được trang cũng thành Admin được, nên chỉ bật với dữ liệu mẫu. Mặc định tắt.

## Ngoài phạm vi

Hệ thống không tự gửi email: HR sao chép link rồi gửi. Ai có link thì vào được phiên, vì hệ thống chưa xác minh người mở link có đúng là ứng viên hay không. Chưa có quên mật khẩu; Admin đặt lại giúp.