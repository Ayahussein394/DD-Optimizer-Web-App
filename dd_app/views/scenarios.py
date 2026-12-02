import plotly.graph_objects as go
import streamlit as st

from core import pipeline as P
from core import portfolio as PF
from ui import nav, state as S
from ui.theme import AMBER, BLUE, GREEN, NAVY_700, TEAL, chart, kpi_row, note, page_title, section

PRESETS = {
    "Cash squeeze": ({"daily_budget": 100.0}, "Only 100 per day available for early payments"),
    "Ample cash": ({"daily_budget": 600.0}, "Plenty of cash: 600 per day"),
    "Higher cost of capital": ({"cost_of_capital": 0.18}, "Money costs 18% a year instead of 12%"),
    "Tight supplier liquidity": ({"market": "Tight supplier liquidity"}, "Assumed: urgency scores +15 points"),
    "Supplier distress": ({"market": "Supplier distress"}, "Assumed: urgency scores +30 points (one tier up)"),
}


def _load(base, overrides):
    s = {**base, **overrides}
    st.session_state.update(sim_budget=float(s["daily_budget"]), sim_coc=float(s["cost_of_capital"] * 100), sim_market=s["market"])


def _use_budget(base, budget):
    _load(base, {"daily_budget": budget})
    st.session_state["sim_settings"] = {**base, "daily_budget": budget}


def _delta(new, old, fmt):
    d = new - old
    return f"<span class='{'up' if d >= 0 else 'down'}'>{'+' if d >= 0 else '−'}{fmt(abs(d))}</span> vs current"


