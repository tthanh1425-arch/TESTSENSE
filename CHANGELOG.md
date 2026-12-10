# CHANGELOG — TextSense (THU088)

Tài liệu ghi nhận nội bộ các thay đổi đồng bộ mã nguồn, notebook, giao diện và báo cáo trên lượt chạy đầy đủ ngày 2026-12-10 (`run_started_at = 2026-12-10T10:43:10+07:00`).

## 1. Tệp bất biến đã khóa (không thay đổi SHA-256)
- `01_TRAIN_MODEL/outputs/best_model.joblib`: `FDFE4C2E33913B1E4EAED452755ADA71624D49575BD60BA87C8F6C0AA2AA487F`
- `01_TRAIN_MODEL/outputs/type_model.joblib`: `8AE6DF43091EF98F9F793E504CAF713DEDC4DB37524CEDDF8BCCAE182A88D1E9`
- `00_DU_LIEU/demo/kiemthu.csv`: `D9B1871A329B581A3D457836723CC1258195262EC541550D98445C9F7EE26C80`
- `00_DU_LIEU/demo/tweets_demo.csv`: `65C57573BF851242D90B5B25F669F7395DE304B8C265A997594BCA1876A08503`
- `00_DU_LIEU/processed/hatexplain_twitter_binary.csv`: `EE92CC6D0CD4CE10B631DA7F2641BF85C66A3C31BA64CAC897A3BF69B86E1EB0`
- `00_DU_LIEU/raw/HateXplain/dataset.json`: `63BB3340FEE0EC469B09690D04CB68F7C187787DD8B83807F071892C084967FB`
- `00_DU_LIEU/raw/hate_speech_mlma/en_dataset_with_stop_words.csv`: `75DAA34F50AFF5522CF39360C45EC0EA9474CBA4BC55ED216CFDABD4C4F46AB`

## 2. Thay đổi mã nguồn, notebook và môi trường
| Vị trí | Trước | Sau | Nguồn / Ghi chú |
|---|---|---|---|
| `03_GIAO_DIEN/web/app.js` (dòng 389) | Đọc tên mô hình từ khóa đơn lẻ khiến cột "Mô hình" hiển thị `-` | `row.Model \|\| row.model \|\| row.model_name \|\| row.name \|\| '-'` | Khớp cấu trúc `model_card.json`; giữ nguyên `predict.py`, `serve_textsense.py`, `index.html` |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 2, 14, 16, 17) | Truy vấn SQL phụ thuộc kết nối trực tiếp | Thêm cờ `USE_SQL_SERVER` (`False` dùng nhánh pandas từ CSV `00_DU_LIEU/`; `True` dùng SQL Server `HateXplainDB`); tự bỏ qua khối RoBERTa nếu thiếu trọng số cục bộ | Kiểm chứng chạy sạch ở cả `USE_SQL_SERVER=False` và `True` |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 16) | Chưa xuất hình trực tiếp Q1–Q2 vào `MANIFEST.json` | Vẽ `fig_2_1_sql_q1_q2.png` có dấu tiếng Việt và nhãn nguồn dữ liệu thực tế | Lưu qua `luu_hinh_bao_cao` vào `MANIFEST.json` |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 20) | Còn cụm `"chấm điểm"` | Đổi thành `"tính điểm"` | Chuẩn hóa thuật ngữ kỹ thuật |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 49, 69) | So sánh 10 cấu hình trên Validation | Bổ sung `MLPClassifier (TF-IDF)` với 5-fold CV và chọn ngưỡng tối ưu F1 trên Validation (tổng 11 cấu hình); xuất `fig_4_10_so_sanh_11_mo_hinh.png` | `F1 = 0,5600` (ngưỡng `0,2761`, `PR-AUC = 0,5580`, `ROC-AUC = 0,8090`), không đổi mô hình khóa LR-L1 |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 55) | Bảng `loai_target_ngoai_pham_vi` thiếu dòng gộp các nhóm nhỏ | Thêm dòng gộp `"Nhóm mục tiêu khác (Hindu: 5, Economic: 4, Christian: 2, None: 1)"` (`12` mẫu, `4` gắn cờ, `33,33%`, TB `0,2077`), tổng khít `1.035` / `139` | Khớp 100% với Bảng 4.3 báo cáo |
| `01_TRAIN_MODEL/Master_Project.ipynb` (ô 64) & `03_GIAO_DIEN/predict.py` | Kiểm tra ánh xạ nhãn RoBERTa | Xác nhận `id2label = {'0': 'nothate', '1': 'hate'}` ánh xạ đúng chỉ số lớp `1` | Giá trị `p = 0,0001` ở ví dụ `"You stupid racist trash get out of here"` là hành vi thật của mô hình |
| `requirements.txt` | Chưa chốt danh sách gói | Xuất đầy đủ phiên bản gói từ `.venv` (`pip freeze`) | Phục vụ tái lập thực nghiệm |

