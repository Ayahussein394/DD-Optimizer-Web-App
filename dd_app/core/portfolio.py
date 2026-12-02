"""Product layer: invoice portfolios, scoring, payment plans and business outputs.

Pure Python (no UI). Every calculation is delegated to the unchanged thesis functions:
  - risk scoring   -> the selected Stage-1 model + leakage-free customer history (core.data / core.ml)
  - payment plan   -> analysis.run_one_scenario (MILP, static program, Net-60, KPIs, constraint checks)
  - approvals      -> optimizer.evaluate / summarise on the approved subset
"""
import io

import numpy as np
import pandas as pd

from .analysis import run_one_scenario
from .config import ASSUMPTIONS, SCENARIOS, copy_assumptions
from .data import history_for
from .ml import urgency_level
from .optimizer import evaluate, summarise

PLAN, FIXED, STANDARD = "Dynamic AI-Optimized", "Static Discounting", "Standard Net-60"

# ---------------------------------------------------------------- settings
DEFAULT_SETTINGS = {
    "daily_budget": float(SCENARIOS["Base Case"]["daily_budget"]),
    "cost_of_capital": ASSUMPTIONS["buyer_cost_of_capital_apr"],
    "max_discount": ASSUMPTIONS["max_discount_rate"],
    "max_days_early": ASSUMPTIONS["max_early_payment_days"],
    "market": "Normal",
    "fixed_rate": ASSUMPTIONS["static_discount_rate"],
    "fixed_days": ASSUMPTIONS["static_days_early"],
    "res_high": ASSUMPTIONS["supplier_reservation_apr"]["High"],
    "res_medium": ASSUMPTIONS["supplier_reservation_apr"]["Medium"],
    "res_low": ASSUMPTIONS["supplier_reservation_apr"]["Low"],
    "currency": "$",
}
MARKET_SHIFT = {"Normal": 0, "Tight supplier liquidity": 15, "Supplier distress": 30}


def settings_key(s):
    """Hashable key of the settings that affect calculations (currency is display-only)."""
    return tuple(sorted((k, v) for k, v in s.items() if k != "currency"))


def assumptions_from(s):
    """Thesis assumptions with the user's business preferences applied (defaults = thesis Base Case)."""
    return copy_assumptions(
        buyer_cost_of_capital_apr=float(s["cost_of_capital"]),
        max_discount_rate=float(s["max_discount"]),
        max_early_payment_days=int(s["max_days_early"]),
        static_discount_rate=float(s["fixed_rate"]),
        static_days_early=int(s["fixed_days"]),
        supplier_reservation_apr={"High": float(s["res_high"]), "Medium": float(s["res_medium"]), "Low": float(s["res_low"])},
    )


# ---------------------------------------------------------------- portfolios
PORTFOLIO_COLUMNS = ["invoiceNumber", "customerID", "countryCode", "PaperlessBill", "InvoiceDate", "InvoiceAmount",
                     "LatePayment", "DaysLate", "Predicted_Late_Probability", "Urgency_Score", "Urgency_Level",
                     "Hist_Invoice_Count", "Hist_Late_Rate", "Hist_Avg_Days_Late", "Hist_Avg_Days_To_Settle"]


def demo_portfolio(urgency_results):
    """The thesis portfolio: 492 out-of-sample invoices scored by the selected model."""
    p = urgency_results.copy()
    return p[PORTFOLIO_COLUMNS].reset_index(drop=True)


ALIASES = {
    "invoiceNumber": ["invoicenumber", "invoice", "invoice_id", "invoiceid", "invoice_no", "invoice number", "id"],
    "customerID": ["customerid", "supplier", "supplier_id", "supplierid", "vendor", "vendor_id", "customer", "customer_id", "counterparty"],
    "InvoiceDate": ["invoicedate", "invoice_date", "date", "issue_date", "issued"],
    "InvoiceAmount": ["invoiceamount", "amount", "invoice_amount", "value", "total"],
    "countryCode": ["countrycode", "country", "country_code"],
    "PaperlessBill": ["paperlessbill", "bill_type", "billtype", "paperless"],
}
REQUIRED = ["invoiceNumber", "customerID", "InvoiceDate", "InvoiceAmount"]


