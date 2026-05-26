import pandas as pd
import numpy as np
from faker import Faker
import random
from datetime import timedelta
import os

fake = Faker()
random.seed(42)
np.random.seed(42)

# ── Config ────────────────────────────────────────────────
N_BENEFICIARIES = 500
PROGRAMS = ["Nairobi Vision Drive", "Kisumu Sight Camp", "Meru Outreach", "Nakuru EyeCare"]
COUNTIES = ["Nairobi", "Kisumu", "Meru", "Nakuru"]
AGE_GROUPS = ["5-12", "13-17", "18-35", "36-60", "60+"]
GLASSES_TYPES = ["Reading", "Distance", "Bifocal", "Children"]
DROPOUT_REASONS = ["Lost glasses", "Broke glasses", "Discomfort", "Social stigma",
                   "No longer needed", "Unknown"]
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

# ── Beneficiaries ─────────────────────────────────────────
def generate_beneficiaries():
    records = []
    for i in range(N_BENEFICIARIES):
        program = random.choice(PROGRAMS)
        county = COUNTIES[PROGRAMS.index(program)]
        enroll_date = fake.date_between(start_date="-18m", end_date="-3m")
        records.append({
            "beneficiary_id": f"BEN{str(i+1).zfill(4)}",
            "name": fake.name(),
            "age_group": random.choice(AGE_GROUPS),
            "gender": random.choice(["Male", "Female"]),
            "county": county,
            "program_name": program,
            "glasses_type": random.choice(GLASSES_TYPES),
            "enrollment_date": enroll_date,
        })
    return pd.DataFrame(records)

# ── Follow-up Surveys ─────────────────────────────────────
def generate_followups(beneficiaries):
    records = []
    for _, ben in beneficiaries.iterrows():
        enroll = pd.to_datetime(ben["enrollment_date"])
        # Each beneficiary gets 1–3 follow-up surveys
        num_followups = random.randint(1, 3)
        still_using = True
        for week in [4, 12, 24]:
            if not still_using or num_followups == 0:
                break
            survey_date = enroll + timedelta(weeks=week)
            dropout = random.random() < 0.25  # 25% dropout chance each round
            wearing_freq = random.choice(["Daily", "Often", "Sometimes", "Rarely", "Never"]) \
                           if not dropout else "Never"
            records.append({
                "survey_id": f"SUR{len(records)+1:05d}",
                "beneficiary_id": ben["beneficiary_id"],
                "survey_date": survey_date.date(),
                "weeks_since_enrollment": week,
                "still_wearing": not dropout,
                "wearing_frequency": wearing_freq,
                "dropout_reason": random.choice(DROPOUT_REASONS) if dropout else None,
                "glasses_condition": random.choice(["Good", "Damaged", "Lost"]),
            })
            num_followups -= 1
            if dropout:
                still_using = False
    return pd.DataFrame(records)

# ── Sentiment Surveys ─────────────────────────────────────
def generate_sentiment(beneficiaries):
    records = []
    for _, ben in beneficiaries.iterrows():
        sentiment_label = random.choices(
            ["positive", "negative", "neutral"],
            weights=[0.55, 0.25, 0.20]
        )[0]
        text = random.choice(SENTIMENT_TEXTS[sentiment_label])
        records.append({
            "feedback_id": f"FB{len(records)+1:04d}",
            "beneficiary_id": ben["beneficiary_id"],
            "feedback_date": fake.date_between(start_date="-12m", end_date="today"),
            "feedback_text": text,
            "true_sentiment": sentiment_label,  # ground truth for validation
        })
    return pd.DataFrame(records)

# ── Save to CSV ───────────────────────────────────────────
os.makedirs("data/raw", exist_ok=True)

beneficiaries = generate_beneficiaries()
followups = generate_followups(beneficiaries)
sentiment = generate_sentiment(beneficiaries)

beneficiaries.to_csv("data/raw/beneficiaries.csv", index=False)
followups.to_csv("data/raw/followup_surveys.csv", index=False)
sentiment.to_csv("data/raw/sentiment_feedback.csv", index=False)

print(f"[OK] Beneficiaries : {len(beneficiaries)} rows")
print(f"[OK] Follow-up surveys: {len(followups)} rows")
print(f"[OK] Sentiment feedback: {len(sentiment)} rows")
print("Saved to data/raw/")