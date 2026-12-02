/* ============================================================================
   TextSense – 00_create_database.sql
   Tạo database HateXplainDB nếu chưa tồn tại.
   - Không ghi đè database hiện có.
   - Tuyệt đối không tác động đến database cũ TextSenseDB.
   ============================================================================ */
USE [master];
GO

IF DB_ID(N'HateXplainDB') IS NULL
BEGIN
    CREATE DATABASE [HateXplainDB];
    PRINT N'Đã tạo mới database HateXplainDB.';
END
ELSE
BEGIN
    PRINT N'Database HateXplainDB đã tồn tại — giữ nguyên dữ liệu hiện có.';
END;
GO

SELECT
    name AS DatabaseName,
    state_desc AS StateDesc,
    recovery_model_desc AS RecoveryModel,
    create_date AS CreatedDate
FROM sys.databases
WHERE name = N'HateXplainDB';
GO
