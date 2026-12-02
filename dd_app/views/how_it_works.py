import pandas as pd
import streamlit as st

from core import pipeline as P
from core import portfolio as PF
from core.config import SCENARIOS, STRATEGIES
from core.data import FINAL_SET
from ui import state as S
from ui.theme import BLUE, GREEN, NAVY_700, TEAL, kpi_row, note, page_title, section


def render():
    s1 = P.get_stage1()
    page_title("Help", "How it works", "What happens behind each recommendation — in three steps.")
    st.markdown("""<div class="flow">
      <div class="step"><div class="n">STEP 1 · PREDICT</div><div class="t">Which suppliers need cash?</div>
        <div class="d">A machine-learning model estimates the risk that each invoice is paid late, from the invoice and the supplier's
        payment history. High risk means the supplier faces a cash gap, so getting paid early is worth more to them.</div></div>
      <div class="arrow">→</div>
      <div class="step"><div class="n">STEP 2 · OPTIMISE</div><div class="t">When to pay, at what discount?</div>
        <div class="d">An optimization model chooses, for every invoice together, the payment day and discount that maximise your net saving,
        never exceeding your daily budget, always beating your cost of capital, and only asking what each supplier is expected to accept.</div></div>
      <div class="arrow">→</div>
      <div class="step"><div class="n">STEP 3 · DECIDE</div><div class="t">You stay in control</div>
        <div class="d">You approve or exclude each early payment, compare the impact with standard terms and a fixed discount program,
        and export the schedule and supplier letters.</div></div>
    </div>""", unsafe_allow_html=True)

    section("What is predicted and what is assumed")
    c1, c2 = st.columns(2)
    c1.markdown("<div class='kpi' style='--accent:#1E5EFF'><div class='lbl'>Predicted from data</div>"
                "<div style='margin-top:.4rem;font-size:.9rem;line-height:1.6'><b>Late-payment risk</b> — the probability that the "
                "<b>customer (buyer account)</b> pays an invoice late, learned from the accounts-receivable ledger: invoice details "
                "and the customer's payment history before the invoice date.</div></div>", unsafe_allow_html=True)
    c2.markdown("<div class='kpi' style='--accent:#F5A524'><div class='lbl'>Modelling assumptions</div>"
                "<div style='margin-top:.4rem;font-size:.9rem;line-height:1.6'><b>Supplier urgency</b> is derived from that risk "
                "(an invoice likely to be paid late leaves the supplier with a cash gap). The supplier acceptance limits "
                "(15/25/40% a year), minimum cash (99/97/95%), Net-60 terms and the buyer's cost of capital are assumptions — the "
                "dataset contains no supplier financial data.</div></div>", unsafe_allow_html=True)

    section("How reliable are the risk scores?", "Measured on invoices the model never saw (Jul–Dec 2013)")
    t = s1["selection"][FINAL_SET]["test_df"].set_index("Model").loc[s1["best_model_name"]]
    base = s1["comparison"].iloc[0]["Accuracy"]
    kpi_row([("Model", s1["best_model_name"], "chosen on validation data", NAVY_700),
             ("Accuracy", f"{t['Accuracy']:.0%}", f"vs {base:.0%} by always guessing 'on time'", BLUE),
             ("Ranking quality (ROC-AUC)", f"{t['ROC-AUC']:.2f}", "1.0 = perfect, 0.5 = random", TEAL),
             ("Late invoices caught", f"{t['Recall']:.0%}", f"precision {t['Precision']:.0%}", GREEN)])
    tc = s1["tier_check"]
    note("Urgency groups match reality: invoices rated "
         + ", ".join(f"<b>{tier}</b> were actually paid late {r:.0%} of the time" for tier, r in tc["Actual_Late_Rate"].items()) + ".", "ok")

    section("Guarantees in every plan")
    p = S.plan()
    checks = p["checks"].loc[PF.PLAN].dropna().astype(bool)
    st.dataframe(pd.DataFrame({"Check": checks.index, "Current plan": checks.map({True: "✓ Pass", False: "✗ Fail"}).values}),
                 hide_index=True, width="stretch")

    section("Research results vs interactive results")
    ref = P.plan_for(P.get_demo_portfolio(), PF.settings_key(PF.DEFAULT_SETTINGS))["kpi"]
    st.markdown(f"- **Research reference result** (demo portfolio = the out-of-sample test set, reference settings, all "
                f"recommendations): optimized discounting saves **{S.money(ref.loc[PF.PLAN, 'Buyer_Net_Savings'])}**, the fixed "
                f"program **{S.money(ref.loc[PF.FIXED, 'Buyer_Net_Savings'])}**, standard terms **{S.money(0)}**.\n"
                "- **Interactive results** — changed settings, partial approvals, scenarios and uploaded invoices — use the same "
                "model and optimizer but are *what-if* results, not research findings. The sidebar shows which mode is active.\n"
                f"- Status now: **{'research reference settings' if S.is_reference() else 'interactive scenario'}**.")

    with st.expander("Research details: Dynamic Discounting Optimization for SME Suppliers"):
        st.markdown("The platform runs the research methodology unchanged: leakage-free customer-history features, chronological "
                    "60/20/20 split, validation-only threshold tuning, urgency bands 30/60, and the mixed-integer program with "
                    "supplier minimum-cash, supplier-acceptance (reservation APR) and buyer-hurdle constraints (HiGHS, 0.1% gap).")
        st.markdown("**Model comparison** (ranked by validation F1)")
        st.dataframe(s1["all_models"].round(4), hide_index=True, width="stretch")
        if st.button("Show research scenario results (≈ 20 s the first time)"):
            st.session_state["show_scen"] = True
        if st.session_state.get("show_scen"):
            with st.spinner("Solving the research scenarios..."):
                k = P.get_scenarios()["kpi"]["Buyer_Net_Savings"].unstack()[STRATEGIES]
            st.dataframe(k.loc[list(SCENARIOS)].round(2), width="stretch")
        st.markdown("**Research workbook** — the notebook's formula-driven Excel output (includes sensitivity analysis and "
                    "urgency ablation; first build takes several minutes).")
        if P.has_run("workbook") or st.button("Build research workbook"):
            with st.spinner("Running the full research pipeline..."):
                x = P.get_workbook_bytes()
            P.mark_run("workbook")
            st.download_button("Download research workbook (Excel)", x, "Dynamic_Discounting_Research_Results.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
