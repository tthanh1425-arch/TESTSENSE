/* ============================================================================
   TextSense – 04_verify_database.sql
   Bộ truy vấn kiểm tra toàn diện cấu trúc, ràng buộc, chỉ mục, migration
   và toàn vẹn quan hệ dữ liệu trên HateXplainDB.
   ============================================================================ */
USE [HateXplainDB];
GO

SET NOCOUNT ON;
GO

/* 1. Database hiện tại và phiên bản SQL Server */
SELECT
    DB_NAME() AS CurrentDatabase,
    @@SERVERNAME AS ServerName,
    SERVERPROPERTY('ProductVersion') AS ProductVersion,
    SERVERPROPERTY('Edition') AS Edition;
GO

/* 2. Danh sách bảng và số lượng bản ghi */
SELECT
    s.name AS SchemaName,
    t.name AS TableName,
    SUM(p.rows) AS TotalRows
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name
ORDER BY t.name;
GO

/* 3. Cấu trúc cột của 5 bảng ứng dụng chính */
SELECT
    TABLE_NAME,
    ORDINAL_POSITION,
    COLUMN_NAME,
    DATA_TYPE,
    CHARACTER_MAXIMUM_LENGTH,
    IS_NULLABLE,
    COLUMN_DEFAULT
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = N'dbo'
  AND TABLE_NAME IN (N'Users', N'TrainingRuns', N'PredictionBatches', N'Predictions', N'UserFeedback')
ORDER BY TABLE_NAME, ORDINAL_POSITION;
GO

/* 4. Khóa chính và ràng buộc UNIQUE */
SELECT
    OBJECT_NAME(kc.parent_object_id) AS TableName,
    kc.name AS ConstraintName,
    kc.type_desc AS ConstraintType
FROM sys.key_constraints kc
WHERE OBJECT_SCHEMA_NAME(kc.parent_object_id) = N'dbo'
ORDER BY TableName, ConstraintName;
GO

/* 5. Khóa ngoại */
SELECT
    fk.name AS ForeignKeyName,
    OBJECT_NAME(fk.parent_object_id) AS ChildTable,
    COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS ChildColumn,
    OBJECT_NAME(fk.referenced_object_id) AS ParentTable,
    COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS ParentColumn
FROM sys.foreign_keys fk
JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
ORDER BY ChildTable, ForeignKeyName;
GO

/* 6. Chỉ mục (Non-heap) */
SELECT
    OBJECT_NAME(i.object_id) AS TableName,
    i.name AS IndexName,
    i.type_desc AS IndexType,
    i.is_unique AS IsUnique
FROM sys.indexes i
WHERE OBJECT_SCHEMA_NAME(i.object_id) = N'dbo'
  AND i.name IS NOT NULL
  AND OBJECT_NAME(i.object_id) IN (N'Users', N'TrainingRuns', N'PredictionBatches', N'Predictions', N'UserFeedback', N'SchemaMigrations')
ORDER BY TableName, IndexName;
GO

/* 7. CHECK constraints */
SELECT
    OBJECT_NAME(cc.parent_object_id) AS TableName,
    cc.name AS CheckName,
    cc.definition AS CheckDefinition
FROM sys.check_constraints cc
WHERE OBJECT_SCHEMA_NAME(cc.parent_object_id) = N'dbo'
ORDER BY TableName, CheckName;
GO

/* 8. Trạng thái Migration */
SELECT MigrationID, Description, CONVERT(VARCHAR(33), AppliedUtc, 127) AS AppliedUtc
FROM dbo.SchemaMigrations
ORDER BY AppliedUtc;
GO

/* 9. Kiểm tra quan hệ dữ liệu (mồ côi phải bằng 0) */
SELECT
    (SELECT COUNT(*) FROM dbo.Predictions p LEFT JOIN dbo.PredictionBatches b ON b.BatchID = p.BatchID WHERE b.BatchID IS NULL) AS OrphanPredictions,
    (SELECT COUNT(*) FROM dbo.PredictionBatches b LEFT JOIN dbo.Users u ON u.UserID = b.UserID WHERE b.UserID IS NOT NULL AND u.UserID IS NULL) AS OrphanBatchesUser,
    (SELECT COUNT(*) FROM dbo.UserFeedback f LEFT JOIN dbo.PredictionBatches b ON b.BatchID = f.BatchID WHERE f.BatchID IS NOT NULL AND b.BatchID IS NULL) AS OrphanFeedbackBatch,
    (SELECT COUNT(*) FROM dbo.UserFeedback f LEFT JOIN dbo.Predictions p ON p.PredictionID = f.PredictionID WHERE f.PredictionID IS NOT NULL AND p.PredictionID IS NULL) AS OrphanFeedbackPrediction,
    (SELECT COUNT(*) FROM dbo.UserFeedback f LEFT JOIN dbo.Users u ON u.UserID = f.UserID WHERE f.UserID IS NOT NULL AND u.UserID IS NULL) AS OrphanFeedbackUser;
GO
