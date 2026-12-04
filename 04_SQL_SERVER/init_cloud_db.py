"""Opt-in SQL Server schema initializer for fresh cloud instances (e.g. Railway).

Reads TEXTSENSE_SQLSERVER_CONNECTION_STRING, ensures HateXplainDB exists, and
executes 00_create_database.sql -> 03_migrate_schema.sql idempotently.
Never touches TextSenseDB and never logs passwords or connection strings.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

SQL_DIR = Path(__file__).resolve().parent
SQL_FILES = (
    '00_create_database.sql',
    '01_create_tables.sql',
    '02_constraints_indexes.sql',
    '03_migrate_schema.sql',
)


def _replace_database(conn_str: str, target_db: str) -> str:
    if re.search(r'(?i)\b(?:DATABASE|Initial Catalog)\s*=\s*[^;]*', conn_str):
        return re.sub(
            r'(?i)\b(DATABASE|Initial Catalog)\s*=\s*[^;]*',
            rf'\1={target_db}',
            conn_str,
        )
    sep = '' if conn_str.endswith(';') else ';'
    return f'{conn_str}{sep}DATABASE={target_db};'


def _split_go_batches(sql_text: str) -> list[str]:
    batches = re.split(r'(?im)^\s*GO\s*(?:--.*)?$', sql_text)
    return [b.strip() for b in batches if b.strip()]


def _sanitize(err: Exception) -> str:
    return re.sub(r'(?i)(PWD|Password|UID|User ID)=[^;]*', r'\1=***', str(err))[:260]


def init_cloud_db(max_retries: int = 8, delay_seconds: float = 4.0) -> int:
    conn_str = os.environ.get('TEXTSENSE_SQLSERVER_CONNECTION_STRING', '').strip()
    if not conn_str:
        print('[init_cloud_db] TEXTSENSE_SQLSERVER_CONNECTION_STRING is not set; skipping.')
        return 0
    if re.search(r'(?i)\b(?:DATABASE|Initial Catalog)\s*=\s*TextSenseDB\b', conn_str):
        print('[init_cloud_db] Refusing to initialize legacy TextSenseDB.', file=sys.stderr)
        return 1

    import pyodbc

    master_conn_str = _replace_database(conn_str, 'master')
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            with pyodbc.connect(master_conn_str, autocommit=True, timeout=10) as conn:
                cursor = conn.cursor()
                for batch in _split_go_batches((SQL_DIR / SQL_FILES[0]).read_text(encoding='utf-8')):
                    cursor.execute(batch)
            last_err = None
            break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            print(f'[init_cloud_db] Waiting for SQL Server ({attempt}/{max_retries}): {_sanitize(exc)}')
            if attempt < max_retries:
                time.sleep(delay_seconds)
    if last_err is not None:
        print(f'[init_cloud_db] Could not initialize HateXplainDB: {_sanitize(last_err)}', file=sys.stderr)
        return 1

    db_conn_str = _replace_database(conn_str, 'HateXplainDB')
    with pyodbc.connect(db_conn_str, autocommit=True, timeout=15) as conn:
        cursor = conn.cursor()
        for fname in SQL_FILES[1:]:
            path = SQL_DIR / fname
            if not path.is_file():
                continue
            for batch in _split_go_batches(path.read_text(encoding='utf-8')):
                cursor.execute(batch)
            print(f'[init_cloud_db] Applied {fname}')
    print('[init_cloud_db] HateXplainDB schema is ready.')
    return 0


if __name__ == '__main__':
    raise SystemExit(init_cloud_db())
