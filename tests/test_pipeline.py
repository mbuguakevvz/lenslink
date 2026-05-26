# -*- coding: utf-8 -*-
"""
LensLink Pipeline Unit Tests
Run with: pytest tests/ -v
"""

import sys
import pytest
import pandas as pd
import duckdb
from pathlib import Path

# ── Project root on path ──────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / "data" / "lenslink.duckdb"

# ═══════════════════════════════════════════════════════════
# FIXTURES
# ═══════════════════════════════════════════════════════════
@pytest.fixture(scope="session")
def con():
    """Single DuckDB connection shared across all tests."""
    assert DB_PATH.exists(), f"Database not found at {DB_PATH}"
    conn = duckdb.connect(str(DB_PATH), read_only=True)
    yield conn
    conn.close()

@pytest.fixture(scope="session")
def raw_beneficiaries(con):
    return con.execute("SELECT * FROM raw.beneficiaries").fetchdf()

@pytest.fixture(scope="session")
def raw_surveys(con):
    return con.execute("SELECT * FROM raw.followup_surveys").fetchdf()

@pytest.fixture(scope="session")
def raw_sentiment(con):
    return con.execute("SELECT * FROM raw.sentiment_feedback").fetchdf()

@pytest.fixture(scope="session")
def mart_adherence(con):
    return con.execute("SELECT * FROM mart.adherence_by_program").fetchdf()

@pytest.fixture(scope="session")
def mart_dropout(con):
    return con.execute("SELECT * FROM mart.dropout_analysis").fetchdf()

@pytest.fixture(scope="session")
def mart_beneficiary(con):
    return con.execute("SELECT * FROM mart.beneficiary_summary").fetchdf()

@pytest.fixture(scope="session")
def mart_sentiment(con):
    return con.execute("SELECT * FROM mart.sentiment_scored").fetchdf()

# ═══════════════════════════════════════════════════════════
# RAW DATA TESTS
# ═══════════════════════════════════════════════════════════
class TestRawData:

    def test_beneficiaries_row_count(self, raw_beneficiaries):
        """Should have exactly 500 beneficiaries."""
        assert len(raw_beneficiaries) == 500

    def test_surveys_row_count(self, raw_surveys):
        """Should have at least 400 survey records."""
        assert len(raw_surveys) >= 400

    def test_sentiment_row_count(self, raw_sentiment):
        """Should have exactly 500 sentiment records."""
        assert len(raw_sentiment) == 500

    def test_beneficiaries_no_null_ids(self, raw_beneficiaries):
        """Beneficiary IDs must never be null."""
        assert raw_beneficiaries["beneficiary_id"].isnull().sum() == 0

    def test_beneficiaries_unique_ids(self, raw_beneficiaries):
        """Beneficiary IDs must be unique."""
        assert raw_beneficiaries["beneficiary_id"].nunique() == len(raw_beneficiaries)

    def test_beneficiaries_valid_programs(self, raw_beneficiaries):
        """All programs must be from the expected list."""
        valid_programs = {
            "Nairobi Vision Drive",
            "Kisumu Sight Camp",
            "Meru Outreach",
            "Nakuru EyeCare"
        }
        actual = set(raw_beneficiaries["program_name"].unique())
        assert actual == valid_programs

    def test_beneficiaries_valid_gender(self, raw_beneficiaries):
        """Gender must only be Male or Female."""
        valid = {"Male", "Female"}
        actual = set(raw_beneficiaries["gender"].unique())
        assert actual.issubset(valid)

    def test_surveys_valid_weeks(self, raw_surveys):
        """Survey weeks must only be 4, 12 or 24."""
        valid_weeks = {4, 12, 24}
        actual = set(raw_surveys["weeks_since_enrollment"].unique())
        assert actual.issubset(valid_weeks)

    def test_sentiment_valid_labels(self, raw_sentiment):
        """Sentiment labels must be positive, negative or neutral."""
        valid = {"positive", "negative", "neutral"}
        actual = set(raw_sentiment["true_sentiment"].unique())
        assert actual.issubset(valid)

