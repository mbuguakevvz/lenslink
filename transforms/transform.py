import duckdb

DB_PATH = "data/lenslink.duckdb"
con = duckdb.connect(DB_PATH)
print("🦆 Connected to DuckDB\n")

# ── Schemas ───────────────────────────────────────────────
con.execute("CREATE SCHEMA IF NOT EXISTS staging")
con.execute("CREATE SCHEMA IF NOT EXISTS mart")

# ═══════════════════════════════════════════════════════════
# STAGING LAYER — clean & cast raw tables
# ═══════════════════════════════════════════════════════════

# ── stg_beneficiaries ─────────────────────────────────────
con.execute("DROP TABLE IF EXISTS staging.stg_beneficiaries")
con.execute("""
    CREATE TABLE staging.stg_beneficiaries AS
    SELECT
        beneficiary_id,
        TRIM(name)                          AS full_name,
        age_group,
        gender,
        county,
        program_name,
        glasses_type,
        CAST(enrollment_date AS DATE)       AS enrollment_date,
        YEAR(CAST(enrollment_date AS DATE)) AS enrollment_year,
        MONTH(CAST(enrollment_date AS DATE))AS enrollment_month
    FROM raw.beneficiaries
""")
print("✅ staging.stg_beneficiaries")

# ── stg_followup_surveys ──────────────────────────────────
con.execute("DROP TABLE IF EXISTS staging.stg_followup_surveys")
con.execute("""
    CREATE TABLE staging.stg_followup_surveys AS
    SELECT
        survey_id,
        beneficiary_id,
        CAST(survey_date AS DATE)           AS survey_date,
        weeks_since_enrollment,
        CAST(still_wearing AS BOOLEAN)      AS still_wearing,
        wearing_frequency,
        COALESCE(dropout_reason, 'N/A')     AS dropout_reason,
        glasses_condition
    FROM raw.followup_surveys
""")
print("✅ staging.stg_followup_surveys")

# ── stg_sentiment ─────────────────────────────────────────
con.execute("DROP TABLE IF EXISTS staging.stg_sentiment")
con.execute("""
    CREATE TABLE staging.stg_sentiment AS
    SELECT
        feedback_id,
        beneficiary_id,
        CAST(feedback_date AS DATE)         AS feedback_date,
        TRIM(feedback_text)                 AS feedback_text,
        true_sentiment
    FROM raw.sentiment_feedback
""")
print("✅ staging.stg_sentiment\n")

# ═══════════════════════════════════════════════════════════
# MART LAYER — business-ready analytics tables
# ═══════════════════════════════════════════════════════════

# ── mart: adherence by program ────────────────────────────
con.execute("DROP TABLE IF EXISTS mart.adherence_by_program")
con.execute("""
    CREATE TABLE mart.adherence_by_program AS
    SELECT
        b.program_name,
        b.county,
        f.weeks_since_enrollment,
        COUNT(DISTINCT f.beneficiary_id)                        AS total_surveyed,
        SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)       AS still_wearing,
        ROUND(
            100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
            / COUNT(DISTINCT f.beneficiary_id), 2
        )                                                        AS adherence_rate_pct
    FROM staging.stg_followup_surveys f
    JOIN staging.stg_beneficiaries b
        ON f.beneficiary_id = b.beneficiary_id
    GROUP BY b.program_name, b.county, f.weeks_since_enrollment
    ORDER BY b.program_name, f.weeks_since_enrollment
""")
print("✅ mart.adherence_by_program")

# ── mart: dropout analysis ────────────────────────────────
con.execute("DROP TABLE IF EXISTS mart.dropout_analysis")
con.execute("""
    CREATE TABLE mart.dropout_analysis AS
    SELECT
        b.program_name,
        b.age_group,
        b.gender,
        f.dropout_reason,
        f.weeks_since_enrollment                                AS dropout_week,
        COUNT(*)                                                AS dropout_count
    FROM staging.stg_followup_surveys f
    JOIN staging.stg_beneficiaries b
        ON f.beneficiary_id = b.beneficiary_id
    WHERE f.still_wearing = FALSE
      AND f.dropout_reason != 'N/A'
    GROUP BY b.program_name, b.age_group, b.gender,
             f.dropout_reason, f.weeks_since_enrollment
    ORDER BY dropout_count DESC
""")
print("✅ mart.dropout_analysis")

# ── mart: beneficiary summary ─────────────────────────────
con.execute("DROP TABLE IF EXISTS mart.beneficiary_summary")
con.execute("""
    CREATE TABLE mart.beneficiary_summary AS
    SELECT
        b.beneficiary_id,
        b.full_name,
        b.program_name,
        b.county,
        b.age_group,
        b.gender,
        b.glasses_type,
        b.enrollment_date,
        COUNT(f.survey_id)                                      AS total_surveys,
        MAX(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)       AS ever_wearing,
        MIN(CASE WHEN NOT f.still_wearing
            THEN f.weeks_since_enrollment END)                  AS dropout_week,
        COALESCE(
            MIN(CASE WHEN NOT f.still_wearing
                THEN f.dropout_reason END), 'Active'
        )                                                        AS dropout_reason
    FROM staging.stg_beneficiaries b
    LEFT JOIN staging.stg_followup_surveys f
        ON b.beneficiary_id = f.beneficiary_id
    GROUP BY
        b.beneficiary_id, b.full_name, b.program_name,
        b.county, b.age_group, b.gender,
        b.glasses_type, b.enrollment_date
""")
print("✅ mart.beneficiary_summary")

# ── mart: sentiment summary ───────────────────────────────
con.execute("DROP TABLE IF EXISTS mart.sentiment_summary")
con.execute("""
    CREATE TABLE mart.sentiment_summary AS
    SELECT
        b.program_name,
        b.county,
        s.true_sentiment                                        AS sentiment,
        COUNT(*)                                                AS feedback_count,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER
            (PARTITION BY b.program_name), 2)                  AS sentiment_pct
    FROM staging.stg_sentiment s
    JOIN staging.stg_beneficiaries b
        ON s.beneficiary_id = b.beneficiary_id
    GROUP BY b.program_name, b.county, s.true_sentiment
    ORDER BY b.program_name, feedback_count DESC
""")
print("✅ mart.sentiment_summary\n")

# ── Final summary ─────────────────────────────────────────
print("📊 Sample — Adherence by Program:")
print(con.execute("""
    SELECT program_name, weeks_since_enrollment,
           total_surveyed, still_wearing, adherence_rate_pct
    FROM mart.adherence_by_program
    LIMIT 8
""").fetchdf().to_string(index=False))

print("\n📊 Sample — Top Dropout Reasons:")
print(con.execute("""
    SELECT dropout_reason, SUM(dropout_count) AS total
    FROM mart.dropout_analysis
    GROUP BY dropout_reason
    ORDER BY total DESC
""").fetchdf().to_string(index=False))

con.close()
print("\n🎉 Transformations complete.")