# TEXTSENSE_MASTER_CONTEXT

Tài liệu ngữ cảnh cốt lõi để tiếp tục dự án **THU088 TextSense** mà không cần đọc lại toàn bộ lịch sử.

## 1. Mục tiêu & Phạm vi hiện tại
- **Bài toán:** Phân loại nhị phân bình luận/tweet tiếng Anh:
  - `1`: Có dấu hiệu phân biệt chủng tộc (`race`), giới tính (`gender`) hoặc cả hai (`both`).
  - `0`: Không thuộc phạm vi trên (`normal` trong HateXplain — vẫn có thể chứa từ thô tục thông thường không nhắm chủng tộc/giới tính).
- **Giới hạn đã chốt:** Không tổng quát hóa ngoài miền HateXplain; mô hình TF-IDF dựa nhiều vào từ khóa miệt thị trực diện nên bỏ sót đa số câu công kích ngầm viết lịch sự.

## 2. Cấu trúc thư mục
- `00_DU_LIEU/`: Dữ liệu gốc (`HateXplain/dataset.json`, `hate_speech_mlma/en_dataset_with_stop_words.csv`), dữ liệu sạch (`hatexplain_twitter_binary.csv`), tập kiểm thử/minh họa (`tweets_demo.csv`, `kiemthu.csv`).
- `01_TRAIN_MODEL/`: `Master_Project.ipynb`, `model_card.json`, `outputs/best_model.joblib`, `outputs/type_model.joblib`, `outputs/roberta_hate_speech/` (chỉ có cục bộ).
- `02_BAO_CAO/`: `Final_Report.docx`, `figures/` (`MANIFEST.json`, `UI_EVIDENCE.json`, 18 hình dữ liệu + ảnh giao diện), `bao_cao_doi_chieu_so.csv`.
- `03_GIAO_DIEN/`: `serve_textsense.py`, `predict.py`, `database.py`, `web/` (`index.html`, `app.js`, `style.css`), `tests/test_web_sentiment.py`.
- `_audit/`: `sync_report_check.py`, `independent_csv_check.py`, `capture_railway_ui.py`.
- `_archive/`: Lưu các tệp cũ không còn dùng (`fig_4_10_so_sanh_10_mo_hinh.png`, `ui_5_2c_y_kien_roberta.png`).

## 3. Dữ liệu & Mô hình khóa (BẤT BIẾN)
- **Chia tập HateXplain (sau khử trùng `7.139` mẫu):** Train `4.997`, Validation `1.071`, Test `1.071` (chỉ mở Test 1 lần).
- **Mô hình chính đã khóa:** `Logistic Regression L1` (`C = 2,0`, không cân bằng, `370/10.000` hệ số khác 0, ngưỡng `0,18811216011696025`).
  - `best_model.joblib` SHA-256: `fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f`
  - `type_model.joblib` SHA-256: `8ae6df43091ef98f9f793e504caf713dedc4db37524ceddf8bccae182a88d1e9`
- **Chỉ số chuẩn đã khóa:**
  - Validation (`n = 1.071`): `F1 = 0,6192`, `PR-AUC = 0,6122`, `ROC-AUC = 0,8583`.
  - Test (`n = 1.071`): `F1 = 0,6376`, `Precision = 0,5266`, `Recall = 0,8077`, `PR-AUC = 0,6132`, `ROC-AUC = 0,8732`, Confusion Matrix `TN=712, FP=151, FN=40, TP=168`.
  - `type_model.joblib` (208 mẫu dương Test): `Accuracy = 0,8606`, `Macro-F1 = 0,7766`.
  - MLMA tập con chính (`N = 3.001`): `ROC-AUC = 0,5797`.
- **Mô hình tham khảo:** `facebook/roberta-hate-speech-dynabench-r4-target` (ngưỡng mặc định `0,50` trên Test/kiemthu, chỉ dùng làm ý kiến phụ khi có trọng số cục bộ).

## 4. Công nghệ & Môi trường
- **Python:** `.venv\Scripts\python.exe` (`Python 3.12.10`, `requirements.txt`, `SEED = 42`).
- **Notebook:** Đặt `USE_SQL_SERVER = False` để chạy độc lập hoàn toàn từ CSV (`pandas` fallback); `True` khi có SQL Server `HateXplainDB`.
- **Web & Cloud:** Chạy cục bộ `http://127.0.0.1:8502` (có SQL Server `HateXplainDB` + RoBERTa cục bộ). Triển khai trực tuyến cấu hình qua GitHub Pages (`https://tthanh1425-arch.github.io/TESTSENSE/`) + Railway (`https://textsense-api-production.up.railway.app`, chạy chế độ không SQL và không có RoBERTa).

## 5. Trạng thái hiện tại & Điểm cần lưu ý
- **Notebook & Báo cáo (`Final_Report.docx`):** Đã đồng bộ số liệu (`1.672` con số, `0` không truy được) và hình ảnh (`23/23` khớp `MANIFEST.json`).
- **Giao diện (`03_GIAO_DIEN/`):** `pytest` đạt `20 passed, 1 skipped`. Đang có thay đổi chưa commit/push (sửa `_check_csrf()`, bật nút `Che từ` mặc định tắt, ẩn thông số mô hình trên kết quả, giữ nhãn phụ RoBERTa gọn).
- **Việc mở:** Xem [TEXTSENSE_PENDING_TASKS.md](TEXTSENSE_PENDING_TASKS.md) để chốt sự đồng bộ giữa UI mới và ảnh Chương 5 báo cáo, rồi push GitHub/Railway và điền 6 mục trang bìa.
