# Triển khai từ GitHub trên Railway

Ứng dụng cần máy chủ Python và ổ dữ liệu lưu bền. GitHub giữ mã nguồn; Railway chạy Docker, lưu hồ sơ/SQLite và cấp địa chỉ HTTPS. Không bật GitHub Pages cho ứng dụng này.

## Khởi tạo một lần

1. Đăng nhập Railway qua GitHub, cài quyền truy cập GitHub chỉ cho `vothithao123/xaydungdethi`. Chọn gói Free hoặc Trial không thêm thẻ; không tự đổi lên gói trả phí.
2. Chọn **New Project → Deploy from GitHub repo**, repo `vothithao123/xaydungdethi`, nhánh `main`. Railway nhận Dockerfile ở gốc; không đặt lệnh start tùy chỉnh. Cả Python, Poppler và OCR tiếng Việt nằm trong image.
3. Gắn **một Volume vào đúng service web** tại `/app/data`, dùng một replica. Biến `RAILWAY_VOLUME_MOUNT_PATH` do Railway tự cấp. Nếu chỉ có ổ tạm, app chủ động không khởi động.
4. Trong **Variables**, đặt tên đăng nhập `APP_USER` (mặc định `giaovien`) và mật khẩu mạnh `APP_PASSWORD` (ít nhất 12 ký tự, không đưa vào Git). Không thiết lập khóa AI nếu chỉ muốn chạy miễn phí. Không cần đặt `PORT`; app đọc cổng Railway đặt.
5. Trong **Settings**, đặt Healthcheck Path thành `/healthz`, đặt thời gian kiểm tra lên đến 120 giây nếu cần. Bật **Wait for CI** để chỉ triển khai sau khi kiểm thử GitHub thành công. Nếu không thấy nút, kiểm tra nhánh và quyền GitHub App.
6. Triển khai các thay đổi vừa cấu hình, sau đó chọn **Generate Domain** để cấp địa chỉ HTTPS. Chỉ gửi link cho người cần sử dụng; chưa có quản lý nhiều tài khoản riêng.

Nếu lần triển khai đầu tự chạy trước khi cấu hình xong, nó có thể báo chưa có mật khẩu hoặc chưa có Volume. Hoàn thành bước 3–5 rồi triển khai lại. Không dùng mật khẩu mẫu.

## Xác minh khi đã có URL

- `GET /healthz` trả HTTP 200 và `{"ok":true}`. Endpoint này chỉ trả trạng thái, không trả dữ liệu đề.
- Mở trang chính ở cửa sổ riêng tư: phải hiện yêu cầu đăng nhập. URL HTTPS không phải kho đề công khai.
- Sau khi đăng nhập, tạo bộ minh họa, chạy kiểm tra, tải bản Word nháp. Không nhập đề thật trước khi xác minh dữ liệu còn sau một lần triển khai lại.
- Bản push tiếp theo lên `main` sẽ được Railway lấy tự động nếu đã bật autodeploy. Kiểm thử GitHub phải thành công trước khi dịch vụ thay phiên bản nếu đã bật Wait for CI.

## Giới hạn và sao lưu

Gói miễn phí có hạn mức tài nguyên và dung lượng; web có thể ngủ hoặc tạm dừng khi hết hạn mức. Theo dõi mục Usage trước khi dùng thường xuyên. Nếu dự án đang ở Trial, kiểm tra ngày hết hạn và chính sách giữ Volume; đừng dựa vào Trial để giữ đề thật mà không sao lưu. Tải bộ Word về làm bản sao; để sao lưu toàn bộ hồ sơ và tệp nguồn, dùng chức năng sao lưu Volume hoặc bản sao SQLite nhất quán. Không cam kết khôi phục dữ liệu khi tự xóa Volume.

Nguồn: [Railway Free Plan](https://docs.railway.com/pricing/free-plan), [Dockerfile](https://docs.railway.com/builds/dockerfiles), [Volumes](https://docs.railway.com/volumes), [GitHub Autodeploy](https://docs.railway.com/deployments/github-autodeploys).
