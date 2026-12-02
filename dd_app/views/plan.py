import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import portfolio as PF
from ui import nav, state as S
from ui.theme import BLUE, GREEN, NAVY_700, RED, TEAL, TIER_COLORS, chart, kpi_row, note, page_title


def _controls():
    s = S.SS.settings
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.4, 1])
        budget = c1.number_input(f"Daily early-payment budget ({S.cur() or 'amount'})", min_value=10.0, max_value=100_000.0,
                                 value=float(s["daily_budget"]), step=25.0,
                                 help="The most you are willing to pay out early on any single day.")
        coc = c2.number_input("Cost of capital (% per year)", min_value=1.0, max_value=40.0,
                              value=float(s["cost_of_capital"] * 100), step=0.5,
                              help="What your cash earns or costs elsewhere. Early payments must beat this return.") / 100
        market = c3.selectbox("Supplier market conditions (assumed)", list(PF.MARKET_SHIFT), index=list(PF.MARKET_SHIFT).index(s["market"]),
                              help="Under stress, suppliers value early cash more and accept higher discounts.")
        c4.write(""); c4.write("")
        run = c4.button("Run optimization", type="primary", width="stretch")
        st.caption(f"Discounts up to {s['max_discount']:.0%} · up to {s['max_days_early']} days early · standard terms Net 60. "
                   "More options in Settings.")
    if run:
        S.SS.settings.update(daily_budget=float(budget), cost_of_capital=float(coc), market=market)
        with st.spinner("Optimising every invoice's payment date and discount..."):
            S.run_optimization()
        st.toast("Payment plan updated", icon="✅")
        st.rerun()
    elif (float(budget), round(coc, 6), market) != (float(s["daily_budget"]), round(s["cost_of_capital"], 6), s["market"]) or S.plan_is_stale():
        note("Settings differ from the last run — press <b>Run optimization</b> to update the plan.", "warn")


