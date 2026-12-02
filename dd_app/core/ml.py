"""Stage 1 machine-learning engine — notebook sections 1.3, 1.3b–d, 1.4 and 1.5."""
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, log_loss, precision_score, recall_score, roc_auc_score, roc_curve)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from .config import RANDOM_STATE
from .data import FEATURE_SETS, FINAL_SET, TARGET

import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

THRESHOLD_CANDIDATES = np.round(np.arange(0.10, 0.91, 0.05), 2)
METRICS = ["Accuracy", "Precision", "Recall", "F1 Score", "ROC-AUC"]

MODELS = {
    "Logistic Regression": LogisticRegression(max_iter=2000, class_weight="balanced", random_state=RANDOM_STATE),
    "Decision Tree": DecisionTreeClassifier(max_depth=5, min_samples_leaf=10, class_weight="balanced",
                                            random_state=RANDOM_STATE),
    "Random Forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=5, class_weight="balanced",
                                            random_state=RANDOM_STATE, n_jobs=-1),
    "Gradient Boosting": GradientBoostingClassifier(n_estimators=100, learning_rate=0.05, max_depth=2,
                                                    random_state=RANDOM_STATE),
}


def make_preprocessor(numeric, categorical):
    return ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median")),
                              ("scaler", StandardScaler())]), numeric),
        ("categorical", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                                  ("encoder", OneHotEncoder(handle_unknown="ignore"))]), categorical)])


def metric_row(y, prob, threshold):
    pred = (prob >= threshold).astype(int)
    return {"Threshold": threshold, "Accuracy": accuracy_score(y, pred),
            "Precision": precision_score(y, pred, zero_division=0),
            "Recall": recall_score(y, pred, zero_division=0), "F1 Score": f1_score(y, pred, zero_division=0),
            "ROC-AUC": roc_auc_score(y, prob), "PR-AUC": average_precision_score(y, prob),
            "Brier Score": brier_score_loss(y, prob), "Log Loss": log_loss(y, prob, labels=[0, 1])}


def pick_threshold(y, p):
    """Validation-only threshold: max F1, ties broken by higher recall (notebook rule)."""
    scored = [(f1_score(y, (p >= t).astype(int), zero_division=0),
               recall_score(y, (p >= t).astype(int), zero_division=0), t) for t in THRESHOLD_CANDIDATES]
    return max(scored)[2]


def _fit_evaluate(name, make_estimator, numeric, categorical, train, val, test, resample=None):
    feats = numeric + categorical
    pre = make_preprocessor(numeric, categorical)
    fit_frame = resample(train) if resample else train
    pipe = Pipeline([("preprocessor", clone(pre)), ("classifier", make_estimator(fit_frame))])
    pipe.fit(fit_frame[feats], fit_frame[TARGET])
    p_val = pipe.predict_proba(val[feats])[:, 1]
    thr = pick_threshold(val[TARGET], p_val)
    dev = pd.concat([train, val])
    dev = resample(dev) if resample else dev
    final_pipe = Pipeline([("preprocessor", clone(pre)), ("classifier", make_estimator(dev))])
    final_pipe.fit(dev[feats], dev[TARGET])
    p_test = final_pipe.predict_proba(test[feats])[:, 1]
    return {"name": name, "threshold": thr, "pipeline": final_pipe, "p_val": p_val, "p_test": p_test,
            "val_row": {"Model": name, **metric_row(val[TARGET], p_val, thr)},
            "test_row": {"Model": name, **metric_row(test[TARGET], p_test, thr)}}


def run_model_selection(numeric, categorical, train, val, test):
    results = {n: _fit_evaluate(n, lambda f, c=c: clone(c), numeric, categorical, train, val, test)
               for n, c in MODELS.items()}
    val_df = (pd.DataFrame([r["val_row"] for r in results.values()])
              .sort_values(["F1 Score", "Recall"], ascending=False).reset_index(drop=True))
    test_df = pd.DataFrame([r["test_row"] for r in results.values()]).set_index("Model").loc[val_df["Model"]].reset_index()
    return {"val_df": val_df, "test_df": test_df, "results": results}


