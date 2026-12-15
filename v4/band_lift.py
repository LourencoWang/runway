# Descriptive figures from the v4 test set, which has already been used once (so nothing here is a new test):
#  1. Lift per band and sector: a band's share of the test failures divided by its share of the test survivors,
#     with a bootstrap interval (failures and survivors resampled separately, 2,000 times, as boot() does for AUC).
#  2. The share of test survivors that lands in each band, to check the wording "riskier than 9 in 10".
#  3. Exploratory: how well the score ranks failures in months 6 to 12 after filing among companies that survived
#     the first 6 months (for wording only).
# Run in Colab after runway_v4.py's setup, or standalone with ROOT pointing at the v4 Drive folder. Prints counts only.
import os, json, pickle, numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = globals().get("ROOT") or os.environ.get("RUNWAY_ROOT", "/content/drive/MyDrive/runway_v4")
d = pd.read_pickle(f"{ROOT}/features_12m.pkl")
M = pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))
res = json.load(open(f"{ROOT}/results_v4.json"))
cols, model, cuts = M["cols"], M["model"], res["sector_cuts"]
for s in ["info_comm", "wholesale_retail", "construction", "professional"]:
    if f"sec_{s}" not in d: d[f"sec_{s}"] = (d["sector"] == s).astype(int)
fd = pd.to_datetime(d["filed_d"] if "filed_d" in d else d["filed"]).dt.date
import datetime as dt
TEST = (dt.date(2024, 1, 1), dt.date(2025, 11, 30)); FINAL = (dt.date(2012, 1, 1), dt.date(2023, 12, 31))
d["score"] = model.predict_proba(d[cols].replace(np.inf, 1e12).replace(-np.inf, -1e12))[:, 1]
te = d[(fd >= TEST[0]) & (fd <= TEST[1])].copy(); fi = d[(fd >= FINAL[0]) & (fd <= FINAL[1])]
band = lambda s, sec: np.where(s >= cuts[sec]["high"], "High", np.where(s >= cuts[sec]["medium"], "Medium", "Low"))
rng = np.random.default_rng(20261215); out = {"note": "descriptive, from the already-used v4 test set", "sectors": {}}
for sec, g in te.groupby("sector"):
    if sec not in cuts: continue
    y = g["label"].values.astype(int); b = band(g["score"].values, sec)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    row = {"n": int(len(g)), "failed": int(y.sum()),
           "auc_check": round(float(roc_auc_score(y, g["score"])), 4),
           "cut_check": {"high": round(float(np.quantile(fi[fi["sector"] == sec]["score"], .9)), 6), "stored": round(cuts[sec]["high"], 6)},
           "bands": {}}
    for B in ("Low", "Medium", "High"):
        def lift(ip, ineg):
            fs, ss = (b[ip] == B).mean(), (b[ineg] == B).mean()
            return fs / ss if ss > 0 else np.nan
        reps = [lift(rng.choice(pos, len(pos)), rng.choice(neg, len(neg))) for _ in range(2000)]
        row["bands"][B] = {"failures": int((b[pos] == B).sum()), "survivors": int((b[neg] == B).sum()),
                           "share_of_failures": round(float((b[pos] == B).mean()), 3), "share_of_survivors": round(float((b[neg] == B).mean()), 3),
                           "lift": round(float(lift(pos, neg)), 2), "lift_ci": [round(float(np.nanpercentile(reps, 2.5)), 2), round(float(np.nanpercentile(reps, 97.5)), 2)]}
    # exploratory: months 6 to 12 among companies still going at month 6
    if "fail_date" in g:
        m = (pd.to_datetime(g["fail_date"]) - pd.to_datetime(g["filed_d"] if "filed_d" in g else g["filed"])).dt.days / 30.44
        keep = (y == 0) | (m >= 6)
        if (y[keep] == 1).sum() >= 10:
            row["exploratory_auc_months_6_to_12"] = {"n": int(keep.sum()), "failed": int((y[keep] == 1).sum()),
                                                     "auc": round(float(roc_auc_score(y[keep], g["score"].values[keep])), 4)}
    out["sectors"][sec] = row
print("RUNWAY_BAND_LIFT:" + json.dumps(out, separators=(",", ":")))
