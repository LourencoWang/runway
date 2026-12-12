# Runway v5, step 0: how good is v4, really, and where is it weak? Uses ONLY the training (2012-2022) and validation (2023)
# companies from v4. The 2024-25 test companies are never loaded into a model or a metric here, so they stay unused
# for anything after the v4 test. Run in Colab with Drive mounted:
#   exec(requests.get(".../v5/diagnose_v4.py").text)
# Prints RUNWAY_DIAG lines and writes diag_v4.json next to v4's files.
import json, pickle, datetime as dt, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score

ROOT = "/content/drive/MyDrive/runway_v4"
d = pd.read_pickle(f"{ROOT}/features_12m.pkl")
cols = list(pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))["cols"])
d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
d = d[d["filed_d"] <= dt.date(2023, 12, 31)].copy()            # never the test period
tr = d[d["filed_d"] <= dt.date(2022, 12, 31)]; va = d[d["filed_d"] >= dt.date(2023, 1, 1)]
d["year"] = pd.to_datetime(d["filed"]).dt.year
OUT = {"rows": {"train": len(tr), "val": len(va), "train_failed": int(tr["label"].sum()), "val_failed": int(va["label"].sum())}}
def say(k, v): OUT[k] = v; print("RUNWAY_DIAG:" + json.dumps({k: v}, default=str), flush=True)

P = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=50, subsample=0.8, subsample_freq=1,
         colsample_bytree=0.8, reg_lambda=1.0, class_weight="balanced", verbose=-1)
X = lambda z, c: z[c].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
def auc(y, s):
    y = np.asarray(y); return None if len(set(y)) < 2 else round(float(roc_auc_score(y, s)), 4)
def fitpred(a, b, c, seed=42, **kw):
    m = lgb.LGBMClassifier(**{**P, **kw}, random_state=seed).fit(X(a, c), a["label"]); return m.predict_proba(X(b, c))[:, 1], m
def by_sector(b, s): return {"pooled": auc(b["label"], s), **{k: auc(g["label"], s[b.index.get_indexer(g.index)]) for k, g in b.groupby("sector")}}
va = va.reset_index(drop=True); tr = tr.reset_index(drop=True)

# 1. how the sample is built: failure share by sector and filing year (the real rate is around 1% a year)
say("failure_share_by_year", {s: {int(y): [int(len(g)), round(float(g["label"].mean()), 3)] for y, g in gs.groupby("year")} for s, gs in d.groupby("sector")})

# 2. does time alone predict the label? (it shouldn't, if the sample is sound)
say("auc_time_only", {s: {"filed_date": auc(g["label"], pd.to_datetime(g["filed"]).astype("int64")), "bank_rate": auc(g["label"], g["bank_rate"]),
                          "age": auc(g["label"], g["age"].fillna(-1))} for s, g in d.groupby("sector")})
say("auc_time_only_val", {s: {"bank_rate": auc(g["label"], g["bank_rate"]), "filed_date": auc(g["label"], pd.to_datetime(g["filed"]).astype("int64"))} for s, g in va.groupby("sector")})

# 3. v4 as shipped, on validation, then without groups of inputs
base, m0 = fitpred(tr, va, cols); say("val_auc_v4_inputs", by_sector(va, base))
ECON = ["bank_rate", "bank_rate_chg"]; SECT = [c for c in cols if c.startswith("sec_")]
for name, drop in {"no_econ": ECON, "no_econ_no_sector": ECON + SECT, "no_funding": ["raised_ta", "months_since_raise", "never_raised", "cash_left_m"],
                   "no_people_backers_grants": ["n_directors", "vd_lender", "iuk_grant", "iuk_total"]}.items():
    s, _ = fitpred(tr, va, [c for c in cols if c not in drop]); say(f"val_auc_{name}", by_sector(va, s))
imp = pd.Series(m0.booster_.feature_importance("gain"), index=cols).sort_values(ascending=False)
say("gain_share_top", {k: round(float(v / imp.sum()), 3) for k, v in imp.head(15).items()})

