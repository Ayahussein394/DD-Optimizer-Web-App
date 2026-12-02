"""Reusable Plotly figures and formatted tables used across pages."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.config import SCENARIOS, STRATEGIES
from .theme import BLUE, MUTED, RED, STRATEGY_COLORS, TIER_COLORS

KPI_LABELS = {
    "Invoices_Paid_Early": "Invoices paid early", "Pct_Paid_Early": "% paid early",
    "Early_Payment_Expenditure": "Early-payment expenditure", "Discount_Savings": "Discount savings",
    "Buyer_Financing_Cost": "Buyer financing cost", "Buyer_Net_Savings": "Buyer net savings",
    "Buyer_Return_on_Early_Cash": "Return on early cash", "Avg_Discount_Rate_Early": "Avg discount (early)",
    "Avg_Days_Accelerated": "Avg days accelerated", "Value_Weighted_Days_Accelerated": "Days accelerated (value-wtd)",
    "Supplier_Cash_Received": "Supplier cash received", "Supplier_Cash_Days_Accelerated": "Cash-days accelerated",
    "Supplier_Liquidity_Value": "Supplier liquidity value", "Supplier_Net_Benefit": "Supplier net benefit",
    "Total_Supply_Chain_Surplus": "Supply-chain surplus", "Share_Early_Cash_High_Urgency": "Early cash → High urgency",
    "Share_Early_Cash_Actually_Late": "Early cash → actually late", "Peak_Daily_Early_Spend": "Peak daily early spend",
    "Daily_Budget": "Daily budget", "Invoices": "Invoices",
}
PCT_KPIS = {"Pct_Paid_Early", "Buyer_Return_on_Early_Cash", "Avg_Discount_Rate_Early",
            "Share_Early_Cash_High_Urgency", "Share_Early_Cash_Actually_Late"}
SHORT_SCEN = {"Base Case": "Base Case", "Tight Buyer Cash": "Tight Cash", "Abundant Buyer Cash": "Abundant Cash",
              "High Supplier Liquidity Distress": "Supplier Distress"}


def strategy_bars(kpi, metric, title, pct=False, scenarios=None):
    scenarios = scenarios or list(SCENARIOS)
    fig = go.Figure()
    for strat in STRATEGIES:
        vals = [kpi.loc[(s, strat), metric] for s in scenarios]
        fig.add_bar(name=strat, x=[SHORT_SCEN.get(s, s) for s in scenarios], y=vals, marker_color=STRATEGY_COLORS[strat],
                    text=[f"{v:.1%}" if pct else f"{v:,.1f}" for v in vals], textposition="outside", cliponaxis=False,
                    hovertemplate="%{x}<br>" + strat + ": %{y:" + (".1%" if pct else ",.2f") + "}<extra></extra>")
    fig.update_layout(title=title, barmode="group", bargap=0.28, yaxis_tickformat=".0%" if pct else ",")
    return fig


def tradeoff_scatter(kpi):
    symbols = {"Base Case": "circle", "Tight Buyer Cash": "triangle-down", "Abundant Buyer Cash": "triangle-up",
               "High Supplier Liquidity Distress": "square"}
    fig = go.Figure()
    for (s, strat), r in kpi.iterrows():
        fig.add_scatter(x=[r["Supplier_Cash_Days_Accelerated"] / 1000], y=[r["Buyer_Net_Savings"]], mode="markers",
                        marker=dict(size=16, color=STRATEGY_COLORS[strat], symbol=symbols.get(s, "circle"),
                                    line=dict(color="#0A1630", width=1)),
                        name=f"{strat} · {SHORT_SCEN.get(s, s)}", showlegend=False,
                        hovertemplate=f"<b>{strat}</b><br>{s}<br>Liquidity: %{{x:.1f}}k cash-days<br>Buyer net: %{{y:,.1f}}<extra></extra>")
    for strat, c in STRATEGY_COLORS.items():
        fig.add_scatter(x=[None], y=[None], mode="markers", marker=dict(size=11, color=c), name=strat)
    fig.update_layout(title="Buyer benefit vs supplier liquidity (all scenarios)",
                      xaxis_title="Supplier liquidity delivered (thousand cash-days accelerated)", yaxis_title="Buyer net savings")
    return fig


def tier_donut(urg, value=False):
    g = urg.groupby("Urgency_Level")["InvoiceAmount"].agg(["count", "sum"]).reindex(["Low", "Medium", "High"])
    col = "sum" if value else "count"
    fig = go.Figure(go.Pie(labels=g.index, values=g[col], hole=0.62, sort=False,
                           marker=dict(colors=[TIER_COLORS[t] for t in g.index], line=dict(color="#fff", width=2)),
                           textinfo="percent", hovertemplate="%{label}: %{value:,.0f}<extra></extra>"))
    fig.update_layout(title="Assumed supplier urgency mix (" + ("invoice value" if value else "invoices") + ")" + "<br><sup>based on predicted late-payment risk</sup>",
                      annotations=[dict(text=f"<b>{int(g['count'].sum())}</b><br><span style='font-size:11px;color:{MUTED}'>invoices</span>",
                                        showarrow=False, font=dict(size=20))])
    return fig


def daily_spend_figure(results, scenario, budget, strategies=("Static Discounting", "Dynamic AI-Optimized")):
    fig = go.Figure()
    e = results[(results.Scenario == scenario) & (results.Days_Early > 0)]
    for strat in strategies:
        d = e[e.Strategy == strat].groupby("Payment_Date")["Supplier_Cash"].sum()
        fig.add_bar(x=d.index, y=d.values, name=strat, marker_color=STRATEGY_COLORS[strat], opacity=0.85)
    fig.add_hline(y=budget, line_dash="dash", line_color=RED, annotation_text=f"Daily budget {budget:,.0f}",
                  annotation_position="top left")
    fig.update_layout(title=f"Daily early-payment spend vs budget · {scenario}", barmode="overlay",
                      yaxis_title="Early payments per day")
    return fig


def kpi_table(df, transpose=False):
    """Pretty KPI table: rows = strategies (or scenario/strategy), columns = KPI labels."""
    t = df.copy()
    shown = {}
    for c in t.columns:
        if c in PCT_KPIS:
            shown[KPI_LABELS.get(c, c)] = t[c].map(lambda v: f"{v:.1%}")
        elif c in ("Invoices", "Invoices_Paid_Early"):
            shown[KPI_LABELS.get(c, c)] = t[c].map(lambda v: f"{v:,.0f}")
        else:
            shown[KPI_LABELS.get(c, c)] = t[c].map(lambda v: f"{v:,.2f}")
    out = pd.DataFrame(shown, index=t.index)
    return out.T if transpose else out


def checks_table(validation):
    return validation.replace({True: "✓ Pass", False: "✗ Fail"}).fillna("—")


def df_show(df, height=None, **kw):
    st.dataframe(df, width="stretch", hide_index=kw.pop("hide_index", True), height=height or "auto", **kw)


def num_config(df, pct_cols=(), money_cols=(), int_cols=(), d=4):
    cfg = {}
    for c in df.columns:
        if c in pct_cols:
            cfg[c] = st.column_config.NumberColumn(c, format="percent")
        elif c in money_cols:
            cfg[c] = st.column_config.NumberColumn(c, format="%.2f")
        elif c in int_cols:
            cfg[c] = st.column_config.NumberColumn(c, format="%d")
        elif pd.api.types.is_float_dtype(df[c]):
            cfg[c] = st.column_config.NumberColumn(c, format=f"%.{d}f")
    return cfg


def gauge(prob, threshold):
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=prob * 100, number=dict(valueformat=".1f", font=dict(size=40)),
        title=dict(text="Late-payment risk score (drives supplier urgency)", font=dict(size=12, color=MUTED)),
        gauge=dict(axis=dict(range=[0, 100], tickwidth=1), bar=dict(color="#0A1630", thickness=0.28),
                   steps=[dict(range=[0, 30], color="#D9F5E8"), dict(range=[30, 60], color="#FDEFD2"),
                          dict(range=[60, 100], color="#FBDADD")],
                   **({"threshold": dict(line=dict(color=BLUE, width=4), thickness=0.85, value=threshold * 100)} if threshold is not None else {}))))
    fig.update_layout(margin=dict(l=30, r=40, t=40, b=10))
    return fig