# ---------- Additional models (notebook 1.3b / 1.3c) ----------
def oversample_minority(frame, seed=RANDOM_STATE):
    counts = frame[TARGET].value_counts()
    minority = counts.idxmin()
    extra = frame[frame[TARGET] == minority].sample(counts.max() - counts.min(), replace=True, random_state=seed)
    return pd.concat([frame, extra]).sample(frac=1, random_state=seed)


XGBOOST_STATUS = {"available": False, "reason": "not checked"}


def additional_model_specs():
    specs = {
        "Support Vector Machine (SVM)": dict(make_estimator=lambda f: SVC(
            kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", probability=True, random_state=RANDOM_STATE)),
        "Artificial Neural Network (MLP)": dict(make_estimator=lambda f: MLPClassifier(
            hidden_layer_sizes=(32, 16), activation="relu", alpha=1e-3, learning_rate_init=1e-3, max_iter=2000,
            random_state=RANDOM_STATE), resample=oversample_minority),
    }
    try:
        from xgboost import XGBClassifier
    except Exception as exc:   # not installed, or its OpenMP runtime is missing (common on macOS)
        XGBOOST_STATUS["available"] = False
        XGBOOST_STATUS["reason"] = str(exc).split("\n")[0][:160]
        return specs
    XGBOOST_STATUS["available"], XGBOOST_STATUS["reason"] = True, ""

    def make_xgb(frame):
        ratio = (frame[TARGET] == 0).sum() / (frame[TARGET] == 1).sum()
        return XGBClassifier(n_estimators=300, learning_rate=0.05, max_depth=3, subsample=0.8,
                             colsample_bytree=0.8, scale_pos_weight=ratio, eval_metric="logloss",
                             random_state=RANDOM_STATE, n_jobs=-1)
    specs["XGBoost"] = dict(make_estimator=make_xgb)
    return specs


def grouped_robustness(data_final, numeric, categorical):
    feats = numeric + categorical
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
    dev_idx, test_idx = next(gss.split(data_final, data_final[TARGET], data_final["customerID"]))
    dev = data_final.iloc[dev_idx]
    tr_idx, va_idx = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=RANDOM_STATE)
                          .split(dev, dev[TARGET], dev["customerID"]))
    g_train, g_val, g_test = dev.iloc[tr_idx], dev.iloc[va_idx], data_final.iloc[test_idx]
    pre = make_preprocessor(numeric, categorical)
    rows = []
    for name, clf in MODELS.items():
        pipe = Pipeline([("preprocessor", clone(pre)), ("classifier", clone(clf))]).fit(g_train[feats], g_train[TARGET])
        thr = pick_threshold(g_val[TARGET], pipe.predict_proba(g_val[feats])[:, 1])
        gdev = pd.concat([g_train, g_val])
        pipe = Pipeline([("preprocessor", clone(pre)), ("classifier", clone(clf))]).fit(gdev[feats], gdev[TARGET])
        rows.append({"Model": name, **metric_row(g_test[TARGET], pipe.predict_proba(g_test[feats])[:, 1], thr)})
    counts = {"train": g_train.customerID.nunique(), "val": g_val.customerID.nunique(), "test": g_test.customerID.nunique()}
    return pd.DataFrame(rows), counts


def urgency_level(scores, bands=(30, 60)):
    s = np.asarray(scores, dtype=float)
    return np.where(s <= bands[0], "Low", np.where(s <= bands[1], "Medium", "High"))


def feature_analysis(pipe):
    clf = pipe.named_steps["classifier"]
    names = [n.replace("numeric__", "").replace("categorical__", "")
             for n in pipe.named_steps["preprocessor"].get_feature_names_out()]
    if hasattr(clf, "feature_importances_"):
        vals, label, signed = clf.feature_importances_, "Feature importance", clf.feature_importances_
    else:
        vals, label, signed = np.abs(clf.coef_[0]), "|standardised coefficient|", clf.coef_[0]
    return (pd.DataFrame({"Feature": names, label: vals, "Signed effect": signed})
            .sort_values(label, ascending=False).reset_index(drop=True)), label