def render():
    page_title("Payment Plan", "Recommended early payments",
               "Set your budget, run the optimizer, then approve the early payments you want to make.")
    _controls()
    p = S.plan()
    rec = p["frames"][PF.PLAN]
    approved_f, k = S.approved_result(p)
    n_rec = int((rec["Days_Early"] > 0).sum())
    budget = p["settings"]["daily_budget"]
    kpi_row([("Recommended", f"{n_rec}", f"of {len(rec)} invoices · {p['solver']['seconds']:.1f}s to optimise", NAVY_700),
             ("Approved", f"{int(k['Invoices_Paid_Early'])}", f"{n_rec - int(k['Invoices_Paid_Early'])} excluded", GREEN),
             ("Paid early", S.money(k["Early_Payment_Expenditure"], 0), f"peak day {S.money(k['Peak_Daily_Early_Spend'], 0)} of {S.money(budget, 0)}", BLUE),
             ("Discounts captured", S.money(k["Discount_Savings"]), f"avg {k['Avg_Discount_Rate_Early']:.2%} of invoice value", TEAL),
             ("Net saving", S.money(k["Buyer_Net_Savings"]), f"after {S.money(k['Buyer_Financing_Cost'])} financing cost", GREEN)])
    checks = p["checks"].loc[PF.PLAN].dropna().astype(bool)
    if checks.all():
        note("✓ Every recommendation respects your daily budget and cost of capital, and stays within the assumed supplier "
             "minimum cash and acceptance limits.", "ok")
    else:
        note("Some checks did not pass: " + ", ".join(checks[~checks].index), "warn")

    tab1, tab2, tab3 = st.tabs(["Review & approve", "Payment calendar", "By customer account"])
    with tab1:
        r = rec[rec["Days_Early"] > 0].copy()
        r["invoiceNumber"] = r["invoiceNumber"].astype(str)
        r = r.sort_values(["Scenario_Urgency_Score", "Buyer_Net_Savings"], ascending=False).reset_index(drop=True)
        b1, b2, b3, _ = st.columns([1, 1.3, 1, 3])
        if b1.button("Approve all"):
            S.SS.approved = set(r["invoiceNumber"]); S.SS.editor_version += 1; st.rerun()
        if b2.button("Approve high assumed urgency only"):
            S.SS.approved = set(r.loc[r["Urgency_Level"] == "High", "invoiceNumber"]); S.SS.editor_version += 1; st.rerun()
        if b3.button("Clear all"):
            S.SS.approved = set(); S.SS.editor_version += 1; st.rerun()
        table = pd.DataFrame({"Approve": r["invoiceNumber"].isin(S.SS.approved), "Priority": range(1, len(r) + 1),
                              "Customer account": r["customerID"], "Invoice": r["invoiceNumber"], S.URG_SHORT: r["Urgency_Level"],
                              "Amount": r["InvoiceAmount"], "Pay on": r["Payment_Date"].dt.date, "Days early": r["Days_Early"],
                              "Discount": r["Discount_Rate"], "Supplier receives": r["Supplier_Cash"], "Net saving": r["Buyer_Net_Savings"]})
        edited = st.data_editor(table, hide_index=True, width="stretch", height=460, key=f"editor_{S.SS.editor_version}",
                                disabled=[c for c in table.columns if c != "Approve"],
                                column_config={"Approve": st.column_config.CheckboxColumn(help="Untick to keep this invoice on standard terms"),
                                               S.URG_SHORT: st.column_config.TextColumn(help=S.URG + " — a modelling assumption"),
                                               "Priority": st.column_config.NumberColumn(help="1 = highest predicted late-payment risk / assumed supplier urgency"),
                                               "Amount": st.column_config.NumberColumn(format="%.2f"),
                                               "Discount": st.column_config.NumberColumn(format="percent"),
                                               "Supplier receives": st.column_config.NumberColumn(format="%.2f"),
                                               "Net saving": st.column_config.NumberColumn(format="%.3f")})
        new_set = set(edited.loc[edited["Approve"], "Invoice"])
        if new_set != S.SS.approved:
            S.SS.approved = new_set
            st.rerun()
        st.caption("Priority follows predicted late-payment risk (assumed supplier urgency). Excluding an invoice keeps it on "
                   "standard terms; the rest of the plan is unchanged.")
        c1, c2 = st.columns([1, 1])
        if c1.button("Review impact", type="primary"):
            nav.go("impact")
        if c2.button("Generate report"):
            nav.go("reports")
    with tab2:
        e = approved_f[approved_f["Days_Early"] > 0]
        d = e.groupby("Payment_Date")["Supplier_Cash"].sum()
        fig = go.Figure(go.Bar(x=d.index, y=d.values, marker_color=BLUE, name="Approved early payments",
                               hovertemplate="%{x|%d %b %Y}: %{y:,.2f}<extra></extra>"))
        fig.add_hline(y=budget, line_dash="dash", line_color=RED, annotation_text=f"Daily budget {S.money(budget, 0)}",
                      annotation_position="top left")
        fig.update_layout(title="Early payments per day vs your daily budget", yaxis_title=f"Paid early ({S.cur() or 'amount'})")
        with st.container(border=True):
            chart(fig, 380)
        wk = (e.assign(Week=e["Payment_Date"].dt.to_period("W-SUN").dt.start_time)
              .groupby("Week").agg(Invoices=("invoiceNumber", "count"), Paid=("Supplier_Cash", "sum"), Saving=("Buyer_Net_Savings", "sum"))
              .reset_index())
        wk["Week"] = wk["Week"].dt.date
        st.dataframe(wk, hide_index=True, width="stretch", column_config={
            "Week": st.column_config.DateColumn("Week starting"), "Paid": st.column_config.NumberColumn("Paid early", format="%.2f"),
            "Saving": st.column_config.NumberColumn("Net saving", format="%.3f")})
    with tab3:
        sup = PF.supplier_table(approved_f)
        c1, c2 = st.columns([1.2, 1])
        with c1:
            st.dataframe(sup, hide_index=True, width="stretch", height=420, column_config={
                c: st.column_config.NumberColumn(format="%.2f") for c in ["Invoice value", "Paid early", "Discount", "Net saving", "Avg days early"]})
        with c2, st.container(border=True):
            top = sup.head(10).iloc[::-1]
            tiers = approved_f.groupby("customerID")["Urgency_Level"].agg(lambda s: s.mode().iloc[0])
            fig = go.Figure(go.Bar(x=top["Net saving"], y=top["Customer account"], orientation="h",
                                   marker_color=[TIER_COLORS.get(tiers.get(s, "Low"), BLUE) for s in top["Customer account"]]))
            fig.update_layout(title="Top 10 customer accounts by net saving<br><sup>colour = assumed supplier urgency (based on predicted late-payment risk)</sup>", xaxis_title="Net saving")
            chart(fig, 420)