# ═══════════════════════════════════════════════════════════
# MART TABLE TESTS
# ═══════════════════════════════════════════════════════════
class TestMartTables:

    def test_adherence_no_nulls(self, mart_adherence):
        """Adherence rate must never be null."""
        assert mart_adherence["adherence_rate_pct"].isnull().sum() == 0

    def test_adherence_rate_range(self, mart_adherence):
        """Adherence rate must be between 0 and 100."""
        assert mart_adherence["adherence_rate_pct"].between(0, 100).all()

    def test_adherence_all_programs_present(self, mart_adherence):
        """All 4 programs must appear in adherence table."""
        assert mart_adherence["program_name"].nunique() == 4

    def test_adherence_all_weeks_present(self, mart_adherence):
        """All 3 survey weeks must appear in adherence table."""
        assert set(mart_adherence["weeks_since_enrollment"].unique()) == {4, 12, 24}

    def test_dropout_positive_counts(self, mart_dropout):
        """All dropout counts must be positive."""
        assert (mart_dropout["dropout_count"] > 0).all()

    def test_dropout_valid_reasons(self, mart_dropout):
        """Dropout reasons must be from the expected list."""
        valid = {
            "Lost glasses", "Broke glasses", "Discomfort",
            "Social stigma", "No longer needed", "Unknown"
        }
        actual = set(mart_dropout["dropout_reason"].unique())
        assert actual.issubset(valid)

    def test_beneficiary_summary_row_count(self, mart_beneficiary):
        """Beneficiary summary must have exactly 500 rows."""
        assert len(mart_beneficiary) == 500

    def test_beneficiary_summary_unique_ids(self, mart_beneficiary):
        """Each beneficiary must appear exactly once."""
        assert mart_beneficiary["beneficiary_id"].nunique() == len(mart_beneficiary)

    def test_beneficiary_dropout_reason_not_null(self, mart_beneficiary):
        """Dropout reason must never be null (Active if still wearing)."""
        assert mart_beneficiary["dropout_reason"].isnull().sum() == 0

# ═══════════════════════════════════════════════════════════
# SENTIMENT PIPELINE TESTS
# ═══════════════════════════════════════════════════════════
class TestSentimentPipeline:

    def test_sentiment_scored_row_count(self, mart_sentiment):
        """Scored sentiment must have 500 rows."""
        assert len(mart_sentiment) == 500

    def test_sentiment_polarity_range(self, mart_sentiment):
        """Polarity must be between -1 and 1."""
        assert mart_sentiment["polarity"].between(-1, 1).all()

    def test_sentiment_predicted_labels(self, mart_sentiment):
        """Predicted labels must be positive, negative or neutral."""
        valid = {"positive", "negative", "neutral"}
        actual = set(mart_sentiment["predicted_sentiment"].unique())
        assert actual.issubset(valid)

    def test_sentiment_accuracy_above_threshold(self, mart_sentiment):
        """Model accuracy must be above 70%."""
        correct  = (mart_sentiment["predicted_sentiment"] ==
                    mart_sentiment["true_sentiment"]).sum()
        accuracy = correct / len(mart_sentiment)
        assert accuracy >= 0.70, f"Accuracy {accuracy:.2%} is below 70% threshold"

    def test_themes_column_exists(self, mart_sentiment):
        """Themes column must exist in scored sentiment."""
        assert "themes" in mart_sentiment.columns

    def test_no_null_feedback_text(self, mart_sentiment):
        """Feedback text must never be null."""
        assert mart_sentiment["feedback_text"].isnull().sum() == 0

# ═══════════════════════════════════════════════════════════
# DATABASE SCHEMA TESTS
# ═══════════════════════════════════════════════════════════
class TestDatabaseSchema:

    def test_all_raw_tables_exist(self, con):
        """All 3 raw tables must exist."""
        tables = con.execute("""
            SELECT table_name FROM duckdb_tables()
            WHERE schema_name = 'raw'
        """).fetchdf()["table_name"].tolist()
        for expected in ["beneficiaries", "followup_surveys", "sentiment_feedback"]:
            assert expected in tables, f"Missing raw table: {expected}"

    def test_all_staging_tables_exist(self, con):
        """All 3 staging views must exist."""
        tables = con.execute("""
            SELECT table_name FROM duckdb_tables()
            WHERE schema_name = 'staging'
        """).fetchdf()["table_name"].tolist()
        for expected in ["stg_beneficiaries", "stg_followup_surveys", "stg_sentiment"]:
            assert expected in tables, f"Missing staging table: {expected}"

    def test_all_mart_tables_exist(self, con):
        """All mart tables must exist."""
        tables = con.execute("""
            SELECT table_name FROM duckdb_tables()
            WHERE schema_name = 'mart'
        """).fetchdf()["table_name"].tolist()
        for expected in [
            "adherence_by_program", "dropout_analysis",
            "beneficiary_summary", "sentiment_scored"
        ]:
            assert expected in tables, f"Missing mart table: {expected}"

    def test_ingestion_log_has_entries(self, con):
        """Ingestion log must have at least one entry."""
        count = con.execute(
            "SELECT COUNT(*) FROM raw.ingestion_log"
        ).fetchone()[0]
        assert count >= 1

    def test_ingestion_log_status_success(self, con):
        """All ingestion log entries must show SUCCESS."""
        result = con.execute("""
            SELECT COUNT(*) FROM raw.ingestion_log
            WHERE status != 'SUCCESS'
        """).fetchone()[0]
        assert result == 0, f"{result} failed ingestion entries found"