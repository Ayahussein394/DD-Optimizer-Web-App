"""Cash Planner: a simple buyer view of the approved plan — how much cash, when, and which payments save most."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui import nav, state as S
from ui.charts import df_show
from ui.theme import AMBER, BLUE, GREEN, chart, kpi_row, note, page_title, section


def render():
    p = S.plan()
    s = p["settings"]
    mine_f, k = S.approved_result(p)
    e = mine_f[mine_f["Days_Early"] > 0].copy()
    page_title("Cash Planner", "Your cash plan",
               "Three simple answers for the buyer: how much cash you need, when you pay it, and which payments save the most.")
    if S.plan_is_stale():
        note("Your settings changed after the last optimization — results below use the previous run.", "warn")
    if e.empty:
        note("No early payments are approved yet. Approve recommendations on the Payment Plan first.", "warn")
        if st.button("Review payment plan", type="primary"):
            nav.go("plan")
        return

    ann = S.annualised_return(k) or 0.0
    cash, saving = k["Early_Payment_Expenditure"], k["Buyer_Net_Savings"]
    kpi_row([("Cash you pay early", S.money(cash, 0), f"for {int(k['Invoices_Paid_Early'])} invoices", BLUE),
             ("Money you save", S.money(saving), "after the cost of using your cash early", GREEN),
             ("Is it worth it?", "Yes" if ann > s["cost_of_capital"] else "No",
              f"your cash earns {ann:.1%} a year — more than the {s['cost_of_capital']:.0%} it costs you"
              if ann > s["cost_of_capital"] else f"your cash earns only {ann:.1%} a year", AMBER)])
    note(f"<b>In short:</b> you pay {S.money(cash, 0)} to suppliers earlier than needed, and in return you save "
         f"<b>{S.money(saving)}</b>.", "ok" if saving > 0 else "info")
    if not S.is_reference(p):
        note("Interactive scenario: figures reflect your settings, approvals or uploaded invoices — they are not research results.", "info")

    # 1 · When do I pay?
    section("1. When do you pay?", "Cash paid early in each month")
    e["Month"] = e["Payment_Date"].dt.to_period("M").dt.to_timestamp()
    m = e.groupby("Month").agg(Payments=("invoiceNumber", "count"), Cash=("Early_Spend", "sum"),
                               Saving=("Buyer_Net_Savings", "sum")).reset_index()
    fig = go.Figure(go.Bar(x=m["Month"].dt.strftime("%b %Y"), y=m["Cash"], marker_color=BLUE,
                           text=[S.money(v, 0) for v in m["Cash"]], textposition="outside",
                           hovertemplate="%{x}: %{y:,.0f} paid early<extra></extra>"))
    fig.update_layout(yaxis=dict(title="Cash paid early", range=[0, float(m["Cash"].max()) * 1.18]), showlegend=False)
    c1, c2 = st.columns([1.5, 1])
    with c1:
        chart(fig, height=320, key="cp_monthly")
    with c2:
        t = pd.DataFrame({"Month": m["Month"].dt.strftime("%b %Y"), "Payments": m["Payments"],
                          "Cash paid": m["Cash"], "You save": m["Saving"]})
        df_show(t, column_config={"Cash paid": st.column_config.NumberColumn(format="%.0f"),
                                  "You save": st.column_config.NumberColumn(format="%.2f")})

    # 2 · Which payments save the most?
    section("2. Which payments save you the most?", "Your 10 best early payments")
    top = e.nlargest(10, "Buyer_Net_Savings")
    t = pd.DataFrame({"Invoice": top["invoiceNumber"].astype(str), "Customer account": top["customerID"],
                      "Invoice amount": top["InvoiceAmount"], "Pay on": top["Payment_Date"].dt.strftime("%d %b %Y"),
                      "Days early": top["Days_Early"].astype(int), "Discount": top["Discount_Rate"],
                      "You save": top["Buyer_Net_Savings"]})
    df_show(t, column_config={"Invoice amount": st.column_config.NumberColumn(format="%.2f"),
                              "Discount": st.column_config.NumberColumn(format="percent"),
                              "You save": st.column_config.NumberColumn(format="%.2f")})
