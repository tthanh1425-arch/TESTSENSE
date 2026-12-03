IF DB_ID(N'HateXplainDB') IS NULL
BEGIN
    CREATE DATABASE [HateXplainDB];
END;

SELECT
    name,
    state_desc
FROM sys.databases
WHERE name IN ('HateXplainDB', 'TextSenseDB');