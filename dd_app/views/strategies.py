import plotly.graph_objects as go
import streamlit as st

from core import portfolio as PF
from core.config import TIERS
from core.optimizer import implied_apr
from ui import nav, state as S
from ui.theme import AMBER, BLUE, SLATE, chart, compare_table, kpi_row, note, page_title, section

NAMES = {PF.STANDARD: "Standard terms", PF.FIXED: "Fixed discount program", PF.PLAN: "Optimized discounting"}
COLORS = {PF.STANDARD: SLATE, PF.FIXED: AMBER, PF.PLAN: BLUE}
ORDER = [PF.STANDARD, PF.FIXED, PF.PLAN]


def render():
    p = S.plan()
    a, k, fr = p["assumptions"], p["kpi"], p["frames"]
    page_title("Analysis", "Strategy comparison",
               "Three ways to pay the same invoices under the same budget and supplier rules. "
               "The optimized strategy is shown with all its recommendations.")
    note(S.ASSUMPTION_NOTE + " Supplier acceptance limits and minimum cash are also assumptions, so supplier responses "
         "below are simulated, not observed.", "info")
    fixed_apr = float(implied_apr(a["static_discount_rate"], a["static_days_early"]))
    o, f, std = k.loc[PF.PLAN], k.loc[PF.FIXED], k.loc[PF.STANDARD]
    kpi_row([("Standard terms", S.money(std["Buyer_Net_Savings"]), "pay every invoice on day 60", SLATE),
             ("Fixed discount program", S.money(f["Buyer_Net_Savings"]),
              f"{a['static_discount_rate']:.0%} for paying {a['static_days_early']} days early, offered to all", AMBER),
             ("Optimized discounting", S.money(o["Buyer_Net_Savings"]),
              f"{o['Buyer_Net_Savings'] / f['Buyer_Net_Savings']:.1f}× the fixed program" if f["Buyer_Net_Savings"] > 0 else "tailored per supplier", BLUE)])
    st.write("")

    def r(lbl, key, fmt):
        return (lbl, [fmt(k.loc[x, key]) for x in ORDER])
    pct2 = lambda v: f"{v:.2%}" if v else "—"  # noqa: E731
    ann = {x: S.annualised_return(k.loc[x]) for x in ORDER}
    compare_table(["", *[NAMES[x] for x in ORDER]], [
        r("Net saving", "Buyer_Net_Savings", lambda v: S.money(v)),
        r("Discounts captured", "Discount_Savings", lambda v: S.money(v)),
        r("Financing cost", "Buyer_Financing_Cost", lambda v: S.money(v)),
        r("Invoices paid early", "Invoices_Paid_Early", lambda v: f"{int(v)} of {int(k.loc[PF.PLAN, 'Invoices'])}"),
        r("Early-payment funding", "Early_Payment_Expenditure", lambda v: S.money(v, 0)),
        r("Average discount", "Avg_Discount_Rate_Early", pct2),
        ("Annualised return on funding", [f"{ann[x]:.1%}" if ann[x] else "—" for x in ORDER]),
        r("Suppliers paid sooner by", "Value_Weighted_Days_Accelerated", lambda v: f"{v:.1f} days"),
        r("Supplier benefit", "Supplier_Net_Benefit", lambda v: S.money(v)),
    ], highlight=3)
    st.caption("Supplier benefit = value of receiving cash earlier at the supplier's assumed financing cost, minus the discount given "
               "— a modelled figure, not an observed measurement.")

    section("Who gets paid early", "Share of each supplier group's invoices paid before the due date")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        fig = go.Figure()
        for x in [PF.FIXED, PF.PLAN]:
            g = fr[x].groupby("Urgency_Level")["Early_Flag"].mean().reindex(TIERS).fillna(0)
            fig.add_bar(x=[f"{t} urgency" for t in TIERS], y=g.values, name=NAMES[x], marker_color=COLORS[x],
                        text=[f"{v:.0%}" for v in g.values], textposition="outside", cliponaxis=False)
        fig.update_layout(title="Invoices paid early, by " + S.URG_TITLE[0].lower() + S.URG_TITLE[1:], barmode="group", yaxis_tickformat=".0%", yaxis_range=[0, 1.12])
        chart(fig, 360)
    with c2, st.container(border=True):
        fig = go.Figure()
        e = fr[PF.PLAN][fr[PF.PLAN]["Days_Early"] > 0]
        g = e.groupby("Urgency_Level").agg(d=("Discount_Rate", "mean"), t=("Days_Early", "mean")).reindex(TIERS)
        fig.add_bar(x=[f"{t} urgency" for t in TIERS], y=g["d"], name="Optimized discount", marker_color=BLUE,
                    text=[f"{v:.1%}<br>{t:.0f} days early" if v == v else "" for v, t in zip(g["d"], g["t"])],
                    textposition="outside", cliponaxis=False)
        fig.add_hline(y=a["static_discount_rate"], line_dash="dash", line_color=AMBER,
                      annotation_text=f"Fixed program {a['static_discount_rate']:.0%}", annotation_position="top left")
        fig.update_layout(title="Discount asked, by " + S.URG_TITLE[0].lower() + S.URG_TITLE[1:], yaxis_tickformat=".1%",
                          yaxis_range=[0, a["max_discount_rate"] * 1.35], showlegend=False)
        chart(fig, 360)

    section("Why the optimized strategy wins")
    declined = int((fr[PF.FIXED]["Days_Early"] == 0).sum())
    low_res = a["supplier_reservation_apr"]["Low"]
    note(f"<b>Fixed terms do not fit every supplier.</b> A {a['static_discount_rate']:.0%} discount for {a['static_days_early']} days "
         f"costs a supplier about {fixed_apr:.1%} a year. Low-urgency suppliers are assumed to accept at most {low_res:.0%}, so they decline — "
         f"{declined} invoices stay on standard terms under the fixed program.", "info")
    note("<b>Urgent suppliers are under-priced by fixed terms.</b> Suppliers whose invoices are likely to be paid late are assumed to value cash "
         "more; the optimizer asks them for a larger discount and pays them earliest, and asks low-urgency suppliers for a "
         "small discount they will accept.", "info")
    note(f"<b>The trade-off.</b> Optimized pricing asks each supplier for close to the most it would accept, so suppliers' "
         f"financial benefit is lower ({S.money(o['Supplier_Net_Benefit'])} vs {S.money(f['Supplier_Net_Benefit'])}), while "
         f"they receive cash sooner and more of them are paid early. Lower the supplier acceptance limits in Settings to share more of the gain.", "warn")
    b1, b2, _ = st.columns([1.2, 1.2, 3])
    if b1.button("Try a scenario", type="primary"):
        nav.go("scenarios")
    if b2.button("Review payment plan"):
        nav.go("plan")
