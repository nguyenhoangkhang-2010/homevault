# Kho Nhà

Cất ảnh, video và file từ iPhone sang máy tính Windows qua Wi-Fi nhà. Không cần iCloud hay App Store.

## Chạy lần đầu

1. Nhấp đúp `start.bat`. Lần đầu cần Internet để cài thư viện.
2. Nhập nơi lưu (Enter để dùng `D:\KhoNha`) và đặt mật khẩu.
3. Nếu Windows hỏi về tường lửa, chỉ cho phép **Mạng riêng (Private)**.
4. Trên iPhone, dùng cùng Wi-Fi, mở Safari và vào địa chỉ hiện trong cửa sổ, dạng `http://192.168.x.x:8765`.
5. Muốn có biểu tượng như app: trong Safari, bấm Chia sẻ rồi Thêm vào MH chính.

Những lần sau chỉ cần nhấp đúp `start.bat`. Giữ cửa sổ mở và máy tính không ngủ khi đang tải.

## iPhone không vào được

- Wi-Fi trên Windows phải là mạng Riêng: Cài đặt > Mạng và Internet > Wi-Fi > thuộc tính mạng > Mạng riêng. Chỉ làm vậy với Wi-Fi nhà bạn.
- Tắt VPN, và không dùng mạng Wi-Fi khách.
- Địa chỉ có thể đổi sau khi khởi động lại. Xem lại địa chỉ trong cửa sổ.

## An toàn dữ liệu

- Chỉ xóa trên iPhone những file ghi "Đã cất" hoặc "Đã có sẵn".
- Chép cả thư mục kho sang ổ cứng rời khi app đã dừng. Một bản duy nhất chưa phải là sao lưu.
- Kết nối dùng HTTP, không mã hóa. Chỉ dùng ở Wi-Fi nhà, đừng mở cổng ra Internet, và đặt mật khẩu không dùng ở nơi khác.
- Quên hoặc muốn đổi mật khẩu: chạy `start.bat --password`.

## Làm được gì

- **Thư viện:** bộ sưu tập, tìm, lọc, 6 kiểu sắp xếp, yêu thích, chọn nhiều. Nhấn giữ ảnh (hoặc chuột phải) để mở menu.
- **Tải lên:** dừng, thử lại file lỗi, tải tiếp khi mất mạng, kéo thả file trên máy tính.
- **Kho:** dung lượng theo loại, thùng rác, kiểm tra file hỏng hoặc bị mất.
- **Nơi lưu:** Cài đặt > Nơi lưu ảnh và file, chỉ đổi được trên máy tính. Khác ổ đĩa thì bản cũ được giữ lại để bạn tự xóa.
- **Cài đặt:** Sáng, Tối, Tự động; bật tắt hiệu ứng; đổi mật khẩu; đăng xuất thiết bị này hoặc thiết bị khác.

Sau khi cập nhật code, đóng cửa sổ đen và chạy lại `start.bat`.

## Cấu trúc

| Phần | Vị trí |
|---|---|
| Giao diện (HTML, CSS, JavaScript) | `app/static/` |
| Backend (FastAPI) | `app/main.py` |
| Database (SQLite) | `app/db.py`, dữ liệu ở `kho.db` trong thư mục kho |
| Ngày chụp, ảnh thu nhỏ | `app/media.py` |
| Kiểm thử | `python -m pytest` |

Ảnh gốc nằm trong `library/năm-tháng/`, mở được bằng File Explorer kể cả khi không chạy app.
Ảnh thu nhỏ của video cần `ffmpeg`.