def template_csv(urgency_results, n=12):
    t = urgency_results.head(n)[["invoiceNumber", "customerID", "InvoiceDate", "InvoiceAmount", "countryCode", "PaperlessBill"]].copy()
    t["InvoiceDate"] = t["InvoiceDate"].dt.strftime("%Y-%m-%d")
    return t.to_csv(index=False).encode()


def read_upload(name, raw):
    if name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(raw))
    return pd.read_csv(io.BytesIO(raw))


def normalise_upload(df):
    """Map flexible column names, validate rows. Returns (clean_df, report dict)."""
    cols = {}
    lower = {c.strip().lower(): c for c in df.columns}
    for target, names in ALIASES.items():
        for n in [target.lower()] + names:
            if n in lower:
                cols[target] = lower[n]
                break
    missing = [c for c in REQUIRED if c not in cols]
    report = {"rows_in": len(df), "missing_columns": missing, "issues": [],
              "outcome_columns": [c for c in df.columns if c.strip().lower() in ("settleddate", "dayslate", "daystosettle", "disputed")]}
    if missing:
        return None, report
    out = pd.DataFrame({k: df[v] for k, v in cols.items()})
    out["invoiceNumber"] = out["invoiceNumber"].astype(str).str.strip()
    out["customerID"] = out["customerID"].astype(str).str.strip()
    out["InvoiceDate"] = pd.to_datetime(out["InvoiceDate"], errors="coerce", dayfirst=False)
    out["InvoiceAmount"] = pd.to_numeric(out["InvoiceAmount"], errors="coerce")
    bad = out["InvoiceDate"].isna() | out["InvoiceAmount"].isna() | (out["InvoiceAmount"] <= 0)
    if bad.any():
        report["issues"].append(f"{int(bad.sum())} row(s) skipped: missing/invalid date or amount ≤ 0")
    out = out[~bad]
    dup = out["invoiceNumber"].duplicated(keep="first")
    if dup.any():
        report["issues"].append(f"{int(dup.sum())} duplicate invoice number(s) skipped")
    out = out[~dup].reset_index(drop=True)
    report["rows_ok"] = len(out)
    return out, report


def score_invoices(inv, ledger, model, features, bands=ASSUMPTIONS["urgency_bands"]):
    """Score open invoices with the thesis model. History comes from the reference ledger, settled before each
    invoice date (leakage-free); unknown customer accounts get no history (imputed with training medians, as in the model)."""
    inv = inv.copy()
    known = ledger.sort_values("InvoiceDate").groupby("customerID").agg(country=("countryCode", "first"),
                                                                         paperless_date=("PaperlessDate", "last"))
    if "countryCode" not in inv:
        inv["countryCode"] = np.nan
    if "PaperlessBill" not in inv:
        inv["PaperlessBill"] = np.nan
    ctry, bill, hist = [], [], []
    for r in inv.itertuples():
        k = known.loc[r.customerID] if r.customerID in known.index else None
        c = r.countryCode if pd.notna(r.countryCode) else (k["country"] if k is not None else -1)
        c = pd.to_numeric(pd.Series([c]), errors="coerce").fillna(-1).astype(int).iloc[0]   # model uses numeric codes
        b = r.PaperlessBill if pd.notna(r.PaperlessBill) else (
            ("Electronic" if k is not None and r.InvoiceDate >= k["paperless_date"] else "Paper"))
        ctry.append(int(c))
        bill.append(b)
        hist.append(history_for(ledger, r.customerID, r.InvoiceDate))
    inv["countryCode"], inv["PaperlessBill"] = ctry, bill
    inv = pd.concat([inv.reset_index(drop=True), pd.DataFrame(hist)], axis=1)
    inv["InvoiceMonth"] = inv["InvoiceDate"].dt.month
    inv["InvoiceDayOfWeek"] = inv["InvoiceDate"].dt.dayofweek
    inv["Predicted_Late_Probability"] = model.predict_proba(inv[features])[:, 1]
    inv["Urgency_Score"] = inv["Predicted_Late_Probability"] * 100
    inv["Urgency_Level"] = urgency_level(inv["Urgency_Score"], bands)
    inv["LatePayment"], inv["DaysLate"] = 0, 0      # unknown for open invoices; not used for decisions
    return inv[PORTFOLIO_COLUMNS]


