import duckdb
import pandas as pd
import numpy as np
from faker import Faker
import random
from datetime import timedelta

fake = Faker()
random.seed(42)
np.random.seed(42)

N_BENEFICIARIES = 500
PROGRAMS  = ["Nairobi Vision Drive", "Kisumu Sight Camp", "Meru Outreach", "Nakuru EyeCare"]
COUNTIES  = ["Nairobi", "Kisumu", "Meru", "Nakuru"]
AGE_GROUPS    = ["5-12", "13-17", "18-35", "36-60", "60+"]
GLASSES_TYPES = ["Reading", "Distance", "Bifocal", "Children"]
DROPOUT_REASONS = ["Lost glasses", "Broke glasses", "Discomfort",
                   "Social stigma", "No longer needed", "Unknown"]
SENTIMENT_TEXTS = {
    "positive": [
        "I can now read the bible clearly, thank you so much",
        "My child is doing better in school since getting glasses",
        "The glasses fit well and I wear them every day",
        "Very comfortable, I forget I am wearing them",
        "My eyesight has improved greatly, I am grateful",
    ],
    "negative": [
        "The glasses broke after two weeks, very disappointed",
        "Children at school laugh at me when I wear them",
        "They give me headaches, I stopped wearing them",
        "The frame is too tight and hurts my ears",
        "I lost them and cannot afford to replace",
    ],
    "neutral": [
        "I wear them sometimes when reading",
        "They are okay, not sure if they help much",
        "I have not had time to use them regularly",
        "Still getting used to wearing glasses",
        "My vision seems the same with or without",
    ]
}

def generate_all():
    # Beneficiaries
    beneficiaries = []
    for i in range(N_BENEFICIARIES):
        program = random.choice(PROGRAMS)
        county  = COUNTIES[PROGRAMS.index(program)]
        enroll_date = fake.date_between(start_date="-18m", end_date="-3m")
        beneficiaries.append({
            "beneficiary_id" : f"BEN{str(i+1).zfill(4)}",
            "name"           : fake.name(),
            "age_group"      : random.choice(AGE_GROUPS),
            "gender"         : random.choice(["Male", "Female"]),
            "county"         : county,
            "program_name"   : program,
            "glasses_type"   : random.choice(GLASSES_TYPES),
            "enrollment_date": enroll_date,
        })
    ben_df = pd.DataFrame(beneficiaries)

    # Follow-up surveys
    surveys = []
    for _, ben in ben_df.iterrows():
        enroll     = pd.to_datetime(ben["enrollment_date"])
        num_followups = random.randint(1, 3)
        still_using   = True
        for week in [4, 12, 24]:
            if not still_using or num_followups == 0:
                break
            dropout = random.random() < 0.25
            surveys.append({
                "survey_id"            : f"SUR{len(surveys)+1:05d}",
                "beneficiary_id"       : ben["beneficiary_id"],
                "survey_date"          : (enroll + timedelta(weeks=week)).date(),
                "weeks_since_enrollment": week,
                "still_wearing"        : not dropout,
                "wearing_frequency"    : random.choice(
                    ["Daily","Often","Sometimes","Rarely","Never"]
                ) if not dropout else "Never",
                "dropout_reason"       : random.choice(DROPOUT_REASONS) if dropout else "N/A",
                "glasses_condition"    : random.choice(["Good","Damaged","Lost"]),
            })
            num_followups -= 1
            if dropout:
                still_using = False
    sur_df = pd.DataFrame(surveys)

    # Sentiment
    sentiment = []
    for _, ben in ben_df.iterrows():
        label = random.choices(
            ["positive","negative","neutral"], weights=[0.55,0.25,0.20]
        )[0]
        sentiment.append({
            "feedback_id"    : f"FB{len(sentiment)+1:04d}",
            "beneficiary_id" : ben["beneficiary_id"],
            "feedback_date"  : fake.date_between(start_date="-12m", end_date="today"),
            "feedback_text"  : random.choice(SENTIMENT_TEXTS[label]),
            "true_sentiment" : label,
        })
    sent_df = pd.DataFrame(sentiment)

    return ben_df, sur_df, sent_df


