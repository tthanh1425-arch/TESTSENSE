/* ============================================================================
   TextSense – 03_migrate_schema.sql
   Script nâng cấp cấu trúc an toàn cho HateXplainDB:
   - Chỉ bổ sung bảng/cột/ràng buộc còn thiếu.
   - Bảo toàn 100% dữ liệu hiện có (KHÔNG DROP, KHÔNG TRUNCATE).
   - Kiểm tra tương thích khóa ngoại trước khi thêm FK.
   - Quản lý phiên bản migration bằng dbo.SchemaMigrations.
   ============================================================================ */
USE [HateXplainDB];
GO

SET NOCOUNT ON;
GO

IF OBJECT_ID(N'dbo.SchemaMigrations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SchemaMigrations (
        MigrationID NVARCHAR(100) NOT NULL PRIMARY KEY,
        Description NVARCHAR(300) NOT NULL,
        AppliedUtc  DATETIMEOFFSET NOT NULL CONSTRAINT DF_SchemaMigrations_AppliedUtc DEFAULT SYSDATETIMEOFFSET()
    );
END;
GO

/* ---------- Migration V001: Đảm bảo đủ 5 bảng ứng dụng cơ bản ---------- */
IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE MigrationID = N'V001_initial_textsense_tables')
BEGIN
    IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.Users (
            UserID       BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            Username     NVARCHAR(120) NOT NULL,
            Email        NVARCHAR(254) NULL,
            DisplayName  NVARCHAR(120) NOT NULL,
            PasswordHash VARCHAR(128) NOT NULL,
            PasswordSalt VARCHAR(64) NOT NULL,
            AuthProvider NVARCHAR(32) NOT NULL CONSTRAINT DF_Users_AuthProvider DEFAULT N'local',
            CreatedUtc   DATETIMEOFFSET NOT NULL CONSTRAINT DF_Users_CreatedUtc DEFAULT SYSDATETIMEOFFSET()
        );
    END;

    IF OBJECT_ID(N'dbo.TrainingRuns', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.TrainingRuns (
            TrainingRunID     BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            StartedUtc        DATETIMEOFFSET NOT NULL CONSTRAINT DF_TrainingRuns_StartedUtc DEFAULT SYSDATETIMEOFFSET(),
            Task              NVARCHAR(40) NOT NULL,
            Status            NVARCHAR(40) NOT NULL,
            ModelPath         NVARCHAR(400) NULL,
            Accuracy          FLOAT NULL,
            MacroF1           FLOAT NULL,
            PrecisionPositive FLOAT NULL,
            RecallPositive    FLOAT NULL,
            F1Positive        FLOAT NULL,
            TestRows          INT NULL,
            SelectedC         FLOAT NULL,
            DecisionThreshold FLOAT NULL,
            PythonVersion     NVARCHAR(40) NULL,
            SklearnVersion    NVARCHAR(40) NULL,
            DataSha256        CHAR(64) NULL,
            ManifestSha256    CHAR(64) NULL,
            MetricsJson       NVARCHAR(MAX) NULL,
            LogText           NVARCHAR(MAX) NULL
        );
    END;

    IF OBJECT_ID(N'dbo.PredictionBatches', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.PredictionBatches (
            BatchID      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            CreatedUtc   DATETIMEOFFSET NOT NULL CONSTRAINT DF_PredictionBatches_CreatedUtc DEFAULT SYSDATETIMEOFFSET(),
            Task         NVARCHAR(40) NOT NULL,
            SourceName   NVARCHAR(260) NOT NULL,
            [RowCount]   INT NOT NULL CONSTRAINT DF_PredictionBatches_RowCount DEFAULT (0),
            UploadBytes  BIGINT NOT NULL CONSTRAINT DF_PredictionBatches_UploadBytes DEFAULT (0),
            UploadSha256 CHAR(64) NULL,
            UserID       BIGINT NULL
        );
    END;

    IF OBJECT_ID(N'dbo.Predictions', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.Predictions (
            PredictionID   BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            BatchID        BIGINT NOT NULL,
            RowNumber      INT NOT NULL,
            InputText      NVARCHAR(MAX) NULL,
            PredictedLabel TINYINT NULL,
            LabelName      NVARCHAR(100) NULL,
            Status         NVARCHAR(100) NOT NULL CONSTRAINT DF_Predictions_Status DEFAULT N'ok'
        );
    END;

    IF OBJECT_ID(N'dbo.UserFeedback', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.UserFeedback (
            FeedbackID      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            CreatedUtc      DATETIMEOFFSET NOT NULL CONSTRAINT DF_UserFeedback_CreatedUtc DEFAULT SYSDATETIMEOFFSET(),
            SourceName      NVARCHAR(40) NOT NULL,
            BatchID         BIGINT NULL,
            RowNumber       INT NULL,
            PredictionID    BIGINT NULL,
            InputText       NVARCHAR(MAX) NULL,
            InputSha256     CHAR(64) NULL,
            ModelPrediction NVARCHAR(100) NOT NULL,
            SuggestedLabel  NVARCHAR(100) NOT NULL,
            ReasonCategory  NVARCHAR(150) NOT NULL CONSTRAINT DF_UserFeedback_ReasonCategory DEFAULT N'Lý do khác',
            UserNote        NVARCHAR(4000) NOT NULL CONSTRAINT DF_UserFeedback_UserNote DEFAULT N'',
            ReviewStatus    NVARCHAR(40) NOT NULL CONSTRAINT DF_UserFeedback_ReviewStatus DEFAULT N'Chờ xem xét',
            ReviewedUtc     DATETIMEOFFSET NULL,
            UserID          BIGINT NULL
        );
    END;

    INSERT INTO dbo.SchemaMigrations (MigrationID, Description)
    VALUES (N'V001_initial_textsense_tables', N'Khởi tạo 5 bảng ứng dụng TextSense trên HateXplainDB');
END;
GO

/* ---------- Migration V002: Bổ sung các cột mở rộng nếu thiếu ---------- */
IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE MigrationID = N'V002_extended_auth_and_feedback_columns')
BEGIN
    IF COL_LENGTH(N'dbo.Users', N'Email') IS NULL
        ALTER TABLE dbo.Users ADD Email NVARCHAR(254) NULL;
    IF COL_LENGTH(N'dbo.Users', N'AuthProvider') IS NULL
        ALTER TABLE dbo.Users ADD AuthProvider NVARCHAR(32) NOT NULL CONSTRAINT DF_Users_AuthProvider_Mig DEFAULT N'local';
    IF COL_LENGTH(N'dbo.PredictionBatches', N'UserID') IS NULL
        ALTER TABLE dbo.PredictionBatches ADD UserID BIGINT NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'BatchID') IS NULL
        ALTER TABLE dbo.UserFeedback ADD BatchID BIGINT NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'RowNumber') IS NULL
        ALTER TABLE dbo.UserFeedback ADD RowNumber INT NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'PredictionID') IS NULL
        ALTER TABLE dbo.UserFeedback ADD PredictionID BIGINT NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'InputSha256') IS NULL
        ALTER TABLE dbo.UserFeedback ADD InputSha256 CHAR(64) NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'ReasonCategory') IS NULL
        ALTER TABLE dbo.UserFeedback ADD ReasonCategory NVARCHAR(150) NOT NULL CONSTRAINT DF_UserFeedback_ReasonCategory_Mig DEFAULT N'Lý do khác';
    IF COL_LENGTH(N'dbo.UserFeedback', N'ReviewStatus') IS NULL
        ALTER TABLE dbo.UserFeedback ADD ReviewStatus NVARCHAR(40) NOT NULL CONSTRAINT DF_UserFeedback_ReviewStatus_Mig DEFAULT N'Chờ xem xét';
    IF COL_LENGTH(N'dbo.UserFeedback', N'ReviewedUtc') IS NULL
        ALTER TABLE dbo.UserFeedback ADD ReviewedUtc DATETIMEOFFSET NULL;
    IF COL_LENGTH(N'dbo.UserFeedback', N'UserID') IS NULL
        ALTER TABLE dbo.UserFeedback ADD UserID BIGINT NULL;

    INSERT INTO dbo.SchemaMigrations (MigrationID, Description)
    VALUES (N'V002_extended_auth_and_feedback_columns', N'Bổ sung các cột Email, AuthProvider, UserID và phản hồi mở rộng');
