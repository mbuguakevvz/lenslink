# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

import duckdb
import pandas as pd
from pathlib import Path
from datetime import datetime

# -- Paths ─────────────────────────────────────────────────
DB_PATH = "data/lenslink.duckdb"
RAW_DIR = Path("data/raw")

# -- Connect ───────────────────────────────────────────────
con = duckdb.connect(DB_PATH)
print(f"Connected to DuckDB -> {DB_PATH}")

# -- Create raw schema ─────────────────────────────────────
con.execute("CREATE SCHEMA IF NOT EXISTS raw")

# -- Helper: load CSV -> DuckDB ────────────────────────────
def ingest_table(csv_filename, table_name):
    filepath = RAW_DIR / csv_filename
    df = pd.read_csv(filepath)

    con.execute(f"DROP TABLE IF EXISTS raw.{table_name}")
    con.execute(f"CREATE TABLE raw.{table_name} AS SELECT * FROM df")

    count = con.execute(f"SELECT COUNT(*) FROM raw.{table_name}").fetchone()[0]
    print(f"  [OK] raw.{table_name:<25} -> {count} rows loaded")

# -- Ingest all tables ─────────────────────────────────────
print("\nIngesting raw tables...")
ingest_table("beneficiaries.csv",      "beneficiaries")
ingest_table("followup_surveys.csv",   "followup_surveys")
ingest_table("sentiment_feedback.csv", "sentiment_feedback")

# -- Log ingestion run ─────────────────────────────────────
con.execute("""
    CREATE TABLE IF NOT EXISTS raw.ingestion_log (
        run_at        TIMESTAMP,
        tables_loaded INTEGER,
        status        VARCHAR
    )
""")
con.execute("""
    INSERT INTO raw.ingestion_log VALUES (?, ?, ?)
""", [datetime.utcnow(), 3, "SUCCESS"])

print("\nIngestion log entry recorded")

# -- Verify ────────────────────────────────────────────────
print("\nSchema summary:")
result = con.execute("""
    SELECT schema_name, table_name
    FROM duckdb_tables()
    WHERE schema_name = 'raw'
    ORDER BY table_name
""").fetchdf()
print(result.to_string(index=False))

con.close()
print("\nIngestion complete. Database saved to data/lenslink.duckdb")