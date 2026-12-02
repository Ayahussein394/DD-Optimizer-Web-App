import streamlit as st

from core import pipeline as P
from core import portfolio as PF
from ui import nav, state as S
from ui.theme import BLUE, GREEN, NAVY_700, RED, TIER_COLORS, kpi_row, note, page_title, section


def render():
    page_title("Workspace", "Invoice data", "Work with the historical test invoices (2013) or upload your own invoices.")
    pf = S.SS.portfolio
    kpi_row([("Active portfolio", "Demo" if S.SS.portfolio_source == "demo" else "Uploaded", S.SS.portfolio_name, NAVY_700),
             ("Invoices", f"{len(pf):,}", S.money(pf["InvoiceAmount"].sum(), 0), BLUE),
             ("Customer accounts", f"{pf['customerID'].nunique()}", f"{int((pf['Hist_Invoice_Count'] > 0).mean() * 100)}% of invoices with payment history", GREEN),
             ("Invoice dates", f"{pf['InvoiceDate'].min():%b %Y}", f"to {pf['InvoiceDate'].max():%b %Y}", RED)])

    t_up, t_demo = st.tabs(["Upload invoices", "Demo portfolio"])
    with t_up:
        c1, c2 = st.columns([1.3, 1])
        with c1:
            file = st.file_uploader("Upload a CSV or Excel file of invoices", type=["csv", "xlsx", "xls"])
        with c2, st.container(border=True):
            st.markdown("**Required columns**: invoice number, customer ID, invoice date, amount  \n"
                        "**Optional**: country code, bill type (Electronic/Paper)  \n"
                        "The original dataset format is supported directly (e.g. *invoiceNumber*, *customerID*, *InvoiceDate*, *InvoiceAmount*).")
            st.download_button("Download template", PF.template_csv(P.get_stage1()["urgency_results"]), "invoice_template.csv", "text/csv")
        if file is not None:
            try:
                raw = PF.read_upload(file.name, file.getvalue())
            except Exception as exc:
                note(f"Could not read the file: {exc}", "warn")
                return
            clean, rep = PF.normalise_upload(raw)
            if clean is None:
                note("Missing required column(s): <b>" + ", ".join(rep["missing_columns"]) + "</b>. Use the template for the expected format.", "warn")
                return
            if clean.empty:
                note("No valid invoice rows found. " + " ".join(rep["issues"]), "warn")
                return
            with st.spinner("Scoring each invoice for payment-delay risk..."):
                scored = P.score_upload(clean)
            known = int((scored["Hist_Invoice_Count"] > 0).sum())
            note(f"<b>{rep['rows_ok']} of {rep['rows_in']}</b> rows ready. {known} invoices belong to customer accounts with payment history; "
                 f"{len(scored) - known} are from new customer accounts (scored on invoice details only). " + " ".join(rep["issues"]),
                 "ok" if not rep["issues"] else "warn")
            if rep["outcome_columns"]:
                note("The file contains settlement information (" + ", ".join(rep["outcome_columns"]) + "). It is ignored: invoices "
                     "are treated as open and scored only with information available on their invoice date.", "info")
            prep = P.get_prep()
            dev_ids = set(prep["train"]["invoiceNumber"].astype(str)) | set(prep["val"]["invoiceNumber"].astype(str))
            in_sample = int(scored["invoiceNumber"].isin(dev_ids).sum())
            if in_sample:
                note(f"<b>{in_sample:,} invoices were used to train the model</b> (Jan 2012 – Jul 2013). Their risk scores are "
                     "in-sample and therefore optimistic; only invoices after the training period give a fair out-of-sample view.", "warn")
            if len(scored) > 1000:
                st.caption(f"Large portfolio ({len(scored):,} invoices): optimisation may take up to about a minute.")
            prev = scored[["invoiceNumber", "customerID", "InvoiceDate", "InvoiceAmount", "Predicted_Late_Probability", "Urgency_Level"]].copy()
            prev.columns = ["Invoice", "Customer account", "Invoice date", "Amount", "Late-payment risk", S.URG_SHORT]
            st.dataframe(prev.head(200), hide_index=True, width="stretch", height=300, column_config={
                "Invoice date": st.column_config.DateColumn(format="YYYY-MM-DD"),
                "Late-payment risk": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
            name = st.text_input("Portfolio name", value=f"Uploaded: {file.name}")
            if st.button("Use these invoices and optimise", type="primary"):
                S.use_upload(scored, name)
                with st.spinner("Building your payment plan..."):
                    S.run_optimization()
                nav.go("plan")
    with t_demo:
        st.markdown("The demo portfolio contains **492 invoices** from the public IBM/Kaggle accounts-receivable dataset "
                    "(Jul–Dec 2013), scored by the platform's payment-delay model, which was trained only on earlier invoices.")
        mix = P.get_demo_portfolio()["Urgency_Level"].value_counts().reindex(["High", "Medium", "Low"])
        st.markdown(" · ".join(f"<b style='color:{TIER_COLORS[t]}'>{t}</b> {int(n)}" for t, n in mix.items()), unsafe_allow_html=True)
        if S.SS.portfolio_source == "demo":
            st.success("The demo portfolio is active.")
        elif st.button("Switch to demo portfolio", type="primary"):
            S.use_demo()
            S.run_optimization()
            st.rerun()
    section("How uploaded invoices are handled")
    st.markdown("- Uploaded files are processed in memory for your session and are not written to disk.\n"
                "- Each invoice is scored with the same model as the demo, using the customer account's payment history where available.\n"
                "- Standard terms are Net 60 from the invoice date; early payments are planned between day 15 and day 60.")
