"""Session state for the product workflow: active portfolio, settings, last optimization run and approvals."""
import hashlib

import pandas as pd
import streamlit as st

from core import pipeline as P
from core import portfolio as PF

SS = st.session_state


def init():
    if "portfolio" not in SS:
        use_demo()
    if "settings" not in SS:
        SS.settings = dict(PF.DEFAULT_SETTINGS)
    if "plan_key" not in SS:          # first visit: run the default plan so every screen has results
        run_optimization()


def _fingerprint(df):
    return hashlib.md5(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()[:10]


def use_demo():
    SS.portfolio = P.get_demo_portfolio()
    SS.portfolio_name, SS.portfolio_source = "Demo portfolio · research test set (Jul–Dec 2013)", "demo"
    _reset_plan()


def use_upload(df, name):
    SS.portfolio, SS.portfolio_name, SS.portfolio_source = df, name, "upload"
    _reset_plan()


def _reset_plan():
    for k in ("plan_key", "approved"):
        SS.pop(k, None)


def current_key():
    return (_fingerprint(SS.portfolio), PF.settings_key(SS.settings))


def run_optimization():
    plan = P.plan_for(SS.portfolio, PF.settings_key(SS.settings))
    SS.plan_key = current_key()
    rec = plan["frames"][PF.PLAN]
    SS.approved = set(rec.loc[rec["Days_Early"] > 0, "invoiceNumber"].astype(str))   # all recommendations pre-approved
    SS.editor_version = SS.get("editor_version", 0) + 1
    return plan


def plan():
    """The last plan that was run (recomputed from cache, never silently re-optimised with new settings)."""
    if "plan_key" not in SS:
        return None
    _, skey = SS.plan_key
    return P.plan_for(SS.portfolio, skey)


def plan_is_stale():
    return "plan_key" in SS and SS.plan_key != current_key()


def approved_result(p=None):
    p = p or plan()
    return PF.approved_frame(p, SS.portfolio, SS.approved)


def is_reference(p=None):
    """True when the demo portfolio is analysed with the research reference settings and every recommendation approved,
    i.e. the figures shown equal the research Base Case. Anything else is an interactive scenario."""
    p = p or plan()
    if p is None or SS.portfolio_source != "demo":
        return False
    same = PF.settings_key(p["settings"]) == PF.settings_key(PF.DEFAULT_SETTINGS)
    rec = p["frames"][PF.PLAN]
    return same and SS.approved == set(rec.loc[rec["Days_Early"] > 0, "invoiceNumber"].astype(str))


def annualised_return(k):
    """Discounts captured per unit of early funding, annualised (same formula on every page)."""
    return k["Discount_Savings"] / (k["Supplier_Cash_Days_Accelerated"] / 365) if k["Supplier_Cash_Days_Accelerated"] > 0 else None


URG = "Assumed supplier urgency (based on predicted late-payment risk)"
URG_SHORT = "Assumed supplier urgency"
URG_TITLE = "Assumed supplier urgency<br><sup>based on predicted late-payment risk</sup>"
ASSUMPTION_NOTE = ("<b>Modelling assumptions.</b> Only the customer's late-payment risk is predicted from data. Supplier urgency "
                   "and the supplier liquidity benefits shown (cash received sooner, supplier net benefit) are modelling "
                   "assumptions derived from that risk — they are not directly observed in the dataset.")


def invoice_label():
    """The demo portfolio is historical (2013) test data; uploads are the user's own invoices."""
    return "Historical test invoices" if SS.portfolio_source == "demo" else "Uploaded invoices"


def cur():
    return SS.settings.get("currency", "")


def money(x, d=2):
    sign = "-" if x < 0 else ""
    return f"{sign}{cur()}{abs(x):,.{d}f}"


def status_table(p=None):
    """Invoice list with plan recommendation and workflow status."""
    p = p or plan()
    pf = SS.portfolio.copy()
    pf["invoiceNumber"] = pf["invoiceNumber"].astype(str)
    if p is None:
        pf["Status"] = "Not analysed"
        return pf
    rec = p["frames"][PF.PLAN].copy()
    rec["invoiceNumber"] = rec["invoiceNumber"].astype(str)
    cols = ["invoiceNumber", "Urgency_Level", "Scenario_Urgency_Score", "Days_Early", "Discount_Rate", "Payment_Date",
            "Net60_Due_Date", "Supplier_Cash", "Buyer_Net_Savings", "Implied_APR"]
    t = pf.drop(columns=["Urgency_Level"]).merge(rec[cols], on="invoiceNumber", how="left")
    early = t["Days_Early"] > 0
    appr = t["invoiceNumber"].isin(SS.approved)
    t["Status"] = "Standard terms"
    t.loc[early & appr, "Status"] = "Early payment approved"
    t.loc[early & ~appr, "Status"] = "Excluded by you"
    t["Recommendation"] = "Pay on standard due date"
    t.loc[early, "Recommendation"] = ("Pay " + t.loc[early, "Days_Early"].astype(int).astype(str) + " days early at "
                                      + (t.loc[early, "Discount_Rate"] * 100).map(lambda v: f"{v:.1f}") + "% discount")
    t["Known customer"] = t["Hist_Invoice_Count"] > 0
    return t
