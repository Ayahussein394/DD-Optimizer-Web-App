"""DD Optimizer — early-payment (dynamic discounting) workspace for buyers paying SME suppliers.

Run:  python -m streamlit run app.py
The research methodology lives unchanged in core/; the screens in views/ only call it.
"""
import streamlit as st

st.set_page_config(page_title="DD Optimizer · Early-payment workspace", page_icon="assets/icon.svg",
                   layout="wide", initial_sidebar_state="expanded")

from core import pipeline as P  # noqa: E402
from ui import nav, state as S  # noqa: E402
from ui.theme import apply_theme  # noqa: E402
from views import (cash_planner, data_sources, how_it_works, impact, invoices, overview, plan, reports, scenarios,  # noqa: E402
                   settings, strategies)

apply_theme()
st.logo("assets/logo.svg", icon_image="assets/icon.svg", size="large")

if "plan_key" not in st.session_state:          # first load: train the model (cached) and build the default plan
    loader = st.empty()

    def _loading(step):
        steps = ["Loading invoices and customer payment histories", "Training the payment-delay model",
                 "Building your first early-payment plan"]
        rows = "".join(f"<div style='padding:6px 0;color:{'#fff' if i <= step else '#8A8A8A'}'>"
                       f"{'✓' if i < step else ('◌' if i == step else '○')}&nbsp;&nbsp;{s}</div>" for i, s in enumerate(steps))
        loader.markdown(f"<div class='hero' style='max-width:720px;margin:8vh auto'><span class='chip'>Setting up your workspace</span>"
                        f"<h1>DD Optimizer</h1><p style='margin-bottom:12px'>First start only — about a minute.</p>{rows}</div>",
                        unsafe_allow_html=True)

    _loading(0); P.get_prep()
    _loading(1); P.get_stage1()
    _loading(2); S.init()
    loader.empty()
S.init()

nav.PAGES.update({
    "overview": st.Page(overview.render, title="Dashboard", icon=":material/space_dashboard:", url_path="dashboard", default=True),
    "invoices": st.Page(invoices.render, title="Invoices", icon=":material/receipt_long:", url_path="invoices"),
    "plan": st.Page(plan.render, title="Payment Plan", icon=":material/event_available:", url_path="plan"),
    "impact": st.Page(impact.render, title="Impact", icon=":material/trending_up:", url_path="impact"),
    "cash": st.Page(cash_planner.render, title="Cash Planner", icon=":material/account_balance_wallet:", url_path="cash-planner"),
    "strategies": st.Page(strategies.render, title="Strategy comparison", icon=":material/compare_arrows:", url_path="strategies"),
    "scenarios": st.Page(scenarios.render, title="Scenario simulation", icon=":material/science:", url_path="scenarios"),
    "reports": st.Page(reports.render, title="Reports", icon=":material/description:", url_path="reports"),
    "data": st.Page(data_sources.render, title="Invoice data", icon=":material/upload_file:", url_path="data"),
    "settings": st.Page(settings.render, title="Settings", icon=":material/tune:", url_path="settings"),
    "help": st.Page(how_it_works.render, title="How it works", icon=":material/help:", url_path="how-it-works"),
})
pg = st.navigation({"": [nav.PAGES[k] for k in ("overview", "invoices", "plan", "impact", "cash")],
                    "Analysis": [nav.PAGES["strategies"], nav.PAGES["scenarios"]],
                    "Workspace": [nav.PAGES[k] for k in ("reports", "data", "settings", "help")]})

with st.sidebar:
    p = S.plan()
    _, k = S.approved_result(p)
    stale = "<br><span style='color:#FEC84B'>● Settings changed — re-run</span>" if S.plan_is_stale() else ""
    st.markdown(
        f"<div class='sb-card'><span class='sb-dot'></span><b>{S.SS.portfolio_name}</b><br>"
        f"{len(S.SS.portfolio):,} invoices · {S.SS.portfolio['customerID'].nunique()} customer accounts<br>"
        f"Budget <b>{S.money(S.SS.settings['daily_budget'], 0)}</b>/day · cost of capital {S.SS.settings['cost_of_capital']:.0%}<br>"
        f"Plan: <b>{int(k['Invoices_Paid_Early'])}</b> early payments · net saving <b>{S.money(k['Buyer_Net_Savings'])}</b>{stale}<br>"
        + ("<span style='color:#86EFAC'>● Research reference settings</span>" if S.is_reference(p)
           else "<span style='color:#D4D4D4'>● Interactive scenario (not research results)</span>") + "</div>",
        unsafe_allow_html=True)

pg.run()
