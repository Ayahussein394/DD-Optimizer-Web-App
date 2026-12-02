import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import portfolio as PF
from ui import nav, state as S
from ui.charts import tier_donut
from ui.theme import (BLUE, GREEN, NAVY_700, RED, TEAL, TIER_COLORS, action_card, chart, kpi_row, note,
                      section)


def render():
    pf, p = S.SS.portfolio, S.plan()
    approved_f, k = S.approved_result(p)
    rec = p["frames"][PF.PLAN]
    st.markdown(
        f"<div class='hero'><span class='chip'>{S.SS.portfolio_name}</span>"
        f"<h1>Pay suppliers early — and get paid for it</h1>"
        f"<p>{len(pf):,} {S.invoice_label().lower()} worth {S.money(pf['InvoiceAmount'].sum(), 0)}. Your current plan pays "
        f"<b>{int(k['Invoices_Paid_Early'])}</b> of them early and saves <b>{S.money(k['Buyer_Net_Savings'])}</b> after "
        f"financing costs, while suppliers get their cash on average <b>{k['Value_Weighted_Days_Accelerated']:.0f} days sooner</b>.</p></div>",
        unsafe_allow_html=True)
    if S.plan_is_stale():
        note("Your settings or invoices changed since the last optimization. Open <b>Payment Plan</b> and press "
             "<b>Run optimization</b> to refresh the recommendations.", "warn")

    high = pf[pf["Urgency_Level"] == "High"]
    fixed = p["kpi"].loc[PF.FIXED]
    kpi_row([(S.invoice_label(), S.money(pf["InvoiceAmount"].sum(), 0), f"{len(pf):,} invoices · {pf['customerID'].nunique()} customer accounts", NAVY_700),
             ("High late-payment risk", f"{len(high)} invoices", f"{S.money(high['InvoiceAmount'].sum(), 0)} · highest {S.URG_SHORT.lower()}", RED),
             ("Approved early payments", f"{int(k['Invoices_Paid_Early'])}", f"{S.money(k['Early_Payment_Expenditure'], 0)} paid early", BLUE),
             ("Projected net saving", S.money(k["Buyer_Net_Savings"]),
              f"vs {S.money(fixed['Buyer_Net_Savings'])} with a fixed {S.SS.settings['fixed_rate']:.0%} program", GREEN),
             ("Annualised return on funding", f"{S.annualised_return(k):.1%}" if S.annualised_return(k) else "—",
              f"vs {p['settings']['cost_of_capital']:.0%} cost of capital", TEAL)])

    section("Next steps")
    cols = st.columns(4)
    steps = [(len(high), "Review high-urgency invoices", "Invoices most likely to be paid late by the customer — the supplier is assumed to need cash most.", "invoices", "Review invoices"),
             (int((rec["Days_Early"] > 0).sum()), "Approve the payment plan", "Check each recommended discount and payment date, exclude any you don't want.", "plan", "Review payment plan"),
             (S.money(k["Buyer_Net_Savings"], 0), "Compare the impact", "Your plan vs standard terms vs a fixed discount program.", "impact", "See impact"),
             ("PDF · Excel", "Generate reports", "Management report, payment workbook and early-payment offer notices.", "reports", "Generate reports")]
    for col, (n, t, d, page, label) in zip(cols, steps):
        with col:
            st.markdown(action_card(n, t, d), unsafe_allow_html=True)
            if st.button(label, key=f"go_{page}", width="stretch"):
                if page == "invoices":
                    st.session_state["inv_tier_preset"] = ["High"]
                nav.go(page)

    c1, c2 = st.columns([1.6, 1])
    with c1, st.container(border=True):
        e = approved_f[approved_f["Days_Early"] > 0]
        wk = e.set_index("Payment_Date")["Supplier_Cash"].resample("W-MON").sum()
        fig = go.Figure(go.Bar(x=wk.index, y=wk.values, marker_color=BLUE, name="Early payments",
                               hovertemplate="Week of %{x|%d %b %Y}<br>%{y:,.2f}<extra></extra>"))
        fig.update_layout(title="Cash going out early, by week", yaxis_title=f"Paid early ({S.cur() or 'amount'})")
        chart(fig, 340)
    with c2, st.container(border=True):
        chart(tier_donut(pf), 340)

    section("Top opportunities", "Approved early payments with the largest net saving")
    top = approved_f[approved_f["Days_Early"] > 0].nlargest(8, "Buyer_Net_Savings")
    show = pd.DataFrame({"Customer account": top["customerID"], "Invoice": top["invoiceNumber"].astype(str),
                         "Amount": top["InvoiceAmount"], S.URG_SHORT: top["Urgency_Level"], "Pay on": top["Payment_Date"].dt.date,
                         "Days early": top["Days_Early"], "Discount": top["Discount_Rate"], "Net saving": top["Buyer_Net_Savings"]})
    st.dataframe(show.style.format({"Amount": "{:,.2f}", "Discount": "{:.1%}", "Net saving": "{:,.3f}"})
                 .map(lambda v: f"color:{TIER_COLORS.get(v, '#1E293B')};font-weight:600", subset=[S.URG_SHORT]),
                 hide_index=True, width="stretch")
    note(S.ASSUMPTION_NOTE, "info")
