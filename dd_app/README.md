# DD Optimizer — early-payment workspace for SME supplier finance

A business application for a buyer's accounts-payable / treasury team: it shows which supplier invoices to pay
early, when, and at what discount — and what that is worth. Behind the screens it runs the unchanged methodology of
the thesis *Dynamic Discounting Optimization for SME Suppliers* (payment-delay ML model → supplier urgency →
mixed-integer optimization).

## Run it (macOS / Windows / Linux)

```bash
cd dd_app
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The browser opens at http://localhost:8501. The first start takes about a minute (the model is trained once and cached).
Next time: `cd dd_app`, `source .venv/bin/activate`, `python -m streamlit run app.py`. Stop with `Ctrl + C`.
Do not run individual files (e.g. `python views/...py`) — always start the app with Streamlit.

## Pages

| Page | Purpose |
|---|---|
| **Dashboard** | Portfolio, savings opportunity and next steps |
| **Invoices** | Search/filter invoices; payment-delay risk, supplier urgency, status, recommendation; approve or exclude each one |
| **Payment Plan** | Set budget, cost of capital and market conditions, **Run optimization**, review and approve prioritised recommendations, payment calendar, supplier view |
| **Impact** | What the approved plan achieves: saving, funding, what suppliers receive, comparison with standard terms and a fixed discount program, budget and rules check |
| **Strategy comparison** | Standard terms vs fixed discount program vs optimized discounting, and why the difference arises |
| **Scenario simulation** | One-click what-ifs (cash squeeze, ample cash, higher cost of capital, supplier stress), apply a scenario to the plan, find the right budget |
| **Reports** | Generate the PDF management report, Excel payment-plan workbook, supplier offer letters and a payment file (CSV) |
| **Invoice data · Settings · How it works** | Demo or uploaded invoices, business preferences, plain-language explanation and research details |

## Behind the screens (unchanged thesis methodology)

```
core/config.py      thesis assumptions (defaults = thesis Base Case)
core/data.py        data preparation, leakage-free supplier payment history, chronological split
core/ml.py          the thesis models; the selected model (Logistic Regression) scores every invoice
core/optimizer.py   the MILP (HiGHS), fixed-program and standard-terms policies, KPIs, constraint checks
core/analysis.py    thesis scenarios, sensitivity and ablation (used by "How it works")
core/excel_export.py  the notebook's research workbook (unchanged logic)
core/portfolio.py   product layer: portfolios, upload scoring, plans, approvals, letters — calls the functions above
core/business_export.py  business Excel report
ui/, views/         the screens
```

Verified: with default settings the plan equals the thesis Base Case (net saving 317.18); a 100/day budget equals the
thesis Tight scenario (269.41); scoring the demo invoices through the upload path reproduces the thesis model's
probabilities exactly. Amounts use the dataset's currency units (the currency symbol is a display setting).

**PDF reports** use `fpdf2` (installed with the requirements).

**macOS / XGBoost:** XGBoost is only part of the research model comparison. If it cannot load (missing OpenMP), the app
skips it; `brew install libomp` enables it.