## 3. Lưu trữ vào `_archive/`
- `_archive/fig_4_10_so_sanh_10_mo_hinh.png`: Thay thế bằng `02_BAO_CAO/figures/fig_4_10_so_sanh_11_mo_hinh.png` (bổ sung MLPClassifier).
- `_archive/ui_5_2c_y_kien_roberta.png`: Không sử dụng riêng do khối ý kiến tham khảo RoBERTa đã hiển thị trực tiếp trong `ui_5_2a_phan_tich_don_duong.png` và `ui_5_2b_phan_tich_don_am.png`.

## 4. Thay đổi trong `02_BAO_CAO/Final_Report.docx`
- **Trang bìa:** Thay các placeholder `[ĐIỀN ...]` bằng `........` theo thông tin người dùng cung cấp.
- **Mục lục, Danh mục bảng, Danh mục hình:** Xóa các dòng hướng dẫn `"Update Field"`; cập nhật Mục lục có số trang thật từ Word và cập nhật số trang cho Danh mục bảng (`Bảng 0.1`–`Bảng 5.1`) và Danh mục hình (`Hình 2.1`–`Hình 5.5`).
- **Tái lập thực nghiệm (Mục 3.7):** Bổ sung hướng dẫn môi trường, cấu trúc thư mục, cờ `USE_SQL_SERVER`, `SEED = 42` và `requirements.txt`.
- **Đối chứng 11 cấu hình & RoBERTa:** Cập nhật Bảng 3.3, Bảng 4.1, Hình 4.1 cho 11 cấu hình; bổ sung ghi chú trung thực về ngưỡng `0,50` của RoBERTa trên Test/kiemthu và hành vi không đồng thuận trên ví dụ Hình 5.2.
- **Bảng 4.3 & Bảng 5.1:** Hoàn thiện dòng gộp nhóm mục tiêu khác trong Bảng 4.3 (`1.035` / `139`); bổ sung dòng câu nhãn 0 `"Black history month exhibit opens at the city museum this weekend"` (`p = 0,1210`) vào Bảng 5.1.
- **Thống nhất số câu đối chiếu:** Thay `"30/30"` bằng `"22/22"` tại Bảng 0.1 khớp với ô 77 notebook.
- **Mục 5.4 (Railway):** Bỏ `"chờ push"`, ghi rõ link cấu hình và trạng thái kiểm tra cục bộ trong lượt nghiệm thu này.
- **Hình ảnh:** Toàn bộ 18 hình dữ liệu và 5 ảnh giao diện chụp lúc `10:55:11–10:55:20+07:00` trên máy chủ cục bộ `http://127.0.0.1:8502` khớp `02_BAO_CAO/figures/MANIFEST.json` và `UI_EVIDENCE.json`.

## 5. Bảng đối chiếu số cũ → số mới (theo lượt chạy mới nhất)
| Chỉ số | Số cũ | Số mới | Nguồn trong notebook / báo cáo |
|---|---|---|---|
| Số cấu hình so sánh trên Validation | `10` | `11` (thêm `MLPClassifier`) | Ô 49, 69; Bảng 3.3, Bảng 4.1, Hình 4.1 |
| Thời gian suy luận LR-L1 (Validation, 1.071 mẫu, CPU) | `0,0536 s` / `0,0665 s` | `0,0527 s` | Ô 49, 69; Mục 4.2 |
| Thời gian suy luận SVC (RBF) (Validation, 1.071 mẫu, CPU) | `0,9086 s` / `1,0312 s` | `0,8259 s` | Ô 49, 69; Mục 4.2 |
| Thời gian suy luận Random Forest (Validation, 1.071 mẫu, CPU) | `0,1978 s` / `0,2322 s` | `0,1831 s` | Ô 49, 69; Mục 4.2 |
| Tỷ lệ tốc độ LR-L1 so với SVC (RBF) | `~17 lần` | `~15,7 lần` (`15,67x`) | Mục 4.2 |
| Tỷ lệ tốc độ LR-L1 so với Random Forest | `~3,7 lần` | `~3,5 lần` (`3,47x`) | Mục 4.2 |
| Số câu đối chiếu đồng bộ notebook ↔ web | `30/30` (Bảng 0.1) | `22/22` | Ô 77; Bảng 0.1, Mục 5.2 |
| Tổng dòng Bảng 4.3 (`loai_target_ngoai_pham_vi`) | Thiếu dòng gộp (`1.023` / `135`) | Đủ `1.035` / `139` (thêm dòng gộp `12` / `4`) | Ô 55; Bảng 4.3 |
| Các chỉ số mô hình khóa LR-L1 (ngưỡng, Val, Test, MLMA) | `0,1881`, Test `F1 = 0,6376`, `712/151/40/168`, MLMA `N = 3.001` | Giữ nguyên 100% | Ô 46, 52, 57, 80 |
