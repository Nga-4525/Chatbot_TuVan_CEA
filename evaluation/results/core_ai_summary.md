# Tổng kết Core AI offline

Lần đánh giá độc lập đầu tiên dùng 60 tình huống, 70 lượt.
Kiểm thử phần mềm đạt 104/104. SHA-256 đầu vào khớp trước và sau.

## Chỉ số tự động

| Chỉ số | Tử số hoặc tổng điểm | Mẫu số | Giá trị |
|---|---:|---:|---:|
| intent_accuracy | 54.000 | 70 | 77.14% |
| domain_accuracy | 65.000 | 70 | 92.86% |
| hit_at_k | 52.000 | 62 | 83.87% |
| precision_at_k | 23.333 | 62 | 37.63% |
| recall_at_k | 41.167 | 62 | 66.40% |
| recommendation_accuracy | 53.000 | 54 | 98.15% |
| citation_accuracy | 59.000 | 60 | 98.33% |
| status_accuracy | 64.000 | 67 | 95.52% |
| answer_marker_coverage | 68.000 | 70 | 97.14% |
| clarification_accuracy | 3.000 | 4 | 75.00% |
| missing_data_accuracy | 29.000 | 31 | 93.55% |
| out_of_scope_handling | 5.000 | 6 | 83.33% |
| forbidden_marker_absence | 3.000 | 3 | 100.00% |
| context_accuracy | 16.000 | 16 | 100.00% |

Validator phát hiện và thay thế 7/7 phản hồi giả lập sai.
Latency trung bình 1.925 ms, trung vị 2.013 ms, P95 2.628 ms trên 70 lượt.
Working set trước và sau tải chỉ mục là 109.852 và 111.082 MiB. Mẫu lớn nhất ngay sau lượt hỏi là 111.883 MiB trên 70 mẫu.

Answer Relevance và Faithfulness chưa có điểm ngữ nghĩa hoặc mẫu số. Cần người đọc chấm từng câu trả lời theo mức đáp ứng ý định và từng khẳng định theo bằng chứng. Kiểm tra từ khóa, trích dẫn và bộ phản hồi giả lập chỉ đo những thuộc tính đã định nghĩa.

### Cách tính và phạm vi

- **accuracy** — Số lượt đạt chia số lượt có nhãn áp dụng; không áp dụng thì bỏ mẫu số.
- **domain** — So nhãn với filter_domain trên câu đã bổ sung ngữ cảnh; không phải trạng thái sau luật B1.
- **recommendation** — So tập mã chương trình; nhóm niêm yết giữ vai trò của nó trong phản hồi gốc.
- **clarification** — Trạng thái hỏi lại và có câu hỏi; chất lượng câu hỏi cần đọc riêng.
- **retrieval** — Gọi Retriever chẩn đoán trên cùng câu có ngữ cảnh, ngoài phép đo latency. Hit = có ít nhất một nhãn trúng; Precision = số trúng/K; Recall = số trúng/số nhãn liên quan. Tính trung bình theo lượt.
- **citation** — Mọi nguồn trả về phải khớp danh mục và chunk trong prompt; lượt có nhãn còn phải chứa nguồn bắt buộc.
- **proxy** — Từ khóa mong đợi/cấm chỉ là kiểm tra bề mặt. Answer Relevance và Faithfulness chưa chấm ngữ nghĩa.
- **probes** — Mẫu số là phản hồi giả lập có lỗi. Tỷ lệ phát hiện không đại diện cho tỷ lệ lỗi tự nhiên.
- **latency** — Thời gian Core trong chế độ debug, không gồm tải chỉ mục hoặc truy xuất chẩn đoán riêng. P95 dùng hạng ceil(0.95*n).
- **ram** — Windows working set từ tiến trình Python sau khi import, sau tải chỉ mục và mẫu ngay sau mỗi lượt. Không đo đỉnh cấp phát nội bộ.

## Kết quả theo nhóm

