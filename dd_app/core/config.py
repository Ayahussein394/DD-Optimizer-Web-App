"""Single source of truth for assumptions — identical to the thesis notebook (section 2.1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "WA_Fn-UseC_-Accounts-Receivable.csv"
RANDOM_STATE = 42

ASSUMPTIONS = {
    "buyer_cost_of_capital_apr": 0.12,
    "standard_terms_days": 60,
    "max_early_payment_days": 45,
    "min_discount_rate": 0.01,
    "max_discount_rate": 0.05,
    "discount_rate_step": 0.005,
    "static_discount_rate": 0.02,
    "static_days_early": 40,
    "urgency_bands": (30, 60),
    "supplier_min_cash": {"High": 0.95, "Medium": 0.97, "Low": 0.99},
    "supplier_reservation_apr": {"High": 0.40, "Medium": 0.25, "Low": 0.15},
    "solver_mip_gap": 1e-3,
    "solver_time_limit_s": 120,
}

SCENARIOS = {
    "Base Case":                        {"daily_budget": 300, "urgency_shift": 0},
    "Tight Buyer Cash":                 {"daily_budget": 100, "urgency_shift": 0},
    "Abundant Buyer Cash":              {"daily_budget": 600, "urgency_shift": 0},
    "High Supplier Liquidity Distress": {"daily_budget": 300, "urgency_shift": 30},
}
STRATEGIES = ["Standard Net-60", "Static Discounting", "Dynamic AI-Optimized"]
TIERS = ["Low", "Medium", "High"]


def copy_assumptions(**changes):
    """Deep-enough copy of ASSUMPTIONS with overrides (used by sensitivity / simulator)."""
    a = {k: (v.copy() if isinstance(v, dict) else v) for k, v in ASSUMPTIONS.items()}
    a.update(changes)
    return a
