"""Design system: white / teal theme (chart colours unchanged), Plotly template and small HTML components."""
import html
import inspect

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY_900, NAVY_800, NAVY_700 = "#0A1630", "#0F2147", "#17326B"
BLUE, BLUE_LIGHT, SKY = "#1E5EFF", "#5B8CFF", "#E9F0FF"
INK, MUTED, BORDER, BG = "#1E293B", "#475569", "#E2E8F0", "#F1F5F9"
GREEN, RED, AMBER, SLATE, TEAL = "#12B76A", "#F04438", "#F5A524", "#94A3B8", "#14B8A6"

STRATEGY_COLORS = {"Standard Net-60": SLATE, "Static Discounting": AMBER, "Dynamic AI-Optimized": BLUE}
TIER_COLORS = {"Low": "#3CCB8B", "Medium": AMBER, "High": "#F0525F"}
SEQ = [NAVY_800, BLUE, BLUE_LIGHT, TEAL, AMBER, "#8B5CF6", "#F0525F", SLATE]

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {{
  font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif !important; }}
.stApp {{ background: #FFFFFF; color: #1E293B; }}
.block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1380px; }}
h1, h2, h3, h4 {{ font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important; color: #1E293B; letter-spacing: -0.01em; }}
#MainMenu, footer, [data-testid="stDecoration"], .stDeployButton, [data-testid="stToolbarActions"] {{ display: none !important; }}
header[data-testid="stHeader"] {{ background: transparent; }}

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {{ background: linear-gradient(180deg, #134E4A 0%, #0F766E 60%, #0D9488 100%); border-right: 0; }}
section[data-testid="stSidebar"] * {{ color: #E2E8F0; }}
[data-testid="stSidebarNav"] a {{ border-radius: 10px; margin: 1px 6px; padding: 6px 10px; transition: background .15s; }}
[data-testid="stSidebarNav"] a:hover {{ background: rgba(255,255,255,.10); }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: linear-gradient(90deg, rgba(255,255,255,.22), rgba(255,255,255,.08)); box-shadow: inset 3px 0 0 #FFFFFF; }}
[data-testid="stSidebarNav"] a span {{ color: #F0FDFA !important; font-weight: 500; font-size: .92rem; }}
[data-testid="stNavSectionHeader"], [data-testid="stSidebarNav"] header {{ color: #99F6E4 !important; text-transform: uppercase; letter-spacing: .09em; font-size: .7rem !important; font-weight: 700; margin-top: .6rem; }}
[data-testid="stSidebarNav"] [data-testid="stIconMaterial"] {{ color: #FFFFFF !important; }}
.sb-card {{ background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.16); border-radius: 12px; padding: 12px 14px; margin: 8px 4px; font-size: .8rem; line-height: 1.55; }}
.sb-card b {{ color: #FFFFFF; }}
.sb-dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; background:{GREEN}; margin-right:6px; box-shadow:0 0 0 3px rgba(18,183,106,.2); }}

/* ---------- Page header ---------- */
.hero {{ background: radial-gradient(1200px 300px at 85% -40%, rgba(255,255,255,.08), transparent 60%),
         linear-gradient(120deg, #134E4A 0%, #0F766E 55%, #14B8A6 100%);
         border-radius: 20px; padding: 26px 30px; color: #fff; margin-bottom: 1.2rem; box-shadow: 0 12px 30px rgba(15,118,110,.20); }}
.hero .chip {{ display:inline-block; font-size:.72rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
              background: rgba(255,255,255,.16); color:#CCFBF1; border:1px solid rgba(255,255,255,.30); padding:4px 10px; border-radius:999px; }}
.hero h1 {{ color:#fff !important; font-size: 1.9rem; margin: .55rem 0 .25rem 0; padding:0; }}
.hero p {{ color:#CCFBF1; margin:0; font-size: .98rem; max-width: 980px; }}

/* ---------- Product page header ---------- */
.pghead {{ display:flex; justify-content:space-between; align-items:flex-end; margin: .2rem 0 1rem; }}
.pghead h1 {{ font-size:1.7rem; margin:0; padding:0; }}
.pghead p {{ color:#475569; margin:.25rem 0 0; font-size:.95rem; }}
.crumb {{ font-size:.72rem; font-weight:700; color:#0D9488; letter-spacing:.08em; text-transform:uppercase; }}
.action {{ background:#fff; border:1px solid #E2E8F0; border-radius:16px; padding:16px 18px; min-height:172px; margin-bottom:8px; }}
.action .t {{ font-weight:700; color:#1E293B; margin:.2rem 0; font-size:1rem; }}
.action .d {{ color:#475569; font-size:.86rem; }}
.action .n {{ font-family:'Plus Jakarta Sans','Inter',sans-serif; font-size:1.5rem; font-weight:800; color:#0D9488; }}
.banner {{ border-radius:14px; padding:12px 16px; display:flex; gap:12px; align-items:center; font-size:.9rem; margin:.2rem 0 .8rem; }}

/* ---------- Result band, checklist, compare grid ---------- */
.band {{ background: linear-gradient(120deg, #134E4A 0%, #0F766E 60%, #14B8A6 100%); border-radius:20px; padding:22px 26px;
         color:#fff; display:grid; grid-template-columns: 1.35fr 1fr 1fr 1fr; gap:18px; box-shadow:0 12px 30px rgba(15,118,110,.20); margin-bottom:1rem; }}
.band .lbl {{ font-size:.72rem; letter-spacing:.08em; text-transform:uppercase; color:#99F6E4; font-weight:700; }}
.band .big {{ font-family:'Plus Jakarta Sans','Inter',sans-serif; font-size:2.5rem; font-weight:800; line-height:1.1; margin:.25rem 0; }}
.band .mid {{ font-family:'Plus Jakarta Sans','Inter',sans-serif; font-size:1.55rem; font-weight:800; margin:.3rem 0 .1rem; }}
.band .sub {{ color:#CCFBF1; font-size:.82rem; }}
.band .cell + .cell {{ border-left:1px solid rgba(255,255,255,.18); padding-left:18px; }}
.check {{ display:flex; gap:12px; align-items:flex-start; padding:11px 4px; border-bottom:1px solid #EEF2F7; }}
.check .ic {{ width:24px; height:24px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:.8rem; flex:none; }}
.check .r {{ font-weight:600; color:#1E293B; font-size:.92rem; }} .check .d {{ color:#475569; font-size:.82rem; }}
.cmp {{ width:100%; border-collapse:separate; border-spacing:0; background:#fff; border:1px solid #E2E8F0; border-radius:16px; overflow:hidden; font-size:.9rem; }}
.cmp th {{ text-align:right; padding:12px 16px; font-size:.74rem; text-transform:uppercase; letter-spacing:.06em; color:#475569; background:#F8FAFC; border-bottom:1px solid #E2E8F0; }}
.cmp th:first-child, .cmp td:first-child {{ text-align:left; }}
.cmp td {{ text-align:right; padding:11px 16px; border-bottom:1px solid #EEF2F7; color:#1E293B; }}
.cmp tr:last-child td {{ border-bottom:0; }}
.cmp .hl {{ background:#F0FDFA; font-weight:700; color:#0D9488; }}

/* ---------- KPI cards ---------- */
.kpi {{ background:#fff; border:1px solid #E2E8F0; border-radius:16px; padding:16px 18px 14px; position:relative; overflow:hidden;
        box-shadow: 0 2px 10px rgba(0,0,0,.05); height: 100%; }}
.kpi:before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background: var(--accent, #0D9488); }}
.kpi:before {{ background:#0D9488 !important; }}
.kpi .lbl {{ font-size:.74rem; font-weight:600; color:#475569; text-transform:uppercase; letter-spacing:.06em; }}
.kpi .val {{ font-family:'Plus Jakarta Sans','Inter',sans-serif; font-size:1.65rem; font-weight:800; color:#1E293B; margin:.25rem 0 .1rem; line-height:1.15; }}
.kpi .val.txt {{ font-size:1.18rem; padding:.28rem 0 .12rem; }}
.kpi .sub {{ font-size:.8rem; color:#475569; }}
.kpi .up {{ color:{GREEN}; font-weight:600; }} .kpi .down {{ color:{RED}; font-weight:600; }}

/* ---------- Sections, notes, pills ---------- */
.sec {{ margin: 1.4rem 0 .6rem; }}
.sec h3 {{ font-size:1.12rem; margin:0; padding:0; }}
.sec p {{ color:#475569; font-size:.88rem; margin:.15rem 0 0; }}
.note {{ border-radius:12px; padding:12px 16px; font-size:.88rem; line-height:1.5; border:1px solid; margin:.4rem 0 .8rem; }}
.note.info {{ background:#F0FDFA; border-color:#99F6E4; color:#115E59; }}
.note.ok {{ background:#ECFDF3; border-color:#ABEFC6; color:#05603A; }}
.note.warn {{ background:#FFFAEB; border-color:#FEDF89; color:#7A4A04; }}
.pill {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:.75rem; font-weight:600; margin-right:6px; }}
.flow {{ display:flex; gap:10px; align-items:stretch; flex-wrap:wrap; }}
.flow .step {{ flex:1; min-width:200px; background:#fff; border:1px solid #E2E8F0; border-radius:16px; padding:14px 16px; }}
.flow .step .n {{ font-size:.7rem; font-weight:800; color:#0D9488; letter-spacing:.08em; }}
.flow .step .t {{ font-weight:700; color:#1E293B; margin:.15rem 0; }}
.flow .step .d {{ font-size:.82rem; color:#475569; }}
.flow .arrow {{ align-self:center; color:#94A3B8; font-size:1.4rem; font-weight:700; }}

/* ---------- Native widgets ---------- */
[data-testid="stVerticalBlockBorderWrapper"] > div:has(> [data-testid="stVerticalBlock"]) {{ }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 16px !important; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid #E2E8F0; }}
.stTabs [data-baseweb="tab"] {{ border-radius: 10px 10px 0 0; padding: 8px 16px; font-weight: 600; color: #475569; }}
.stTabs [aria-selected="true"] {{ color: #0D9488 !important; background: #fff; }}
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  border-radius: 10px; font-weight: 600; border: 1px solid #E2E8F0; padding: .5rem 1rem; }}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
  background: linear-gradient(90deg, #0F766E, #14B8A6); border: 0; color: #fff; box-shadow: 0 6px 16px rgba(15,118,110,.25); }}
[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; border: 1px solid #E2E8F0; }}
[data-testid="stMetric"] {{ background:#fff; border:1px solid #E2E8F0; border-radius:14px; padding:10px 14px; }}
[data-testid="stExpander"] details {{ border-radius: 12px; border-color: #E2E8F0; background: #fff; }}
</style>
"""


def apply_theme():
    st.markdown(CSS, unsafe_allow_html=True)
    pio.templates["dd"] = go.layout.Template(layout=go.Layout(
        font=dict(family="Inter, Segoe UI, sans-serif", size=12.5, color=INK),
        title=dict(font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=15, color=INK), x=0.01, xanchor="left"),
        colorway=SEQ, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(gridcolor="#EAF0F8", zerolinecolor="#D5DEEC", linecolor="#D5DEEC", ticks=""),
        yaxis=dict(gridcolor="#EAF0F8", zerolinecolor="#D5DEEC", linecolor="#D5DEEC", ticks=""),
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="#fff", bordercolor=BORDER, font=dict(color=INK)),
        margin=dict(l=10, r=10, t=56, b=20)))
    pio.templates.default = "plotly_white+dd"


def esc(x):
    return html.escape(str(x))


def page_header(chip, title, subtitle):
    st.markdown(f'<div class="hero"><span class="chip">{esc(chip)}</span><h1>{esc(title)}</h1>'
                f'<p>{subtitle}</p></div>', unsafe_allow_html=True)


def page_title(crumb, title, subtitle=""):
    st.markdown(f'<div class="pghead"><div><div class="crumb">{esc(crumb)}</div><h1>{esc(title)}</h1>'
                f'{f"<p>{subtitle}</p>" if subtitle else ""}</div></div>', unsafe_allow_html=True)


def action_card(number, title, desc):
    return f'<div class="action"><div class="n">{number}</div><div class="t">{esc(title)}</div><div class="d">{desc}</div></div>'


def checklist(items):
    rows = "".join(
        f"<div class='check'><div class='ic' style='background:{'#ECFDF3' if i['ok'] else '#FEF3F2'};"
        f"color:{GREEN if i['ok'] else RED}'>{'✓' if i['ok'] else '!'}</div>"
        f"<div><div class='r'>{esc(i['rule'])}</div><div class='d'>{esc(i['detail'])}</div></div></div>" for i in items)
    st.markdown(f"<div class='kpi' style='--accent:{GREEN if all(i['ok'] for i in items) else RED}'>{rows}</div>",
                unsafe_allow_html=True)


def compare_table(columns, rows, highlight=None):
    """columns: header labels; rows: list of (label, [values]); highlight: column index to emphasise."""
    head = "".join(f"<th>{esc(c)}</th>" for c in columns)
    body = "".join("<tr>" + f"<td>{esc(lbl)}</td>" + "".join(
        f"<td class='{'hl' if highlight is not None and j == highlight else ''}'>{v}</td>" for j, v in enumerate(vals, start=1))
        + "</tr>" for lbl, vals in rows)
    st.markdown(f"<table class='cmp'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>", unsafe_allow_html=True)


def kpi_card(label, value, sub="", accent=BLUE):
    return (f'<div class="kpi" style="--accent:{accent}"><div class="lbl">{esc(label)}</div>'
            f'<div class="val{" txt" if len(str(value)) > 11 else ""}">{value}</div><div class="sub">{sub}</div></div>')


def kpi_row(cards):
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        col.markdown(kpi_card(*card), unsafe_allow_html=True)


def section(title, caption=""):
    st.markdown(f'<div class="sec"><h3>{esc(title)}</h3>{f"<p>{caption}</p>" if caption else ""}</div>',
                unsafe_allow_html=True)


def note(text, kind="info"):
    st.markdown(f'<div class="note {kind}">{text}</div>', unsafe_allow_html=True)


def pill(text, color):
    return f'<span class="pill" style="background:{color}22;color:{color};border:1px solid {color}55">{esc(text)}</span>'


# Streamlit >= 1.52 sizes charts with width="stretch"; older versions (e.g. 1.50 on Python 3.9) use
# use_container_width and treat unknown keywords as deprecated Plotly options (shown as warnings).
_STRETCH = ({"width": "stretch"} if "width" in inspect.signature(st.plotly_chart).parameters
            else {"use_container_width": True})


def chart(fig, height=380, key=None):
    fig.update_layout(height=height)
    st.plotly_chart(fig, config={"displaylogo": False, "displayModeBar": "hover"}, key=key, **_STRETCH)


def money(x, d=2):
    return f"{x:,.{d}f}"


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"
