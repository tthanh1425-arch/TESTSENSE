# TextSense — Phát hiện Tweet Phân biệt Chủng tộc / Giới tính (THU088)

**TextSense** là đồ án môn Khoa học dữ liệu ứng dụng (THU088), xây dựng quy trình phân loại nhị phân văn bản tiếng Anh trên Twitter nhằm hỗ trợ phát hiện nội dung **Phân biệt chủng tộc/giới tính** (`1`) so với **Không phân biệt** (`0`), kèm giải thích từ khóa tuyến tính và ứng dụng web hỗ trợ kiểm duyệt viên con người.

- **Mô hình chính đã khóa (`01_TRAIN_MODEL/outputs/best_model.joblib`):** `Logistic Regression L1` (`C = 2,0`, không cân bằng, `threshold = 0,18811216011696025`).
  - SHA-256: `fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f`
  - HateXplain Test (`n = 1.071`): `F1 = 0,6376` (CI 95%: `0,5988–0,6766`), `Precision = 0,5266`, `Recall = 0,8077`, `ROC-AUC = 0,8732`, `PR-AUC = 0,6132`.

---

## 1. Cấu trúc thư mục

```text
TextSense/
├── 00_DU_LIEU/
│   ├── raw/                        # Dữ liệu gốc (HateXplain dataset.json, MLMA en_dataset*.csv)
│   ├── processed/                  # hatexplain_twitter_binary.csv (sau lọc phạm vi)
│   └── demo/
│       ├── tweets_demo.csv         # 100 tweet thật trích cân bằng 50/50 từ MLMA
│       └── kiemthu.csv             # 100 câu tự soạn (8 nhóm A–H) thăm dò điểm yếu ngữ cảnh
├── 01_TRAIN_MODEL/
│   ├── Master_Project.ipynb        # Notebook chính (71 ô, chạy độc lập có/không SQL & RoBERTa)
│   ├── model_card.json             # Hồ sơ mô hình theo schema 28 trường bắt buộc
│   └── outputs/
│       ├── best_model.joblib       # Mô hình nhị phân đã khóa (LR-L1)
│       ├── type_model.joblib       # Mô hình phụ phân loại race / gender / both
│       └── roberta_hate_speech/    # (Tùy chọn) Trọng số cục bộ RoBERTa Dynabench-R4
├── 02_BAO_CAO/
│   ├── Final_Report.docx           # Báo cáo đồ án (5 chương, 17 hình)
│   └── figures/                    # Biểu đồ và ảnh chụp minh họa
├── 03_GIAO_DIEN/
│   ├── serve_textsense.py          # Python HTTP Server & API
│   ├── predict.py                  # Hàm normalize_text, suy luận chính LR-L1 & tham khảo RoBERTa
│   ├── database.py                 # Tích hợp SQL Server (HateXplainDB, tùy chọn)
│   ├── web/                        # Giao diện HTML/CSS/JS thuần
│   └── tests/test_web_sentiment.py # Bộ kiểm thử tự động pytest
├── 04_SQL_SERVER/                  # Tập lệnh SQL tạo schema, chỉ mục, sao lưu HateXplainDB
├── _audit/                         # Script kiểm toán độc lập & báo cáo rà soát
├── Chuan_bi_van_dap.md             # Bộ câu hỏi phản biện & gợi ý trả lời có số liệu
├── requirements.txt                # Danh sách thư viện Python 3.12 (bắt buộc & tùy chọn)
├── .env.example                    # Mẫu biến môi trường (không chứa khóa bí mật)
└── README.md
```

---

## 2. Cài đặt môi trường (`Python 3.12`)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

> **Lưu ý:** `requirements.txt` đã tách rõ phần **bắt buộc** (đủ chạy toàn bộ `Master_Project.ipynb` ở chế độ CSV/pandas độc lập và chạy ứng dụng web) và phần **tùy chọn** (`torch`, `transformers`, `wordcloud`, `pyodbc`, `SQLAlchemy`) ở cuối tệp. Nếu thiếu thư viện tùy chọn, notebook tự động bỏ qua phần tương ứng kèm thông báo rõ ràng mà không báo lỗi.

---

## 3. Thứ tự chạy dự án

### Bước 1 — Chạy Notebook chính
Mở `01_TRAIN_MODEL/Master_Project.ipynb` và chọn **Restart & Run All**, hoặc chạy qua CLI:

```bash
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 01_TRAIN_MODEL/Master_Project.ipynb
```

- Không cần SQL Server hay trọng số RoBERTa vẫn chạy hết 71/71 ô (`0 cảnh báo tái lập`).
- Nếu muốn kết nối SQL Server cục bộ (`HateXplainDB`), sao chép `.env.example` và thiết lập biến môi trường `TEXTSENSE_SQLSERVER_CONNECTION_STRING`.

### Bước 2 — (Tùy chọn) Tải trọng số RoBERTa làm ý kiến tham khảo thứ hai

```bash
pip install torch transformers safetensors huggingface-hub
huggingface-cli download facebook/roberta-hate-speech-dynabench-r4-target --local-dir 01_TRAIN_MODEL/outputs/roberta_hate_speech
```

### Bước 3 — Chạy ứng dụng Web TextSense

```bash
python 03_GIAO_DIEN/serve_textsense.py
```

Mở trình duyệt tại `http://127.0.0.1:8502`.
- Kết luận chính luôn sử dụng `best_model.joblib` (`Logistic Regression L1`, ngưỡng `0,1881`).
- Khi có thư mục `01_TRAIN_MODEL/outputs/roberta_hate_speech`, giao diện hiển thị thêm dòng **"Ý kiến tham khảo (RoBERTa — không phải kết luận chính)"** bên dưới kết quả chính.
- Khi không có SQL Server, toàn bộ chức năng phân tích đơn lẻ, giải thích từ khóa, phân tích lô CSV/XLSX và trang Mô hình vẫn hoạt động bình thường.

### Bước 4 — Chạy kiểm thử tự động & kiểm toán độc lập

```bash
pytest 03_GIAO_DIEN/tests -v
python _audit/independent_verify.py
```

*(Để chạy thêm bài test tích hợp SQL Server thật, đặt `TEXTSENSE_RUN_SQL_IT=1` trước khi chạy `pytest`.)*

---

## 4. Nguồn dữ liệu và giấy phép

- **HateXplain [1]:** Mathew et al. (AAAI 2021), [arXiv:2012.10289](https://arxiv.org/abs/2012.10289). Giấy phép: **CC BY 4.0 / MIT** (theo trang phát hành).
- **MLMA English [2]:** Ousidhoum et al. (EMNLP-IJCNLP 2019), [ACL Anthology D19-1474](https://aclanthology.org/D19-1474/). Giấy phép: **MIT**.
- **RoBERTa Dynabench-R4 [4]:** Vidgen et al. (ACL 2021), mô hình `facebook/roberta-hate-speech-dynabench-r4-target`.

---

## 5. Khuyến cáo đạo đức và giới hạn sử dụng

TextSense là công cụ hỗ trợ sàng lọc cho kiểm duyệt viên con người, **không dùng để tự động xóa bài hay khóa tài khoản**. Xác suất đầu ra chưa được hiệu chuẩn; `@username` được ẩn danh thành `<user>`, và từ miệt thị được che ký tự mặc định trên giao diện web dành cho người dùng cuối (`maskProfanity`), trong khi báo cáo và notebook giữ nguyên văn để phục vụ phân tích khoa học (`CHE_TU_NHAY_CAM = False`, có thể bật `True` khi trình chiếu).
