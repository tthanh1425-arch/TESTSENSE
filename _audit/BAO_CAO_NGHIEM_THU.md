# BÁO CÁO NGHIỆM THU ĐỒ ÁN THU088 — TEXTSENSE

- **Đề tài:** TextSense – Phân loại nhị phân tweet tiếng Anh có nội dung phân biệt chủng tộc / giới tính (Twitter Sentiment Analysis)
- **Môn học:** Khoa học dữ liệu ứng dụng (THU088)
- **Ngày nghiệm thu:** 2026-12-09
- **Môi trường chuẩn:** Python 3.12.10, scikit-learn 1.9.1, `SEED = 42`
- **Trạng thái tổng thể:** **ĐẠT NGHIỆM THU (PASS 100% các mốc kiểm tra)**

---

## 1. Xác minh các ràng buộc bất biến (Trạng thái khóa)

| Thành phần | Giá trị yêu cầu / tham chiếu | Giá trị đo thực tế | Trạng thái |
|---|---|---|---|
| `best_model.joblib` SHA-256 | `fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f` | Khớp 100% | PASS |
| `type_model.joblib` SHA-256 | `8ae6df43091ef98f9f793e504caf713dedc4db37524ceddf8bccae182a88d1e9` | Khớp 100% | PASS |
| Ngưỡng phân loại khóa | `0.18811216011696025` | `0.18811216011696025` | PASS |
| Danh sách ID Test SHA-256 | `d51585762287327aeadb4b9bb63c43001af7a35f2e9c4dd25ac7903bb138859a` | Khớp 100% | PASS |
| Quy trình lọc HateXplain | `20.148 → 9.055 → 7.159 → 7.139` | `20.148 → 9.055 → 7.159 → 7.139` | PASS |
| Chia tập 70/15/15 (phân tầng) | `4.997 / 1.071 / 1.071`, 0 giao nhau ID & text | `4.997 / 1.071 / 1.071`, 0 giao nhau | PASS |

---

## 2. Kết quả kiểm toán độc lập (`_audit/independent_verify.py`)

Chạy độc lập ngoài notebook (`ALL INDEPENDENT AUDIT CHECKS PASSED — 0 discrepancies > 0.0001`):

| Bộ dữ liệu / Kiểm tra | N | Precision | Recall | F1 | PR-AUC | ROC-AUC | BalAcc | Confusion Matrix (TN/FP/FN/TP) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **HateXplain Validation** | 1.071 | 0,5160 | 0,7740 | 0,6192 | 0,6122 | 0,8583 | 0,7995 | 712 / 151 / 47 / 161 |
| **HateXplain Test** | 1.071 | 0,5266 | 0,8077 | **0,6376** | 0,6132 | 0,8732 | 0,8164 | 712 / 151 / 40 / 168 |
| **MLMA English (đầy đủ)** | 5.588 | 0,9070 | 0,2961 | 0,4464 | 0,9013 | 0,5532 | 0,5321 | 497 / 150 / 3.478 / 1.463 |
| **MLMA English (sạch mơ hồ)** | 4.894 | 0,8943 | 0,2988 | 0,4479 | 0,8878 | 0,5573 | 0,5335 | 497 / 150 / 2.978 / 1.269 |
| **MLMA tập con chính (`origin/gender + normal`, sạch mơ hồ)** | 3.001 | 0,8555 | 0,3772 | 0,5236 | 0,8388 | **0,5797** | 0,5727 | 497 / 150 / 1.466 / 888 |

- **Bootstrap CI 95% trên HateXplain Test:** F1 `[0,5988; 0,6766]`, ROC-AUC `[0,8466; 0,8987]`.
- **Kiểm chứng tweet bị loại khỏi phạm vi:** Ngoài phạm vi (`1.035` bài) bị gắn cờ `13,43%`; không đồng thuận target (`612` bài) bị gắn cờ `32,03%`.
- **Đối chiếu Web (`03_GIAO_DIEN/predict.py`) vs Notebook (30 câu từ `kiemthu.csv` & `tweets_demo.csv`):** Khớp `30/30` nhãn, sai lệch xác suất tối đa `0,00e+00`.

---

## 3. Nghiệm thu Notebook (`01_TRAIN_MODEL/Master_Project.ipynb`)

