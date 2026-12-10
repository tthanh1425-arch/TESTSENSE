# TEXTSENSE_PENDING_TASKS

Danh sách trạng thái công việc tính đến `2026-12-10`.

## 1. Đã hoàn thành & đã kiểm chứng
- [x] Khóa mô hình `best_model.joblib` (`LR-L1`, ngưỡng `0,188112`) và `type_model.joblib` (SHA-256 không đổi).
- [x] Hoàn thiện `Master_Project.ipynb`: cờ `USE_SQL_SERVER`, nhánh pandas fallback, `MLPClassifier` (11 cấu hình), sửa tiêu đề Hình 4.1 (`n = 1.071, cùng ngưỡng tối ưu F1`), chạy sạch từ đầu đến cuối (`0` cảnh báo tái lập).
- [x] Đồng bộ `Final_Report.docx`: `23/23` hình khớp `MANIFEST.json`, `1.672` con số (`0` không truy được trong `bao_cao_doi_chieu_so.csv`), `independent_csv_check.py` đạt `PASS`, sửa lỗi lặp `MỤC LỤC` và cập nhật số trang Danh mục bảng/hình.
- [x] Sửa lỗi `-` trên bảng trang Mô hình (`app.js`), sửa lỗi `403` cross-site cho GitHub Pages → Railway (`serve_textsense.py`), thiết kế hiển thị RoBERTa gọn (`đồng ý ✓` / `có thể khác ⓘ`).
- [x] Cập nhật giao diện theo yêu cầu mới nhất của người dùng (thêm nút `Che từ` mặc định tắt, ẩn thông số mô hình trên thẻ kết quả & ẩn tab Mô hình) và chạy `pytest 03_GIAO_DIEN\tests\` (`20 passed, 1 skipped`).

## 2. Cần quyết định & kiểm chứng (Ưu tiên cao)
| ID | Công việc | Trạng thái | Ưu tiên | Điều kiện hoàn thành & Phụ thuộc |
|---|---|---|---|---|
| P01 | **Chốt sự đồng bộ giữa UI mới và Chương 5 `Final_Report.docx`** | **Cần quyết định** | Cao | Hiện `Final_Report.docx` đang dùng ảnh giao diện có thanh ngưỡng `0,1881` & tab Mô hình (khớp đề bài Yêu cầu 4), còn `03_GIAO_DIEN/web/` vừa ẩn các thông số đó theo yêu cầu người dùng cuối. Cần chốt: (A) chụp lại ảnh & sửa Mục 5.4 theo UI mới, hoặc (B) tách chế độ hiển thị kỹ thuật (`?audit=1` / `<details>`). |

## 3. Chưa thực hiện / Đang bị chặn (Ưu tiên cao)
| ID | Công việc | Trạng thái | Ưu tiên | Điều kiện hoàn thành & Phụ thuộc |
|---|---|---|---|---|
| P02 | **Commit và push các thay đổi mới trong `03_GIAO_DIEN/` lên GitHub** | **Chưa thực hiện** | Cao | Push `serve_textsense.py`, `web/index.html`, `web/app.js`, `web/style.css`, `tests/test_web_sentiment.py` (kèm 5 file bàn giao nếu muốn lưu trên repo). Phụ thuộc `P01`. |
| P03 | **Kiểm chứng trực tiếp trên GitHub Pages & Railway sau khi deploy** | **Đang bị chặn** | Cao | Bị chặn bởi `P02`. Sau khi push xong, mở `https://tthanh1425-arch.github.io/TESTSENSE/`, nhấn `Ctrl+F5`, kiểm tra `/api/health` và test `POST /api/analyze` không còn lỗi `403`. |
| P04 | **Điền thông tin cá nhân trên trang bìa `Final_Report.docx` và xuất PDF nộp** | **Chưa thực hiện** | Cao | Người dùng tự điền 6 mục `........` (`Trường`, `Khoa`, `Mã lớp học phần`, `Họ tên – MSSV`, `Giảng viên hướng dẫn`, `Năm học`), nhấn `Ctrl+A`, `F9` trong Word và xuất PDF. |

## 4. Phần ngoài phạm vi truy xuất hiện tại
| ID | Công việc | Trạng thái | Ưu tiên | Ghi chú |
|---|---|---|---|---|
| P05 | Kiểm toán phần lịch sử trò chuyện cũ trên tài khoản ChatGPT (ngoài repo Git) | **Không thể thực hiện tự động** | Thấp | Chỉ bổ sung được vào `DECISION_LOG` / `LESSONS_LEARNED` nếu người dùng xuất file lịch sử ChatGPT. |
