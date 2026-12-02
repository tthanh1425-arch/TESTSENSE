/* ============================================================================
   TextSense – 05_backup_restore.sql
   Mẫu sao lưu (BACKUP) và khôi phục (RESTORE) cho HateXplainDB.
   - Đường dẫn backup đã xác minh từ SERVERPROPERTY('InstanceDefaultBackupPath'):
     C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\
   - HateXplainDB đang dùng Recovery Model = FULL nên hỗ trợ cả BACKUP LOG.
   - CẢNH BÁO: Khối RESTORE được chú thích sẵn để tránh ghi đè nhầm dữ liệu.
   ============================================================================ */
USE [master];
GO

/* ---------- 1. FULL BACKUP ---------- */
BACKUP DATABASE [HateXplainDB]
TO DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\HateXplainDB_Full.bak'
WITH
    FORMAT,
    INIT,
    COMPRESSION,
    CHECKSUM,
    NAME = N'HateXplainDB - Full Database Backup',
    STATS = 10;
GO

/* ---------- 2. TRANSACTION LOG BACKUP (chỉ dùng khi Recovery Model = FULL) ---------- */
BACKUP LOG [HateXplainDB]
TO DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\HateXplainDB_Log.trn'
WITH
    INIT,
    COMPRESSION,
    CHECKSUM,
    NAME = N'HateXplainDB - Transaction Log Backup',
    STATS = 10;
GO

/* ---------- 3. KIỂM TRA TÍNH TOÀN VẸN FILE BACKUP ---------- */
RESTORE VERIFYONLY
FROM DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\HateXplainDB_Full.bak'
WITH CHECKSUM;
GO

/* ---------- 4. MẪU KHÔI PHỤC (CHỈ BỎ CHÚ THÍCH KHI THỰC SỰ MUỐN KHÔI PHỤC) ----------
   Khuyến nghị khôi phục sang database mới (HateXplainDB_Restored) để kiểm tra trước,
   không ghi đè trực tiếp HateXplainDB đang chạy trừ khi đã sao lưu.

-- Khôi phục bản FULL (NORECOVERY để tiếp tục áp dụng LOG nếu cần):
ALTER DATABASE [HateXplainDB] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
RESTORE DATABASE [HateXplainDB]
FROM DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\HateXplainDB_Full.bak'
WITH REPLACE, NORECOVERY, STATS = 10;

RESTORE LOG [HateXplainDB]
FROM DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\HateXplainDB_Log.trn'
WITH RECOVERY, STATS = 10;

ALTER DATABASE [HateXplainDB] SET MULTI_USER;
*/