def run_stage1(prep):
    """Everything Stage 1 produces, mirroring the notebook."""
    train, val, test, data_final = prep["train"], prep["val"], prep["test"], prep["data_final"]
    selection = {s: run_model_selection(n, c, train, val, test) for s, (n, c) in FEATURE_SETS.items()}
    numeric, categorical = FEATURE_SETS[FINAL_SET]
    final = selection[FINAL_SET]
    best = final["val_df"].iloc[0]["Model"]
    best_res = final["results"][best]
    y_test = test[TARGET].to_numpy()
    orig = selection["Original features"]
    orig_best = orig["val_df"].iloc[0]["Model"]
    comparison = pd.DataFrame([
        {"Model": "Always 'not late' baseline", "Accuracy": accuracy_score(y_test, np.zeros_like(y_test)),
         "Precision": 0.0, "Recall": 0.0, "F1 Score": 0.0, "ROC-AUC": 0.5},
        {"Model": f"Original notebook: {orig_best} (original features)",
         **orig["test_df"].set_index("Model").loc[orig_best, METRICS].to_dict()},
        {"Model": f"Final: {best} (+ customer history)",
         **final["test_df"].set_index("Model").loc[best, METRICS].to_dict()},
    ])
    # Additional models (comparison only - selection unchanged)
    extra = {n: _fit_evaluate(n, numeric=numeric, categorical=categorical, train=train, val=val, test=test, **spec)
             for n, spec in additional_model_specs().items()}
    rows = []
    for group, res in [("Original", final["results"]), ("Additional", extra)]:
        for r in res.values():
            v, t = r["val_row"], r["test_row"]
            rows.append({"Model": r["name"], "Group": group, "Threshold": v["Threshold"], "Val F1": v["F1 Score"],
                         "Val Recall": v["Recall"], "Val ROC-AUC": v["ROC-AUC"], **{f"Test {m}": t[m] for m in METRICS}})
    all_models = pd.DataFrame(rows).sort_values(["Val F1", "Val Recall"], ascending=False).reset_index(drop=True)
    roc = {}
    for n, r in {**final["results"], **extra}.items():
        fpr, tpr, _ = roc_curve(y_test, r["p_test"])
        roc[n] = (fpr, tpr, roc_auc_score(y_test, r["p_test"]))
    grouped, grouped_counts = grouped_robustness(data_final, numeric, categorical)
    fi, fi_label = feature_analysis(best_res["pipeline"])
    # Urgency scoring (notebook 1.5)
    urg = test.copy().reset_index(drop=True)
    urg["Predicted_Late_Probability"] = best_res["p_test"]
    urg["Predicted_Late"] = (best_res["p_test"] >= best_res["threshold"]).astype(int)
    urg["Urgency_Score"] = urg["Predicted_Late_Probability"] * 100
    urg["Urgency_Level"] = urgency_level(urg["Urgency_Score"])
    tier_check = (urg.groupby("Urgency_Level")
                  .agg(Invoices=("invoiceNumber", "count"), Avg_Urgency_Score=("Urgency_Score", "mean"),
                       Actual_Late_Rate=("LatePayment", "mean"), Avg_Days_Late=("DaysLate", "mean"),
                       Invoice_Value=("InvoiceAmount", "sum")).reindex(["Low", "Medium", "High"]))
    return {"selection": {s: {"val_df": v["val_df"], "test_df": v["test_df"]} for s, v in selection.items()},
            "best_model_name": best, "final_threshold": best_res["threshold"], "final_model": best_res["pipeline"],
            "final_probability": best_res["p_test"], "val_probability": best_res["p_val"],
            "test_probabilities": {n: r["p_test"] for n, r in {**final["results"], **extra}.items()},
            "thresholds": {n: r["threshold"] for n, r in {**final["results"], **extra}.items()},
            "comparison": comparison, "all_models": all_models, "roc": roc,
            "group_test_results": grouped, "grouped_counts": grouped_counts,
            "feature_importance": fi, "feature_label": fi_label,
            "urgency_results": urg, "tier_check": tier_check, "features": numeric + categorical,
            "numeric_features": numeric, "categorical_features": categorical,
            "xgboost_status": dict(XGBOOST_STATUS)}


def confusion(y, prob, threshold):
    return confusion_matrix(y, (prob >= threshold).astype(int), labels=[0, 1])
