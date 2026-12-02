import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.optimizer import is_acceptable, offer_curve
from ui import nav, state as S
from ui.charts import gauge
from ui.theme import AMBER, BLUE, GREEN, MUTED, NAVY_700, RED, TIER_COLORS, chart, kpi_row, note, page_title, pill, section

STATUS_COLORS = {"Early payment approved": GREEN, "Excluded by you": AMBER, "Standard terms": "#94A3B8"}


def _detail(row, p):
    a = p["assumptions"]
    inv = row["invoiceNumber"]
    tier = row["Urgency_Level"]
    st.markdown(f"#### Invoice {inv} &nbsp; {pill(tier + ' assumed supplier urgency', TIER_COLORS[tier])}{pill(row['Status'], STATUS_COLORS[row['Status']])}",
                unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 1.15, 1.25])
    with c1, st.container(border=True):
        chart(gauge(row["Predicted_Late_Probability"], None), 230, key=f"g_{inv}")
        st.markdown(f"<div style='text-align:center;color:{MUTED};font-size:.84rem'>Predicted risk that the customer pays this invoice late: "
                    f"<b>{row['Predicted_Late_Probability']:.0%}</b></div>", unsafe_allow_html=True)
    with c2, st.container(border=True):
        st.markdown("**Why: the customer's payment history**")
        if row["Hist_Invoice_Count"] > 0:
            st.markdown(f"- Customer account **{row['customerID']}**: {int(row['Hist_Invoice_Count'])} earlier invoices settled before this one\n"
                        f"- {row['Hist_Late_Rate']:.0%} of them were paid late (avg {row['Hist_Avg_Days_Late']:.1f} days late)\n"
                        f"- They took {row['Hist_Avg_Days_To_Settle']:.0f} days to settle on average\n"
                        f"- Invoice of {S.money(row['InvoiceAmount'])} issued {row['InvoiceDate']:%d %b %Y}")
        else:
            note("No payment history for this customer account yet — the score relies on invoice details only, so treat it "
                 "as indicative.", "warn")
        st.caption("Late-payment risk is predicted from data. Supplier urgency is a modelling assumption derived from it "
                   "(an invoice likely to be paid late is assumed to leave the supplier with a cash gap) — not an observed measurement.")
    with c3, st.container(border=True):
        st.markdown("**Recommendation**")
        if row["Days_Early"] > 0:
            st.markdown(f"<div style='font-size:1.25rem;font-weight:800;color:#0D9488'>Pay on {row['Payment_Date']:%d %b %Y}</div>"
                        f"<div style='color:{MUTED}'>{int(row['Days_Early'])} days before the standard due date "
                        f"({row['Net60_Due_Date']:%d %b %Y})</div>", unsafe_allow_html=True)
            st.markdown(f"- Ask for a **{row['Discount_Rate']:.1%} discount** → supplier receives **{S.money(row['Supplier_Cash'])}**\n"
                        f"- Your net saving after financing cost: **{S.money(row['Buyer_Net_Savings'], 3)}**")
            approved = inv in S.SS.approved
            if approved:
                if st.button("Exclude from plan", key=f"ex_{inv}"):
                    S.SS.approved.discard(inv); S.SS.editor_version += 1; st.rerun()
            elif st.button("Approve early payment", key=f"ap_{inv}", type="primary"):
                S.SS.approved.add(inv); S.SS.editor_version += 1; st.rerun()
        else:
            st.markdown(f"<div style='font-size:1.15rem;font-weight:800;color:#0D9488'>Pay on the standard due date</div>"
                        f"<div style='color:{MUTED}'>{row['Net60_Due_Date']:%d %b %Y}</div>", unsafe_allow_html=True)
            st.caption("No early-payment offer is both within the assumed supplier acceptance limit and profitable for you within the "
                       "budget, so the optimizer keeps standard terms.")
    with st.expander("Compare alternative offers for this invoice"):
        curve = offer_curve(row["InvoiceAmount"], tier, a)
        if curve.empty:
            st.info("No discount in your allowed range is within the assumed supplier acceptance limit.")
            return
        fig = go.Figure()
        fig.add_bar(x=curve["Days_Early"], y=curve["Buyer_Net_Savings"], marker_color=[BLUE if v else "#C9D3E6" for v in curve["Profitable"]],
                    name="Net saving", hovertemplate="%{x} days early: %{y:.4f}<extra></extra>")
        fig.add_scatter(x=curve["Days_Early"], y=curve["Discount_Rate"], yaxis="y2", mode="lines", line=dict(color=AMBER, shape="hv", width=2.5),
                        name="Highest discount supplier accepts (assumed)")
        if row["Days_Early"] > 0:
            fig.add_vline(x=int(row["Days_Early"]), line_dash="dash", line_color=GREEN, annotation_text="recommended")
        fig.update_layout(title="Net saving by how early you pay (grey = not worth it)", xaxis_title="Days before standard due date",
                          yaxis2=dict(overlaying="y", side="right", tickformat=".1%", showgrid=False, range=[0, a["max_discount_rate"] * 1.15]))
        chart(fig, 330, key=f"c_{inv}")
        fixed_ok = bool(is_acceptable(a["static_discount_rate"], a["static_days_early"], [tier], a)[0])
        st.caption(f"Fixed program ({a['static_discount_rate']:.0%} for {a['static_days_early']} days early): "
                   f"{'within the assumed supplier acceptance limit' if fixed_ok else 'above the assumed supplier acceptance limit, so it would be declined'}. "
                   "The recommended date may differ from the single best point above because the daily budget is shared across invoices.")


