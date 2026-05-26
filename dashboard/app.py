# -*- coding: utf-8 -*-
import sys
import streamlit as st
import duckdb
import pandas as pd
import plotly.express as px
from pathlib import Path
from collections import Counter

st.set_page_config(
    page_title="LensLink Dashboard",
    page_icon="👓",
    layout="wide"
)

# ── Load DB: local file or in-memory for cloud ────────────
@st.cache_resource
def load_db():
    DB_PATH = "data/lenslink.duckdb"
    if Path(DB_PATH).exists():
        return duckdb.connect(DB_PATH, read_only=True)
    else:
        from dashboard.bootstrap import build_db
        return build_db()

con = load_db()

@st.cache_data
def load_data():
    scorecard = con.execute("SELECT * FROM mart.adherence_by_program").fetchdf()
    dropout   = con.execute("SELECT * FROM mart.dropout_analysis").fetchdf()
    beneficiary = con.execute("SELECT * FROM mart.beneficiary_summary").fetchdf()
    sentiment = con.execute("SELECT * FROM mart.sentiment_scored").fetchdf()
    retention = con.execute("""
        SELECT
            b.program_name,
            f.weeks_since_enrollment,
            ROUND(100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
                / COUNT(*), 2) AS retention_pct
        FROM staging.stg_followup_surveys f
        JOIN staging.stg_beneficiaries b ON f.beneficiary_id = b.beneficiary_id
        GROUP BY b.program_name, f.weeks_since_enrollment
        ORDER BY b.program_name, f.weeks_since_enrollment
    """).fetchdf()
    age_retention = con.execute("""
        SELECT
            b.age_group,
            f.weeks_since_enrollment,
            ROUND(100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
                / COUNT(*), 2) AS retention_pct
        FROM staging.stg_followup_surveys f
        JOIN staging.stg_beneficiaries b ON f.beneficiary_id = b.beneficiary_id
        GROUP BY b.age_group, f.weeks_since_enrollment
        ORDER BY b.age_group, f.weeks_since_enrollment
    """).fetchdf()
    return scorecard, dropout, beneficiary, sentiment, retention, age_retention

scorecard, dropout, beneficiary, sentiment, retention, age_retention = load_data()

# ── Sidebar ───────────────────────────────────────────────
st.sidebar.image("https://img.icons8.com/fluency/96/glasses.png", width=80)
st.sidebar.title("LensLink")
st.sidebar.caption("Adherence & Sentiment Pipeline\nfor Community Eyewear Programs")
st.sidebar.divider()

programs = ["All Programs"] + sorted(scorecard["program_name"].unique().tolist())
selected_program = st.sidebar.selectbox("Filter by Program", programs)
st.sidebar.divider()
st.sidebar.markdown("**Data last updated**")
st.sidebar.caption("Live DuckDB")

# ── Filter helper ─────────────────────────────────────────
def filter_program(df, col="program_name"):
    if selected_program == "All Programs":
        return df
    return df[df[col] == selected_program]

# ═══════════════════════════════════════════════════════════
# HEADER
# ═══════════════════════════════════════════════════════════
st.title("👓 LensLink — Community Eyewear Dashboard")
st.caption("Tracking glasses adherence and beneficiary sentiment across outreach programs in Kenya")
st.divider()

# ═══════════════════════════════════════════════════════════
# KPI CARDS
# ═══════════════════════════════════════════════════════════
filtered_ben  = filter_program(beneficiary)
filtered_sent = filter_program(sentiment)

total_enrolled = len(filtered_ben)
avg_adherence  = round(filtered_ben["ever_wearing"].mean() * 100, 1)
total_dropouts = (filtered_ben["dropout_reason"] != "Active").sum()
positive_pct   = round((filtered_sent["predicted_sentiment"] == "positive").mean() * 100, 1)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Enrolled",     f"{total_enrolled:,}")
k2.metric("Avg Adherence",      f"{avg_adherence}%")
k3.metric("Total Dropouts",     f"{total_dropouts:,}")
k4.metric("Positive Sentiment", f"{positive_pct}%")

st.divider()

# ═══════════════════════════════════════════════════════════
# ROW 1 — Retention Curves + Dropout Reasons
# ═══════════════════════════════════════════════════════════
col1, col2 = st.columns([3, 2])

with col1:
    st.subheader("Retention Curve by Program")
    ret_data = filter_program(retention) if selected_program != "All Programs" else retention
    fig_ret = px.line(
        ret_data,
        x="weeks_since_enrollment",
        y="retention_pct",
        color="program_name",
        markers=True,
        labels={
            "weeks_since_enrollment": "Weeks Since Enrollment",
            "retention_pct": "Retention %",
            "program_name": "Program"
        },
        color_discrete_sequence=px.colors.qualitative.Set2
    )
    fig_ret.update_layout(yaxis_range=[0, 105], height=350)
    st.plotly_chart(fig_ret, use_container_width=True)

