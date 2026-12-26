"""Local presentation helpers; no external fonts, scripts or analytics."""
from html import escape
import pandas as pd
import streamlit as st

CSS = """
<style>
:root { --ink:#153748; --teal:#087f82; --muted:#718591; }
.stApp { background:#f6f8fa; }
.block-container { max-width:1480px; padding-top:4rem; padding-bottom:2rem; }
[data-testid="stSidebar"] { background:#fff; border-right:1px solid #e3eaef; }
[data-testid="stSidebar"] .block-container { padding-top:1.5rem; }
[data-testid="stSidebar"] label { font-size:12px; font-weight:600; color:#48616f; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { font-size:12px; }
h1,h2,h3 { color:var(--ink); letter-spacing:-.035em; }
h1 { font-weight:700 !important; }
h3 { font-size:1.15rem !important; }
.brand { display:flex; align-items:center; gap:11px; margin-bottom:32px; }
.brand-symbol { background:#153748; color:#f1cb79; padding:8px 12px; font-size:24px; font-weight:800; border-radius:11px; }
.brand-name { font-size:17px; font-weight:750; letter-spacing:-.5px; line-height:1.15; }
.brand-name small { display:block; font-size:9px; color:#7a8d96; letter-spacing:2px; margin-top:5px; }
.eyebrow { color:#67818d; font-size:10px; font-weight:700; letter-spacing:2.2px; text-transform:uppercase; margin-bottom:10px; }
.hero h1 { font-size:clamp(28px,3vw,42px); margin:0 0 10px; line-height:1.08; }
.hero p { color:#66808c; max-width:800px; font-size:14px; line-height:1.6; margin:0; }
.pills { display:flex; gap:8px; flex-wrap:wrap; margin:16px 0 22px; }
.pill { padding:5px 10px; border-radius:6px; background:#e9eff4; color:#486273; font-size:11px; font-weight:600; }
.pill.green { background:#e0f2eb; color:#08735f; }
.pill.amber { background:#fff0d6; color:#875619; }
[data-testid="stMetric"] { background:white; border:1px solid #e4ebef; border-radius:12px; padding:clamp(10px,1.3vw,20px); box-shadow:0 3px 10px rgba(20,49,68,.025); }
[data-testid="stMetricLabel"] { color:#70848e; font-size:12px; }
[data-testid="stMetricValue"] { font-size:clamp(18px,1.7vw,30px); color:#153748; letter-spacing:-.6px; font-weight:650; }
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *, [data-testid="stMetricLabel"] p { white-space:normal !important; overflow:visible !important; text-overflow:clip !important; }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius:12px; }
[data-testid="stRadio"] div[role="radiogroup"] { gap:4px; padding:4px 0 12px; border-bottom:1px solid #dfe7ec; margin-bottom:16px; }
[data-testid="stRadio"] div[role="radiogroup"] label { padding:9px 13px; background:transparent; border-radius:7px; font-size:13px; }
[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) { background:#153748; color:#fff; }
.insight { border-left:3px solid #d7b26c; padding:4px 0 4px 15px; margin:13px 0 20px; color:#58717e; font-size:13px; }
.insight b { color:#153748; }
.section-note { font-size:12px; color:#7a8f9b; margin:0 0 18px; }
.forecast-note { padding:16px 20px; background:#eaf4f2; border:1px solid #d2e8e2; border-radius:10px; color:#28645e; font-size:13px; margin:10px 0 20px; }
.day-card { background:white; border:1px solid #e2eaee; padding:15px 9px; border-radius:10px; text-align:center; margin:8px 0; }
.day-card small { display:block; color:#79909b; font-size:11px; margin-bottom:8px; }
.day-card strong { font-size:19px; color:#153748; letter-spacing:-.6px; }
.footer { border-top:1px solid #e0e9ed; color:#82949e; font-size:11px; padding-top:17px; margin-top:32px; }
[data-testid="stCaptionContainer"] { color:#79909b; }
button[kind="secondary"] { border-radius:7px; }
@media(max-width:800px) { .block-container {padding-top:3.5rem;} .hero h1{font-size:28px;} [data-testid="stMetric"]{padding:12px;} }
</style>
"""


def number(value, decimals=0):
    if value is None or pd.isna(value):
        return "—"
    return f"{value:,.{decimals}f}".replace(",", "\u202f").replace(".", ",")


def date_label(value):
    return pd.Timestamp(value).strftime("%d/%m/%Y")


def metric(label, value, unit=None, decimals=0, help=None):
    text = number(value, decimals)
    if text != "—" and unit:
        text += " " + unit
    st.metric(label, text, help=help)


def section(title, note=None):
    st.subheader(title)
    if note:
        st.caption(note)


def pill(text, color=""):
    return f'<span class="pill {color}">{escape(str(text))}</span>'