def build_db():
    """Build full in-memory DuckDB and return connection."""
    con = duckdb.connect(":memory:")
    ben_df, sur_df, sent_df = generate_all()

    # Raw schema
    con.execute("CREATE SCHEMA raw")
    con.execute("CREATE TABLE raw.beneficiaries      AS SELECT * FROM ben_df")
    con.execute("CREATE TABLE raw.followup_surveys   AS SELECT * FROM sur_df")
    con.execute("CREATE TABLE raw.sentiment_feedback AS SELECT * FROM sent_df")

    # Staging
    con.execute("CREATE SCHEMA staging")
    con.execute("""
        CREATE TABLE staging.stg_beneficiaries AS
        SELECT beneficiary_id, TRIM(name) AS full_name, age_group, gender,
               county, program_name, glasses_type,
               CAST(enrollment_date AS DATE) AS enrollment_date
        FROM raw.beneficiaries
    """)
    con.execute("""
        CREATE TABLE staging.stg_followup_surveys AS
        SELECT survey_id, beneficiary_id,
               CAST(survey_date AS DATE) AS survey_date,
               weeks_since_enrollment,
               CAST(still_wearing AS BOOLEAN) AS still_wearing,
               wearing_frequency,
               COALESCE(dropout_reason, 'N/A') AS dropout_reason,
               glasses_condition
        FROM raw.followup_surveys
    """)
    con.execute("""
        CREATE TABLE staging.stg_sentiment AS
        SELECT feedback_id, beneficiary_id,
               CAST(feedback_date AS DATE) AS feedback_date,
               TRIM(feedback_text) AS feedback_text,
               true_sentiment
        FROM raw.sentiment_feedback
    """)

    # Mart
    con.execute("CREATE SCHEMA mart")
    con.execute("""
        CREATE TABLE mart.adherence_by_program AS
        SELECT b.program_name, b.county,
               f.weeks_since_enrollment,
               COUNT(DISTINCT f.beneficiary_id) AS total_surveyed,
               SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END) AS still_wearing,
               ROUND(100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
                   / COUNT(DISTINCT f.beneficiary_id), 2) AS adherence_rate_pct
        FROM staging.stg_followup_surveys f
        JOIN staging.stg_beneficiaries b ON f.beneficiary_id = b.beneficiary_id
        GROUP BY b.program_name, b.county, f.weeks_since_enrollment
    """)
    con.execute("""
        CREATE TABLE mart.beneficiary_summary AS
        SELECT b.beneficiary_id, b.full_name, b.program_name, b.county,
               b.age_group, b.gender, b.glasses_type, b.enrollment_date,
               COUNT(f.survey_id) AS total_surveys,
               MAX(CASE WHEN f.still_wearing THEN 1 ELSE 0 END) AS ever_wearing,
               COALESCE(MIN(CASE WHEN NOT f.still_wearing
                   THEN f.dropout_reason END), 'Active') AS dropout_reason
        FROM staging.stg_beneficiaries b
        LEFT JOIN staging.stg_followup_surveys f ON b.beneficiary_id = f.beneficiary_id
        GROUP BY b.beneficiary_id, b.full_name, b.program_name, b.county,
                 b.age_group, b.gender, b.glasses_type, b.enrollment_date
    """)

    # Sentiment scoring
    from textblob import TextBlob
    from collections import Counter

    THEME_KEYWORDS = {
        "stigma"     : ["laugh","tease","stigma","embarrass","mock"],
        "comfort"    : ["hurt","tight","headache","pain","discomfort","uncomfortable"],
        "loss"       : ["lost","lose","missing","gone"],
        "breakage"   : ["broke","broken","crack","snap","damaged"],
        "gratitude"  : ["thank","grateful","appreciate","blessed","happy"],
        "improvement": ["better","improve","clear","see well","read well"],
    }

    def score(text):
        blob   = TextBlob(str(text))
        pol    = round(blob.sentiment.polarity, 4)
        themes = [t for t, kws in THEME_KEYWORDS.items()
                  if any(k in str(text).lower() for k in kws)]
        label  = "positive" if pol > 0.1 else ("negative" if pol < -0.1 else "neutral")
        return pol, label, ", ".join(themes) if themes else "none"

    sent_df = con.execute("""
        SELECT s.*, b.program_name, b.county, b.age_group, b.gender
        FROM staging.stg_sentiment s
        JOIN staging.stg_beneficiaries b ON s.beneficiary_id = b.beneficiary_id
    """).fetchdf()

    scored = sent_df["feedback_text"].apply(
        lambda t: pd.Series(score(t), index=["polarity","predicted_sentiment","themes"])
    )
    sent_df = pd.concat([sent_df, scored], axis=1)
    con.execute("CREATE TABLE mart.sentiment_scored AS SELECT * FROM sent_df")

    return con