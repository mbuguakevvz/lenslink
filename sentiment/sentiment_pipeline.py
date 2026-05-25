import duckdb
import pandas as pd
from textblob import TextBlob
from pathlib import Path

DB_PATH  = "data/lenslink.duckdb"
OUT_DIR  = Path("data/processed")
OUT_DIR.mkdir(exist_ok=True)

con = duckdb.connect(DB_PATH)
print("🦆 Connected to DuckDB\n")

# ═══════════════════════════════════════════════════════════
# 1. LOAD FEEDBACK TEXT
# ═══════════════════════════════════════════════════════════
df = con.execute("""
    SELECT
        s.feedback_id,
        s.beneficiary_id,
        s.feedback_date,
        s.feedback_text,
        s.true_sentiment,
        b.program_name,
        b.county,
        b.age_group,
        b.gender
    FROM staging.stg_sentiment s
    JOIN staging.stg_beneficiaries b
        ON s.beneficiary_id = b.beneficiary_id
""").fetchdf()

print(f"📋 Loaded {len(df)} feedback records\n")

# ═══════════════════════════════════════════════════════════
# 2. RUN SENTIMENT SCORING (TextBlob)
# ═══════════════════════════════════════════════════════════
def analyze_sentiment(text):
    blob = TextBlob(str(text))
    polarity    = round(blob.sentiment.polarity, 4)      # -1 to +1
    subjectivity = round(blob.sentiment.subjectivity, 4) #  0 to  1

    if polarity > 0.1:
        label = "positive"
    elif polarity < -0.1:
        label = "negative"
    else:
        label = "neutral"

    return polarity, subjectivity, label

results = df["feedback_text"].apply(
    lambda t: pd.Series(analyze_sentiment(t),
    index=["polarity", "subjectivity", "predicted_sentiment"])
)
df = pd.concat([df, results], axis=1)

# ═══════════════════════════════════════════════════════════
# 3. ACCURACY CHECK vs GROUND TRUTH
# ═══════════════════════════════════════════════════════════
correct = (df["predicted_sentiment"] == df["true_sentiment"]).sum()
accuracy = round(100 * correct / len(df), 2)
print(f"🎯 Sentiment Accuracy vs ground truth: {accuracy}%\n")

# Confusion breakdown
print("📊 Prediction breakdown:")
breakdown = df.groupby(["true_sentiment", "predicted_sentiment"]).size().reset_index(name="count")
print(breakdown.to_string(index=False))

# ═══════════════════════════════════════════════════════════
# 4. KEYWORD FLAGS — surface actionable themes
# ═══════════════════════════════════════════════════════════
THEME_KEYWORDS = {
    "stigma"     : ["laugh", "tease", "stigma", "embarrass", "mock"],
    "comfort"    : ["hurt", "tight", "headache", "pain", "discomfort", "uncomfortable"],
    "loss"       : ["lost", "lose", "missing", "gone"],
    "breakage"   : ["broke", "broken", "crack", "snap", "damaged"],
    "gratitude"  : ["thank", "grateful", "appreciate", "blessed", "happy"],
    "improvement": ["better", "improve", "clear", "see well", "read well"],
}

def flag_themes(text):
    text_lower = str(text).lower()
    found = [theme for theme, kws in THEME_KEYWORDS.items()
             if any(kw in text_lower for kw in kws)]
    return ", ".join(found) if found else "none"

df["themes"] = df["feedback_text"].apply(flag_themes)

print("\n🏷️  Theme distribution:")
from collections import Counter
all_themes = [t.strip() for themes in df["themes"] for t in themes.split(",") if t.strip() != "none"]
theme_counts = Counter(all_themes)
for theme, count in sorted(theme_counts.items(), key=lambda x: -x[1]):
    print(f"  {theme:<15} {count}")

# ═══════════════════════════════════════════════════════════
# 5. PROGRAM-LEVEL SENTIMENT SUMMARY
# ═══════════════════════════════════════════════════════════
program_sentiment = df.groupby(["program_name", "predicted_sentiment"]).size()\
                      .reset_index(name="count")
program_pivot = program_sentiment.pivot(
    index="program_name",
    columns="predicted_sentiment",
    values="count"
).fillna(0).astype(int)
program_pivot["total"]    = program_pivot.sum(axis=1)
program_pivot["positive%"] = (program_pivot.get("positive", 0) * 100 / program_pivot["total"]).round(1)
program_pivot["negative%"] = (program_pivot.get("negative", 0) * 100 / program_pivot["total"]).round(1)

print("\n📊 Sentiment by Program:")
print(program_pivot.to_string())

# ═══════════════════════════════════════════════════════════
# 6. SAVE RESULTS
# ═══════════════════════════════════════════════════════════
df.to_csv(OUT_DIR / "sentiment_scored.csv", index=False)

# Write back to DuckDB mart
con.execute("DROP TABLE IF EXISTS mart.sentiment_scored")
con.execute("CREATE TABLE mart.sentiment_scored AS SELECT * FROM df")

print(f"\n✅ Scored sentiment saved → data/processed/sentiment_scored.csv")
print("✅ mart.sentiment_scored written to DuckDB")

# ═══════════════════════════════════════════════════════════
# 7. ALERT FLAGS — programs needing attention
# ═══════════════════════════════════════════════════════════
print("\n🚨 Programs with high negative sentiment (>20%):")
alerts = program_pivot[program_pivot["negative%"] > 20]
if len(alerts):
    print(alerts[["negative%", "total"]].to_string())
else:
    print("  ✅ All programs within acceptable range")

con.close()
print("\n🎉 Phase 5 complete — Sentiment pipeline done.")