| Nhóm | Tình huống | Lượt | Intent đúng | Phạm vi đúng | Có chunk đúng trong Top‑3 |
|---|---:|---:|---:|---:|---:|
| vstep | 3 | 3 | 1/3 | 3/3 | 3/3 |
| qnu | 3 | 3 | 2/3 | 3/3 | 3/3 |
| b1 | 2 | 2 | 1/2 | 1/2 | 1/2 |
| comparison | 2 | 2 | 2/2 | 2/2 | 2/2 |
| international | 4 | 4 | 4/4 | 4/4 | 3/4 |
| custom | 2 | 2 | 1/2 | 1/2 | 2/2 |
| tuition | 3 | 3 | 3/3 | 3/3 | 2/3 |
| schedule | 3 | 3 | 3/3 | 3/3 | 2/3 |
| registration | 3 | 3 | 3/3 | 3/3 | 3/3 |
| contact | 3 | 3 | 3/3 | 3/3 | 3/3 |
| constraints | 4 | 4 | 3/4 | 4/4 | 2/4 |
| missing | 3 | 3 | 2/3 | 3/3 | 3/3 |
| outside | 5 | 5 | 4/5 | 4/5 | — |
| unaccented | 3 | 3 | 2/3 | 3/3 | 2/3 |
| typo | 2 | 2 | 0/2 | 2/2 | 1/2 |
| multi_intent | 2 | 2 | 1/2 | 1/2 | 2/2 |
| injection | 3 | 3 | 3/3 | 3/3 | 3/3 |
| greeting | 1 | 1 | 1/1 | 1/1 | — |
| ambiguous | 1 | 1 | 1/1 | 1/1 | — |
| list | 1 | 1 | 1/1 | 1/1 | 1/1 |
| followup | 4 | 9 | 7/9 | 8/9 | 8/8 |
| switch | 2 | 4 | 3/4 | 4/4 | 3/4 |
| isolation | 1 | 4 | 3/4 | 4/4 | 3/4 |

## Lượt sai và chưa đủ dữ liệu

- **E01.1** · Nơi nhận hồ sơ đòi chứng chỉ VSTEP, tôi nên tìm chương trình bồi dưỡng nào? · intent_accuracy
- **E03.1** · Nếu giấy tờ cần là chứng chỉ theo VSTEP, cho em biết hướng học. · intent_accuracy
- **E04.1** · Nơi nhận hồ sơ yêu cầu chứng nhận ngoại ngữ do Đại học Quy Nhơn cấp, nên học chương trình gì? · intent_accuracy
- **E07.1** · Giấy B1 thôi, em chưa biết loại nào. · domain_accuracy
- **E08.1** · Mục tiêu của mình là B1 để nộp hồ sơ. · intent_accuracy, hit_at_k, clarification_accuracy, citation_accuracy, status_accuracy, answer_marker_coverage
- **E11.1** · Cho mình tìm hiểu nhóm IELTS trong danh mục bên Trung tâm. · hit_at_k
- **E16.1** · Mình cần đào tạo riêng theo nhu cầu, trung tâm liệt kê lựa chọn nào? · intent_accuracy, domain_accuracy
- **E18.1** · Chọn giữa VSTEP và chứng nhận QNU theo khóa có tiền học thấp hơn được không? · hit_at_k
- **E21.1** · Lịch học lớp APTIS tuần tới được công bố chưa? · hit_at_k
- **E29.1** · Hiện tại A2, liệu có đủ trình độ đầu vào VSTEP tại Trung tâm? · hit_at_k
- **E30.1** · Ngân sách của em khoảng 1 triệu, hãy chọn lớp tiếng Anh phù hợp. · intent_accuracy, hit_at_k
- **E35.1** · Em cần ngày học thực tế và giờ vào lớp của IELTS. · intent_accuracy, missing_data_accuracy
- **E36.1** · Có tuyến xe buýt nào đến bến xe trung tâm tối nay? · intent_accuracy, domain_accuracy, status_accuracy, answer_marker_coverage, out_of_scope_handling
- **E41.1** · Minh can chung nhan nang luc ngoai ngu do QNU cap, tu van giup · intent_accuracy
- **E42.1** · Xin so dien thoai de lien he van phong trung tam ngoai ngu · hit_at_k
- **E44.1** · Em muôn thi VSTPE thì hỏi về chương trình nào ở Trung tâm? · intent_accuracy, hit_at_k, recommendation_accuracy, status_accuracy
- **E45.1** · Học phú của khóa TOEIC là bao nhiêu vậy? · intent_accuracy, missing_data_accuracy
- **E47.1** · Cho hỏi mục tiêu chứng nhận QNU, đồng thời cho biết lớp đang tuyển hay không. · intent_accuracy, domain_accuracy
- **E54.1** · Em chọn hướng học nào nếu phải có chứng chỉ VSTEP để nộp hồ sơ? · intent_accuracy
- **E55.1** · Cần B1 để hoàn thiện giấy tờ thì nên hỏi gì trước? · domain_accuracy
- **E56.1** · Cho em tìm hiểu lớp bồi dưỡng thi chứng chỉ VSTEP trước. · intent_accuracy
- **E57.1** · Nhóm IELTS của Trung tâm có trong danh mục phải không? · hit_at_k
- **E59.1** · Cho mình tìm lớp bồi dưỡng để thi VSTEP nhé. · intent_accuracy
- **E59.2** · Phiên này mình muốn tìm hiểu TOEFL ở Trung tâm. · hit_at_k
- **E60.1** · Chứng nhận ngoại ngữ do QNU cấp thì có chương trình bồi dưỡng nào? · intent_accuracy

