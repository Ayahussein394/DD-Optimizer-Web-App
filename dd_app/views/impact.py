import plotly.graph_objects as go
import streamlit as st

from core import portfolio as PF
from core.config import TIERS
from ui import nav, state as S
from ui.theme import (AMBER, BLUE, GREEN, RED, SLATE, TIER_COLORS, chart, checklist, compare_table, kpi_row, note,
                      page_title, section)


def _band(k, e, budget, a):
    ann = S.annualised_return(k) or 0.0
    face = e["InvoiceAmount"].sum()
    return f"""<div class="band">
      <div class="cell"><div class="lbl">You save</div><div class="big">{S.money(k['Buyer_Net_Savings'])}</div>
        <div class="sub">net of financing cost · {ann:.1%} annualised return vs {a['buyer_cost_of_capital_apr']:.0%} cost of capital</div></div>
      <div class="cell"><div class="lbl">Early-payment funding</div><div class="mid">{S.money(k['Early_Payment_Expenditure'], 0)}</div>
        <div class="sub">{int(k['Invoices_Paid_Early'])} invoices · busiest day {k['Peak_Daily_Early_Spend'] / budget:.0%} of budget</div></div>
      <div class="cell"><div class="lbl">Supplier invoices settled early</div><div class="mid">{S.money(face, 0)}</div>
        <div class="sub">{e['customerID'].nunique()} customer accounts · supplier gives up {S.money(k['Discount_Savings'])} ({k['Avg_Discount_Rate_Early']:.2%})</div></div>
      <div class="cell"><div class="lbl">Suppliers paid sooner by</div><div class="mid">{k['Value_Weighted_Days_Accelerated']:.0f} days</div>
        <div class="sub">on average, versus standard Net 60 terms</div></div></div>"""


