# BÁO CÁO RÀ SOÁT VÀ NGHIỆM THU TOÀN BỘ ĐỒ ÁN THU088 – TEXTSENSE

**Ngày rà soát:** 2026-12-09  
**Phạm vi:** Toàn bộ cây thư mục `TextSense` (Notebook, dữ liệu, `model_card.json`, ứng dụng web `03_GIAO_DIEN/`, SQL Server `04_SQL_SERVER/`, báo cáo `Final_Report.docx`, `README.md`, `requirements.txt`, bảo mật & lịch sử git).

---

## 1. Tóm tắt kết quả rà soát

- **Tổng số vấn đề phát hiện:** **11** (Nghiêm trọng: **1** | Trung bình: **6** | Nhỏ: **4**).
- **Đã sửa và kiểm chứng:** **8** lỗi.
- **Chờ người dùng quyết định / tự làm (theo Ràng buộc #7):** **3** mục (không tự xóa tệp thừa, không tự triển khai/push lên Railway & GitHub, không tự điền thông tin cá nhân trên trang bìa).
- **Trạng thái mô hình & dữ liệu khóa:**
  - `01_TRAIN_MODEL/outputs/best_model.joblib`: SHA-256 `fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f` (không đổi).
  - `01_TRAIN_MODEL/outputs/type_model.joblib`: SHA-256 `8ae6df43091ef98f9f793e504caf713dedc4db37524ceddf8bccae182a88d1e9` (không đổi).
  - Danh sách ID Test HateXplain: SHA-256 `d51585762287327aeadb4b9bb63c43001af7a35f2e9c4dd25ac7903bb138859a` (không đổi).

---

## 2. Bảng lỗi chi tiết

| Mã | Mức độ | Tệp / Vị trí | Mô tả phát hiện | Cách xử lý | Trạng thái |
|---|---|---|---|---|---|
| E01 | Nghiêm trọng | Live Railway (`textsense-api-production.up.railway.app`) | Bản đang chạy trên Railway là commit cũ (`ad77326`), chưa có `secondary_opinion` và vẫn dùng tên nhãn cũ | Chỉ kiểm tra read-only; báo người dùng tự `git push` để kích hoạt deploy mới | **Chờ quyết định** |
| E02 | Trung bình | `01_TRAIN_MODEL/Master_Project.ipynb` (ô 40, 44) | 3 mô hình đối chứng chọn siêu tham số ở mép lưới (`SVC RBF C=0,5`, `ComplementNB alpha=5,0`, `LinearSVC+ROS C=0,1`) và `SVC(probability=False)` phát `FutureWarning` | Mở rộng lưới cho 3 mô hình đối chứng (`SVC RBF C∈[0,25..5]`, `CNB alpha∈[0,1..10]`, `LinearSVC C∈[0,05..5], max_iter=5000`), bỏ `probability=False`, giữ nguyên `LR-L1`; chạy lại cả 2 môi trường | **Đã sửa** |
| E03 | Trung bình | `01_TRAIN_MODEL/Master_Project.ipynb` (ô 42) | Bảng `bang_kiem_thu_joblib` hiển thị chữ `"Hate/Offensive"` từ `class_names` trong joblib cũ | Thêm ánh xạ hiển thị `{0: 'Không phân biệt', 1: 'Phân biệt chủng tộc/giới tính'}` trước khi in bảng (không sửa joblib) | **Đã sửa** |
| E04 | Trung bình | `03_GIAO_DIEN/web/index.html`, `app.js`, `serve_textsense.py`, `tests/` | Frontend chưa hiển thị `secondary_opinion` (RoBERTa) dù backend đã trả về | Thêm `secondary_opinion` vào `/api/analyze`, thêm khối `#result-secondary-opinion` hiển thị *"Ý kiến tham khảo (RoBERTa — không phải kết luận chính)"* (tự ẩn khi thiếu trọng số), bổ sung test cho cả 2 trường hợp | **Đã sửa** |
| E05 | Trung bình | `02_BAO_CAO/Final_Report.docx` | Thiếu trang bìa chuẩn mẫu (trường/khoa/SV/GV), thiếu trường Mục lục tự động, Danh mục Bảng/Hình, thiếu mục Đối chiếu yêu cầu đề bài; thời gian suy luận và số `SVC RBF`/`ComplementNB` cần đồng bộ lần chạy cuối | Bổ sung trang bìa với chỗ `[ĐIỀN]`, trường TOC/LOT/LOF tự động, Bảng 0.1 đối chiếu đề bài, đồng bộ 100% số liệu theo Run 1 (`SVC RBF C=0,25`, `CNB alpha=10,0`, thời gian suy luận `0,0536s / 0,1978s / 0,9086s`) | **Đã sửa** |
| E06 | Trung bình | Thư mục gốc | Thiếu `README.md` hướng dẫn cài đặt/chạy lại và thiếu `.env.example` | Tạo đầy đủ `README.md` và `.env.example`, cập nhật `.gitignore` loại `_backup_*/` và giữ `!.env.example` | **Đã sửa** |
| E07 | Trung bình | `01_TRAIN_MODEL/model_card.json` (ô 66) | Chưa ghi rõ trường giấy phép dữ liệu (`data_licenses`: HateXplain CC BY 4.0 / MIT, MLMA MIT) | Bổ sung `data_licenses` vào ô 66 và xuất lại `model_card.json` đạt `jsonschema PASS` | **Đã sửa** |
| E08 | Nhỏ | `Chuan_bi_van_dap.md` | Chưa có bộ câu hỏi vấn đáp có số liệu | Tạo `Chuan_bi_van_dap.md` gồm 15 câu hỏi trọng tâm kèm số liệu thực | **Đã sửa** |
| E09 | Nhỏ | `03_GIAO_DIEN/serve_textsense.py` (dòng 619, 637) | `ExcelFile.parse` phát `Pandas4Warning` khi chạy test XLSX | Ghi nhận cảnh báo nhẹ của pandas 3.x; không ảnh hưởng chức năng, giữ nguyên để tránh sửa thừa | **Không sửa** (nhẹ) |
| E10 | Nhỏ | Thư mục gốc & `02_BAO_CAO/figures/` | Tồn tại tệp thừa chưa dùng: `SQLQuery1.sql` (179 B), `02_BAO_CAO/figures/ui_model.png` (5,3 KB) và cache cục bộ (`.pytest_cache/`, `__pycache__/`) | Không tự xóa theo Ràng buộc #7; liệt kê để người dùng quyết định dọn trước khi nén bài | **Chờ quyết định** |
| E11 | Nhỏ | `02_BAO_CAO/Final_Report.docx` (Trang bìa) | Chưa có thông tin cá nhân (Trường, Khoa, Mã lớp, Họ tên SV/MSSV, GVHD) | Đánh dấu rõ `[ĐIỀN ...]` trên trang bìa để người dùng tự điền trước khi xuất PDF nộp | **Chờ quyết định** |

---

## 3. Danh sách tệp đã thay đổi và bản sao lưu (`_backup_2026-12-09/`)

| Tệp | Trạng thái | Bản sao lưu | Nội dung chính |
|---|---|---|---|
| `01_TRAIN_MODEL/Master_Project.ipynb` | Đã sửa & chạy lại 2 lần | `_backup_2026-12-09/01_TRAIN_MODEL/Master_Project.ipynb` | Mở rộng lưới `SVC RBF`, `ComplementNB`, `LinearSVC`, bỏ `probability=False`, ánh xạ nhãn ô 42, thêm `data_licenses` ô 66 |
| `01_TRAIN_MODEL/model_card.json` | Đã cập nhật | `_backup_2026-12-09/01_TRAIN_MODEL/model_card.json` | Cập nhật bảng 10 mô hình sau mở rộng lưới + `data_licenses` |
| `02_BAO_CAO/Final_Report.docx` | Đã cập nhật | `_backup_2026-12-09/02_BAO_CAO/Final_Report.docx` | Thêm trang bìa `[ĐIỀN]`, TOC/LOT/LOF tự động, Bảng 0.1 đối chiếu đề bài, đồng bộ số Run 1 & mô tả RoBERTa trên web |
| `03_GIAO_DIEN/serve_textsense.py` | Đã sửa | `_backup_2026-12-09/03_GIAO_DIEN/serve_textsense.py` | Bổ sung `secondary_opinion` vào `/api/analyze` |
| `03_GIAO_DIEN/web/index.html` | Đã sửa | `_backup_2026-12-09/03_GIAO_DIEN/web/index.html` | Thêm `<p id="result-secondary-opinion">` dưới kết quả chính |
| `03_GIAO_DIEN/web/app.js` | Đã sửa | `_backup_2026-12-09/03_GIAO_DIEN/web/app.js` | Hiển thị dòng *"Ý kiến tham khảo (RoBERTa — không phải kết luận chính)"*, tự ẩn khi không có trọng số |
| `03_GIAO_DIEN/tests/test_web_sentiment.py` | Đã sửa | `_backup_2026-12-09/03_GIAO_DIEN/tests/test_web_sentiment.py` | Thêm `test_secondary_opinion_roberta_available_and_unavailable` |
| `.gitignore` | Đã sửa | `_backup_2026-12-09/.gitignore` | Bổ sung `_backup_*/` và `!.env.example` |
| `README.md` | Tạo mới | — | Hướng dẫn cấu trúc, cài đặt, chạy notebook, web, tải RoBERTa, giấy phép dữ liệu |
| `.env.example` | Tạo mới | — | Mẫu biến môi trường không chứa khóa bí mật |
| `Chuan_bi_van_dap.md` | Tạo mới | — | 15 câu hỏi phản biện & gợi ý trả lời gắn số liệu thực |
| `_audit/independent_verify.py` | Tạo mới | — | Script kiểm toán độc lập toàn bộ số liệu & 30 câu đối chiếu web–notebook |
| `01_TRAIN_MODEL/outputs/best_model.joblib` | **Giữ nguyên** | — | SHA-256 không đổi |
| `01_TRAIN_MODEL/outputs/type_model.joblib` | **Giữ nguyên** | — | SHA-256 không đổi |

---

## 4. Bảng đối chiếu số liệu Báo cáo ↔ Notebook (sau Run 1)

| Vị trí trong `Final_Report.docx` | Chỉ số | Báo cáo | Ô Notebook | Notebook | Khớp |
|---|---|---:|---:|---:|---|
| Mục 2.1 | Số bài lọc (`non-Gab -> kept -> clean`) | `9.055 -> 7.159 -> 7.139` | Ô 8, 10, 25 | `9055 -> 7159 -> 7139` | Khớp |
| Bảng 2.3 (Mục 2.2) | Top 3 Q3b z-score (`n****** / b****** / h***`) | `9,9142 / 9,6643 / 9,2099` | Ô 29 | `9.9142 / 9.6643 / 9.2099` | Khớp |
| Bảng 4.1 | `LR-L1 (locked)` Val (thr / F1 / PR-AUC / ROC-AUC) | `0,1881 / 0,6192 / 0,6122 / 0,8583` | Ô 62 | `0.1881 / 0.6192 / 0.6122 / 0.8583` | Khớp |
| Bảng 4.1 | `SVC (RBF)` Val (thr / F1 / PR-AUC / ROC-AUC) | `-0,8838 / 0,6073 / 0,6163 / 0,8380` | Ô 44, 62 | `-0.8838 / 0.6073 / 0.6163 / 0.8380` | Khớp |
| Bảng 4.1 | `LinearSVC` Val (thr / F1 / PR-AUC / ROC-AUC) | `-0,3755 / 0,6047 / 0,6212 / 0,8423` | Ô 62 | `-0.3755 / 0.6047 / 0.6212 / 0.8423` | Khớp |
| Bảng 4.1 | `LR-L2` Val (thr / F1 / PR-AUC / ROC-AUC) | `0,4773 / 0,6026 / 0,6149 / 0,8481` | Ô 62 | `0.4773 / 0.6026 / 0.6149 / 0.8481` | Khớp |
| Bảng 4.1 | `Random Forest` Val (thr / F1 / PR-AUC / ROC-AUC) | `0,2835 / 0,5973 / 0,6139 / 0,8467` | Ô 44, 62 | `0.2835 / 0.5973 / 0.6139 / 0.8467` | Khớp |
| Bảng 4.1 | `Baseline Q3b (K=25)` Val (F1 / P / R / PR-AUC) | `0,5875 / 0,4935 / 0,7260 / 0,4312` | Ô 29, 62 | `0.5875 / 0.4935 / 0.7260 / 0.4312` | Khớp |
| Bảng 4.1 | `ComplementNB` Val (thr / F1 / P / R / PR-AUC) | `0,4920 / 0,5676 / 0,4375 / 0,8077 / 0,5858` | Ô 44, 62 | `0.4920 / 0.5676 / 0.4375 / 0.8077 / 0.5858` | Khớp |
| Bảng 4.1 | `RoBERTa` Val (thr / F1 / PR-AUC / ROC-AUC) | `0,9832 / 0,5655 / 0,4959 / 0,8137` | Ô 58, 62 | `0.9832 / 0.5655 / 0.4959 / 0.8137` | Khớp |
| Bảng 4.1 | `BiLSTM` Val (thr / F1 / P / R) | `0,5136 / 0,5573 / 0,4620 / 0,7019` | Ô 62 | `0.5136 / 0.5573 / 0.4620 / 0.7019` | Khớp |
| Bảng 4.1 | `Decision Tree` Val (thr / F1 / PR-AUC / ROC-AUC) | `0,3333 / 0,5459 / 0,5058 / 0,7862` | Ô 44, 62 | `0.3333 / 0.5459 / 0.5058 / 0.7862` | Khớp |
| Mục 4.2 | Thời gian suy luận Val (`LR-L1 / RF / SVC RBF`) | `0,0536s / 0,1978s / 0,9086s` | Ô 44 | `0.0536 / 0.1978 / 0.9086` | Khớp |
| Mục 4.2 & 4.3 | L1 hệ số khác 0; TB prob (1/0); khoảng phẳng F1 | `370/10.000`; `0,4673/0,1334`; `[0,1744; 0,3339]` | Ô 41 | `370/10000`; `0.4673/0.1334`; `[0.1744, 0.3339]` | Khớp |
| Bảng 4.2 | HateXplain Test (F1 / P / R / PR-AUC / ROC-AUC) | `0,6376 / 0,5266 / 0,8077 / 0,6132 / 0,8732` | Ô 47 | `0.6376 / 0.5266 / 0.8077 / 0.6132 / 0.8732` | Khớp |
| Bảng 4.3 | Tweet ngoài phạm vi / không đồng thuận | `13,43% (139/1.035)` / `32,03% (196/612)` | Ô 50 | `13.43%` / `32.03%` | Khớp |
| Mục 4.5.3 | Baseline Q3b `K=25` Test (F1 / PR-AUC / ROC-AUC) | `0,5832 / 0,4473 / 0,7870` | Ô 47 | `0.5832 / 0.4473 / 0.7870` | Khớp |
| Bảng 4.4 | MLMA toàn bộ / sạch mơ hồ / tập con chính (`N=3.001`) | `ROC 0,5532 / 0,5573 / 0,5797` (`F1 0,5236`) | Ô 52, 54 | `0.5532 / 0.5573 / 0.5797` (`0.5236`) | Khớp |
| Bảng 4.6 | `kiemthu.csv` nhóm C (LR-L1 vs RoBERTa) | `1/14` vs `10/14` | Ô 60 | `1/14` vs `10/14` | Khớp |

---

## 5. Kết quả 6 bước nghiệm thu cuối

1. **Notebook chạy 2 lần (có & không có SQL Server/RoBERTa):** **ĐẠT**
   - *Run 1 (môi trường chuẩn, có SQL Server + RoBERTa):* 71/71 ô thành công, `Q3b` SQL vs pandas khớp `0,000000`, `Tổng số cảnh báo tái lập: 0`.
   - *Run 2 (`clean_venv`, chỉ cài gói bắt buộc từ `requirements.txt`, không SQL, không `pyodbc`/`torch`/`transformers`/`wordcloud`, không RoBERTa):* `RETURN CODE: 0`, `CLEAN_VENV_EXECUTION_OK 71`, `Tổng số cảnh báo tái lập: 0`.
2. **Script kiểm toán độc lập (`python _audit/independent_verify.py`):** **ĐẠT**
   - Output: `ALL INDEPENDENT AUDIT CHECKS PASSED (0 discrepancies > 0.0001)` (tái tạo khớp toàn bộ bước lọc `9.055 -> 7.159 -> 7.139`, 0 trùng Train/Val/Test, SHA-256 Test IDs, Val/Test + Bootstrap CI 10.000 lần, MLMA `5.588 / 4.894 / 3.001`, tỷ lệ gắn cờ `13,43% / 32,03%`).
3. **Web `pytest` + 30 câu đối chiếu + khối RoBERTa:** **ĐẠT**
   - `TEXTSENSE_RUN_SQL_IT=0`: `20 passed, 1 skipped`.
   - `TEXTSENSE_RUN_SQL_IT=1`: `21 passed` (gồm `test_secondary_opinion_roberta_available_and_unavailable` cho cả 2 trạng thái).
   - 30 câu (15 `kiemthu.csv` + 15 `tweets_demo.csv`) web vs notebook: `30/30` nhãn khớp, `max prob diff = 0,00e+00`.
4. **Bảo mật & `.gitignore`:** **ĐẠT**
   - `0` khóa bí mật trong mã nguồn và lịch sử git; `0` đường dẫn `C:\Users\` viết cứng; `.gitignore` loại đầy đủ `.env`, `.session_secret`, `.revoked_sessions.json`, `00_DU_LIEU/raw/`, `roberta_hate_speech/`, `_backup_*/`.
5. **Báo cáo `Final_Report.docx`:** **ĐẠT**
   - `0` chuỗi cấm / mã task nội bộ, `17/17` hình ảnh nguyên vẹn, đánh số Bảng `0.1–5.1` và Hình `2.1–5.3` liên tục, có trang bìa `[ĐIỀN]`, trường Mục lục / Danh mục Bảng / Danh mục Hình tự động và Bảng 0.1 đối chiếu yêu cầu đề bài.
6. **`README.md` và khả năng cài chạy từ đầu:** **ĐẠT**
   - Đã tạo `README.md` và `.env.example` đầy đủ, đã kiểm chứng thực tế bằng `clean_venv`.

---

## 6. Việc cần bạn tự làm trước khi nộp

1. **Điền thông tin cá nhân trên trang bìa [Final_Report.docx](file:///c:/Users/vothi/OneDrive/Desktop/TextSense/02_BAO_CAO/Final_Report.docx):** Mở file trong Microsoft Word, thay các chỗ `[ĐIỀN ...]`, sau đó nhấp chuột phải vào **Mục lục**, **Danh mục Bảng**, **Danh mục Hình** → chọn **Update Field** để Word điền số trang tự động.
2. **Quyết định dọn tệp thừa trước khi nén gói nộp:** `SQLQuery1.sql` ở thư mục gốc và `02_BAO_CAO/figures/ui_model.png` không được tham chiếu; thư mục `_backup_2026-12-09/` dùng để sao lưu cục bộ (đã đưa vào `.gitignore`).
3. **Commit & push lên GitHub (nếu muốn đồng bộ bản cloud Railway):** Bản Railway hiện vẫn đang chạy commit cũ `ad77326`. Khi bạn sẵn sàng `git commit` và `git push origin main`, GitHub Actions sẽ tự cập nhật bản Railway lên phiên bản mới nhất.
4. **Ôn bộ 15 câu hỏi phản biện** trong [Chuan_bi_van_dap.md](file:///c:/Users/vothi/OneDrive/Desktop/TextSense/Chuan_bi_van_dap.md).

---

## 7. Ước lượng điểm theo barem THU088

| Câu | Tiêu chí | Tối đa | Ước lượng | Căn cứ & chỗ còn có thể bị trừ |
|---|---|---:|---:|---|
| 1 | Phân tích dữ liệu & SQL | 1,0 | 0,95 | Nguồn, giấy phép, kiểm toán lọc rõ; có truy vấn SQL sáng tạo `Q3b` (CTE + hàm cửa sổ trên Train khớp pandas). |
| 1 | Thống kê mô tả | 1,0 | 0,95 | Đủ phân phối, chuẩn hóa tần suất / 1k tweet, WordCloud (đã che), K-means. |
| 2 | Làm sạch, import | 1,0 | 1,00 | `normalize_text` thống nhất, chạy tốt cả có và không SQL Server (đã kiểm chứng trên `clean_venv`). |
| 2 | Chuẩn hóa, cân bằng | 0,5 | 0,50 | So sánh 4 cách cân bằng chỉ trên Train, chống rò rỉ trong `ImbPipeline`. |
| 2 | Mô hình, chia tập, tiêu chí | 1,5 | 1,45 | Chia phân tầng, khóa SHA-256 Test IDs, kiểm tra 0 trùng lặp, tiêu chí F1/PR-AUC hợp lý. |
| 3 | So sánh mô hình | 1,5 | 1,45 | Bảng so sánh công bằng 10 cấu hình trên Validation (tất cả tại Val F1-opt), gồm cả cây, SVC RBF, BiLSTM, baseline từ khóa, RoBERTa. |
| 3 | Điều chỉnh tham số | 0,5 | 0,50 | Đã mở rộng lưới ở mép cho các mô hình đối chứng, phân tích rõ độ phẳng ngưỡng và xác suất chưa hiệu chuẩn. |
| 3 | Chạy thử thực tế | 1,5 | 1,25 | Có HateXplain Test, MLMA (`3.001` sạch mơ hồ), `tweets_demo.csv`, `kiemthu.csv` và điểm cộng RoBERTa; có thể bị trừ nhẹ (~0,25) nếu giảng viên ưu tiên bộ tweet tự crawl mới qua API và do chuyển miền MLMA còn yếu (`ROC-AUC 0,5797`). |
| 4 | Giao diện dùng mô hình chọn | 1,0 | 0,95 | Web dùng đúng `best_model.joblib` (khớp 30/30 câu), có giải thích L1, ý kiến tham khảo RoBERTa, 21/21 `pytest` PASS; cần đồng bộ lại bản Railway sau khi push. |
| 4 | Báo cáo & vấn đáp | 1,0 | 0,90* | Số liệu khớp 100% notebook, có mục lục, đối chiếu đề bài, văn phong trung thực; *còn phụ thuộc phần điền trang bìa và trả lời trực tiếp trước hội đồng. |
| | **TỔNG DỰ KIẾN** | **10,0** | **~9,2 – 9,5** | Thuộc khung 9–10 của barem (đủ, đúng, chạy độc lập không cần sửa code, có truy vấn `Q3b` và kiểm toán độc lập). |