- **Thực thi toàn bộ:** 72/72 ô chạy tuần tự không lỗi; Ô 71 xác nhận `Tổng số cảnh báo tái lập: 0`.
- **Cờ hiển thị từ nhạy cảm:** Ô 02 bổ sung `CHE_TU_NHAY_CAM = False` (có thể bật `True` khi trình chiếu), giữ nguyên hàm `che_tu_nhay_cam()` để tương thích.
- **Sửa lỗi ký tự điều khiển:** Ô 21 ("Tổng hợp 5 điểm chung") đã viết lại sạch bằng raw string; toàn bộ 72 ô (cả source lẫn output) có `0` ký tự điều khiển (`[\x00-\x08\x0b\x0c\x0e-\x1f]`), `0` lỗi `" oth "` / `"(oth"`.
- **Bỏ che từ trong output:** Quét `\b[a-z]\*{2,}` trên toàn bộ output của 72 ô trả về `0` kết quả.
- **Xác minh 11 từ chung top 20 `race` & `gender` (Q4, Ô 16):**
  `['<user>', 'ass', 'fuck', 'fucking', 'just', 'like', 'niggas', 'not', 'number', 'shit', 'white']`
- **Không lệch số liệu sau khi bỏ che từ:** Toàn bộ bảng tần suất, z-score Q3b, hệ số L1, kết quả Validation/Test/MLMA/tweets_demo/kiemthu khớp 100% với bản sao lưu trước khi sửa.

---

## 4. Nghiệm thu Báo cáo (`02_BAO_CAO/Final_Report.docx`)

- **Cấu trúc & đánh số:** Đủ `17` hình ảnh nhúng (`Hình 2.1` → `Hình 5.3`), `16` bảng (`Bảng 0.1` → `Bảng 5.1`), đánh số liên tục, mở bình thường trong Word.
- **Hình ảnh xuất lại không che từ:** `sql_queries_result.png` (Hình 2.1), `cell_17_fig_0.png` (Hình 2.3), `cell_30_fig_4.png` (Hình 4.2) đã được cập nhật và nhúng lại.
- **Cảnh báo nội dung:** Đã thêm dòng chữ nghiêng ngay đầu Chương 2 nêu rõ mục đích phân tích khoa học khi trích dẫn nguyên văn từ ngữ xúc phạm.
- **Thống nhất mô tả che từ:** Mục 2.1 đã bỏ câu che từ cũ; Mục 5.3 nêu rõ web che từ mặc định cho người dùng cuối, còn báo cáo và notebook giữ nguyên văn để phục vụ phân tích.
- **Kiểm tra tự động trên `Final_Report.docx`:**
  - Ký tự điều khiển trong `word/document.xml`: `0`
  - Từ bị che (`\b[a-z]\*{2,}`): `0`
  - Chuỗi `" oth "` / `"(oth"`: `0`
  - Chú thích bảng/hình còn cụm `"đã che"`: `0`

---

## 5. Nghiệm thu Ứng dụng Web (`03_GIAO_DIEN/`) & Kiểm thử tự động

- **Kiểm thử tự động `pytest` (`03_GIAO_DIEN/tests/test_web_sentiment.py`):** `20 passed, 1 skipped` (1 test tích hợp SQL Server thật tự bỏ qua khi không bật `TEXTSENSE_RUN_SQL_IT=1`).
- **Động cơ suy luận:** Sử dụng `best_model.joblib` (ngưỡng `0,188112`) làm kết luận chính; RoBERTa hiển thị ở khối "Ý kiến tham khảo (RoBERTa)" bên dưới kết luận chính khi có trọng số cục bộ.
- **Giữ nguyên chế độ che từ mặc định trên web:** Đối chiếu SHA-256 toàn bộ `61` tệp trong `03_GIAO_DIEN/` trước và sau đợt bỏ che từ cho kết quả `0` tệp thay đổi (`maskProfanity` vẫn hoạt động tại `web/app.js` dòng 33–35, 191, 585, 607).

---

## 6. Tài liệu kèm theo & Bảo mật

- `README.md`: Đã cập nhật mục khuyến cáo đạo đức khớp Mục 5.3; đủ hướng dẫn cài đặt, chạy notebook, chạy web, tải trọng số RoBERTa và giấy phép dữ liệu (HateXplain CC BY 4.0 / MIT, MLMA MIT).
- `Chuan_bi_van_dap.md` và `01_TRAIN_MODEL/model_card.json`: 0 từ bị che, nhất quán với số liệu notebook và vai trò RoBERTa.
- `.env.example` & `.gitignore`: Đã cấu hình loại trừ `.env`, bản sao lưu `_backup_*`, trọng số lớn và cache.

---

## 7. Kết luận nghiệm thu

Toàn bộ các thành phần của đồ án THU088 – TextSense (Notebook, Mô hình khóa, Kiểm toán độc lập, Ứng dụng web, Báo cáo Word, Model Card và Tài liệu vấn đáp) đều **đạt toàn bộ tiêu chí nghiệm thu**, nhất quán số liệu tuyệt đối và sẵn sàng nộp bài cũng như trình diễn bảo vệ.