# ---------------------------------------------------------------- plans
def stage_frame(portfolio, a):
    sd = portfolio.copy()
    sd["DueDate"] = sd["InvoiceDate"] + pd.Timedelta(days=30)
    sd["Net60_Due_Date"] = sd["InvoiceDate"] + pd.Timedelta(days=a["standard_terms_days"])
    return sd


def run_plan(portfolio, settings):
    """Optimise the portfolio with the thesis MILP and evaluate the fixed program and standard terms."""
    a = assumptions_from(settings)
    sd = stage_frame(portfolio, a)
    frames, kpis, checks, info = run_one_scenario(sd, sd["Urgency_Score"].to_numpy(), "Plan",
                                                  float(settings["daily_budget"]), MARKET_SHIFT[settings["market"]], a)
    by = {f["Strategy"].iloc[0]: f.drop(columns=["Scenario"]) for f in frames}
    return {"frames": by, "kpi": pd.DataFrame(kpis).set_index("Strategy").drop(columns="Scenario"),
            "checks": pd.DataFrame(checks).set_index("Strategy").drop(columns="Scenario"),
            "solver": info, "assumptions": a, "settings": dict(settings)}


def approved_frame(plan, portfolio, approved):
    """Your plan: recommended early payments you approved; everything else on standard terms."""
    a = plan["assumptions"]
    rec = plan["frames"][PLAN]
    keep = rec["invoiceNumber"].astype(str).isin(approved).to_numpy() & (rec["Days_Early"].to_numpy() > 0)
    dec = pd.DataFrame({"Days_Early": np.where(keep, rec["Days_Early"], 0),
                        "Discount_Rate": np.where(keep, rec["Discount_Rate"], 0.0)})
    sd = stage_frame(portfolio, a)
    f = evaluate(sd, dec, rec["Urgency_Level"].to_numpy(), rec["Scenario_Urgency_Score"].to_numpy(), a, strategy="Your plan")
    return f.drop(columns=["Scenario"]), summarise(f, plan["settings"]["daily_budget"])


def budget_curve(portfolio, settings, budgets):
    rows = []
    for b in budgets:
        p = run_plan(portfolio, {**settings, "daily_budget": float(b)})
        rows.append({"Daily budget": b, "Net savings": p["kpi"].loc[PLAN, "Buyer_Net_Savings"],
                     "Invoices paid early": p["kpi"].loc[PLAN, "Invoices_Paid_Early"],
                     "Fixed program savings": p["kpi"].loc[FIXED, "Buyer_Net_Savings"]})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- business outputs
def schedule_table(f):
    e = f[f["Days_Early"] > 0].sort_values(["Payment_Date", "customerID"])
    return pd.DataFrame({
        "Payment date": e["Payment_Date"].dt.date, "Customer account": e["customerID"], "Invoice": e["invoiceNumber"].astype(str),
        "Invoice date": e["InvoiceDate"].dt.date, "Standard due date": e["Net60_Due_Date"].dt.date,
        "Days early": e["Days_Early"], "Invoice amount": e["InvoiceAmount"].round(6), "Discount %": e["Discount_Rate"],
        "Pay supplier": e["Supplier_Cash"].round(6), "Discount captured": e["Discount_Savings"].round(6),
        "Financing cost": e["Opportunity_Cost"].round(6), "Net saving": e["Buyer_Net_Savings"].round(6),
        "Assumed supplier urgency": e["Urgency_Level"]})


