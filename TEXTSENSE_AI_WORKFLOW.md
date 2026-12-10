# TEXTSENSE_AI_WORKFLOW

Quy trình làm việc chuẩn với AI cho dự án **TextSense** (và các dự án ML/Web tương tự) nhằm giảm token, giảm thời gian chạy lại và giữ độ chính xác tuyệt đối.

## 1. Phân công công cụ & mô hình
- **Dùng script / SQL / `pytest` (không dùng LLM):** Kiểm tra SHA-256, đếm/đối chiếu số liệu (`sync_report_check.py`), quét từ khóa cấm bằng regex, kiểm thử API & CSRF, cập nhật số trang Word COM.
- **Dùng mô hình nhanh / ít suy luận:** Đọc log lỗi, sửa lỗi chính tả hoặc cập nhật file cấu hình/tài liệu ngắn.
- **Dùng mô hình suy luận mạnh + Agent truy cập file:** Phân tích lỗi đa thành phần (CORS, đồng bộ notebook ↔ web ↔ báo cáo), thiết kế UI và viết script kiểm toán.
- **Nguyên tắc chống trùng lặp:** Một nhiệm vụ chỉ giao cho một Agent tại một thời điểm; không chạy nhiều Agent cùng sửa một tệp.

## 2. Quy trình 4 bước cho mỗi phiên làm việc

### Bước 1: Mở phiên (giảm token đầu vào)
1. Chỉ yêu cầu AI đọc [TEXTSENSE_MASTER_CONTEXT.md](TEXTSENSE_MASTER_CONTEXT.md) và [TEXTSENSE_PENDING_TASKS.md](TEXTSENSE_PENDING_TASKS.md).
2. Chạy `git status -s` để biết chính xác tệp nào đang sửa dở hoặc chưa push.
3. **Không** dán lại toàn bộ bảng số liệu, mã nguồn hoặc toàn bộ file CSV vào khung chat; chỉ đưa đường dẫn file và mục tiêu cụ thể.

### Bước 2: Lập kế hoạch & Chốt phạm vi (trước khi sửa code)
- Nếu thay đổi ảnh hưởng đến **> 2 tệp** hoặc chạm tới **giao diện / báo cáo**, yêu cầu AI trình bày kế hoạch 3–5 dòng (sửa tệp nào, giữ nguyên tệp bất biến nào) để người dùng duyệt trước.
- Xác định rõ môi trường đích: **cục bộ (`127.0.0.1:8502`)** hay **Cloud (`GitHub Pages + Railway`)**.

### Bước 3: Thực thi gọn một lượt
- Không đụng vào các artifact đã khóa (`best_model.joblib`, `type_model.joblib`, dữ liệu gốc `00_DU_LIEU/`).
- Nếu sửa giao diện có thể cần vừa gọn cho người dùng vừa đủ thông số để kiểm tra: dùng cơ chế ẩn/hiện (`<details>` hoặc tham số URL `?audit=1`) thay vì xóa rồi khôi phục code.
- Nếu phải sửa notebook: gom tất cả chỉnh sửa vào 1 lượt rồi mới chạy `Restart & Run All` 1 lần.

### Bước 4: Kiểm tra độc lập & Bàn giao
1. Chạy bộ kiểm thử tự động (`pytest 03_GIAO_DIEN\tests\`).
2. Nếu thay đổi liên quan đến web/GitHub Pages: kiểm tra cross-origin (`Origin` + `Sec-Fetch-Site: cross-site`) và DOM bằng headless Edge.
3. Nếu thay đổi liên quan đến notebook/báo cáo: chạy `_audit/sync_report_check.py` và `_audit/independent_csv_check.py`.
4. Cập nhật [TEXTSENSE_PENDING_TASKS.md](TEXTSENSE_PENDING_TASKS.md) (và [TEXTSENSE_DECISION_LOG.md](TEXTSENSE_DECISION_LOG.md) nếu có quyết định mới) trước khi kết thúc phiên.
