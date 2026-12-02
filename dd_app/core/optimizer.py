"""Stage 2 optimization model — notebook sections 2.2 / 2.3 (MILP, static and Net-60 policies, KPIs, checks)."""
import time
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .config import ASSUMPTIONS, TIERS


def discount_grid(a=ASSUMPTIONS):
    return np.round(np.arange(a["min_discount_rate"], a["max_discount_rate"] + 1e-9, a["discount_rate_step"]), 4)


def implied_apr(d, t):
    d = np.asarray(d, dtype=float); t = np.asarray(t, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(t > 0, d / (1 - d) * 365 / np.where(t > 0, t, 1), np.nan)


def is_acceptable(d, t, tiers, a=ASSUMPTIONS):
    """Supplier accepts an early-payment offer (d, t) if min-cash and reservation-APR rules hold."""
    d = np.asarray(d, float); t = np.asarray(t, float); tiers = np.asarray(tiers)
    min_cash = np.array([a["supplier_min_cash"][u] for u in tiers])
    res_apr = np.array([a["supplier_reservation_apr"][u] for u in tiers])
    early = t > 0
    ok = (d >= a["min_discount_rate"] - 1e-12) & (d <= a["max_discount_rate"] + 1e-12) \
        & (1 - d >= min_cash - 1e-12) & (implied_apr(d, t) <= res_apr + 1e-12)
    return np.where(early, ok, d == 0)


def best_discount_table(a=ASSUMPTIONS):
    """Highest admissible grid discount per tier and day-early t (exact dominance pruning)."""
    grid = discount_grid(a)
    table = {}
    for u in TIERS:
        for t in range(1, a["max_early_payment_days"] + 1):
            ok = [d for d in grid if is_acceptable(d, t, [u], a)[0]]
            table[(u, t)] = max(ok) if ok else None
    return table


def build_options(data, tiers, a=ASSUMPTIONS):
    table = best_discount_table(a)
    r_b = a["buyer_cost_of_capital_apr"]
    rows = []
    for i, (amount, u) in enumerate(zip(data["InvoiceAmount"].to_numpy(), tiers)):
        rows.append((i, 0, 0.0))
        for t in range(1, a["max_early_payment_days"] + 1):
            d = table[(u, t)]
            if d is None:
                continue
            if amount * d - amount * (1 - d) * r_b * t / 365 > 1e-9:
                rows.append((i, t, d))
    o = pd.DataFrame(rows, columns=["i", "t", "d"])
    amt = data["InvoiceAmount"].to_numpy()[o["i"]]
    o["payout"] = amt * (1 - o["d"])
    o["net"] = amt * o["d"] - o["payout"] * r_b * o["t"] / 365
    o["date"] = data["InvoiceDate"].to_numpy()[o["i"]] + pd.to_timedelta(a["standard_terms_days"] - o["t"], unit="D")
    return o


def optimise_dynamic(data, tiers, budget, a=ASSUMPTIONS):
    data = data.reset_index(drop=True)
    o = build_options(data, np.asarray(tiers), a)
    n, m = len(data), len(o)
    early = o[o["t"] > 0]
    dates = pd.Index(early["date"].unique())
    rows = np.r_[o["i"].to_numpy(), n + dates.get_indexer(early["date"])]
    cols = np.r_[np.arange(m), early.index.to_numpy()]
    vals = np.r_[np.ones(m), early["payout"].to_numpy()]
    M = coo_matrix((vals, (rows, cols)), shape=(n + len(dates), m)).tocsr()
    cons = LinearConstraint(M, np.r_[np.ones(n), np.full(len(dates), -np.inf)],
                            np.r_[np.ones(n), np.full(len(dates), float(budget))])
    t0 = time.time()
    res = milp(-o["net"].to_numpy(), integrality=np.ones(m), bounds=Bounds(0, 1), constraints=cons,
               options={"mip_rel_gap": a["solver_mip_gap"], "time_limit": a["solver_time_limit_s"]})
    if res.x is None:
        raise RuntimeError("No feasible solution: " + res.message)
    chosen = o[res.x > 0.5].sort_values("i")
    if len(chosen) != n or not chosen["i"].is_unique:
        raise RuntimeError("Solver did not select exactly one option per invoice")
    decisions = pd.DataFrame({"Days_Early": chosen["t"].to_numpy(), "Discount_Rate": chosen["d"].to_numpy()})
    info = {"status": res.message.split("(")[-1].rstrip(")"), "success": bool(res.success),
            "objective": -res.fun, "mip_gap": getattr(res, "mip_gap", np.nan),
            "variables": m, "budget_rows": len(dates), "seconds": round(time.time() - t0, 1)}
    return decisions, info


def static_policy(data, tiers, budget, a=ASSUMPTIONS):
    data = data.reset_index(drop=True)
    d, t = a["static_discount_rate"], a["static_days_early"]
    accept = is_acceptable(np.full(len(data), d), np.full(len(data), t), tiers, a)
    spend = defaultdict(float)
    days, rates = np.zeros(len(data), int), np.zeros(len(data))
    for i in data.sort_values(["InvoiceDate", "invoiceNumber"]).index:
        if not accept[i]:
            continue
        pay = data.at[i, "InvoiceAmount"] * (1 - d)
        date = data.at[i, "InvoiceDate"] + pd.Timedelta(days=a["standard_terms_days"] - t)
        if spend[date] + pay <= budget + 1e-9:
            spend[date] += pay; days[i] = t; rates[i] = d
    return pd.DataFrame({"Days_Early": days, "Discount_Rate": rates})


def net60_policy(data):
    return pd.DataFrame({"Days_Early": np.zeros(len(data), int), "Discount_Rate": np.zeros(len(data))})


def supplier_response(decisions, true_tiers, a=ASSUMPTIONS):
    dec = decisions.copy()
    ok = is_acceptable(dec["Discount_Rate"], dec["Days_Early"], true_tiers, a)
    dec.loc[~ok, ["Days_Early", "Discount_Rate"]] = 0
    return dec, int((~ok).sum())


def evaluate(data, decisions, tiers, scores, a=ASSUMPTIONS, scenario="", strategy=""):
    f = data.reset_index(drop=True)[["invoiceNumber", "customerID", "InvoiceDate", "InvoiceAmount",
                                     "LatePayment", "DaysLate", "Urgency_Score"]].copy()
    f.insert(0, "Strategy", strategy); f.insert(0, "Scenario", scenario)
    f["Scenario_Urgency_Score"] = np.asarray(scores, float)
    f["Urgency_Level"] = np.asarray(tiers)
    f["Days_Early"] = decisions["Days_Early"].to_numpy().astype(int)
    f["Discount_Rate"] = decisions["Discount_Rate"].to_numpy().astype(float)
    terms, r_b = a["standard_terms_days"], a["buyer_cost_of_capital_apr"]
    f["Net60_Due_Date"] = f["InvoiceDate"] + pd.Timedelta(days=terms)
    f["Payment_Date"] = f["Net60_Due_Date"] - pd.to_timedelta(f["Days_Early"], unit="D")
    f["Supplier_Cash"] = f["InvoiceAmount"] * (1 - f["Discount_Rate"])
    f["Discount_Savings"] = f["InvoiceAmount"] - f["Supplier_Cash"]
    f["Opportunity_Cost"] = f["Supplier_Cash"] * r_b * f["Days_Early"] / 365
    f["Buyer_Net_Savings"] = f["Discount_Savings"] - f["Opportunity_Cost"]
    f["Implied_APR"] = implied_apr(f["Discount_Rate"], f["Days_Early"])
    f["Min_Cash_Pct"] = f["Urgency_Level"].map(a["supplier_min_cash"])
    f["Reservation_APR"] = f["Urgency_Level"].map(a["supplier_reservation_apr"])
    f["Early_Flag"] = (f["Days_Early"] > 0).astype(int)
    f["Early_Spend"] = f["Supplier_Cash"] * f["Early_Flag"]
    f["Supplier_Liquidity_Value"] = f["Supplier_Cash"] * f["Reservation_APR"] * f["Days_Early"] / 365
    f["Supplier_Net_Benefit"] = f["Supplier_Liquidity_Value"] - f["Discount_Savings"]
    f["Cash_Days"] = f["Supplier_Cash"] * f["Days_Early"]
    return f


def summarise(f, budget):
    e = f[f["Days_Early"] > 0]
    spend = e["Supplier_Cash"].sum()
    daily = e.groupby("Payment_Date")["Supplier_Cash"].sum()
    net = f["Buyer_Net_Savings"].sum()
    return {
        "Invoices": len(f),
        "Invoices_Paid_Early": len(e),
        "Pct_Paid_Early": len(e) / len(f),
        "Early_Payment_Expenditure": spend,
        "Discount_Savings": f["Discount_Savings"].sum(),
        "Buyer_Financing_Cost": f["Opportunity_Cost"].sum(),
        "Buyer_Net_Savings": net,
        "Buyer_Return_on_Early_Cash": net / spend if spend > 0 else 0.0,
        "Avg_Discount_Rate_Early": e["Discount_Savings"].sum() / e["InvoiceAmount"].sum() if len(e) else 0.0,
        "Avg_Days_Accelerated": f["Days_Early"].mean(),
        "Value_Weighted_Days_Accelerated": f["Cash_Days"].sum() / f["Supplier_Cash"].sum(),
        "Supplier_Cash_Received": f["Supplier_Cash"].sum(),
        "Supplier_Cash_Days_Accelerated": f["Cash_Days"].sum(),
        "Supplier_Liquidity_Value": f["Supplier_Liquidity_Value"].sum(),
        "Supplier_Net_Benefit": f["Supplier_Net_Benefit"].sum(),
        "Total_Supply_Chain_Surplus": net + f["Supplier_Net_Benefit"].sum(),
        "Share_Early_Cash_High_Urgency": e.loc[e["Urgency_Level"] == "High", "Supplier_Cash"].sum() / spend if spend > 0 else 0.0,
        "Share_Early_Cash_Actually_Late": e.loc[e["LatePayment"] == 1, "Supplier_Cash"].sum() / spend if spend > 0 else 0.0,
        "Peak_Daily_Early_Spend": daily.max() if len(daily) else 0.0,
        "Daily_Budget": budget,
    }


def validate(f, budget, strategy, a=ASSUMPTIONS, n_expected=None):
    tol = 1e-6
    e = f[f["Days_Early"] > 0]
    peak = e.groupby("Payment_Date")["Supplier_Cash"].sum().max() if len(e) else 0.0
    checks = {
        "One decision per invoice": bool(f["invoiceNumber"].is_unique and (n_expected is None or len(f) == n_expected)),
        "Paid on/after invoice date": bool((f["Payment_Date"] >= f["InvoiceDate"]).all()),
        "Paid on/before Net-60 due date": bool((f["Payment_Date"] <= f["Net60_Due_Date"]).all()),
        "Days early within 0-45": bool(f["Days_Early"].between(0, a["max_early_payment_days"]).all()),
        "Discount 1-5% if early, 0 otherwise": bool(e["Discount_Rate"].between(a["min_discount_rate"] - tol, a["max_discount_rate"] + tol).all()
                                                    and (f.loc[f["Days_Early"] == 0, "Discount_Rate"] == 0).all()),
        "Supplier minimum cash": bool((e["Supplier_Cash"] >= e["Min_Cash_Pct"] * e["InvoiceAmount"] - tol).all()),
        "Supplier acceptance (APR <= reservation)": bool((e["Implied_APR"] <= e["Reservation_APR"] + tol).all()),
        "Buyer daily budget": bool(peak <= budget + tol),
        "Financial identities": bool(np.allclose(f["Buyer_Net_Savings"],
                                                 f["InvoiceAmount"] * f["Discount_Rate"]
                                                 - f["InvoiceAmount"] * (1 - f["Discount_Rate"]) * a["buyer_cost_of_capital_apr"] * f["Days_Early"] / 365)),
    }
    if strategy == "Dynamic AI-Optimized":
        checks["Buyer hurdle (APR > cost of capital)"] = bool((e["Implied_APR"] > a["buyer_cost_of_capital_apr"] - tol).all())
    return checks


def offer_curve(amount, tier, a=ASSUMPTIONS):
    """All admissible (dominant) offers for one invoice — the per-invoice view of the MILP option set."""
    table = best_discount_table(a)
    r_b = a["buyer_cost_of_capital_apr"]
    rows = []
    for t in range(1, a["max_early_payment_days"] + 1):
        d = table[(tier, t)]
        if d is None:
            continue
        payout = amount * (1 - d)
        net = amount * d - payout * r_b * t / 365
        rows.append({"Days_Early": t, "Payment_Day": a["standard_terms_days"] - t, "Discount_Rate": d,
                     "Implied_APR": float(implied_apr(d, t)), "Supplier_Cash": payout, "Discount_Savings": amount * d,
                     "Financing_Cost": payout * r_b * t / 365, "Buyer_Net_Savings": net, "Profitable": net > 1e-9})
    return pd.DataFrame(rows)
