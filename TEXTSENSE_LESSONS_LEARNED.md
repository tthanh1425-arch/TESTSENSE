# TEXTSENSE_LESSONS_LEARNED

Tổng hợp kinh nghiệm kỹ thuật, lỗi đã gặp, nguyên nhân và cách phòng tránh từ quá trình phát triển và kiểm toán **TextSense**.

## 1. Những việc nên tiếp tục duy trì
- **Khóa artifact bằng SHA-256 trước và sau mọi đợt chỉnh sửa:** Giúp đảm bảo không vô tình huấn luyện lại hoặc làm trôi mô hình khóa (`best_model.joblib`, `type_model.joblib`) và tập Test.
- **Kiểm toán số liệu và hình ảnh bằng script độc lập:** `_audit/sync_report_check.py` và `_audit/independent_csv_check.py` bắt chính xác hình cũ, số không truy được và lỗi xếp nhầm nhóm trong `bao_cao_doi_chieu_so.csv` (từng phát hiện 64 dòng số liệu thực nghiệm bị xếp nhầm sang "Không phải số liệu thực nghiệm").
- **Ghi nhận trung thực giới hạn mô hình:** Luôn báo cáo rõ chuyển miền MLMA yếu (`ROC-AUC = 0,5797`) và việc TF-IDF bỏ sót câu công kích ngầm lịch sự (`kiemthu.csv` nhóm C `1/14`).
- **Tạo nhánh dự phòng cho hạ tầng ngoài:** Cờ `USE_SQL_SERVER=False` và tự bỏ qua RoBERTa khi thiếu trọng số giúp notebook luôn chạy tái lập trên mọi máy.

## 2. Những việc không nên lặp lại
- **Thay đổi yêu cầu giao diện qua lại khi chưa chốt tiêu chí sử dụng:** Việc chuyển qua lại giữa "UI gọn cho người dùng cuối" và "UI đầy đủ thông số để chụp ảnh nộp báo cáo" làm phải sửa `index.html`/`app.js` nhiều vòng và làm lệch ảnh Chương 5 vừa đồng bộ.
- **Chỉ kiểm tra API cross-origin bằng `curl` hoặc `pytest` localhost:** `curl` không tự gắn `Sec-Fetch-Site: cross-site` như trình duyệt thật, dẫn đến bỏ sót lỗi `403` giữa GitHub Pages và Railway.
- **Chạy lại toàn bộ notebook 81 ô cho một sửa đổi văn bản nhỏ ở 1 hình:** Mỗi lần chạy lại tốn `6–8 phút` (CV + Bootstrap + BiLSTM). Nên gom toàn bộ chỉnh sửa notebook vào một lượt rồi mới `Restart & Run All`.
- **Dán khối dữ liệu lớn hoặc lịch sử dài lặp lại trong prompt:** Làm tăng mạnh token đầu vào và nhanh chạm ngưỡng nén ngữ cảnh.

## 3. Các lỗi kỹ thuật tiêu biểu từng gặp & cách phòng tránh

| Lỗi gặp phải | Nguyên nhân | Cách khắc phục & phòng tránh |
|---|---|---|
| Mọi `POST` từ GitHub Pages sang Railway bị `403` | `_check_csrf()` chặn cứng `Sec-Fetch-Site: cross-site` trước khi kiểm tra `Origin` nằm trong `TEXTSENSE_ALLOWED_ORIGINS` | Cho phép `cross-site` **chỉ khi** có `Origin` khớp danh sách `allowed`; thêm test case giả lập `Origin` + `Sec-Fetch-Site: cross-site` vào `pytest` |
| Cột tên mô hình trên trang Mô hình chỉ hiện `-` | `app.js` đọc sai tên khóa so với `model_card.json` (`Model` vs `model`) | Đọc dự phòng đa khóa (`row.Model \|\| row.model \|\| row.model_name \|\| row.name \|\| '-'`) và kiểm tra bằng headless browser |
| Tiêu đề Hình 4.1 bị dấu chấm sai (`n = 1.071. cùng...`) | Dùng `.replace(',', '.')` trên cả chuỗi tiêu đề thay vì chỉ trên chuỗi số `f'{len(y_val):,}'` | Chỉ format dấu phân cách nghìn trên đúng biến số trước khi ghép vào chuỗi tiêu đề |
| `MỤC LỤC` Word kéo nhầm toàn bộ `DANH MỤC BẢNG` vào trang 2 | Các đoạn trong `DANH MỤC BẢNG` kế thừa style `Heading 2` (`OutlineLevel = 2`) | Ép toàn bộ dòng danh mục bảng/hình về `Style = Normal`, `OutlineLevel = 10` trước khi chạy `TablesOfContents.Update()` |
| Số trang `DANH MỤC BẢNG` lệch 1–2 trang | Dùng danh sách trang tĩnh trước khi Mục lục co/giãn | Dùng script Word COM đọc `Information(3)` (`wdActiveEndPageNumber`) của từng caption thật để cập nhật |
| Chạy `python 03_GIAO_DIEN\serve_textsense.py` báo thiếu `openpyxl` | Gọi nhầm Python toàn cục thay vì `.venv` | Luôn dùng `.venv\Scripts\python.exe` |
| `ui_5_2a` / `ui_5_2b` trên Railway không hiện RoBERTa | Trọng số RoBERTa (~500 MB) không nằm trên Railway (`secondary_model: null`) | Phân biệt rõ trong tài liệu: RoBERTa chỉ chạy ở bản cục bộ, tự ẩn trên Railway |
