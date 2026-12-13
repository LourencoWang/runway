# Two cheap modelling ideas from the improvement plan, tested on v4's training (2012-2022) and 2023 check companies with
# phase 1 inputs (no Bank Rate). Study only; the test companies are not touched.
# A. Common-sense rules (LightGBM monotone constraints): risk can only rise with filing lateness, leverage, late
#    confirmation statements, strike-off notices and director resignations, and only fall with equity and liquidity.
# B. Blend: average the tree model's rank with a logistic regression's rank.
# Run in Colab (Drive mounted): exec(requests.get(GH + "v5/model_ideas_study.py").text). Writes ROOT/v5/model_ideas_study.json
import json, pickle, datetime as dt, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import QuantileTransformer
from scipy.stats import rankdata
ROOT = "/content/drive/MyDrive/runway_v4"; P1 = f"{ROOT}/v5"; OUT = {}
def say(k, v): OUT[k] = v; print("RUNWAY_IDEAS:" + json.dumps({k: v}, default=str), flush=True)
d = pd.read_pickle(f"{ROOT}/features_12m.pkl"); d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
d = d[d["filed_d"] <= dt.date(2023, 12, 31)]
X1 = pd.read_pickle(f"{P1}/phase1_features.pkl").drop(columns=["p1_miss"], errors="ignore")
df = d.merge(X1, on=["company_number", "made_up", "filed"], how="left").reset_index(drop=True)
V4 = [c for c in pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))["cols"] if c not in ("bank_rate", "bank_rate_chg")]
P1C = ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta",
       "turnover_ta", "margin", "roa", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m"]
cols = [c for c in V4 + P1C if c in df]
UP = ["days_late", "prev_days_late", "conf_late_24m", "gaz1_24m", "tm01_24m", "X2", "X51", "delay_days"]
DOWN = ["X10", "X4", "X40", "X8"]
mono = [1 if c in UP else -1 if c in DOWN else 0 for c in cols]
say("constraints", {"up": [c for c in UP if c in cols], "down": [c for c in DOWN if c in cols]})
tr = df[df["filed_d"] <= dt.date(2022, 12, 31)].reset_index(drop=True); va = df[df["filed_d"] > dt.date(2022, 12, 31)].reset_index(drop=True); y = va["label"].values
Xf = lambda z: z[cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
P = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20, subsample=0.8, subsample_freq=1, class_weight="balanced")
def gbm(extra): return np.mean([lgb.LGBMClassifier(**P, **extra, verbose=-1, random_state=s).fit(Xf(tr), tr["label"]).predict_proba(Xf(va))[:, 1] for s in (1, 2, 3)], axis=0)
base = gbm({}); mon = gbm({"monotone_constraints": mono, "monotone_constraints_method": "advanced"})
lr = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), QuantileTransformer(output_distribution="normal", n_quantiles=200), LogisticRegression(C=0.1, max_iter=2000, class_weight="balanced"))
lin = lr.fit(Xf(tr).clip(-1e9, 1e9), tr["label"]).predict_proba(Xf(va).clip(-1e9, 1e9))[:, 1]
blend = (rankdata(base) + rankdata(lin)) / 2; blend3 = 0.75 * rankdata(base) + 0.25 * rankdata(lin)
def boot(a, b, n=1000):
    r = np.random.default_rng(0); pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]; v = []
    for _ in range(n):
        i = np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))]; v.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
    return [round(float(roc_auc_score(y, b) - roc_auc_score(y, a)), 4), round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
res = {"base": round(float(roc_auc_score(y, base)), 4)}
for k, s in (("monotone", mon), ("logistic", lin), ("blend_half", blend), ("blend_quarter", blend3)):
    res[k] = {"auc": round(float(roc_auc_score(y, s)), 4), "gain_vs_base_95": boot(base, s)}
by = {}
for k, s in (("base", base), ("monotone", mon), ("blend_quarter", blend3)):
    by[k] = {sec: round(float(roc_auc_score(g["label"], s[g.index])), 4) for sec, g in va.groupby("sector")}
say("results_2023", res); say("by_sector", by)
json.dump(OUT, open(f"{P1}/model_ideas_study.json", "w"), indent=1, default=str)
print("RUNWAY_IDEAS_DONE")
