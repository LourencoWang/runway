# Exports the chosen v2.1 model for the website. Run inside the v2.1 notebook after section 10,
# with one line:  exec(requests.get("<raw URL of this file>").text)
# Refits the chosen model on train + validation (the same fit that was scored on the test set),
# then saves everything the browser engine needs to Drive and prints it.
from sklearn.model_selection import StratifiedKFold

kind, cols, gb = CANDIDATES[CHOSEN]
assert kind == "LR", "The website engine supports the logistic regression model only"
final = pd.concat([tr, va])
rules = fit_rules(final[cols])
pipe = make(kind, cols, gb).fit(clean(final[cols], rules), final["label"])
sc, lr = pipe.named_steps["s"], pipe.named_steps["m"]

# Score bands: percentiles of out-of-fold scores on train + validation (as in v1)
oof = np.zeros(len(final))
for a, b in StratifiedKFold(5, shuffle=True, random_state=SEED).split(final, final["label"]):
    fa, fb = final.iloc[a], final.iloc[b]
    r2 = fit_rules(fa[cols])
    m2 = make(kind, cols, gb).fit(clean(fa[cols], r2), fa["label"])
    oof[b] = m2.predict_proba(clean(fb[cols], r2))[:, 1]

# Driver thresholds: the riskiest quarter of training companies for each feature, in its risk direction
X_raw = final[cols].replace([np.inf, -np.inf], np.nan)
risky = {}
for c in cols:
    d = MONO.get(c, 0)
    if d > 0: risky[c] = {"dir": "above", "value": float(X_raw[c].quantile(0.75))}
    elif d < 0: risky[c] = {"dir": "below", "value": float(X_raw[c].quantile(0.25))}

test_scores = pipe.predict_proba(clean(te[cols], rules))[:, 1]
export = {
    "version": "2.1", "chosen": CHOSEN, "horizon_months": 12, "features": cols,
    "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
    "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
    "rules": {k: {c: float(v[c]) for c in cols} for k, v in rules.items()},
    "high_cut": float(np.percentile(oof, 90)), "medium_cut": float(np.percentile(oof, 70)),
    "driver_thresholds": risky, "min_total_assets": MIN_TOTAL_ASSETS,
    "train_n": int(len(final)), "train_failed": int(final["label"].sum()),
    "test_n": int(len(te)), "test_failed": int(te["label"].sum()),
    "test_auc": float(roc_auc_score(te["label"], test_scores)),
}
raw_cols = NUM_COLS + ["kind"]
parity = te.sample(40, random_state=SEED)
export["parity"] = [{**{c: (None if pd.isna(r[c]) else (r[c] if c == "kind" else float(r[c]))) for c in raw_cols},
                     "score": float(s)} for (_, r), s in zip(parity.iterrows(), pipe.predict_proba(clean(parity[cols], rules))[:, 1])]
with open(f"{RUN}/v21_model.json", "w") as fh: json.dump(export, fh)
print("Saved", f"{RUN}/v21_model.json", "| test AUC of exported model:", round(export["test_auc"], 3))
print("RUNWAY_EXPORT_JSON:" + json.dumps(export, separators=(",", ":")))
