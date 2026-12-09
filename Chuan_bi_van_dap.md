# Chuẩn bị Vấn đáp & Phản biện Đồ án THU088 – TextSense

Tài liệu tổng hợp 15 câu hỏi trọng tâm hội đồng dễ đặt khi bảo vệ, kèm câu trả lời ngắn gọn, trung thực và gắn trực tiếp với số liệu từ `Master_Project.ipynb`.

---

### 1. Vì sao chọn bộ dữ liệu HateXplain thay vì dùng bộ mặc định?
- HateXplain (Mathew et al., AAAI 2021, giấy phép CC BY 4.0 / MIT) có **3 người gán nhãn độc lập** cho mỗi bài kèm **nhóm mục tiêu cụ thể** (`African`, `Arab`, `Asian`, `Caucasian`, `Hispanic`, `Women`, `Men`), giúp lọc chính xác phạm vi phân biệt chủng tộc/giới tính theo đề bài.
- Sau khi bỏ nguồn Gab (`11.093` bài), lọc đồng thuận 3 người gán và khử trùng, thu được `7.139` bài sạch (Train `4.997` / Validation `1.071` / Test `1.071`), đảm bảo độ tin cậy nhãn cao hơn các tập gán đơn nhãn không rõ đối tượng.

### 2. Vì sao gộp cả `offensive` và `hatespeech` vào nhãn 1?
- Ranh giới giữa `hate speech` và `offensive language` mang tính chủ quan cao (Davidson et al., 2017).
- Bài toán đề yêu cầu phân loại **nhị phân** nhằm hỗ trợ sàng lọc cho kiểm duyệt viên: mọi tweet xúc phạm hoặc thù ghét **nhắm vào nhóm chủng tộc/giới tính** đều cần đưa vào hàng đợi xem xét (nhãn `1 — Phân biệt chủng tộc/giới tính`), còn `normal` là nhãn `0 — Không phân biệt`.
- Nhược điểm được ghi nhận rõ: nhãn `0` vẫn có khoảng `~33%` mẫu chứa từ thô tục thông thường không nhắm chủng tộc/giới tính (ước lượng theo từ khóa).

### 3. Vì sao chọn ngưỡng quyết định `0,1881` (thấp hơn rất nhiều so với `0,50`)?
- Ngưỡng `0,188112` là điểm **tối đa hóa F1 trên tập Validation** tìm bằng `precision_recall_curve` trước khi mở Test.
- Mô hình `Logistic Regression L1` huấn luyện **không cân bằng** trên dữ liệu chỉ có `19,4%` nhãn dương, nên xác suất dự đoán bị lệch về vùng thấp: trung bình `0,4673` ở lớp 1 và `0,1334` ở lớp 0.
- Ở ngưỡng `0,50`, Validation chỉ đạt `F1 = 0,5235` (`Recall = 0,4279`); ở ngưỡng `0,1881`, Validation đạt `F1 = 0,6192` (`Recall = 0,7740`). Đường cong F1 khá phẳng trên khoảng `[0,1744; 0,3339]` (chênh `<= 0,01`), và xác suất **chưa hiệu chuẩn** nên không diễn giải `0,1881` như xác suất thật.

### 4. Vì sao chọn `Logistic Regression L1` thay vì `SVC (RBF)` hay `LinearSVC` khi PR-AUC của chúng nhỉnh hơn?
- Trên Validation, `SVC (RBF)` (`PR-AUC = 0,6216`) và `LinearSVC` (`0,6212`) nhỉnh hơn `LR-L1` (`0,6122`) khoảng `0,009`, nhưng mức chênh này **nhỏ hơn độ lệch chuẩn 5-fold CV** (`0,0249–0,0288`).
- `LR-L1` được chọn vì 4 lợi thế thực tế: (1) đạt **F1 cao nhất trên Validation (`0,6192`)** và **ROC-AUC cao nhất (`0,8583`)**; (2) xuất trực tiếp `predict_proba` (trong khi SVC chỉ có `decision_function`); (3) trọng số L1 cực thưa (**`370 / 10.000`** hệ số khác `0`, `3,70%`) cho phép giải thích từ khóa ngay trên web; (4) suy luận nhanh hơn `SVC (RBF)` khoảng **14 lần** (`0,0686s` vs `0,9328s` trên 1.071 mẫu).

