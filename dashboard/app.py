# -*- coding: utf-8 -*-
import sys
import streamlit as st
import duckdb
import pandas as pd
import plotly.express as px
from pathlib import Path
from collections import Counter

st.set_page_config(
    page_title="LensLink",
    page_icon="👓",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=Space+Grotesk:wght@400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.stApp { background: #0a0f1e; color: #e8eaf0; }

[data-testid="stSidebar"] {
    background: #0d1428 !important;
    border-right: 1px solid #1e2d4a;
}
[data-testid="stSidebar"] * { color: #a8b4cc !important; }
[data-testid="stHeader"] { background: transparent; }

[data-testid="metric-container"] {
    background: linear-gradient(135deg, #111827 0%, #1a2540 100%);
    border: 1px solid #1e3a5f;
    border-radius: 16px;
    padding: 20px 24px !important;
    box-shadow: 0 4px 24px rgba(0,0,0,0.4);
}
[data-testid="stMetricLabel"] {
    color: #6b7fa3 !important;
    font-size: 0.72rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
}
[data-testid="stMetricValue"] {
    color: #ffffff !important;
    font-family: 'Space Grotesk', sans-serif !important;
    font-size: 2rem !important;
    font-weight: 700 !important;
}

hr { border-color: #1e2d4a !important; }

h2, h3 {
    font-family: 'Space Grotesk', sans-serif !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    letter-spacing: -0.02em !important;
}

.hero-banner {
    background: linear-gradient(135deg, #0d1f3c 0%, #1a1040 50%, #0a1628 100%);
    border: 1px solid #1e3a5f;
    border-radius: 20px;
    padding: 40px 48px;
    margin-bottom: 8px;
}
.hero-badge {
    display: inline-block;
    background: rgba(45,106,255,0.12);
    border: 1px solid rgba(45,106,255,0.3);
    color: #2d6aff;
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    padding: 4px 14px;
    border-radius: 20px;
    margin-bottom: 16px;
}
.hero-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 2.8rem;
    font-weight: 800;
    color: #ffffff;
    letter-spacing: -0.03em;
    line-height: 1.1;
    margin: 0 0 12px 0;
}
.hero-accent { color: #2d6aff; }
.hero-sub {
    color: #6b7fa3;
    font-size: 1rem;
    font-weight: 400;
    max-width: 520px;
    line-height: 1.6;
}
.section-label {
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #2d6aff;
    margin-bottom: 4px;
}
.badge-healthy {
    background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.3);
    color: #10b981; padding: 3px 12px; border-radius: 20px;
    font-size: 0.73rem; font-weight: 600;
}
.badge-risk {
    background: rgba(245,158,11,0.12); border: 1px solid rgba(245,158,11,0.3);
    color: #f59e0b; padding: 3px 12px; border-radius: 20px;
    font-size: 0.73rem; font-weight: 600;
}
.badge-critical {
    background: rgba(239,68,68,0.12); border: 1px solid rgba(239,68,68,0.3);
    color: #ef4444; padding: 3px 12px; border-radius: 20px;
    font-size: 0.73rem; font-weight: 600;
}
</style>
""", unsafe_allow_html=True)

CHART_BG     = "#111827"
GRID_COLOR   = "#1e2d4a"
FONT_COLOR   = "#a8b4cc"
PROG_COLORS  = ["#2d6aff", "#10b981", "#f59e0b", "#8b5cf6"]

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
    scorecard   = con.execute("SELECT * FROM mart.adherence_by_program").fetchdf()
    dropout     = con.execute("SELECT * FROM mart.dropout_analysis").fetchdf()
    beneficiary = con.execute("SELECT * FROM mart.beneficiary_summary").fetchdf()
    sentiment   = con.execute("SELECT * FROM mart.sentiment_scored").fetchdf()
    retention   = con.execute("""
        SELECT b.program_name, f.weeks_since_enrollment,
               ROUND(100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
                   / COUNT(*), 2) AS retention_pct
        FROM staging.stg_followup_surveys f
        JOIN staging.stg_beneficiaries b ON f.beneficiary_id = b.beneficiary_id
        GROUP BY b.program_name, f.weeks_since_enrollment
        ORDER BY b.program_name, f.weeks_since_enrollment
    """).fetchdf()
    age_ret = con.execute("""
        SELECT b.age_group, f.weeks_since_enrollment,
               ROUND(100.0 * SUM(CASE WHEN f.still_wearing THEN 1 ELSE 0 END)
                   / COUNT(*), 2) AS retention_pct
        FROM staging.stg_followup_surveys f
        JOIN staging.stg_beneficiaries b ON f.beneficiary_id = b.beneficiary_id
        GROUP BY b.age_group, f.weeks_since_enrollment
        ORDER BY b.age_group, f.weeks_since_enrollment
    """).fetchdf()
    return scorecard, dropout, beneficiary, sentiment, retention, age_ret

scorecard, dropout, beneficiary, sentiment, retention, age_retention = load_data()

# ── Sidebar ───────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
    <div style='padding:8px 0 28px 0;'>
      <div style='font-family:Space Grotesk,sans-serif;font-size:1.4rem;
                  font-weight:800;color:#fff;letter-spacing:-0.02em;'>
        👓 LensLink
      </div>
      <div style='font-size:0.73rem;color:#4a5568;margin-top:4px;'>
        Eyewear Adherence Intelligence
      </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='font-size:0.68rem;color:#4a5568;font-weight:700;"
                "letter-spacing:0.1em;text-transform:uppercase;"
                "margin-bottom:6px;'>Filter Program</div>", unsafe_allow_html=True)

    programs = ["All Programs"] + sorted(scorecard["program_name"].unique().tolist())
    selected_program = st.selectbox("", programs, label_visibility="collapsed")

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:0.68rem;color:#4a5568;font-weight:700;"
                "letter-spacing:0.1em;text-transform:uppercase;'>Coverage</div>",
                unsafe_allow_html=True)
    for c in scorecard["county"].unique():
        st.markdown(f"<div style='font-size:0.83rem;color:#6b7fa3;"
                    f"padding:3px 0;'>📍 {c}</div>", unsafe_allow_html=True)

    st.markdown("<br><br>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:0.7rem;color:#2a3548;'>"
                "Built by Kevin Mbugua<br>github.com/mbuguakevvz</div>",
                unsafe_allow_html=True)

def fp(df, col="program_name"):
    if selected_program == "All Programs":
        return df
    return df[df[col] == selected_program]

filtered_ben  = fp(beneficiary)
filtered_sent = fp(sentiment)

# ── Hero ──────────────────────────────────────────────────
st.markdown("""
<div class="hero-banner">
  <div class="hero-badge">Kenya Community Health Data</div>
  <div class="hero-title">Glasses given.<br>
    <span class="hero-accent">Are they worn?</span>
  </div>
  <div class="hero-sub">
    Tracking glasses adherence and beneficiary sentiment across
    outreach programs in Nairobi, Kisumu, Meru and Nakuru.
  </div>
</div>
""", unsafe_allow_html=True)
st.markdown("<br>", unsafe_allow_html=True)

# ── KPIs ──────────────────────────────────────────────────
total_enrolled = len(filtered_ben)
avg_adherence  = round(filtered_ben["ever_wearing"].mean() * 100, 1)
total_dropouts = (filtered_ben["dropout_reason"] != "Active").sum()
positive_pct   = round((filtered_sent["predicted_sentiment"] == "positive").mean() * 100, 1)
negative_pct   = round((filtered_sent["predicted_sentiment"] == "negative").mean() * 100, 1)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Beneficiaries",     f"{total_enrolled:,}")
k2.metric("Wearing Glasses",   f"{avg_adherence}%")
k3.metric("Dropouts",          f"{total_dropouts:,}")
k4.metric("Positive Feedback", f"{positive_pct}%")
k5.metric("Negative Feedback", f"{negative_pct}%")
st.markdown("<br>", unsafe_allow_html=True)

# ── Row 1 ─────────────────────────────────────────────────
col1, col2 = st.columns([3, 2], gap="medium")

with col1:
    st.markdown("<div class='section-label'>Adherence Over Time</div>",
                unsafe_allow_html=True)
    st.markdown("### Retention Curve by Program")
    ret_data = fp(retention) if selected_program != "All Programs" else retention
    fig = px.line(ret_data, x="weeks_since_enrollment", y="retention_pct",
                  color="program_name", markers=True,
                  color_discrete_sequence=PROG_COLORS,
                  labels={"weeks_since_enrollment": "Weeks",
                          "retention_pct": "Retention %", "program_name": "Program"})
    fig.update_traces(line_width=3, marker_size=10)
    fig.update_layout(height=360, yaxis_range=[0, 105],
                      paper_bgcolor=CHART_BG, plot_bgcolor=CHART_BG,
                      font_color=FONT_COLOR,
                      legend=dict(bgcolor="rgba(0,0,0,0)"),
                      xaxis=dict(gridcolor=GRID_COLOR, tickvals=[4,12,24],
                                 ticktext=["Week 4","Week 12","Week 24"]),
                      yaxis=dict(gridcolor=GRID_COLOR),
                      margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.markdown("<div class='section-label'>Why People Stop</div>",
                unsafe_allow_html=True)
    st.markdown("### Dropout Reasons")
    drop_agg = fp(dropout).groupby("dropout_reason")["dropout_count"].sum().reset_index()
    drop_agg = drop_agg[drop_agg["dropout_reason"] != "N/A"].sort_values("dropout_count")
    fig2 = px.bar(drop_agg, x="dropout_count", y="dropout_reason", orientation="h",
                  color="dropout_count",
                  color_continuous_scale=["#1e3a5f","#2d6aff"],
                  labels={"dropout_count": "Cases", "dropout_reason": ""})
    fig2.update_layout(height=360, coloraxis_showscale=False,
                       paper_bgcolor=CHART_BG, plot_bgcolor=CHART_BG,
                       font_color=FONT_COLOR,
                       xaxis=dict(gridcolor=GRID_COLOR),
                       yaxis=dict(gridcolor="rgba(0,0,0,0)"),
                       margin=dict(l=0, r=0, t=10, b=0))
    fig2.update_traces(marker_line_width=0)
    st.plotly_chart(fig2, use_container_width=True)

# ── Row 2 ─────────────────────────────────────────────────
col3, col4 = st.columns(2, gap="medium")

with col3:
    st.markdown("<div class='section-label'>Demographics</div>",
                unsafe_allow_html=True)
    st.markdown("### Retention by Age Group")
    fig3 = px.line(age_retention, x="weeks_since_enrollment", y="retention_pct",
                   color="age_group", markers=True,
                   color_discrete_sequence=["#2d6aff","#10b981","#f59e0b","#8b5cf6","#ef4444"],
                   labels={"weeks_since_enrollment": "Weeks",
                           "retention_pct": "Retention %", "age_group": "Age Group"})
    fig3.update_traces(line_width=2.5, marker_size=8)
    fig3.update_layout(height=320, yaxis_range=[0, 105],
                       paper_bgcolor=CHART_BG, plot_bgcolor=CHART_BG,
                       font_color=FONT_COLOR,
                       legend=dict(bgcolor="rgba(0,0,0,0)", font_size=11),
                       xaxis=dict(gridcolor=GRID_COLOR, tickvals=[4,12,24],
                                  ticktext=["Wk 4","Wk 12","Wk 24"]),
                       yaxis=dict(gridcolor=GRID_COLOR),
                       margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig3, use_container_width=True)

with col4:
    st.markdown("<div class='section-label'>Beneficiary Voice</div>",
                unsafe_allow_html=True)
    st.markdown("### Sentiment Distribution")
    sent_agg = filtered_sent.groupby("predicted_sentiment").size().reset_index(name="count")
    fig4 = px.pie(sent_agg, names="predicted_sentiment", values="count",
                  color="predicted_sentiment",
                  color_discrete_map={"positive":"#10b981",
                                      "neutral":"#f59e0b","negative":"#ef4444"},
                  hole=0.62)
    fig4.update_traces(textfont_size=13, textfont_color="white",
                       marker=dict(line=dict(color="#0a0f1e", width=3)))
    fig4.update_layout(height=320, paper_bgcolor=CHART_BG, font_color=FONT_COLOR,
                       legend=dict(bgcolor="rgba(0,0,0,0)", font_size=12),
                       margin=dict(l=0, r=0, t=10, b=0),
                       annotations=[dict(text=f"<b>{positive_pct}%</b><br>positive",
                                        x=0.5, y=0.5, font_size=14,
                                        font_color="#10b981", showarrow=False)])
    st.plotly_chart(fig4, use_container_width=True)

# ── Scorecard ─────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
st.markdown("<div class='section-label'>Program Health</div>", unsafe_allow_html=True)
st.markdown("### Scorecard")

health = scorecard.groupby(["program_name","county"]).agg(
    avg_adherence=("adherence_rate_pct","mean"),
    total_surveyed=("total_surveyed","sum")
).reset_index()
health["avg_adherence"] = health["avg_adherence"].round(1)

for _, row in health.iterrows():
    pct   = row["avg_adherence"]
    if pct >= 80:
        status, badge, col = "Healthy",  "badge-healthy", "#10b981"
    elif pct >= 60:
        status, badge, col = "At Risk",  "badge-risk",    "#f59e0b"
    else:
        status, badge, col = "Critical", "badge-critical","#ef4444"

    st.markdown(f"""
    <div style='background:#111827;border:1px solid #1e2d4a;border-radius:14px;
                padding:18px 24px;margin-bottom:10px;'>
      <div style='display:flex;justify-content:space-between;
                  align-items:center;margin-bottom:10px;'>
        <div>
          <span style='font-family:Space Grotesk,sans-serif;font-weight:700;
                       font-size:1rem;color:#fff;'>{row["program_name"]}</span>
          <span style='color:#4a5568;font-size:0.8rem;
                       margin-left:10px;'>📍 {row["county"]}</span>
        </div>
        <div style='display:flex;align-items:center;gap:12px;'>
          <span style='font-family:Space Grotesk;font-size:1.4rem;
                       font-weight:800;color:{col};'>{pct}%</span>
          <span class='{badge}'>{status}</span>
        </div>
      </div>
      <div style='background:#1e2d4a;border-radius:6px;height:6px;'>
        <div style='background:{col};width:{int(pct)}%;height:6px;
                    border-radius:6px;'></div>
      </div>
      <div style='color:#4a5568;font-size:0.75rem;margin-top:6px;'>
        {int(row["total_surveyed"])} beneficiaries surveyed
      </div>
    </div>
    """, unsafe_allow_html=True)

# ── Themes + Feedback ─────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
col5, col6 = st.columns([2, 3], gap="medium")

with col5:
    st.markdown("<div class='section-label'>What People Talk About</div>",
                unsafe_allow_html=True)
    st.markdown("### Feedback Themes")
    all_themes = [
        t.strip()
        for themes in filtered_sent["themes"]
        for t in str(themes).split(",")
        if t.strip() not in ("none","nan","")
    ]
    theme_df = pd.DataFrame(
        Counter(all_themes).items(), columns=["Theme","Count"]
    ).sort_values("Count", ascending=True)
    fig5 = px.bar(theme_df, x="Count", y="Theme", orientation="h",
                  color="Count",
                  color_continuous_scale=["#1e3a5f","#2d6aff","#10b981"])
    fig5.update_layout(height=300, coloraxis_showscale=False,
                       paper_bgcolor=CHART_BG, plot_bgcolor=CHART_BG,
                       font_color=FONT_COLOR,
                       xaxis=dict(gridcolor=GRID_COLOR),
                       yaxis=dict(gridcolor="rgba(0,0,0,0)"),
                       margin=dict(l=0, r=0, t=10, b=0))
    fig5.update_traces(marker_line_width=0)
    st.plotly_chart(fig5, use_container_width=True)

with col6:
    st.markdown("<div class='section-label'>Raw Voices</div>", unsafe_allow_html=True)
    st.markdown("### Beneficiary Feedback")
    sf = st.selectbox("Filter by sentiment",
                      ["All","positive","neutral","negative"],
                      label_visibility="collapsed")
    fb = filtered_sent.copy()
    if sf != "All":
        fb = fb[fb["predicted_sentiment"] == sf]
    st.dataframe(
        fb[["feedback_text","predicted_sentiment","polarity","themes"]]
        .rename(columns={"feedback_text":"Feedback",
                         "predicted_sentiment":"Sentiment",
                         "polarity":"Score","themes":"Themes"})
        .head(50),
        use_container_width=True, hide_index=True, height=270
    )

# ── Footer ────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
st.markdown("""
<div style='text-align:center;padding:20px;color:#2a3548;font-size:0.75rem;'>
  LensLink &nbsp;·&nbsp; Built by Kevin Mbugua &nbsp;·&nbsp;
  <a href='https://github.com/mbuguakevvz/lenslink'
     style='color:#2d6aff;text-decoration:none;'>github.com/mbuguakevvz</a>
</div>
""", unsafe_allow_html=True)