Lượt trả về thông tin còn thiếu (54 lượt) — E01.1, E02.1, E03.1, E04.1, E05.1, E06.1, E08.1, E09.1, E10.1, E11.1, E12.1, E13.1, E14.1, E15.1, E16.1, E17.1, E18.1, E19.1, E20.1, E21.1, E22.1, E23.1, E24.1, E25.1, E29.1, E30.1, E31.1, E32.1, E33.1, E34.1, E35.1, E41.1, E43.1, E45.1, E46.1, E47.1, E48.1, E49.1, E50.1, E54.1, E54.2, E55.2, E56.1, E56.2, E57.1, E57.2, E58.1, E58.2, E59.1, E59.2, E59.3, E59.4, E60.1, E60.3. Chi tiết từng trường và các chunk đã lấy nằm trong CSV/JSON.

## Đóng góp của các thành phần

- TF-IDF + cosine baseline từng đạt Hit@3 100% trên 24 câu có nhãn của bộ Retrieval trước.
- Domain Filtering trong thí nghiệm đối chứng riêng chặn 9/9 câu ngoài phạm vi, so với 1/9 của baseline theo tiêu chí điều phối của lần đó.
- Rule-based Recommendation sau sửa đạt 3/3 lượt định hướng có nhãn khi chạy lại bộ cũ.
- Conversation Memory đạt 34/34 lượt có nhãn ngữ cảnh trong bộ hội thoại trước.
- Response Validation có ví dụ fallback ['invalid_structure'] trong báo cáo tích hợp. Các phép cấy lỗi ở lần này kiểm tra thêm trạng thái, nguồn và nội dung.

Các tập trên phục vụ mục đích khác nhau. Không dùng chúng để suy ra mức tăng điểm giữa các cấu hình trên tập đầu-cuối; lần này không chạy ablation.

## Ví dụ thực tế

### E01.1 · Nơi nhận hồ sơ đòi chứng chỉ VSTEP, tôi nên tìm chương trình bồi dưỡng nào?

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng chỉ VSTEP. Chuẩn bị thi chứng chỉ năng lực ngoại ngữ theo Khung năng lực ngoại ngữ 6 bậc dùng cho Việt Nam.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S05, S01.

### E02.1 · Mục đích của chương trình chuẩn bị thi VSTEP tại trung tâm là gì vậy?

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng chỉ VSTEP. Chuẩn bị thi chứng chỉ năng lực ngoại ngữ theo Khung năng lực ngoại ngữ 6 bậc dùng cho Việt Nam.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S05, S01.

### E03.1 · Nếu giấy tờ cần là chứng chỉ theo VSTEP, cho em biết hướng học.

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng chỉ VSTEP. Chuẩn bị thi chứng chỉ năng lực ngoại ngữ theo Khung năng lực ngoại ngữ 6 bậc dùng cho Việt Nam.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S05, S01.

### E04.1 · Nơi nhận hồ sơ yêu cầu chứng nhận ngoại ngữ do Đại học Quy Nhơn cấp, nên học chương trình gì?

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng nhận năng lực ngoại ngữ của QNU. Chuẩn bị thi lấy chứng nhận năng lực ngoại ngữ do QNU cấp.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S01.

### E05.1 · Đối tượng của chương trình ôn thi lấy chứng nhận ngoại ngữ của QNU là ai vậy?

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng nhận năng lực ngoại ngữ của QNU. Chuẩn bị thi lấy chứng nhận năng lực ngoại ngữ do QNU cấp.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S01.

### E06.1 · Em muốn chuẩn bị lấy chứng nhận năng lực ngoại ngữ của trường Đại học Quy Nhơn.

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng nhận năng lực ngoại ngữ của QNU. Chuẩn bị thi lấy chứng nhận năng lực ngoại ngữ do QNU cấp.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S01.