with col2:
    st.subheader("Dropout Reasons")
    drop_data = filter_program(dropout)
    drop_agg  = drop_data.groupby("dropout_reason")["dropout_count"].sum().reset_index()
    drop_agg  = drop_agg[drop_agg["dropout_reason"] != "N/A"].sort_values("dropout_count")
    fig_drop  = px.bar(
        drop_agg,
        x="dropout_count",
        y="dropout_reason",
        orientation="h",
        color="dropout_count",
        color_continuous_scale="Reds",
        labels={"dropout_count": "Cases", "dropout_reason": "Reason"}
    )
    fig_drop.update_layout(height=350, showlegend=False, coloraxis_showscale=False)
    st.plotly_chart(fig_drop, use_container_width=True)

# ═══════════════════════════════════════════════════════════
# ROW 2 — Age Group Retention + Sentiment Breakdown
# ═══════════════════════════════════════════════════════════
col3, col4 = st.columns(2)

with col3:
    st.subheader("Retention by Age Group")
    fig_age = px.line(
        age_retention,
        x="weeks_since_enrollment",
        y="retention_pct",
        color="age_group",
        markers=True,
        labels={
            "weeks_since_enrollment": "Weeks Since Enrollment",
            "retention_pct": "Retention %",
            "age_group": "Age Group"
        },
        color_discrete_sequence=px.colors.qualitative.Pastel
    )
    fig_age.update_layout(yaxis_range=[0, 105], height=350)
    st.plotly_chart(fig_age, use_container_width=True)

with col4:
    st.subheader("Sentiment Distribution")
    sent_agg = filtered_sent.groupby("predicted_sentiment").size().reset_index(name="count")
    fig_sent = px.pie(
        sent_agg,
        names="predicted_sentiment",
        values="count",
        color="predicted_sentiment",
        color_discrete_map={
            "positive": "#2ecc71",
            "neutral" : "#f39c12",
            "negative": "#e74c3c"
        },
        hole=0.4
    )
    fig_sent.update_layout(height=350)
    st.plotly_chart(fig_sent, use_container_width=True)

# ═══════════════════════════════════════════════════════════
# ROW 3 — Program Health Scorecard
# ═══════════════════════════════════════════════════════════
st.divider()
st.subheader("Program Health Scorecard")

health = scorecard.groupby(["program_name", "county"]).agg(
    avg_adherence=("adherence_rate_pct", "mean"),
    total_surveyed=("total_surveyed", "sum")
).reset_index()
health["avg_adherence"] = health["avg_adherence"].round(1)
health["status"] = health["avg_adherence"].apply(
    lambda x: "Healthy" if x >= 80 else ("At Risk" if x >= 60 else "Critical")
)

st.dataframe(
    health.rename(columns={
        "program_name"  : "Program",
        "county"        : "County",
        "avg_adherence" : "Avg Adherence %",
        "total_surveyed": "Surveyed",
        "status"        : "Status"
    }),
    use_container_width=True,
    hide_index=True
)

# ═══════════════════════════════════════════════════════════
# ROW 4 — Sentiment Themes + Raw Feedback
# ═══════════════════════════════════════════════════════════
col5, col6 = st.columns([2, 3])

with col5:
    st.subheader("Feedback Themes")
    all_themes = [
        t.strip()
        for themes in filtered_sent["themes"]
        for t in str(themes).split(",")
        if t.strip() not in ("none", "nan", "")
    ]
    theme_df = pd.DataFrame(
        Counter(all_themes).items(),
        columns=["Theme", "Count"]
    ).sort_values("Count", ascending=False)

    fig_themes = px.bar(
        theme_df,
        x="Count",
        y="Theme",
        orientation="h",
        color="Count",
        color_continuous_scale="Blues"
    )
    fig_themes.update_layout(height=300, coloraxis_showscale=False)
    st.plotly_chart(fig_themes, use_container_width=True)

with col6:
    st.subheader("Beneficiary Feedback")
    sentiment_filter = st.selectbox(
        "Filter by sentiment",
        ["All", "positive", "neutral", "negative"]
    )
    fb_data = filtered_sent.copy()
    if sentiment_filter != "All":
        fb_data = fb_data[fb_data["predicted_sentiment"] == sentiment_filter]

    st.dataframe(
        fb_data[["feedback_id", "feedback_text", "predicted_sentiment", "polarity", "themes"]]
        .rename(columns={
            "feedback_id"         : "ID",
            "feedback_text"       : "Feedback",
            "predicted_sentiment" : "Sentiment",
            "polarity"            : "Score",
            "themes"              : "Themes"
        })
        .head(50),
        use_container_width=True,
        hide_index=True,
        height=280
    )

st.divider()
st.caption("LensLink 2025 | Built by Kevin Mbugua | github.com/mbuguakevvz")