def render():
    p = S.plan()
    t = S.status_table(p)
    page_title("Invoices", S.invoice_label(),
               "Every invoice is scored for payment-delay risk and checked for a profitable early-payment offer.")
    if S.plan_is_stale():
        note("Recommendations below come from your last optimization — settings have changed since. Re-run it on <b>Payment Plan</b>.", "warn")

    counts = t["Status"].value_counts()
    kpi_row([("All invoices", f"{len(t):,}", S.money(t["InvoiceAmount"].sum(), 0), NAVY_700),
             ("High assumed supplier urgency", f"{int((t['Urgency_Level'] == 'High').sum())}", "based on predicted late-payment risk", RED),
             ("Early payment approved", f"{int(counts.get('Early payment approved', 0))}", "in your current plan", GREEN),
             ("Excluded by you", f"{int(counts.get('Excluded by you', 0))}", "will be paid on standard terms", AMBER),
             ("Standard terms", f"{int(counts.get('Standard terms', 0))}", "no profitable offer", "#94A3B8")])
    st.write("")
    if "inv_tier_preset" in st.session_state:          # arriving from "Review high-urgency invoices"
        st.session_state["inv_tiers"] = st.session_state.pop("inv_tier_preset")
    st.session_state.setdefault("inv_tiers", ["High", "Medium", "Low"])
    with st.form("inv_filters", border=True):
        f1, f2, f3, f4, f5 = st.columns([1.4, 1.2, 1.4, 1.1, 0.8])
        q = f1.text_input("Search customer account or invoice", placeholder="e.g. 0187-ERLSR", key="inv_q")
        tiers = f2.multiselect(S.URG, ["High", "Medium", "Low"], key="inv_tiers")
        statuses = f3.multiselect("Status", list(STATUS_COLORS), default=list(STATUS_COLORS), key="inv_status")
        sort = f4.selectbox("Sort by", ["Priority (late-payment risk)", "Net saving", "Amount", "Invoice date"], key="inv_sort")
        f5.write(""); f5.write("")
        f5.form_submit_button("Apply filters", type="primary", width="stretch")
    v = t[t["Urgency_Level"].isin(tiers) & t["Status"].isin(statuses)]
    if q:
        v = v[v["customerID"].str.contains(q, case=False) | v["invoiceNumber"].str.contains(q, case=False)]
    key = {"Priority (late-payment risk)": "Scenario_Urgency_Score", "Net saving": "Buyer_Net_Savings", "Amount": "InvoiceAmount",
           "Invoice date": "InvoiceDate"}[sort]
    v = v.sort_values(key, ascending=(sort == "Invoice date")).reset_index(drop=True)
    show = pd.DataFrame({"Invoice": v["invoiceNumber"], "Customer account": v["customerID"], "Invoice date": v["InvoiceDate"].dt.date,
                         "Amount": v["InvoiceAmount"], "Late-payment risk": v["Predicted_Late_Probability"], S.URG_SHORT: v["Urgency_Level"],
                         "Status": v["Status"], "Recommendation": v["Recommendation"], "Pay on": v["Payment_Date"].dt.date,
                         "Net saving": v["Buyer_Net_Savings"], "Customer history": v["Known customer"].map({True: "Yes", False: "New customer"})})
    st.caption(f"{len(show):,} invoices · click a row to see details and approve or exclude it")
    ev = st.dataframe(show, hide_index=True, width="stretch", height=420, on_select="rerun", selection_mode="single-row",
                      key="inv_table", column_config={
                          "Amount": st.column_config.NumberColumn(format="%.2f"),
                          "Late-payment risk": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, help="Predicted probability that the customer pays this invoice late"),
                          S.URG_SHORT: st.column_config.TextColumn(help=S.URG + " — a modelling assumption"),
                          "Net saving": st.column_config.NumberColumn(format="%.3f")})
    rows = ev.selection.rows if ev is not None and hasattr(ev, "selection") else []
    if rows:
        _detail(v.iloc[rows[0]], p)
    else:
        section("Invoice details", "Select an invoice in the table to see its risk explanation and recommendation")
    b1, b2, _ = st.columns([1.3, 1.2, 3])
    if b1.button("Review payment plan", type="primary"):
        nav.go("plan")
    if b2.button("See the impact"):
        nav.go("impact")
