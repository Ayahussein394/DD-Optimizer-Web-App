import streamlit as st

from core import portfolio as PF
from ui import nav, state as S
from ui.theme import note, page_title, section


def render():
    page_title("Workspace", "Settings", "Your budget and business preferences. The optimizer uses them on every run.")
    s = S.SS.settings
    with st.form("settings_form"):
        section("Cash & returns")
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input("Daily early-payment budget", 10.0, 100_000.0, float(s["daily_budget"]), 25.0,
                                 help="Maximum amount paid out early on any one day.")
        coc = c2.number_input("Cost of capital (% per year)", 1.0, 40.0, float(s["cost_of_capital"] * 100), 0.5,
                              help="Minimum annual return an early payment must beat.") / 100
        currency = c3.text_input("Currency symbol (display only)", s["currency"], max_chars=4)
        section("Discount policy")
        c1, c2, c3 = st.columns(3)
        max_disc = c1.slider("Maximum discount to request", 0.01, 0.05, float(s["max_discount"]), 0.005, format="%.3f")
        max_days = c2.slider("Pay at most this many days early", 15, 45, int(s["max_days_early"]), 1,
                             help="Standard terms are Net 60; 45 means the earliest payment is on day 15.")
        market = c3.selectbox("Supplier market conditions (assumed)", list(PF.MARKET_SHIFT), index=list(PF.MARKET_SHIFT).index(s["market"]),
                              help="Tight or distressed markets raise every supplier's urgency.")
        section("Benchmark program", "Used for comparison on the Impact page")
        c1, c2 = st.columns(2)
        fixed_rate = c1.slider("Fixed program discount", 0.005, 0.05, float(s["fixed_rate"]), 0.005, format="%.3f")
        fixed_days = c2.slider("Fixed program: days paid early", 5, 45, int(s["fixed_days"]), 1)
        with st.expander("Advanced: supplier assumptions (highest annual cost of a discount each urgency group is assumed to accept)"):
            c1, c2, c3 = st.columns(3)
            rh = c1.number_input("High urgency (%)", 5.0, 100.0, float(s["res_high"] * 100), 1.0) / 100
            rm = c2.number_input("Medium urgency (%)", 5.0, 100.0, float(s["res_medium"] * 100), 1.0) / 100
            rl = c3.number_input("Low urgency (%)", 5.0, 100.0, float(s["res_low"] * 100), 1.0) / 100
            st.caption("Defaults: 40% / 25% / 15%. Assumed minimum cash kept by suppliers: 95% (High), 97% (Medium), 99% (Low). "
                       "These are modelling assumptions, not observed data.")
        b1, b2, _ = st.columns([1.2, 1, 3])
        save = b1.form_submit_button("Save and re-optimise", type="primary")
        reset = b2.form_submit_button("Reset to defaults")
    if save:
        S.SS.settings.update(daily_budget=float(budget), cost_of_capital=float(coc), currency=currency, max_discount=float(max_disc),
                             max_days_early=int(max_days), market=market, fixed_rate=float(fixed_rate), fixed_days=int(fixed_days),
                             res_high=float(rh), res_medium=float(rm), res_low=float(rl))
        with st.spinner("Re-optimising your payment plan..."):
            S.run_optimization()
        nav.go("plan")
    if reset:
        S.SS.settings = dict(PF.DEFAULT_SETTINGS)
        with st.spinner("Re-optimising with default settings..."):
            S.run_optimization()
        st.rerun()
    note("Defaults reproduce the reference scenario of the underlying research (budget 300/day, 12% cost of capital, "
         "Net 60, discounts 1–5%, up to 45 days early).", "info")