def render():
    base = S.plan()
    bs = base["settings"]
    page_title("Analysis", "Scenario simulation",
               "Test how the plan would change if your cash, funding cost or supplier conditions changed — without touching "
               "your current plan until you choose to apply it.")
    if "sim_budget" not in st.session_state:
        _load(bs, {})
    st.markdown("**Start from a scenario**")
    cols = st.columns(len(PRESETS))
    for col, (name, (ov, desc)) in zip(cols, PRESETS.items()):
        col.button(name, key=f"pre_{name}", help=desc, width="stretch", on_click=_load, args=(bs, ov))
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.4, 1])
        budget = c1.number_input(f"Daily budget ({S.cur() or 'amount'})", 10.0, 100_000.0, step=25.0, key="sim_budget")
        coc = c2.number_input("Cost of capital (% per year)", 1.0, 40.0, step=0.5, key="sim_coc") / 100
        market = c3.selectbox("Supplier market conditions (assumed)", list(PF.MARKET_SHIFT), key="sim_market")
        c4.write(""); c4.write("")
        run = c4.button("Run simulation", type="primary", width="stretch")
    if run:
        st.session_state["sim_settings"] = {**bs, "daily_budget": float(budget), "cost_of_capital": float(coc), "market": market}
    sim_s = st.session_state.get("sim_settings")
    if sim_s:
        with st.spinner("Optimising the scenario..."):
            sim = P.plan_for(S.SS.portfolio, PF.settings_key(sim_s))
        o, b = sim["kpi"].loc[PF.PLAN], base["kpi"].loc[PF.PLAN]
        changes = [f"budget {S.money(sim_s['daily_budget'], 0)}/day" if sim_s["daily_budget"] != bs["daily_budget"] else "",
                   f"cost of capital {sim_s['cost_of_capital']:.0%}" if sim_s["cost_of_capital"] != bs["cost_of_capital"] else "",
                   sim_s["market"].lower() if sim_s["market"] != bs["market"] else ""]
        changes = [c for c in changes if c]
        section("Scenario result", "Changes: " + (", ".join(changes) if changes else "none — same as your current settings")
                + " · compared with all recommendations under your current settings")
        kpi_row([("Net saving", S.money(o["Buyer_Net_Savings"]), _delta(o["Buyer_Net_Savings"], b["Buyer_Net_Savings"], S.money), BLUE),
                 ("Invoices paid early", f"{int(o['Invoices_Paid_Early'])}",
                  _delta(o["Invoices_Paid_Early"], b["Invoices_Paid_Early"], lambda v: f"{int(v)}"), NAVY_700),
                 ("Early-payment funding", S.money(o["Early_Payment_Expenditure"], 0),
                  _delta(o["Early_Payment_Expenditure"], b["Early_Payment_Expenditure"], lambda v: S.money(v, 0)), TEAL),
                 ("Suppliers paid sooner by", f"{o['Value_Weighted_Days_Accelerated']:.1f} days",
                  _delta(o["Value_Weighted_Days_Accelerated"], b["Value_Weighted_Days_Accelerated"], lambda v: f"{v:.1f} d"), GREEN)])
        c1, c2 = st.columns([1.3, 1])
        with c1, st.container(border=True):
            fig = go.Figure()
            for label, plan, col in [("Current settings", base, "#C9D6F0"), ("Scenario", sim, BLUE)]:
                vals = [plan["kpi"].loc[x, "Buyer_Net_Savings"] for x in [PF.FIXED, PF.PLAN]]
                fig.add_bar(x=["Fixed discount program", "Optimized discounting"], y=vals, name=label, marker_color=col,
                            text=[S.money(v) for v in vals], textposition="outside", cliponaxis=False)
            fig.update_layout(title="Net saving: current settings vs scenario", barmode="group")
            chart(fig, 340)
        with c2:
            ok = all(i["ok"] for i in PF.compliance(sim["frames"][PF.PLAN], sim_s, sim["assumptions"]))
            note(("✓ The scenario plan respects the budget, your cost of capital and all supplier rules."
                  if ok else "Some rules are not met in this scenario."), "ok" if ok else "warn")
            better = o["Buyer_Net_Savings"] >= b["Buyer_Net_Savings"]
            note(f"In this scenario the optimized plan would {'save' if better else 'lose'} "
                 f"<b>{S.money(abs(o['Buyer_Net_Savings'] - b['Buyer_Net_Savings']))}</b> {'more' if better else 'of saving'} "
                 f"compared with your current settings.", "info")
            if st.button("Apply this scenario to my plan", type="primary", width="stretch"):
                S.SS.settings.update(daily_budget=sim_s["daily_budget"], cost_of_capital=sim_s["cost_of_capital"], market=sim_s["market"])
                with st.spinner("Updating your payment plan..."):
                    S.run_optimization()
                st.session_state.pop("sim_settings", None)
                nav.go("plan")
    else:
        note("Pick a scenario above or adjust the inputs, then press <b>Run simulation</b>.", "info")

    section("Find the right budget", "How the saving grows with the daily early-payment budget (re-optimised at 7 levels)")
    budgets = (50, 100, 150, 200, 300, 450, 600)
    key = (S.current_key(), budgets)
    if st.session_state.get("budget_curve_key") != key:
        st.caption("Takes about a minute the first time.")
        if not st.button("Analyse budget levels"):
            return
        st.session_state["budget_curve_key"] = key
    with st.spinner("Optimising at each budget level..."):
        bc = P.budget_curve_for(S.SS.portfolio, PF.settings_key(S.SS.settings), budgets)
    top = bc["Net savings"].max()
    enough = bc[bc["Net savings"] >= 0.99 * top]["Daily budget"].min()
    c1, c2 = st.columns([1.6, 1])
    with c1, st.container(border=True):
        fig = go.Figure()
        fig.add_scatter(x=bc["Daily budget"], y=bc["Net savings"], mode="lines+markers", name="Optimized discounting",
                        line=dict(color=BLUE, width=3), marker=dict(size=9))
        fig.add_scatter(x=bc["Daily budget"], y=bc["Fixed program savings"], mode="lines+markers", name="Fixed discount program",
                        line=dict(color=AMBER, width=3), marker=dict(size=9, symbol="square"))
        fig.add_vline(x=S.SS.settings["daily_budget"], line_dash="dash", line_color=GREEN, annotation_text="current budget")
        fig.update_layout(title="Net saving by daily budget", xaxis_title=f"Daily budget ({S.cur() or 'amount'})", yaxis_title="Net saving")
        chart(fig, 360)
    with c2:
        note(f"<b>Recommended budget: about {S.money(enough, 0)} per day.</b> It already achieves at least 99% of the maximum "
             f"saving ({S.money(top)}); more cash adds almost nothing.", "ok")
        if enough != S.SS.settings["daily_budget"]:
            st.button(f"Simulate {S.money(enough, 0)}/day", width="stretch", on_click=_use_budget, args=(bs, float(enough)))