# 4. who are the "survivors"? Non-failures are companies still active today, observed at a random filing. The older the
#    filing, the longer they had to survive, so the further back, the healthier the comparison group should look.
ctl = d[(d["label"] == 0) & d["fail_date"].isna()]
say("controls_by_year", {int(y): {"n": int(len(g)), "median_equity_to_assets": round(float(pd.to_numeric(g["X10"], errors="coerce").replace([np.inf, -np.inf], np.nan).median()), 3),
                                  "share_negative_equity": round(float((pd.to_numeric(g["equity"], errors="coerce") < 0).mean()), 3),
                                  "median_age": round(float(g["age"].median()), 1)} for y, g in ctl.groupby("year")})
fl = d[d["label"] == 1]
say("failures_by_year", {int(y): {"n": int(len(g)), "median_equity_to_assets": round(float(pd.to_numeric(g["X10"], errors="coerce").replace([np.inf, -np.inf], np.nan).median()), 3),
                                  "share_negative_equity": round(float((pd.to_numeric(g["equity"], errors="coerce") < 0).mean()), 3)} for y, g in fl.groupby("year")})

# 5. label noise: "non-failures" that are companies which did fail, just more than 12 months after these accounts
late = d[(d["label"] == 0) & d["fail_date"].notna()].copy()
late["gap_m"] = (pd.to_datetime(late["fail_date"]) - pd.to_datetime(late["filed"])).dt.days / 30.44
say("late_failures_labelled_0", {"n": int(len(late)), "share_of_label0": round(len(late) / int((d["label"] == 0).sum()), 3),
                                 "gap_months_quartiles": [round(float(x), 1) for x in late["gap_m"].quantile([.25, .5, .75])]})
s, _ = fitpred(tr[~(tr["label"].eq(0) & tr["fail_date"].notna())], va, cols); say("val_auc_drop_late_failures_from_train", by_sector(va, s))

# 6. would more data help? learning curve on the training years, three seeds each
lc = {}
for f in (0.125, 0.25, 0.5, 0.75, 1.0):
    a = []
    for seed in (1, 2, 3):
        sub = tr.sample(frac=f, random_state=seed) if f < 1 else tr
        s, _ = fitpred(sub, va, cols, seed=seed); a.append(auc(va["label"], s))
    lc[f] = [round(float(np.mean(a)), 4), round(float(np.std(a)), 4), int(len(tr) * f)]
say("learning_curve_val_auc", lc)

# 7. tuning headroom: search on 2012-2021 -> 2022, then refit the best on all training years and score 2023 once
inner_tr = tr[tr["filed_d"] <= dt.date(2021, 12, 31)]; inner_va = tr[tr["filed_d"] >= dt.date(2022, 1, 1)]
rng = np.random.default_rng(0); trials = []
for t in range(40):
    kw = dict(num_leaves=int(rng.choice([7, 15, 31, 63])), n_estimators=int(rng.choice([200, 400, 800, 1500])), learning_rate=float(rng.choice([0.01, 0.02, 0.03, 0.05])),
              min_child_samples=int(rng.choice([20, 50, 100, 200])), colsample_bytree=float(rng.choice([0.5, 0.7, 0.9])), reg_lambda=float(rng.choice([0, 1, 5, 20])))
    s, _ = fitpred(inner_tr, inner_va, cols, **kw); trials.append((auc(inner_va["label"], s), kw))
trials.sort(key=lambda z: -z[0]); best = trials[0]
s, _ = fitpred(tr, va, cols, **best[1])
say("tuning", {"inner_default": auc(inner_va["label"], fitpred(inner_tr, inner_va, cols)[0]), "inner_best": best[0], "best_params": best[1], "val_auc_best": by_sector(va, s)})

# 8. one model per sector against the pooled model
per = np.zeros(len(va))
for sec, g in va.groupby("sector"):
    s, _ = fitpred(tr[tr["sector"] == sec], g, cols); per[va.index.get_indexer(g.index)] = s
say("val_auc_per_sector_models", by_sector(va, per))

# 9. what the model can see: missing inputs and accounts types
say("missing_share", {c: round(float(pd.to_numeric(d[c], errors="coerce").isna().mean()), 3) for c in cols if not c.startswith("sec_")})
say("accounts_kind_by_label", {str(k): {int(l): int(n) for l, n in g["label"].value_counts().items()} for k, g in d.groupby(d["kind"].fillna("unknown"))})

json.dump(OUT, open(f"{ROOT}/diag_v4.json", "w"), default=str, indent=1)
print("RUNWAY_DIAG_DONE", flush=True)
