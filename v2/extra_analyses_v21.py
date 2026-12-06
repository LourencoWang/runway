# Extra analyses for v2.1, run after the main test. None of these were pre-registered, so they are reported as exploratory.
# Run inside the v2.1 notebook after section 10, with one line:
#   exec(requests.get("<raw URL of this file>").text)
# 1. Which filing signals matter: drop one group at a time. Primary: fit on train, measured on 2023 validation.
#    Also shown on the test set (refit on train plus validation), labelled after-the-fact.
# 2. Fintech (SIC 64/66) against general tech (SIC 62/63) on the test set.
# 3. The model against simple rules an analyst might use.
# 4. Calibration constants to turn the score into a real-world probability (Platt scaling on out-of-fold
#    training scores, then a prior shift to the population failure rate on the website).
from sklearn.model_selection import StratifiedKFold
from sklearn.linear_model import LogisticRegression as _LR

kind, cols, gb = CANDIDATES[CHOSEN]
final = pd.concat([tr, va])
res = {"chosen": CHOSEN}

GROUPS = {
    "Filing late (accounts, previous accounts, confirmation statements)": ["days_late", "prev_days_late", "conf_late_24m"],
    "Leadership changes (directors leaving, office moves, auditor changes)": ["tm01_24m", "ad01_24m", "aud_24m"],
    "New secured borrowing (charges)": ["mr01_24m"],
    "Strike-off warnings": ["gaz1_24m", "ds_withdrawn_24m"],
    "Cash change": ["cash_change"],
    "Share allotments": ["sh01_24m"],
    "Age and accounts type": ["age", "acc_micro", "acc_full"],
    "All filing signals": [c for c in SIGNALS],
}
full_va = fit(kind, cols, gb, tr)(va)
full_te = fit(kind, cols, gb, final)(te)
abl = []
for g, drop in GROUPS.items():
    keep = [c for c in cols if c not in drop]
    s_va = fit(kind, keep, gb, tr)(va)
    s_te = fit(kind, keep, gb, final)(te)
    dv = pdiff(va["label"], full_va, s_va); dt = pdiff(te["label"], full_te, s_te)
    abl.append({"group": g, "n_features": len(drop),
                "val_loss": round(dv[0], 4), "val_lo": round(dv[1], 4), "val_hi": round(dv[2], 4),
                "test_loss": round(dt[0], 4), "test_lo": round(dt[1], 4), "test_hi": round(dt[2], 4)})
res["ablation"] = abl
res["val_auc_full"] = round(float(roc_auc_score(va["label"], full_va)), 4)
print(pd.DataFrame(abl).to_string(index=False))

# 2. Fintech against general tech
uni = universe[["company_number", "sic"]].copy() if "universe" in globals() else pd.read_csv(f"{RUN}/universe.csv", dtype=str)[["company_number", "sic"]]
t = te.merge(uni, on="company_number", how="left")
t["score"] = full_te
codes = t["sic"].fillna("").str.split(",")
t["fintech"] = codes.apply(lambda cs: any(c.strip()[:2] in ("64", "66") for c in cs if c.strip()))
t["tech"] = codes.apply(lambda cs: any(c.strip()[:2] in ("62", "63") for c in cs if c.strip()))
seg = {}
for name, m in [("Fintech (SIC 64, 66)", t["fintech"]), ("General tech only (SIC 62, 63)", t["tech"] & ~t["fintech"])]:
    d = t[m]
    a = boot(d["label"], d["score"]) if d["label"].nunique() == 2 else (np.nan,) * 3
    seg[name] = {"companies": int(len(d)), "failed": int(d["label"].sum()), "auc": round(a[0], 4), "lo": round(a[1], 4), "hi": round(a[2], 4)}
res["segments"] = seg
print(seg)

# 3. Rules of thumb on the test set (a yes/no rule gets a single-threshold AUC)
f = lambda c: te[c].astype(float).fillna(0)
RULES = {
    "Filed these accounts late": (f("days_late") > 0).astype(float),
    "Negative equity": (te["X10"].astype(float) < 0).astype(float),
    "Late filing or negative equity": ((f("days_late") > 0) | (te["X10"].astype(float) < 0)).astype(float),
    "Any filing red flag (late accounts or confirmation statement, strike-off warning)": ((f("days_late") > 0) | (f("conf_late_24m") > 0) | (f("gaz1_24m") > 0)).astype(float),
    "Balance sheet ratios only (model R)": fit("LR", RATIOS, None, final)(te),
}
rt = []
for name, s in RULES.items():
    a = boot(te["label"], s); d = pdiff(te["label"], full_te, s)
    flagged = float((s > 0).mean()) if set(np.unique(s)) <= {0.0, 1.0} else None
    caught = float(((s > 0) & (te["label"] == 1)).sum() / te["label"].sum()) if flagged is not None else None
    rt.append({"rule": name, "auc": round(a[0], 4), "lo": round(a[1], 4), "hi": round(a[2], 4),
               "model_minus_rule": round(d[0], 4), "d_lo": round(d[1], 4), "d_hi": round(d[2], 4),
               "share_flagged": None if flagged is None else round(flagged, 3), "share_failures_flagged": None if caught is None else round(caught, 3)})
res["rules"] = rt
res["model_auc"] = round(float(roc_auc_score(te["label"], full_te)), 4)
# the model's own High band, for comparison with the yes/no rules
rules_f = fit_rules(final[cols]); pipe = make(kind, cols, gb).fit(clean(final[cols], rules_f), final["label"])
oof = np.zeros(len(final))
for a_, b_ in StratifiedKFold(5, shuffle=True, random_state=SEED).split(final, final["label"]):
    fa, fb = final.iloc[a_], final.iloc[b_]
    r2 = fit_rules(fa[cols]); m2 = make(kind, cols, gb).fit(clean(fa[cols], r2), fa["label"])
    oof[b_] = m2.predict_proba(clean(fb[cols], r2))[:, 1]
HIGH = np.percentile(oof, 90)
hi = full_te >= HIGH
res["model_high"] = {"share_flagged": round(float(hi.mean()), 3), "share_failures_flagged": round(float(hi[te["label"].values == 1].mean()), 3)}
print(pd.DataFrame(rt).to_string(index=False)); print(res["model_high"])

# 4. Calibration: p_sample = sigmoid(a + b * logit(score)) fitted on out-of-fold training scores
lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
cal = _LR(C=1e6, max_iter=1000).fit(lg(oof).reshape(-1, 1), final["label"])
A, B = float(cal.intercept_[0]), float(cal.coef_[0][0])
pi_s = float(final["label"].mean())
res["calibration"] = {"a": A, "b": B, "train_rate": pi_s}
# check on the test set: shift to the test failure rate, compare by tenth of predicted risk
pi_t = float(te["label"].mean())
z = A + B * lg(full_te) + lg(pi_t) - lg(pi_s)
p = 1 / (1 + np.exp(-z))
dec = pd.qcut(p, 10, labels=False, duplicates="drop")
chk = pd.DataFrame({"p": p, "y": te["label"].values, "d": dec}).groupby("d").agg(predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size"))
res["calibration"]["test_rate"] = pi_t
res["calibration"]["test_check"] = chk.round(4).reset_index().to_dict("records")
res["calibration"]["test_brier"] = round(float(np.mean((p - te["label"].values) ** 2)), 4)
print(chk.round(3).to_string())
print("RUNWAY_EXTRA_JSON:" + json.dumps(res, separators=(",", ":"), default=float))
