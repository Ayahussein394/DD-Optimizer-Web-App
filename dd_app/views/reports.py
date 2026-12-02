import hashlib

import streamlit as st

from core import portfolio as PF
from core.business_export import build_business_workbook
from core.pdf_report import build_pdf
from ui import nav, state as S
from ui.theme import kpi_row, note, page_title, BLUE, GREEN, NAVY_700, TEAL

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _version():
    approved = ",".join(sorted(S.SS.approved))
    return hashlib.md5((str(S.SS.plan_key) + approved + S.cur() + st.session_state.get("company", "")).encode()).hexdigest()


def _report(slot, title, desc, button, builder, filename, mime, primary=False):
    with st.container(border=True):
        st.markdown(f"<div style='font-weight:700;font-size:1.05rem;color:#1E293B'>{title}</div>"
                    f"<div style='color:#475569;font-size:.86rem;margin:.2rem 0 .7rem'>{desc}</div>", unsafe_allow_html=True)
        ready = st.session_state.get(f"rep_{slot}")
        if ready and ready[0] == _version():
            st.download_button(f"Download {filename}", ready[1], filename, mime, type="primary", width="stretch", key=f"dl_{slot}")
            st.caption("Ready — reflects your current plan and approvals.")
        elif st.button(button, key=f"gen_{slot}", type="primary" if primary else "secondary", width="stretch"):
            with st.spinner("Generating..."):
                st.session_state[f"rep_{slot}"] = (_version(), builder())
            st.rerun()


def render():
    p = S.plan()
    approved_f, mine = S.approved_result(p)
    page_title("Reports", "Generate reports", "Share the plan with management, send early-payment offers and pass payments to your payment system.")
    if S.plan_is_stale():
        note("Reports use your last optimization run — re-run it on the Payment Plan to include new settings.", "warn")
    kpi_row([("Approved early payments", f"{int(mine['Invoices_Paid_Early'])}", f"{approved_f.loc[approved_f['Days_Early'] > 0, 'customerID'].nunique()} customer accounts", NAVY_700),
             ("Early-payment funding", S.money(mine["Early_Payment_Expenditure"], 0), "", BLUE),
             ("Net saving", S.money(mine["Buyer_Net_Savings"]), "", GREEN),
             ("Plan period", f"{approved_f['Payment_Date'][approved_f['Days_Early'] > 0].min():%d %b}" if mine["Invoices_Paid_Early"] else "—",
              f"to {approved_f['Payment_Date'][approved_f['Days_Early'] > 0].max():%d %b %Y}" if mine["Invoices_Paid_Early"] else "", TEAL)])
    if mine["Invoices_Paid_Early"] == 0:
        note("No early payments are approved yet — approve recommendations on the Payment Plan first.", "warn")
        if st.button("Review payment plan", type="primary"):
            nav.go("plan")
        return
    st.write("")
    opts = {"Your plan": mine, "Full recommendation": p["kpi"].loc[PF.PLAN].to_dict(),
            "Fixed discount program": p["kpi"].loc[PF.FIXED].to_dict(), "Standard terms": p["kpi"].loc[PF.STANDARD].to_dict()}
    s, a = p["settings"], p["assumptions"]
    c1, c2 = st.columns(2)
    with c1:
        _report("pdf", "📄 Management report (PDF)",
                "Summary for decision makers: savings, funding, strategy comparison, budget and rules check, largest customer accounts.",
                "Generate management report",
                lambda: build_pdf(S.SS.portfolio_name, s, mine, opts, PF.compliance(approved_f, s, a), PF.supplier_table(approved_f), S.cur()),
                "management_report.pdf", "application/pdf", primary=True)
    with c2:
        _report("xlsx", "📊 Payment plan workbook (Excel)",
                "Summary with live formulas, full payment schedule, customer-account view and a cash calendar checked against your budget.",
                "Generate Excel workbook",
                lambda: build_business_workbook(approved_f, s, S.SS.portfolio_name, opts), "early_payment_plan.xlsx", XLSX, primary=True)
    c3, c4 = st.columns(2)
    with c3:
        st.session_state.setdefault("company", "Our company")
        with st.container(border=True):
            st.text_input("Company name for offer notices", key="company")
        _report("letters", "✉️ Early-payment offer notices",
                "One notice to the supplier per customer account, listing each invoice, payment date, discount and the amount the supplier receives.",
                "Generate offer notices", lambda: PF.offer_letters(approved_f, st.session_state["company"], S.cur()).encode(),
                "early_payment_offer_notices.txt", "text/plain")
    with c4:
        _report("csv", "🏦 Payment file (CSV)",
                "Approved early payments in a flat file for your ERP or banking system: date, customer account, invoice, amount to pay.",
                "Generate payment file", lambda: PF.schedule_table(approved_f).to_csv(index=False).encode(), "payment_file.csv", "text/csv")