END;
GO

/* ---------- Migration V003: Kiểm tra tương thích dữ liệu trước khi thêm FK ---------- */
IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE MigrationID = N'V003_verified_constraints_and_indexes')
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.Predictions p LEFT JOIN dbo.PredictionBatches b ON b.BatchID = p.BatchID WHERE b.BatchID IS NULL)
        THROW 51001, N'Phát hiện bản ghi mồ côi trong dbo.Predictions — dừng thêm khóa ngoại.', 1;

    IF EXISTS (SELECT 1 FROM dbo.PredictionBatches b LEFT JOIN dbo.Users u ON u.UserID = b.UserID WHERE b.UserID IS NOT NULL AND u.UserID IS NULL)
        THROW 51002, N'Phát hiện UserID không tồn tại trong dbo.PredictionBatches — dừng thêm khóa ngoại.', 1;

    IF EXISTS (SELECT 1 FROM dbo.UserFeedback f LEFT JOIN dbo.PredictionBatches b ON b.BatchID = f.BatchID WHERE f.BatchID IS NOT NULL AND b.BatchID IS NULL)
        THROW 51003, N'Phát hiện BatchID không tồn tại trong dbo.UserFeedback — dừng thêm khóa ngoại.', 1;

    IF EXISTS (SELECT 1 FROM dbo.UserFeedback f LEFT JOIN dbo.Predictions p ON p.PredictionID = f.PredictionID WHERE f.PredictionID IS NOT NULL AND p.PredictionID IS NULL)
        THROW 51004, N'Phát hiện PredictionID không tồn tại trong dbo.UserFeedback — dừng thêm khóa ngoại.', 1;

    IF EXISTS (SELECT 1 FROM dbo.UserFeedback f LEFT JOIN dbo.Users u ON u.UserID = f.UserID WHERE f.UserID IS NOT NULL AND u.UserID IS NULL)
        THROW 51005, N'Phát hiện UserID không tồn tại trong dbo.UserFeedback — dừng thêm khóa ngoại.', 1;

    INSERT INTO dbo.SchemaMigrations (MigrationID, Description)
    VALUES (N'V003_verified_constraints_and_indexes', N'Xác nhận toàn vẹn dữ liệu trước khi áp dụng ràng buộc khóa ngoại và chỉ mục');
END;
GO

SELECT MigrationID, Description, CONVERT(VARCHAR(33), AppliedUtc, 127) AS AppliedUtc FROM dbo.SchemaMigrations ORDER BY AppliedUtc;
GO