### 5. Vì sao kết quả chuyển miền trên MLMA lại kém (`ROC-AUC = 0,5797`)?
- Trên tập con chính MLMA (`origin/gender + normal`, loại `363` dòng nhãn ghép mơ hồ, `N = 3.001`), `PR-AUC = 0,8388` chỉ cao hơn tỷ lệ nền dương (`0,7844`) một mức `0,0544`, còn `ROC-AUC = 0,5797` (CI 95%: `0,5562–0,6032`) gần mức `0,5`.
- Nguyên nhân là **chuyển miền (domain shift)** và khác biệt định nghĩa nhãn (MLMA gộp rộng `fearful`, `disrespectful`, `abusive` với tỷ lệ dương `78–88%` so với `19,4%` của HateXplain). Đồ án báo cáo trung thực đây là giới hạn chuyển miền, không tuyên bố mô hình tổng quát hóa tốt sang MLMA.

### 6. Vì sao mô hình cuối (`LR-L1`) lại dùng phương pháp **không cân bằng** trên Train?
- Khi dò 5-fold CV (`scoring='average_precision'`) kết hợp cả 3 phương án (`Không cân bằng`, `class_weight='balanced'`, `RandomOverSampler`), `LR-L1` không cân bằng đạt `CV PR-AUC = 0,6015` cao hơn `balanced` (`0,5943`) và `ROS` (`0,5908`).
- Sau đó việc hạ ngưỡng từ `0,50` xuống `0,1881` trên Validation giúp tăng Recall (`0,4279 -> 0,7740`) mà không làm méo phân bố từ vựng gốc như oversampling.

### 7. Vì sao mô hình học sâu `BiLSTM` đạt kết quả thấp hơn `TF-IDF + LR-L1`?
- Sau khi tối ưu ngưỡng F1 trên Validation (`thr = 0,5136`), `BiLSTM` đạt `F1 = 0,5573` (`PR-AUC = 0,5752`, `ROC-AUC = 0,8183`), thấp hơn `LR-L1` (`F1 = 0,6192`).
- Nguyên nhân: `BiLSTM` huấn luyện embedding từ đầu trên tập Train chỉ có `4.997` tweet ngắn nên dễ thiếu dữ liệu cho các từ hiếm, trong khi TF-IDF 1–2 gram + chuẩn hóa L1 tận dụng hiệu quả tín hiệu từ vựng bề mặt trên tập cỡ vừa.

### 8. Tại sao các câu kỳ thị viết lịch sự (công kích ngầm) bị LR-L1 bỏ sót?
- Trên tập câu tự soạn `kiemthu.csv`, LR-L1 chỉ bắt được `0/10` câu nhóm A và `1/14` câu nhóm C (ví dụ `"Women are not fit for leadership"`, `p = 0,0877`).
- Đây là **giới hạn bản chất của biểu diễn túi từ TF-IDF**: mô hình học từ tweet thật nên trọng số dương tập trung vào từ miệt thị đặc trưng; câu tiếng Anh chuẩn không có từ miệt thị nhận xác suất thấp. Vì vậy ứng dụng web bổ sung dòng **"Ý kiến tham khảo (RoBERTa)"** (bắt được `10/14` câu nhóm C) hỗ trợ kiểm duyệt viên.

### 9. Quy trình chống rò rỉ dữ liệu được thực hiện như thế nào?
- Chia tập phân tầng 70/15/15 sau khi khử trùng, kiểm tra **0 trùng ID và 0 trùng `text_clean`** giữa Train/Val/Test, khóa SHA-256 danh sách ID Test (`d5158576...`).
- Đặt `TfidfVectorizer` và `RandomOverSampler` **bên trong `ImbPipeline`** để mỗi fold 5-fold CV chỉ fit trên phần Train của fold đó.
- Chọn siêu tham số, chọn `K` cho baseline từ khóa (`Q3b` chỉ tính trên Train), và chọn ngưỡng `0,1881` **chỉ trên Validation**; tập Test và MLMA chỉ mở đúng **1 lần duy nhất** sau khi đã khóa `best_model.joblib`.

