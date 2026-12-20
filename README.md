# Chatbot tư vấn lựa chọn khóa học tiếng Anh tại CEA – Trường Đại học Quy Nhơn

Chatbot giúp người học tìm chương trình phù hợp với mục tiêu học tiếng Anh và tra cứu thông tin từ tài liệu của trung tâm. Ứng dụng chạy trên máy cá nhân, không cần khóa API.

**Chạy nhanh trên Windows** · Cài Python 3.13 64-bit → chọn **Code → Download ZIP** → giải nén → nhấp đúp **`RUN_CHATBOT.bat`**. [Xem hướng dẫn chi tiết](#m8) · [Thử hội thoại mẫu](#m11) · [Xem kết quả đánh giá](#m13)

## Mục lục

1. [Giới thiệu](#m1)
2. [Mục tiêu và phạm vi](#m2)
3. [Chức năng chính](#m3)
4. [Kiến trúc hệ thống](#m4)
5. [Cơ sở toán học](#m5)
6. [Quy trình xây dựng](#m6)
7. [Công nghệ sử dụng](#m7)
8. [Chuẩn bị máy](#m8)
9. [Tải và cài đặt](#m9)
10. [Chạy chương trình](#m10)
11. [Demo trên giao diện](#m11)
12. [Cấu trúc mã nguồn](#m12)
13. [Kiểm thử và đánh giá](#m13)
14. [Xử lý lỗi](#m14)
15. [Hạn chế và hướng phát triển](#m15)

<a id="m1"></a>

## 1. Giới thiệu

Mọi người hay hỏi “Em cần học B1 thì học lớp nào?”. Chỉ biết trình độ mục tiêu có thể chưa đủ để chọn chương trình. Người tư vấn cần biết người học muốn thi chứng chỉ VSTEP hay cần chứng nhận năng lực ngoại ngữ của trường. Đây là tình huống minh họa cho bài toán tư vấn theo mục tiêu.

<a id="m2"></a>

## 2. Mục tiêu và phạm vi

- Hỗ trợ phân biệt các chương trình và định hướng lựa chọn khóa học dựa trên tài liệu đã thu thập.
- Tra cứu học phí, lịch học, cách đăng ký và thông tin liên hệ khi có căn cứ.
- Ghi rõ khi thiếu thông tin. Người học cần xác nhận đợt tuyển sinh, mức phí và lịch mở lớp với trung tâm.

Dữ liệu được thu thập ngày **01/12/2026**. Chatbot không tiếp nhận hồ sơ hay kiểm tra chỗ trống theo thời gian thực.

<a id="m3"></a>

## 3. Chức năng chính

| Nhu cầu | Câu hỏi có thể thử |
|---|---|
| Xem danh mục | Trung tâm có những chương trình tiếng Anh nào? |
| Chọn chương trình | Em muốn thi chứng chỉ VSTEP thì nên học gì? |
| Tìm hiểu chứng nhận | Em cần chứng nhận năng lực ngoại ngữ của QNU thì học lớp nào? |
| Hỏi tiếp trong cùng phiên | Học phí bao nhiêu? |
| Tra cứu liên hệ | Văn phòng Trung tâm Ngoại ngữ ở đâu, liên hệ thế nào? |

<a id="m4"></a>

## 4. Kiến trúc hệ thống

Hệ thống chuẩn bị chỉ mục trước để có thể dùng lại khi người học đặt nhiều câu hỏi.

```mermaid
flowchart TD
  A["Tài liệu trung tâm"] --> B["Làm sạch và chia đoạn"]
  B --> C["Chỉ mục TF-IDF"]
  D["Câu hỏi và ngữ cảnh"] --> E{"Cần tra cứu tài liệu?"}
  E -->|Có| F["Xếp hạng đoạn theo cosine"]
  C --> F
  F --> G["Áp dụng luật tư vấn"]
  G --> H["Tạo và kiểm tra phản hồi"]
  E -->|Không| I["Xử lý lời chào, lệnh hoặc câu ngoài phạm vi"]
  H --> J["Trả lời trên web hoặc Terminal"]
  I --> J
```

Sơ đồ mô tả các luồng chính. Phiên bản hiện tại kết hợp truy xuất tài liệu, luật tư vấn và mẫu câu tiếng Việt. Bộ tạo câu trả lời mặc định là `TemplateGenerator`.

<a id="m5"></a>

## 5. Cơ sở toán học

### Biểu diễn đoạn văn bằng TF-IDF

Mỗi đoạn tài liệu là một vector. Mỗi tọa độ ứng với một từ hoặc một cặp từ liên tiếp trong từ vựng. Cấu hình dùng tần suất theo thang logarit và IDF có làm trơn.

Gọi $N$ là tổng số đoạn, $f_{t,d}$ là số lần đặc trưng $t$ xuất hiện trong đoạn $d$, còn $df_t$ là số đoạn chứa $t$. Khi $f_{t,d}>0$, trọng số trước chuẩn hóa là

$$
w_{t,d}=(1+\ln f_{t,d})\left(1+\ln\frac{1+N}{1+df_t}\right).
$$

Nếu đặc trưng không xuất hiện thì trọng số bằng 0. Sau đó hệ thống chuẩn hóa các vector khác 0 theo chuẩn L2. Theo [thông tin chỉ mục](data/index/index_metadata.json), ma trận có **31 hàng × 1.174 cột**, tương ứng với 31 đoạn và 1.174 đặc trưng.

### Xếp hạng bằng độ tương đồng cosine

Câu hỏi được biến đổi bằng cùng bộ từ vựng và trọng số IDF. Với hai vector khác 0, độ tương đồng giữa câu hỏi $q$ và đoạn $d$ là

$$
s(q,d)=\frac{q^\top d}{\lVert q\rVert_2\lVert d\rVert_2}.
$$

Khi cả hai vector đã chuẩn hóa L2, điểm cosine chính là tích vô hướng. Ví dụ minh họa với $q=(1,0)$ và $d=(0.8,0.6)$ cho điểm $0.8$. Đây là ví dụ tính tay, không phải điểm đo từ dữ liệu dự án.

[Bộ truy xuất](src/retriever.py) mặc định lấy tối đa **3 đoạn** có điểm từ **0,10** trở lên. Nếu chỉ hai đoạn đạt ngưỡng thì chỉ trả về hai đoạn. Điểm cosine phản ánh mức tương đồng văn bản, không biểu thị xác suất câu trả lời đúng.

<a id="m6"></a>

## 6. Quy trình xây dựng

1. Thu thập tài liệu và lưu thông tin nguồn để có thể đối chiếu.
2. Đọc văn bản, chuẩn hóa và chia thành các đoạn có mã định danh.
3. Học từ vựng TF-IDF trên các đoạn, lưu ma trận thưa và thông tin chỉ mục.
4. Khi có câu hỏi, xét ngữ cảnh, xác định ý định và kiểm tra phạm vi tư vấn.
5. Với câu cần tra cứu, xếp hạng các đoạn và kết hợp bằng chứng với hồ sơ người học để đề xuất chương trình.
6. Tạo phản hồi theo mẫu, kiểm tra nội dung và lưu ngữ cảnh trong phiên.
7. Đánh giá riêng khả năng truy xuất, nhận diện ý định và đề xuất khóa học.

<a id="m7"></a>

## 7. Công nghệ sử dụng

| Thành phần | Vai trò |
|---|---|
| Python 3.13 và Streamlit | Chạy chatbot và hiển thị giao diện web |
| python-docx, pypdf | Đọc tài liệu Word và PDF |
| scikit-learn | Biểu diễn TF-IDF và tính độ tương đồng |
| NumPy, SciPy, joblib | Xử lý vector, lưu ma trận thưa và bộ biến đổi |
| pytest | Kiểm thử tự động |

Xem phiên bản thư viện trong [requirements.txt](requirements.txt).

<a id="m8"></a>

## 8. Chuẩn bị máy

Cài Python 3.13 64-bit trên Windows. Dự án đã được thử với Python 3.13.14. Cần Internet để tải thư viện lần đầu. Mở PowerShell và kiểm tra phiên bản bằng lệnh sau.

```powershell
py -3.13 --version
```

Nếu máy không có lệnh `py`, thử `python --version`. Khi kết quả là Python 3.13.x, có thể dùng `python` thay cho `py -3.13` ở bước tạo môi trường.

<a id="m9"></a>

## 9. Tải và cài đặt

1. Trên GitHub, chọn nhánh muốn tải rồi nhấn **Code → Download ZIP**.
2. Nhấp chuột phải vào tệp ZIP, chọn **Extract All… (Giải nén tất cả)** rồi chọn **Extract**. Chọn thư mục có quyền ghi.
3. Mở thư mục đã giải nén đến khi thấy `app.py`, `RUN_CHATBOT.bat` và thư mục `data` nằm cùng cấp.
4. Nhấp đúp **`RUN_CHATBOT.bat`**. Lần đầu, chương trình tạo môi trường `.venv`, cài thư viện và kiểm tra ba tệp chỉ mục. Nếu thiếu tệp, chương trình xây lại chỉ mục từ `chunks.json`.

Giữ cửa sổ lệnh mở khi sử dụng. Những lần sau, chỉ cần mở lại `RUN_CHATBOT.bat`.

<a id="m10"></a>

## 10. Chạy chương trình

**Giao diện web.** Nếu đã chạy tệp BAT, chờ trình duyệt mở. Nếu trình duyệt chưa mở, sao chép địa chỉ sau dòng `Mo trinh duyet` vào trình duyệt. Địa chỉ thường là http://127.0.0.1:8510 và có thể đổi khi cổng 8510 đang bận. Nhấn **Ctrl+C** trong cửa sổ lệnh để dừng.

**Chạy thủ công bằng PowerShell.** Mở PowerShell tại thư mục chứa `app.py`. Bỏ qua dòng đầu nếu đã có môi trường. Các lệnh gọi trực tiếp Python trong môi trường nên không cần chạy `Activate.ps1`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**Trò chuyện trong Terminal.** Sau khi cài thư viện, chạy lệnh dưới đây và nhập câu hỏi. Gõ `exit` để thoát.

```powershell
.\.venv\Scripts\python.exe main.py
```

<a id="m11"></a>

## 11. Demo trên giao diện

Trang đầu có bốn nút gợi ý **Các khóa học**, **Học phí VSTEP**, **Lịch học VSTEP** và **Liên hệ**. Có thể nhấn nút hoặc nhập câu hỏi riêng rồi nhấn Enter.

| Bước | Thao tác | Điểm cần quan sát khi báo cáo |
|---|---|---|
| 1 | Chọn **Các khóa học** | Đối chiếu danh mục với tài liệu nguồn. |
| 2 | Nhập “Em muốn thi chứng chỉ VSTEP.” | Xem chương trình được đề xuất có đúng mục tiêu không. |
| 3 | Hỏi tiếp “Học phí bao nhiêu?” | Kiểm tra chatbot có giữ ngữ cảnh VSTEP và nêu rõ thông tin còn thiếu không. |
| 4 | Chọn **Trò chuyện mới**, hỏi “Em cần chứng nhận của QNU thì học gì?” | Kiểm tra phiên mới có tách khỏi mục tiêu VSTEP trước đó không. |

Đây là kịch bản để thử trực tiếp. Mặc định chatbot giữ tối đa 10 lượt trong bộ nhớ hội thoại của phiên.

<a id="m12"></a>

## 12. Cấu trúc mã nguồn

| Tệp hoặc thư mục | Nội dung |
|---|---|
| [app.py](app.py), [main.py](main.py) | Giao diện web và dòng lệnh |
| [RUN_CHATBOT.bat](RUN_CHATBOT.bat), [launcher.py](launcher.py) | Chuẩn bị môi trường Windows và mở máy chủ cục bộ |
| [data/raw](data/raw) | Tài liệu gốc và danh sách nguồn |
| [data/processed](data/processed) | Dữ liệu đã xử lý, các đoạn văn và danh mục khóa học |
| [data/index](data/index) | Bộ biến đổi TF-IDF, ma trận và thông tin chỉ mục |
| [src/preprocessing.py](src/preprocessing.py), [src/vectorizer.py](src/vectorizer.py), [src/indexer.py](src/indexer.py) | Chuẩn hóa, vector hóa, lưu và kiểm tra chỉ mục |
| [src/retriever.py](src/retriever.py), [src/recommendation.py](src/recommendation.py) | Tìm đoạn phù hợp và đề xuất khóa học |
| [src/chatbot.py](src/chatbot.py), [src/memory.py](src/memory.py) | Điều phối phản hồi và quản lý bộ nhớ |
| [tests](tests), [evaluation](evaluation) | Kiểm thử, câu hỏi có nhãn và báo cáo |

<a id="m13"></a>

## 13. Kiểm thử và đánh giá

**Kiểm thử phần mềm.** [Kết quả pytest đã lưu](evaluation/submission-tests.xml) ghi nhận **104/104** kiểm thử đạt. Kết quả này cho biết chương trình vượt qua các trường hợp kiểm thử đã viết. Độ chính xác tư vấn được đo riêng trên câu hỏi có nhãn.

**Đánh giá hội thoại.** [Báo cáo Core AI đã lưu](evaluation/results/core_ai_summary.md) gồm **60 tình huống, 70 lượt hỏi**. Mỗi chỉ số chỉ tính trên các lượt có nhãn tương ứng.

| Chỉ số | Số lượt áp dụng | Kết quả |
|---|---:|---:|
| Nhận diện đúng ý định | 70 | 54/70 · 77,14% |
| Xác định đúng phạm vi | 70 | 65/70 · 92,86% |
| Hit@3 · tìm được ít nhất một đoạn đúng | 62 | 52/62 · 83,87% |
| Precision@3 · trung bình số đoạn đúng chia cho 3 | 62 | 37,63% |
| Recall@3 · trung bình tỷ lệ đoạn liên quan tìm được | 62 | 66,40% |
| Đề xuất đúng tập mã chương trình | 54 | 53/54 · 98,15% |
| Trích dẫn đạt tiêu chí tự động | 60 | 59/60 · 98,33% |

**Cách đọc kết quả.** Trong 62 lượt đánh giá truy xuất, có 10 lượt không tìm được đoạn đúng trong ba vị trí đầu. Hit@3 có thể cao hơn Precision@3 vì chỉ cần một đoạn đúng là đạt Hit@3, còn một đoạn đúng chỉ được 1/3 điểm Precision@3. Tỷ lệ 98,15% chỉ áp dụng cho việc chọn đúng tập mã chương trình. Mức độ phù hợp và độ trung thực của toàn bộ câu trả lời vẫn cần người đọc đánh giá.

**Chạy lại trên Windows** từ thư mục dự án sau khi cài đặt.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.evaluate_chatbot --output-dir evaluation/results_lan_2
```

Đổi tên thư mục đầu ra ở mỗi lần chạy để giữ báo cáo cũ. Xem `core_ai_summary.md` để đọc tổng kết và `end_to_end_results.csv` để kiểm tra từng lượt. Chạy lại trên cùng bộ câu hỏi không tạo ra tập đánh giá độc lập mới.

<a id="m14"></a>

## 14. Xử lý lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| Không thấy tệp BAT hoặc thiếu dữ liệu | Giải nén toàn bộ ZIP và mở đúng thư mục chứa `app.py`. |
| Máy không nhận lệnh Python | Kiểm tra phiên bản theo mục 8, cài Python 3.13 và chọn **Add Python to PATH** nếu cần. |
| PowerShell chặn `Activate.ps1` | Dùng trực tiếp các lệnh ở mục 10. |
| Cài thư viện thất bại | Kiểm tra kết nối Internet và đọc thông báo trước dòng tạm dừng trong cửa sổ lệnh. |
| Web chưa mở | Dùng đúng địa chỉ chương trình in ra, kể cả khi cổng khác 8510. |
| Báo `chunks.json đã thay đổi` hoặc chỉ mục không khớp | Dừng ứng dụng, kiểm tra tệp dữ liệu rồi xây lại chỉ mục bằng lệnh dưới đây. |

```powershell
.\.venv\Scripts\python.exe -c "from src.indexer import build_index; build_index()"
```

Lệnh này tạo lại chỉ mục từ `data/processed/chunks.json`. Nếu tệp dữ liệu đó bị thiếu, cần khôi phục nó trước khi chạy lệnh.

<a id="m15"></a>

## 15. Hạn chế và hướng phát triển

- **Dữ liệu tuyển sinh** có thể thay đổi. Ưu tiên cập nhật tài liệu theo từng đợt và ghi ngày xác minh học phí, lịch học.
- **Truy xuất theo từ khóa** có thể bỏ sót cách diễn đạt khác. Nên xem lại 10 lượt chưa đạt Hit@3, sau đó thử thêm câu hỏi đồng nghĩa và không dấu trên tập mới.
- **Nhận diện ý định** còn sai ở 16/70 lượt. Nên phân nhóm các trường hợp nhầm lẫn trước khi điều chỉnh luật.
- **Phản hồi theo mẫu** còn hạn chế về cách diễn đạt. Có thể bổ sung đánh giá thủ công xem từng câu trả lời có đáp ứng đúng nhu cầu và bám sát nguồn hay không.
