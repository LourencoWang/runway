# How well do Runway v4's scores work as percentages? Study only: nothing here changes the website.
# Uses v4's training (2012-2022) and 2023 check companies; the 2024-25 test companies are not touched.
# 1. Fit v4's model on 2012-2022 with v4's inputs and settings, score 2023 (out of sample).
# 2. Reliability: mean score vs observed failure rate, in tenths of the scores.
# 3. Isotonic calibration fitted on one half of 2023 (split by a hash of the company number) and checked on the other half.
# 4. What a score means for a typical company on the register: the sample over-represents failures, so rates are shifted
#    to an assumed real base rate (0.5% and 1% a year) with the standard prior-shift formula; labelled as estimates.
# Run in Colab (Drive mounted): exec(requests.get(GH + "v5/calibration_study.py").text). Writes ROOT/v5/calibration_study.json
import json, pickle, hashlib, datetime as dt, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.isotonic import IsotonicRegression
ROOT = "/content/drive/MyDrive/runway_v4"; OUT = {}
def say(k, v): OUT[k] = v; print("RUNWAY_CAL:" + json.dumps({k: v}, default=str), flush=True)
d = pd.read_pickle(f"{ROOT}/features_12m.pkl"); d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
d = d[d["filed_d"] <= dt.date(2023, 12, 31)].reset_index(drop=True)
M = pickle.load(open(f"{ROOT}/model_v4.pkl", "rb")); cols = M["cols"]
say("pickle_keys", [k for k in M])
params = M["model"].get_params() if "model" in M and hasattr(M["model"], "get_params") else dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20, subsample=0.8, subsample_freq=1, class_weight="balanced")
params = {k: v for k, v in params.items() if k in ("num_leaves", "n_estimators", "learning_rate", "min_child_samples", "colsample_bytree", "reg_lambda", "reg_alpha", "subsample", "subsample_freq", "class_weight", "max_depth", "min_split_gain")}
say("params", params)
Xf = lambda z: z[cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
tr = d[d["filed_d"] <= dt.date(2022, 12, 31)].reset_index(drop=True); va = d[d["filed_d"] > dt.date(2022, 12, 31)].reset_index(drop=True)
m = lgb.LGBMClassifier(**params, verbose=-1, random_state=0).fit(Xf(tr), tr["label"])
s_tr = m.predict_proba(Xf(tr))[:, 1]; s = m.predict_proba(Xf(va))[:, 1]; y = va["label"].values
say("check_set", {"rows": len(va), "failed": int(y.sum()), "sample_rate": round(float(y.mean()), 4), "auc": round(float(roc_auc_score(y, s)), 4), "mean_score": round(float(s.mean()), 4)})
q = pd.qcut(s, 10, labels=False, duplicates="drop")
say("reliability_tenths", [{"tenth": int(k) + 1, "mean_score": round(float(s[q == k].mean()), 3), "observed": round(float(y[q == k].mean()), 3), "n": int((q == k).sum())} for k in sorted(set(q))])
def ece(p, yy, b=10):
    e = 0; qq = pd.qcut(p, b, labels=False, duplicates="drop")
    for k in set(qq): mk = qq == k; e += mk.mean() * abs(p[mk].mean() - yy[mk].mean())
    return float(e)
half = np.array([int(hashlib.sha256(str(c).encode()).hexdigest(), 16) % 2 for c in va["company_number"]])
iso = IsotonicRegression(out_of_bounds="clip").fit(s[half == 0], y[half == 0]); c1 = iso.predict(s[half == 1])
say("isotonic_on_other_half", {"n": int((half == 1).sum()), "ece_raw": round(ece(s[half == 1], y[half == 1]), 4), "ece_calibrated": round(ece(c1, y[half == 1]), 4),
    "brier_raw": round(float(brier_score_loss(y[half == 1], s[half == 1])), 4), "brier_calibrated": round(float(brier_score_loss(y[half == 1], c1)), 4),
    "auc_raw": round(float(roc_auc_score(y[half == 1], s[half == 1])), 4), "auc_calibrated": round(float(roc_auc_score(y[half == 1], c1)), 4)})
# bands as on the site: each sector's 70th and 90th percentiles of training scores
rows = []
for sec, g in va.groupby("sector"):
    ref = s_tr[tr["sector"].values == sec]
    if len(ref) < 50: continue
    lo, hi = np.percentile(ref, 70), np.percentile(ref, 90); sv = s[g.index]; yv = y[g.index]
    for band, mk in (("Low", sv < lo), ("Medium", (sv >= lo) & (sv < hi)), ("High", sv >= hi)):
        if mk.sum() == 0: continue
        rows.append({"sector": sec, "band": band, "n": int(mk.sum()), "failed": int(yv[mk].sum()), "sample_rate": round(float(yv[mk].mean()), 3),
                     "share_of_failures": round(float(yv[mk].sum() / max(yv.sum(), 1)), 3), "share_of_survivors": round(float((1 - yv[mk]).sum() / max((1 - yv).sum(), 1)), 3)})
say("bands_2023", rows)
pi_s = float(tr["label"].mean())
def shift(p, pi_pop): a = p * pi_pop / pi_s; b = (1 - p) * (1 - pi_pop) / (1 - pi_s); return a / (a + b)
est = {}
for pi in (0.005, 0.01):
    est[str(pi)] = {}
    for band in ("Low", "Medium", "High"):
        sel = [r for r in rows if r["band"] == band]
        if not sel: continue
        rate = sum(r["failed"] for r in sel) / sum(r["n"] for r in sel)
        est[str(pi)][band] = {"sample_rate": round(rate, 3), "population_estimate": round(float(shift(rate, pi)), 4), "one_in": int(round(1 / max(shift(rate, pi), 1e-9)))}
say("population_estimates", {"training_sample_rate": round(pi_s, 4), "by_assumed_base_rate": est})
json.dump(OUT, open(f"{ROOT}/v5/calibration_study.json", "w"), indent=1, default=str)
print("RUNWAY_CAL_DONE")
