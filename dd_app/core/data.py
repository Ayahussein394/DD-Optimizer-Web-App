"""Stage 1 data preparation — same steps as the notebook (sections 1, 1.1, 1.2)."""
import numpy as np
import pandas as pd

from .config import DATA_PATH

DATE_COLUMNS = ["PaperlessDate", "InvoiceDate", "DueDate", "SettledDate"]
HISTORY_FEATURES = ["Hist_Invoice_Count", "Hist_Late_Rate", "Hist_Avg_Days_Late",
                    "Hist_Dispute_Rate", "Hist_Avg_Days_To_Settle"]
TARGET = "LatePayment"
BASE_NUMERIC = ["InvoiceAmount", "InvoiceMonth", "InvoiceDayOfWeek"]
CATEGORICAL = ["countryCode", "PaperlessBill"]
FEATURE_SETS = {
    "Original features": (BASE_NUMERIC, CATEGORICAL),
    "Final features (+ customer history)": (BASE_NUMERIC + HISTORY_FEATURES, CATEGORICAL),
}
FINAL_SET = "Final features (+ customer history)"


def load_raw(path=DATA_PATH):
    df = pd.read_csv(path)
    for column in DATE_COLUMNS:
        df[column] = pd.to_datetime(df[column], format="%m/%d/%Y")
    df["LatePayment"] = (df["DaysLate"] > 0).astype(int)
    df["InvoiceMonth"] = df["InvoiceDate"].dt.month
    df["InvoiceDayOfWeek"] = df["InvoiceDate"].dt.dayofweek
    df["PaymentTermDays"] = (df["DueDate"] - df["InvoiceDate"]).dt.days
    return df


def quality_checks(df):
    return pd.DataFrame([
        ("Missing values (all columns)", int(df.isnull().sum().sum())),
        ("Duplicate rows", int(df.duplicated().sum())),
        ("Duplicate invoice numbers", int(df["invoiceNumber"].duplicated().sum())),
        ("Unique customers", int(df["customerID"].nunique())),
        ("Payment terms (days) - distinct values", str(sorted(df["PaymentTermDays"].unique().tolist()))),
        ("DaysToSettle = SettledDate - InvoiceDate (share of rows)",
         round(((df["SettledDate"] - df["InvoiceDate"]).dt.days == df["DaysToSettle"]).mean(), 4)),
        ("DaysLate = max(0, SettledDate - DueDate) (share of rows)",
         round((np.maximum(0, (df["SettledDate"] - df["DueDate"]).dt.days) == df["DaysLate"]).mean(), 4)),
        ("PaperlessBill = 'Electronic' iff InvoiceDate >= PaperlessDate (share)",
         round(((df["PaperlessBill"] == "Electronic") == (df["InvoiceDate"] >= df["PaperlessDate"])).mean(), 4)),
        ("Invoice amount range", f'{df["InvoiceAmount"].min():.2f} - {df["InvoiceAmount"].max():.2f}'),
        ("Invoice date range", f'{df["InvoiceDate"].min().date()} - {df["InvoiceDate"].max().date()}'),
        ("Late-payment rate", round(df["LatePayment"].mean(), 4)),
    ], columns=["Check", "Result"]).astype({"Result": str})


def history_for(df, customer_id, as_of_date):
    """Leakage-free history: the customer's invoices settled strictly before `as_of_date`."""
    h = df[(df["customerID"] == customer_id) & (df["SettledDate"] < as_of_date)]
    n = len(h)
    return {"Hist_Invoice_Count": n,
            "Hist_Late_Rate": h["LatePayment"].mean() if n else np.nan,
            "Hist_Avg_Days_Late": h["DaysLate"].mean() if n else np.nan,
            "Hist_Dispute_Rate": (h["Disputed"] == "Yes").mean() if n else np.nan,
            "Hist_Avg_Days_To_Settle": h["DaysToSettle"].mean() if n else np.nan}


def add_customer_history(frame):
    frame = frame.copy()
    groups = {c: g for c, g in frame.groupby("customerID")}
    records = {}
    for idx, row in frame.iterrows():
        records[idx] = history_for(groups[row["customerID"]], row["customerID"], row["InvoiceDate"])
    hist = pd.DataFrame.from_dict(records, orient="index")[HISTORY_FEATURES]
    return frame.join(hist)


def chronological_split(data_final):
    unique_dates = np.array(sorted(data_final["InvoiceDate"].unique()))
    train_end = pd.Timestamp(unique_dates[int(len(unique_dates) * 0.60)])
    val_end = pd.Timestamp(unique_dates[int(len(unique_dates) * 0.80)])
    train = data_final[data_final["InvoiceDate"] < train_end].copy()
    val = data_final[(data_final["InvoiceDate"] >= train_end) & (data_final["InvoiceDate"] < val_end)].copy()
    test = data_final[data_final["InvoiceDate"] >= val_end].copy()
    summary = pd.DataFrame([
        {"Dataset": n, "Invoices": len(p), "Start Date": p["InvoiceDate"].min().date(),
         "End Date": p["InvoiceDate"].max().date(), "Late Payment Rate": round(p[TARGET].mean(), 3)}
        for n, p in [("Training", train), ("Validation", val), ("Testing", test)]])
    return train, val, test, summary


def prepare():
    """Full Stage-1 data pipeline. Returns raw df, feature table, split frames and summaries."""
    df = load_raw()
    data_final = add_customer_history(df).sort_values(["InvoiceDate", "invoiceNumber"]).reset_index(drop=True)
    train, val, test, split_summary = chronological_split(data_final)
    return {"df": df, "data_final": data_final, "train": train, "val": val, "test": test,
            "split_summary": split_summary, "quality": quality_checks(df)}