### 10. Truy vấn SQL `Q3b` (smoothed log-odds) khác gì so với `Q3` (tỷ lệ thô)?
- `Q3` dùng tỷ lệ thô `tan_suat_1 / tan_suat_0` nên dễ bị chi phối bởi từ hiếm có mẫu số nhỏ hoặc bằng 0.
- `Q3b` sử dụng CTE + hàm cửa sổ T-SQL `SUM(...) OVER ()`, chỉ tính trên tập Train (`tổng tần suất >= 10`), áp dụng làm mượt Dirichlet/Laplace (`alpha = 1,0`) và xếp hạng bằng `z-score` (khớp 100% nhánh `pandas`, lệch `0,000000`). Kết quả vừa loại từ nhiễu vừa làm nguồn khách quan cho Baseline từ khóa (`K=25`, Test `F1 = 0,5832`, kém LR-L1 `-0,0544`).

### 11. Ứng dụng web đang dùng mô hình nào làm kết luận chính?
- Kết luận chính trên web luôn sử dụng đúng mô hình đã khóa **`best_model.joblib`** (`Logistic Regression L1`, ngưỡng `0,188112`), đã kiểm tra đối chiếu **30/30 câu** (15 từ `kiemthu.csv` + 15 từ `tweets_demo.csv`) khớp 100% nhãn và lệch xác suất `0,00e+00` với notebook.
- Khi máy chủ có sẵn trọng số cục bộ RoBERTa, giao diện hiển thị thêm một dòng riêng **"Ý kiến tham khảo (RoBERTa — không phải kết luận chính)"**; khi không có trọng số, khối này tự ẩn mà không ảnh hưởng chức năng chính.

### 12. Làm sao chứng minh mô hình thực sự nhận diện phân biệt chủng tộc/giới tính chứ không chỉ bắt mọi câu chửi?
- Đề tài kiểm chứng mô hình khóa trên các tweet `offensive`/`hatespeech` bị loại khỏi phạm vi ở bước lọc dữ liệu: trên `1.035` bài ngoài phạm vi `race/gender`, tỷ lệ bị gắn cờ chỉ là **`13,43%`** (`Refugee: 0,78%`, `Jewish: 2,67%`, `Islam: 6,98%`, `Homosexual: 15,21%`) và `32,03%` trên `612` bài không đồng thuận — thấp hơn rất nhiều so với Recall **`80,77%`** trên nhóm mục tiêu `race/gender` của Test.

### 13. Precision trên Test chỉ `0,5266` (151 FP) — làm sao biện minh cho việc triển khai?
- Với bài toán sàng lọc kiểm duyệt, bỏ sót nội dung thù ghét (FN) gây hại trực tiếp hơn việc kiểm duyệt viên phải liếc qua thêm một số bài gắn cờ (FP). Ngưỡng `0,1881` đẩy Recall lên `80,77%` (chỉ sót 40/208 bài) và thu hẹp 1.071 bài xuống còn 319 bài cần xem xét (~30% khối lượng).
- Vì `Precision = 0,5266` và có nguy cơ thiên lệch phương ngữ cộng đồng (AAVE), hệ thống chỉ hỗ trợ con người, **tuyệt đối không tự động xóa bài hay khóa tài khoản**.

### 14. Nếu máy chấm không có SQL Server, không có PyTorch/RoBERTa thì notebook và web có chạy được không?
- **Có.** Đã kiểm thử thực tế trong môi trường ảo sạch (`clean_venv`, chỉ cài thư viện bắt buộc trong `requirements.txt`, không SQL Server, không `pyodbc`/`torch`/`transformers`/`wordcloud`, không RoBERTa): notebook chạy hết **71/71 ô không lỗi, 0 cảnh báo tái lập** (tự động chuyển sang CSV/pandas và bỏ qua các phần tùy chọn có thông báo).
- Trên web, khi không có SQL Server, phân tích đơn lẻ, giải thích từ khóa, phân tích lô CSV/XLSX và trang Mô hình vẫn chạy 100%; chỉ đăng nhập/lịch sử/feedback tạm ngưng.

### 15. Hướng cải thiện thực tế nhất nếu có thêm thời gian và tài nguyên?
- Thu thập và gán nhãn đa người gán một bộ dữ liệu Twitter mới hơn (sau 2021) để giảm lệch thời gian và phương ngữ.
- Fine-tune một mô hình Transformer nhẹ (như DeBERTa-v3-small / DistilRoBERTa) **trên đúng tập Train HateXplain** kèm hiệu chuẩn xác suất (Platt scaling / Isotonic calibration) để vừa bắt được công kích ngầm vừa giữ Precision cao trong miền.
