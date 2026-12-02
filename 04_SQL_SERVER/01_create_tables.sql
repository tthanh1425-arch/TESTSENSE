/* ============================================================================
   TextSense – 01_create_tables.sql
   Tạo 5 bảng ứng dụng chính (Users, TrainingRuns, PredictionBatches,
   Predictions, UserFeedback) và bảng quản lý phiên bản SchemaMigrations
   trong HateXplainDB.
   - Idempotent: có thể chạy lại an toàn, không xóa/ghi đè dữ liệu hiện có.
   - Bảo toàn các bảng phân tích dữ liệu GĐ2 (dbo.tweets, dbo.tokens).
   ============================================================================ */
USE [HateXplainDB];
GO

SET NOCOUNT ON;
GO

IF OBJECT_ID(N'dbo.SchemaMigrations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SchemaMigrations (
        MigrationID   NVARCHAR(100) NOT NULL,
        Description   NVARCHAR(300) NOT NULL,
        AppliedUtc    DATETIMEOFFSET NOT NULL CONSTRAINT DF_SchemaMigrations_AppliedUtc DEFAULT SYSDATETIMEOFFSET(),
        CONSTRAINT PK_SchemaMigrations PRIMARY KEY (MigrationID)
    );
END;
GO

IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Users (
        UserID        BIGINT IDENTITY(1,1) NOT NULL,
        Username      NVARCHAR(120) NOT NULL,
        Email         NVARCHAR(254) NULL,
        DisplayName   NVARCHAR(120) NOT NULL,
        PasswordHash  VARCHAR(128) NOT NULL,
        PasswordSalt  VARCHAR(64) NOT NULL,
        AuthProvider  NVARCHAR(32) NOT NULL CONSTRAINT DF_Users_AuthProvider DEFAULT N'local',
        CreatedUtc    DATETIMEOFFSET NOT NULL CONSTRAINT DF_Users_CreatedUtc DEFAULT SYSDATETIMEOFFSET(),
        CONSTRAINT PK_Users PRIMARY KEY (UserID)
    );
END;
GO

IF OBJECT_ID(N'dbo.TrainingRuns', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TrainingRuns (
        TrainingRunID     BIGINT IDENTITY(1,1) NOT NULL,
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
        LogText           NVARCHAR(MAX) NULL,
        CONSTRAINT PK_TrainingRuns PRIMARY KEY (TrainingRunID)
    );
END;
GO

IF OBJECT_ID(N'dbo.PredictionBatches', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.PredictionBatches (
        BatchID      BIGINT IDENTITY(1,1) NOT NULL,
        CreatedUtc   DATETIMEOFFSET NOT NULL CONSTRAINT DF_PredictionBatches_CreatedUtc DEFAULT SYSDATETIMEOFFSET(),
        Task         NVARCHAR(40) NOT NULL,
        SourceName   NVARCHAR(260) NOT NULL,
        [RowCount]   INT NOT NULL CONSTRAINT DF_PredictionBatches_RowCount DEFAULT (0),
        UploadBytes  BIGINT NOT NULL CONSTRAINT DF_PredictionBatches_UploadBytes DEFAULT (0),
        UploadSha256 CHAR(64) NULL,
        UserID       BIGINT NULL,
        CONSTRAINT PK_PredictionBatches PRIMARY KEY (BatchID)
    );
END;
GO

IF OBJECT_ID(N'dbo.Predictions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Predictions (
        PredictionID   BIGINT IDENTITY(1,1) NOT NULL,
        BatchID        BIGINT NOT NULL,
        RowNumber      INT NOT NULL,
        InputText      NVARCHAR(MAX) NULL,
        PredictedLabel TINYINT NULL,
        LabelName      NVARCHAR(100) NULL,
        Status         NVARCHAR(100) NOT NULL CONSTRAINT DF_Predictions_Status DEFAULT N'ok',
        CONSTRAINT PK_Predictions PRIMARY KEY (PredictionID)
    );
END;
GO

IF OBJECT_ID(N'dbo.UserFeedback', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserFeedback (
        FeedbackID      BIGINT IDENTITY(1,1) NOT NULL,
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
        UserID          BIGINT NULL,
        CONSTRAINT PK_UserFeedback PRIMARY KEY (FeedbackID)
    );
END;
GO
