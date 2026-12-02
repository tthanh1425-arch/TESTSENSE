/* ============================================================================
   TextSense – 02_constraints_indexes.sql
   Bổ sung khóa ngoại, ràng buộc UNIQUE/CHECK và các chỉ mục phục vụ truy vấn
   lịch sử, lọc theo người dùng, ngày tháng, nhãn và trạng thái phản hồi.
   - Idempotent: kiểm tra tồn tại trước khi tạo.
   ============================================================================ */
USE [HateXplainDB];
GO

SET NOCOUNT ON;
GO

/* ---------- UNIQUE CONSTRAINTS ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.key_constraints WHERE name = N'UQ_Users_Username' AND parent_object_id = OBJECT_ID(N'dbo.Users'))
    ALTER TABLE dbo.Users ADD CONSTRAINT UQ_Users_Username UNIQUE (Username);
GO

IF NOT EXISTS (SELECT 1 FROM sys.key_constraints WHERE name = N'UQ_Predictions_Batch_Row' AND parent_object_id = OBJECT_ID(N'dbo.Predictions'))
    ALTER TABLE dbo.Predictions ADD CONSTRAINT UQ_Predictions_Batch_Row UNIQUE (BatchID, RowNumber);
GO

/* ---------- CHECK CONSTRAINTS ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'CK_PredictionBatches_RowCount' AND parent_object_id = OBJECT_ID(N'dbo.PredictionBatches'))
    ALTER TABLE dbo.PredictionBatches ADD CONSTRAINT CK_PredictionBatches_RowCount CHECK ([RowCount] >= 0 AND UploadBytes >= 0);
GO

IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'CK_Predictions_Label' AND parent_object_id = OBJECT_ID(N'dbo.Predictions'))
    ALTER TABLE dbo.Predictions ADD CONSTRAINT CK_Predictions_Label CHECK (PredictedLabel IS NULL OR PredictedLabel IN (0, 1));
GO

IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'CK_Predictions_RowNumber' AND parent_object_id = OBJECT_ID(N'dbo.Predictions'))
    ALTER TABLE dbo.Predictions ADD CONSTRAINT CK_Predictions_RowNumber CHECK (RowNumber >= 1);
GO

IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'CK_UserFeedback_ReviewStatus' AND parent_object_id = OBJECT_ID(N'dbo.UserFeedback'))
    ALTER TABLE dbo.UserFeedback ADD CONSTRAINT CK_UserFeedback_ReviewStatus
    CHECK (ReviewStatus IN (N'Chờ xem xét', N'Đã xác minh', N'Không chấp nhận'));
GO

/* ---------- FOREIGN KEY CONSTRAINTS ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_PredictionBatches_Users')
    ALTER TABLE dbo.PredictionBatches
    ADD CONSTRAINT FK_PredictionBatches_Users FOREIGN KEY (UserID) REFERENCES dbo.Users(UserID);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_Predictions_PredictionBatches')
    ALTER TABLE dbo.Predictions
    ADD CONSTRAINT FK_Predictions_PredictionBatches FOREIGN KEY (BatchID) REFERENCES dbo.PredictionBatches(BatchID);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_UserFeedback_PredictionBatches')
    ALTER TABLE dbo.UserFeedback
    ADD CONSTRAINT FK_UserFeedback_PredictionBatches FOREIGN KEY (BatchID) REFERENCES dbo.PredictionBatches(BatchID);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_UserFeedback_Predictions')
    ALTER TABLE dbo.UserFeedback
    ADD CONSTRAINT FK_UserFeedback_Predictions FOREIGN KEY (PredictionID) REFERENCES dbo.Predictions(PredictionID);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_UserFeedback_Users')
    ALTER TABLE dbo.UserFeedback
    ADD CONSTRAINT FK_UserFeedback_Users FOREIGN KEY (UserID) REFERENCES dbo.Users(UserID);
GO

/* ---------- INDEXES ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_Users_Email' AND object_id = OBJECT_ID(N'dbo.Users'))
    CREATE INDEX IX_Users_Email ON dbo.Users (Email) WHERE Email IS NOT NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_TrainingRuns_StartedUtc' AND object_id = OBJECT_ID(N'dbo.TrainingRuns'))
    CREATE INDEX IX_TrainingRuns_StartedUtc ON dbo.TrainingRuns (StartedUtc DESC);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_PredictionBatches_User_Created' AND object_id = OBJECT_ID(N'dbo.PredictionBatches'))
    CREATE INDEX IX_PredictionBatches_User_Created ON dbo.PredictionBatches (UserID, CreatedUtc DESC, BatchID DESC);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_Predictions_Batch_Label' AND object_id = OBJECT_ID(N'dbo.Predictions'))
    CREATE INDEX IX_Predictions_Batch_Label ON dbo.Predictions (BatchID, PredictedLabel, RowNumber);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_UserFeedback_User_Status_Created' AND object_id = OBJECT_ID(N'dbo.UserFeedback'))
    CREATE INDEX IX_UserFeedback_User_Status_Created ON dbo.UserFeedback (UserID, ReviewStatus, CreatedUtc DESC);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_UserFeedback_InputSha256' AND object_id = OBJECT_ID(N'dbo.UserFeedback'))
    CREATE INDEX IX_UserFeedback_InputSha256 ON dbo.UserFeedback (InputSha256, CreatedUtc DESC) WHERE InputSha256 IS NOT NULL;
GO