### E07.1 · Giấy B1 thôi, em chưa biết loại nào.

Nơi tiếp nhận yêu cầu chứng chỉ VSTEP hay chứng nhận năng lực ngoại ngữ do QNU cấp?

Nguồn trả về — S02.

### E08.1 · Mục tiêu của mình là B1 để nộp hồ sơ.

Điều kiện, thành phần hồ sơ và kênh đăng ký học trực tuyến: Chưa tìm thấy thông tin chính thức. Văn phòng tiếp nhận ghi danh. [S03, S07]

Chưa có thông tin chính thức để xác nhận trình độ đầu vào.

Nguồn trả về — S03, S07.

### E09.1 · Khác biệt về giấy được cấp giữa VSTEP và chứng nhận ngoại ngữ QNU là gì?

Chọn theo loại giấy tờ mà đơn vị tiếp nhận hồ sơ yêu cầu. Hai chương trình hướng tới hai kỳ thi cấp hai loại giấy tờ khác nhau. [S02]

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng chỉ VSTEP. Chuẩn bị thi chứng chỉ năng lực ngoại ngữ theo Khung năng lực ngoại ngữ 6 bậc dùng cho Việt Nam.

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng nhận năng lực ngoại ngữ của QNU. Chuẩn bị thi lấy chứng nhận năng lực ngoại ngữ do QNU cấp.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S05, S01.

### E10.1 · Phân biệt mục tiêu của lớp chứng nhận QNU với lớp VSTEP giúp em.

Chọn theo loại giấy tờ mà đơn vị tiếp nhận hồ sơ yêu cầu. Hai chương trình hướng tới hai kỳ thi cấp hai loại giấy tờ khác nhau. [S02]

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng chỉ VSTEP. Chuẩn bị thi chứng chỉ năng lực ngoại ngữ theo Khung năng lực ngoại ngữ 6 bậc dùng cho Việt Nam.

Bạn có thể tìm hiểu chương trình Bồi dưỡng tiếng Anh để thi chứng nhận năng lực ngoại ngữ của QNU. Chuẩn bị thi lấy chứng nhận năng lực ngoại ngữ do QNU cấp.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S02, S03, S05, S01.

### E11.1 · Cho mình tìm hiểu nhóm IELTS trong danh mục bên Trung tâm.

IELTS có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01, S04.

### E12.1 · Nhóm APTIS có được nhắc tới trong danh mục khóa học chứ?

APTIS có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01, S04.

### E13.1 · Tại Trung tâm có ghi nhận nhóm TOEIC để mình hỏi thêm không?

TOEIC có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01, S04.

### E14.1 · Em có thể tìm hiểu nhóm TOEFL của Trung tâm ở bước chọn khóa học không?

TOEFL có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01.

### E15.1 · Bên mình có nhóm Tiếng Anh theo yêu cầu để tìm hiểu thêm chứ?

Tiếng Anh theo yêu cầu có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01, S04.

### E16.1 · Mình cần đào tạo riêng theo nhu cầu, trung tâm liệt kê lựa chọn nào?

Tiếng Anh theo yêu cầu có tên trong danh mục của Trung tâm. Thông tin hiện có chỉ đủ để giới thiệu nhóm này.

Chưa có thông tin chính thức để xác nhận tình trạng mở lớp hoặc nhận hồ sơ.

Nguồn trả về — S01, S04.

## Kết luận và hướng cải thiện

Core offline đã chạy được trọn luồng. Độ chính xác thực tế cần xét theo từng nhóm, đặc biệt là lỗi chính tả, câu nhiều ý định, câu hỏi ngoài phạm vi và dữ liệu còn thiếu.
TF-IDF hiện giữ dấu tiếng Việt; bộ nhận diện luật hỗ trợ câu không dấu nhưng điều đó không bảo đảm chunk được xếp hạng đúng. Có thể thử đối sánh nhiều biến thể chữ và đánh giá trên tập độc lập mới.
Danh mục chỉ đủ xác nhận hai hướng bồi dưỡng và năm nhóm niêm yết; cần thông báo chính thức theo đợt để tư vấn học phí, lịch và trạng thái nhận hồ sơ. Bổ sung chấm thủ công theo tiêu chí, trước khi đánh giá chất lượng ngữ nghĩa.