def render():
    p = S.plan()
    a, s = p["assumptions"], p["settings"]
    mine_f, k = S.approved_result(p)
    e = mine_f[mine_f["Days_Early"] > 0]
    page_title("Impact", "What your payment plan achieves",
               f"Based on the {int(k['Invoices_Paid_Early'])} early payments you approved, with a "
               f"{S.money(s['daily_budget'], 0)} daily budget and {s['cost_of_capital']:.0%} cost of capital.")
    if S.plan_is_stale():
        note("Your settings changed after the last optimization — results below use the previous run.", "warn")
    if k["Invoices_Paid_Early"] == 0:
        note("No early payments are approved yet. Approve recommendations on the Payment Plan to see their impact.", "warn")
        if st.button("Review payment plan", type="primary"):
            nav.go("plan")
        return
    st.markdown(_band(k, e, s["daily_budget"], a), unsafe_allow_html=True)
    std, fixed = p["kpi"].loc[PF.STANDARD], p["kpi"].loc[PF.FIXED]
    rules = PF.compliance(mine_f, s, a)
    n_ok = sum(r["ok"] for r in rules)
    gain_fixed, gain_std = k["Buyer_Net_Savings"] - fixed["Buyer_Net_Savings"], k["Buyer_Net_Savings"] - std["Buyer_Net_Savings"]
    sign = lambda v: ("+" if v >= 0 else "−") + S.money(abs(v))  # noqa: E731
    kpi_row([("vs fixed discount program", sign(gain_fixed),
              f"{S.money(fixed['Buyer_Net_Savings'])} with {s['fixed_rate']:.0%} for {s['fixed_days']} days early", GREEN if gain_fixed >= 0 else RED),
             ("vs standard terms", sign(gain_std), "paying every invoice on day 60 saves nothing", GREEN if gain_std >= 0 else RED),
             ("Budget and rules", f"{n_ok} of {len(rules)} met", "see the check at the bottom of this page", GREEN if n_ok == len(rules) else RED)])
    if S.is_reference(p):
        note("These figures equal the research reference result (demo portfolio, reference settings, all recommendations approved).", "ok")
    else:
        note("Interactive scenario: figures reflect your settings, approvals or uploaded invoices — they are not research results.", "info")
    note(S.ASSUMPTION_NOTE, "info")

    # 1 · Comparison (most important context first)
    section("Compared with other ways of paying", "Same invoices, same budget and assumed supplier rules")
    cols = st.columns([1.35, 1])
    with cols[0]:
        def row(lbl, key, fmt):
            return (lbl, [fmt(std[key]), fmt(fixed[key]), fmt(k[key])])
        money = lambda v: S.money(v)  # noqa: E731
        ann = {n: S.annualised_return(x) for n, x in [("std", std), ("fixed", fixed), ("mine", k)]}
        compare_table(["", "Standard terms", f"Fixed {s['fixed_rate']:.0%} discount", "Your plan"], [
            row("Net saving", "Buyer_Net_Savings", money),
            row("Invoices paid early", "Invoices_Paid_Early", lambda v: f"{int(v)}"),
            row("Early-payment funding", "Early_Payment_Expenditure", lambda v: S.money(v, 0)),
            row("Average discount", "Avg_Discount_Rate_Early", lambda v: f"{v:.2%}" if v else "—"),
            ("Annualised return on funding", [f"{ann[x]:.1%}" if ann[x] else "—" for x in ("std", "fixed", "mine")]),
            row("Suppliers paid sooner by", "Value_Weighted_Days_Accelerated", lambda v: f"{v:.1f} days"),
        ], highlight=3)
    with cols[1], st.container(border=True):
        names = ["Standard terms", "Fixed discount", "Your plan"]
        vals = [std["Buyer_Net_Savings"], fixed["Buyer_Net_Savings"], k["Buyer_Net_Savings"]]
        fig = go.Figure(go.Bar(x=vals, y=names, orientation="h", marker_color=[SLATE, AMBER, BLUE],
                               text=[S.money(v) for v in vals], textposition="outside", cliponaxis=False))
        fig.update_layout(title="Net saving", xaxis_title="", margin=dict(l=10, r=60, t=50, b=10))
        chart(fig, 290)

    # 2 · How the saving is made and where the funding goes
    section("How the saving is made", "Discounts captured minus the cost of paying early")
    c1, c2 = st.columns([1.15, 1])
    with c1, st.container(border=True):
        fig = go.Figure(go.Waterfall(
            x=["Discounts captured", "Financing cost", "Net saving"], measure=["relative", "relative", "total"],
            y=[k["Discount_Savings"], -k["Buyer_Financing_Cost"], 0],
            text=[S.money(k["Discount_Savings"]), "−" + S.money(k["Buyer_Financing_Cost"]), S.money(k["Buyer_Net_Savings"])],
            textposition="outside", connector=dict(line=dict(color="#C9D3E6")),
            increasing=dict(marker=dict(color=BLUE)), decreasing=dict(marker=dict(color=AMBER)), totals=dict(marker=dict(color=GREEN))))
        fig.update_traces(cliponaxis=False)
        fig.update_layout(title="Saving breakdown", showlegend=False, yaxis_title=f"Amount ({S.cur() or 'currency'})",
                          yaxis_range=[0, k["Discount_Savings"] * 1.18])
        chart(fig, 340)
    with c2, st.container(border=True):
        g = e.groupby("Urgency_Level")["Supplier_Cash"].sum().reindex(TIERS).fillna(0)
        fig = go.Figure(go.Pie(labels=[f"{t} assumed urgency" for t in g.index], values=g.values, hole=0.62, sort=False,
                               marker=dict(colors=[TIER_COLORS[t] for t in g.index], line=dict(color="#fff", width=2)),
                               textinfo="percent", hovertemplate="%{label}: %{value:,.2f}<extra></extra>"))
        fig.update_layout(title="Where the funding goes<br><sup>by assumed supplier urgency (based on predicted late-payment risk)</sup>",
                          annotations=[dict(text=f"<b>{S.money(g.sum(), 0)}</b><br>funded", showarrow=False, font=dict(size=15))])
        chart(fig, 340)

    # 3 · Funding vs budget
    section("Early-payment funding vs your budget", "Every payment day stays within the daily limit")
    daily = e.groupby("Payment_Date")["Supplier_Cash"].sum()
    with st.container(border=True):
        fig = go.Figure()
        fig.add_bar(x=daily.index, y=daily.values, name="Funding used", marker_color=BLUE,
                    hovertemplate="%{x|%d %b %Y}: %{y:,.2f}<extra></extra>")
        fig.add_scatter(x=[daily.index.min(), daily.index.max()], y=[s["daily_budget"]] * 2, mode="lines", name="Daily budget",
                        line=dict(color=RED, dash="dash", width=2))
        fig.update_layout(title=f"{len(daily)} payment days · average {S.money(daily.mean(), 0)} · busiest {S.money(daily.max(), 0)}",
                          yaxis_title="Paid early per day")
        chart(fig, 320)

    # 4 · Compliance
    section("Budget and rules check", "Verified on every approved payment · supplier rules are modelling assumptions")
    checklist(rules)

    st.write("")
    b1, b2, b3, _ = st.columns([1.2, 1.2, 1.4, 2])
    if b1.button("Review payment plan"):
        nav.go("plan")
    if b2.button("Compare strategies"):
        nav.go("strategies")
    if b3.button("Generate report", type="primary"):
        nav.go("reports")
