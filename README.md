# Xưởng ra đề tiểu học

Web tiếng Việt chạy trên Python 3.11+, trình duyệt và SQLite. Không cần cài thư viện Python để chạy phần lõi. Có thể chạy trên máy chủ nhỏ để laptop chỉ mở trình duyệt. Đây là **bản đầu cho một giáo viên**, chưa áp mẫu riêng của trường.

## Chạy nhanh
```sh
python app.py
```
Mở http://127.0.0.1:8080, chọn **Tạo bộ minh họa** để thử. Dữ liệu nằm ở `data/app.sqlite3`; có thể đổi bằng `--data`. Trên Windows dùng `py app.py` nếu lệnh `python` không có.

1. **Tài liệu:** dán nội dung hoặc tải TXT/MD/CSV UTF‑8, DOCX, PDF, PNG, JPG. Gắn loại Phạm vi, YCCĐ, SGK/ngữ liệu, hoặc Mẫu trường.
2. **Phạm vi:** trích các dòng từ tài liệu Phạm vi/YCCĐ, ghép các đoạn nguồn, giữ/bỏ từng mục rồi chốt. Chỉ có SGK thì nhập YCCĐ và căn cứ thủ công. Nhấn Lưu nháp nếu còn làm dở.
3. **Ma trận:** nhập mức độ theo mẫu đang dùng, thang điểm, cách đếm câu hoặc ý. Chia số lượng và điểm theo từng ô. Xem đặc tả cùng nguồn.
4. **Câu hỏi:** soạn tay, lấy từ kho câu đã xác nhận hoặc dùng gợi ý AI nếu đã bật. Ghép ô, nguồn và đáp án; có thể gắn một ảnh PNG minh họa cho mỗi câu. Giáo viên xác nhận từng câu. Soát phần loại trừ bằng mắt (không có bộ phán đoán ngữ nghĩa tự động cho câu soạn tay).
5. **Kiểm tra và xuất:** các lỗi số câu, điểm, nguồn, dạng câu hoặc duyệt chưa xong chặn bản chính thức. Xuất ma trận, đặc tả, đề học sinh và đáp án dạng DOCX riêng hoặc ZIP gộp. Sửa sau duyệt sẽ gỡ quyền xuất bản làm việc, không xóa bản cũ.

## Tệp, OCR và định dạng
- TXT và DOCX trích văn bản. PDF dùng Poppler (`pdfinfo`, `pdftotext`, `pdftoppm`); ảnh và PDF quét dùng Tesseract với dữ liệu tiếng Việt (`vie`). Trên Debian/Ubuntu: `apt-get install poppler-utils tesseract-ocr tesseract-ocr-vie`. Tệp > 8 MB, PDF > 20 trang hoặc > 4 trang cần OCR bị từ chối để giữ thời gian xử lý. Mỗi PDF quét được nhận dạng từng trang; đối chiếu lại ảnh gốc.
- Phần trích xuất chưa khôi phục đầy đủ bảng, công thức và hình, và Word hiện xuất theo mẫu có sẵn. Hình PNG gắn trực tiếp vào câu sẽ xuất kèm đề (tối đa 450 KB/ảnh, 2.600 pixel mỗi chiều và tổng 3 MB/hồ sơ). Các hình nhúng trong tài liệu nguồn không tự chuyển thành hình của câu. Kiểm tra bản in và mẫu đặc thù trước khi sử dụng.
- Phạm vi nội dung và mức độ là cấu hình hồ sơ, không phải kết luận tự động về yêu cầu của trường hay văn bản hiện hành.

## Gợi ý câu tùy chọn
Mặc định **tắt** và app không gọi AI. Để bật, cấu hình `OPENAI_API_KEY` và `OPENAI_MODEL` phía máy chủ (chọn model tài khoản được phép dùng có Structured Outputs). Không nhập vào giao diện hoặc đặt trong Git. Tham khảo [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
Khi bấm và xác nhận, app gửi mô tả phạm vi/YCCĐ và tối đa 8 đoạn SGK đã duyệt của đúng ô đến OpenAI. App bỏ gợi ý không có bằng chứng trích đúng nguồn; giáo viên vẫn phải soát ý nghĩa, đáp án và xác nhận. Có thể phát sinh phí API. Không bật với nguồn chưa được phép gửi. Các kiểm thử dùng phản hồi mô phỏng, không cần khóa và không gửi tài liệu thật.

## Triển khai từ GitHub qua Railway

Đọc [hướng dẫn Railway](docs/railway.md) để dựng từ nhánh `main`, gắn ổ dữ liệu riêng và bật triển khai tự động. GitHub Pages không chạy phần Python của ứng dụng.

## Vận hành trên máy chủ
- Dùng `python app.py --host 127.0.0.1 --port 8080 --data /đường/dẫn/riêng` sau reverse proxy HTTPS hoặc truy cập qua đường hầm SSH. Có thể bật Basic Auth bằng `APP_USER` và `APP_PASSWORD`. Máy chủ từ chối bind ngoài loopback nếu chưa có mật khẩu tối thiểu 12 ký tự. Không đưa cổng HTTP thuần ra Internet.
- Docker (có PDF/OCR tiếng Việt): `docker build -t xaydungdethi .`. Sau đó chạy `docker run --rm --env-file /path/to/private.env -p 127.0.0.1:8080:8080 -v dethi-data:/app/data xaydungdethi`. Tệp môi trường riêng gồm `APP_PASSWORD` (bắt buộc), `APP_USER` (tùy chọn), biến AI nếu muốn. Máy chủ này chỉ có một không gian dữ liệu, không cấp nhiều tài khoản cho nhiều giáo viên.
- Sao lưu SQLite bằng cơ chế backup SQLite hoặc dừng server trước khi sao chép thư mục dữ liệu. Không đưa dữ liệu thật, SGK, đáp án, khóa hay mật khẩu lên GitHub. Chưa có chức năng quản trị xóa tệp gốc theo thời hạn; đây là giới hạn trước khi dùng trong trường.

## Kiểm thử
```sh
python -m unittest discover -s tests -v
npm install --no-save --no-package-lock playwright
npx playwright install chromium
node tests/browser.cjs
```
Kiểm thử trình duyệt tự mở máy chủ với dữ liệu tạm. Có thể dùng biến `CHROME_BIN` để chỉ tới Chromium có sẵn. Không cần tài khoản GitHub hoặc OpenAI để chạy test. Với DOCX, test đọc XML và tách lại văn bản; vẫn cần một lần in thử/mở bằng Word và đối chiếu mẫu của trường.

## Chưa làm
Nhiều tài khoản và tổ trưởng duyệt trên web; nhập mẫu Word của từng trường; đồ họa/phương trình nguyên định dạng; kho tài liệu dùng chung; triển khai công khai. Dùng bản đầu với một môn, một khối và một bộ minh họa trước khi mở rộng.