def supplier_table(f):
    e = f[f["Days_Early"] > 0]
    g = (e.groupby("customerID").agg(Invoices=("invoiceNumber", "count"), Invoice_value=("InvoiceAmount", "sum"),
                                     Paid_early=("Supplier_Cash", "sum"), Discount=("Discount_Savings", "sum"),
                                     Net_saving=("Buyer_Net_Savings", "sum"), Avg_days_early=("Days_Early", "mean"))
         .sort_values("Net_saving", ascending=False).reset_index())
    return g.rename(columns={"customerID": "Customer account", "Invoice_value": "Invoice value", "Paid_early": "Paid early",
                             "Net_saving": "Net saving", "Avg_days_early": "Avg days early"})


def offer_letters(f, company="our company", cur="$"):
    e = f[f["Days_Early"] > 0].sort_values(["customerID", "Payment_Date"])
    blocks = []
    for sup, g in e.groupby("customerID"):
        lines = ["To: Supplier - accounts receivable", f"Re: Early payment offer - invoices billed to customer account {sup}",
                 f"Subject: Early payment offer for {len(g)} invoice(s)", "", "Dear supplier,", "",
                 f"{company} would like to pay the following invoice(s) for customer account {sup} before the standard "
                 "Net-60 due date, in exchange for a small early-payment discount:", ""]
        for r in g.itertuples():
            lines.append(f"  • Invoice {r.invoiceNumber} ({cur}{r.InvoiceAmount:,.2f}, due {r.Net60_Due_Date:%d %b %Y}): "
                         f"paid on {r.Payment_Date:%d %b %Y} ({r.Days_Early} days early) at a {r.Discount_Rate:.1%} discount "
                         f"— you receive {cur}{r.Supplier_Cash:,.2f}.")
        lines += ["", f"Total paid early: {cur}{g['Supplier_Cash'].sum():,.2f}.",
                  "If you accept, please confirm by reply. Invoices not accepted will be paid on their standard due date.",
                  "", "Kind regards,", "Accounts Payable", "-" * 72, ""]
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


def compliance(f, settings, a):
    """Business-readable constraint checks for an invoice-level plan frame (same rules as optimizer.validate)."""
    e = f[f["Days_Early"] > 0]
    daily = e.groupby("Payment_Date")["Supplier_Cash"].sum()
    budget = float(settings["daily_budget"])
    peak = float(daily.max()) if len(daily) else 0.0
    min_ret = float(e["Implied_APR"].min()) if len(e) else None
    max_share = float((e["Implied_APR"] / e["Reservation_APR"]).max()) if len(e) else None
    min_cash = float((e["Supplier_Cash"] / (e["Min_Cash_Pct"] * e["InvoiceAmount"])).min()) if len(e) else None
    return [
        {"rule": "Daily budget never exceeded", "ok": peak <= budget + 1e-6,
         "detail": f"busiest day uses {peak:,.2f} of {budget:,.0f} ({peak / budget:.0%}) across {len(daily)} payment days"},
        {"rule": "Every early payment beats your cost of capital", "ok": min_ret is None or min_ret > a["buyer_cost_of_capital_apr"] - 1e-6,
         "detail": (f"lowest annualised return {min_ret:.1%} vs {a['buyer_cost_of_capital_apr']:.0%} required" if min_ret is not None else "no early payments")},
        {"rule": "Discounts stay within the assumed supplier acceptance limits", "ok": max_share is None or max_share <= 1 + 1e-6,
         "detail": (f"highest offer uses {max_share:.0%} of the assumed acceptance limit" if max_share is not None else "no early payments")},
        {"rule": "Suppliers keep their assumed minimum cash", "ok": min_cash is None or min_cash >= 1 - 1e-6,
         "detail": f"discounts between {e['Discount_Rate'].min():.1%} and {e['Discount_Rate'].max():.1%} (limit {a['max_discount_rate']:.0%})" if len(e) else "no early payments"},
        {"rule": "All payments on or before the standard due date", "ok": bool((f["Payment_Date"] <= f["Net60_Due_Date"]).all()),
         "detail": f"earliest payment {int(e['Days_Early'].max()) if len(e) else 0} days ahead of terms (max {a['max_early_payment_days']})"},
    ]
