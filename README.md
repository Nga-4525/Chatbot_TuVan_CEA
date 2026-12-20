# Chatbot tư vấn khóa học tiếng Anh QNU

Ứng dụng Streamlit giúp người học tra cứu khóa học, học phí, lịch học và thông tin liên hệ của Trung tâm Ngoại ngữ – Trường Đại học Quy Nhơn. Chatbot dùng TF-IDF để tìm nội dung liên quan, kết hợp luật tư vấn và mẫu trả lời tiếng Việt.

## Chạy nhanh trên Windows

Cài Python 3.13 64-bit (đã thử với 3.13.14), có lệnh `py` hoặc `python`. Cần Internet để tải thư viện lần đầu. Chatbot xử lý câu hỏi trên máy, không cần khóa API.

1. Trên trang GitHub của dự án, nhấn nút **Code** màu xanh rồi chọn **Download ZIP** để tải nhánh đang xem.
2. Nhấp chuột phải vào tệp ZIP vừa tải, sau đó **Giải nén**
3. Mở thư mục vừa giải nén, tìm thư mục chứa `app.py` và nhấp đúp vào **`RUN_CHATBOT.bat`** trong thư mục để chạy chatbot.
4. Đợi tạo `.venv`, cài thư viện và kiểm tra đủ ba tệp chỉ mục. Nếu thiếu, chương trình tự xây lại từ `chunks.json`.
5. Giữ cửa sổ lệnh mở. Nếu trình duyệt chưa mở, vào http://127.0.0.1:8510. Nhấn Ctrl+C trong cửa sổ lệnh để dừng.

Nếu gặp lỗi, đọc thông báo trước dòng tạm dừng. Kiểm tra phiên bản Python, kết nối mạng và bảo đảm cổng 8510 chưa bị ứng dụng khác sử dụng.

## Chạy thủ công bằng PowerShell

Mở PowerShell tại thư mục chứa `app.py`. Bỏ qua dòng đầu nếu đã tạo môi trường. Có thể thay `py -3.13` bằng `python` nếu Python mặc định là 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Bản nộp có sẵn chỉ mục. Nếu thiếu tệp trong `data/index/`, chạy lệnh sau trước khi mở ứng dụng.

```powershell
.\.venv\Scripts\python.exe -c "from src.indexer import build_index; build_index()"
```

## Câu hỏi mẫu

- Trung tâm có những chương trình tiếng Anh nào?
- Học phí VSTEP bao nhiêu?
- Lịch học VSTEP thế nào?
- Văn phòng Trung tâm Ngoại ngữ ở đâu, liên hệ thế nào?

Chọn **Trò chuyện mới** để thử một tình huống độc lập.

## Cấu trúc và kiểm thử

- `app.py` mở giao diện web. `main.py` chạy chatbot trong terminal.
- `src/` chứa mã xử lý tài liệu, truy xuất, tư vấn và quản lý hội thoại.
- `data/raw/` chứa tài liệu và danh sách nguồn. `data/processed/` chứa dữ liệu đã xử lý. `data/index/` chứa chỉ mục TF-IDF.
- `tests/` chứa bài kiểm thử và bộ câu hỏi. Chạy `.\.venv\Scripts\python.exe -m pytest -q` để kiểm tra lại.
- `evaluation/submission-tests.xml` lưu kết quả pytest khi đóng gói. `evaluation/results/` lưu các báo cáo thực nghiệm cũ. Khi đánh giá lại, chọn thư mục đầu ra mới cho `evaluation.evaluate_chatbot` bằng `--output-dir`.

## Hạn chế

Dữ liệu thu thập ngày 01/12/2026 không tự cập nhật. Cần xác nhận học phí và lịch mở lớp với trung tâm. TF-IDF có thể bỏ sót câu hỏi dùng từ khác tài liệu. Câu trả lời phụ thuộc vào luật và mẫu có sẵn. Lịch sử chỉ giữ một số lượt gần nhất trong phiên.
