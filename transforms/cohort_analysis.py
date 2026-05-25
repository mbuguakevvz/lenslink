import duckdb
import pandas as pd
from pathlib import Path

DB_PATH = "data/lenslink.duckdb"
OUT_DIR = Path("data/processed")
OUT_DIR.mkdir(exist_ok=True)

con = duckdb.connect(DB_PATH)
print("🦆 Connected to DuckDB\n")

# ═══════════════════════════════════════════════════════════
# 1. RETENTION CURVE — overall across all programs
# ═══════════════════════════════════════════════════════════
retention = con.execute("""
    SELECT
        weeks_since_enrollment,
        COUNT(DISTINCT beneficiary_id)                          AS cohort_size,
        SUM(CASE WHEN still_wearing THEN 1 ELSE 0 END)         AS retained,
        ROUND(
            100.0 * SUM(CASE WHEN still_wearing THEN 1 ELSE 0 END)
            / COUNT(DISTINCT beneficiary_id), 2
        )                                                        AS retention_pct
    FROM staging.stg_followup_surveys
    GROUP BY weeks_since_enrollment
    ORDER BY weeks_since_enrollment
""").fetchdf()

print("📈 Overall Retention Curve:")
print(retention.to_string(index=False))
retention.to_csv(OUT_DIR / "retention_curve.csv", index=False)

# ═══════════════════════════════════════════════════════════
# 2. RETENTION BY PROGRAM
# ═══════════════════════════════════════════════════════════
retention_program = con.execute("""
    SELECT
        b.program_name,
        f.weeks_since_enrollment,
        COUNT(DISTINCT f.beneficiary_id)                        AS cohort_size,
        SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)       AS retained,
        ROUND(
            100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
            / COUNT(DISTINCT f.beneficiary_id), 2
        )                                                        AS retention_pct
    FROM staging.stg_followup_surveys f
    JOIN staging.stg_beneficiaries b
        ON f.beneficiary_id = b.beneficiary_id
    GROUP BY b.program_name, f.weeks_since_enrollment
    ORDER BY b.program_name, f.weeks_since_enrollment
""").fetchdf()

print("\n📈 Retention by Program:")
print(retention_program.to_string(index=False))
retention_program.to_csv(OUT_DIR / "retention_by_program.csv", index=False)

# ═══════════════════════════════════════════════════════════
# 3. RETENTION BY AGE GROUP
# ═══════════════════════════════════════════════════════════
retention_age = con.execute("""
    SELECT
        b.age_group,
        f.weeks_since_enrollment,
        COUNT(DISTINCT f.beneficiary_id)                        AS cohort_size,
        SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)       AS retained,
        ROUND(
            100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
            / COUNT(DISTINCT f.beneficiary_id), 2
        )                                                        AS retention_pct
    FROM staging.stg_followup_surveys f
    JOIN staging.stg_beneficiaries b
        ON f.beneficiary_id = b.beneficiary_id
    GROUP BY b.age_group, f.weeks_since_enrollment
    ORDER BY b.age_group, f.weeks_since_enrollment
""").fetchdf()

print("\n📈 Retention by Age Group:")
print(retention_age.to_string(index=False))
retention_age.to_csv(OUT_DIR / "retention_by_age.csv", index=False)

# ═══════════════════════════════════════════════════════════
# 4. DROPOUT RISK PROFILE
# ═══════════════════════════════════════════════════════════
dropout_profile = con.execute("""
    SELECT
        b.program_name,
        b.age_group,
        b.gender,
        b.glasses_type,
        f.dropout_reason,
        f.weeks_since_enrollment                                AS dropout_week,
        COUNT(*)                                                AS cases
    FROM staging.stg_followup_surveys f
    JOIN staging.stg_beneficiaries b
        ON f.beneficiary_id = b.beneficiary_id
    WHERE f.still_wearing = FALSE
      AND f.dropout_reason != 'N/A'
    GROUP BY
        b.program_name, b.age_group, b.gender,
        b.glasses_type, f.dropout_reason,
        f.weeks_since_enrollment
    ORDER BY cases DESC
""").fetchdf()

print("\n⚠️  Top Dropout Risk Profiles:")
print(dropout_profile.head(10).to_string(index=False))
dropout_profile.to_csv(OUT_DIR / "dropout_profiles.csv", index=False)

# ═══════════════════════════════════════════════════════════
# 5. PROGRAM HEALTH SCORECARD
# ═══════════════════════════════════════════════════════════
scorecard = con.execute("""
    WITH base AS (
        SELECT
            b.program_name,
            b.county,
            COUNT(DISTINCT b.beneficiary_id)                    AS total_enrolled,
            COUNT(DISTINCT f.beneficiary_id)                    AS total_surveyed,
            ROUND(
                100.0 * COUNT(DISTINCT f.beneficiary_id)
                / COUNT(DISTINCT b.beneficiary_id), 2
            )                                                    AS survey_coverage_pct,
            ROUND(AVG(
                CASE WHEN f.still_wearing THEN 1.0 ELSE 0.0 END
            ) * 100, 2)                                          AS avg_adherence_pct,
            SUM(CASE WHEN NOT f.still_wearing
                AND f.dropout_reason != 'N/A' THEN 1 ELSE 0 END) AS total_dropouts
        FROM staging.stg_beneficiaries b
        LEFT JOIN staging.stg_followup_surveys f
            ON b.beneficiary_id = f.beneficiary_id
        GROUP BY b.program_name, b.county
    )
    SELECT *,
        CASE
            WHEN avg_adherence_pct >= 80 THEN '🟢 Healthy'
            WHEN avg_adherence_pct >= 60 THEN '🟡 At Risk'
            ELSE '🔴 Critical'
        END AS program_status
    FROM base
    ORDER BY avg_adherence_pct DESC
""").fetchdf()

print("\n🏥 Program Health Scorecard:")
print(scorecard.to_string(index=False))
scorecard.to_csv(OUT_DIR / "program_scorecard.csv", index=False)

con.close()
print("\n✅ All cohort analysis files saved to data/processed/")
print("🎉 Phase 4 complete.")