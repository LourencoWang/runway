# Runway v5: export the trained model for the website, after v5/train.py (same session, or STAGE = "export";
# exec(runway_v4.py); exec(this file)). Writes under ROOT:
#   site_v5.json     the three LightGBM tree sets (seeds 1, 2, 3; the score is the average of their probabilities), the
#                    input list, per-sector percentiles, cut-offs, typical values and the test results
#   parity_v5.jsonl  test companies with their inputs, the model's input values, its score and per-input contributions,
#                    for the website's parity test
import json, pickle, numpy as np, pandas as pd
M = pickle.load(open(f"{ROOT}/model_v5.pkl", "rb")); cols = list(M["cols"]); models = M["models"]
R = json.load(open(f"{ROOT}/results_v5.json"))
AUC_KEY = "auc_v5_bank_rate" if R.get("chosen_variant") == "with_bank_rate" else "auc_v5"   # the version that shipped (amendment 3)
d = pd.read_pickle(f"{ROOT}/v5_features.pkl")
trn = d[~d["test"]]; final = trn[trn["filed_d"] <= dt.date(2023, 12, 31)]; te = d[d["test"]]
def rawX(Z): return Z[cols].apply(pd.to_numeric, errors="coerce").replace(np.inf, 1e12).replace(-np.inf, -1e12)
def predict(Z): return np.mean([m.predict_proba(rawX(Z))[:, 1] for m in models], axis=0)

# ---- trees, in v4's flat form: internal [feature, threshold, default_left, missing(0 none, 1 zero, 2 nan), left, right, count],
#      leaf [-1, value, count]
MT = {"None": 0, "Zero": 1, "NaN": 2}
def flat(node, out):
    i = len(out); out.append(None)
    if "leaf_index" in node or "split_index" not in node:
        out[i] = [-1, node["leaf_value"], node.get("leaf_count", 0)]; return i
    assert node["decision_type"] == "<=", node["decision_type"]
    l = flat(node["left_child"], out); r = flat(node["right_child"], out)
    out[i] = [node["split_feature"], node["threshold"], int(node["default_left"]), MT[node["missing_type"]], l, r, node["internal_count"]]
    return i
ensembles = []
for m in models:
    dm = m.booster_.dump_model(); assert dm["feature_names"] == cols, (dm["feature_names"], cols)
    trees = []
    for t in dm["tree_info"]:
        out = []; flat(t["tree_structure"], out); trees.append(out)
    ensembles.append(trees)
def walk(trees, x):
    s = 0.0
    for t in trees:
        n = t[0]
        while n[0] != -1:
            v = x[n[0]]; thr, dl, mt = n[1], n[2], n[3]
            if mt == 2 and np.isnan(v): left = bool(dl)
            elif mt == 1 and (np.isnan(v) or abs(v) <= 1e-35): left = bool(dl)
            else: left = (0.0 if np.isnan(v) else v) <= thr
            n = t[n[4] if left else n[5]]
        s += n[1]
    return s
Xt = rawX(te).values.astype(float)
p_walk = np.array([np.mean([1 / (1 + np.exp(-walk(T, x))) for T in ensembles]) for x in Xt])
diff = float(np.max(np.abs(p_walk - predict(te)))); print("tree walk vs LightGBM, max abs diff:", diff); assert diff < 1e-9

# ---- per-sector figures from the training companies the shipped model was fit on
final = final.assign(_s=predict(final))
SHOW = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51", "cash_change", "days_late", "prev_days_late", "age", "raised_ta",
        "months_since_raise", "cash_left_m", "n_directors", "employees", "tax_ta", "dirloan_ta", "delay_days", "margin", "roa"]
RISK_DIR = {"X2": "above", "X3": "below", "X4": "below", "X6": "below", "X8": "below", "X10": "below", "X40": "below", "X51": "above",
            "cash_change": "below", "days_late": "above", "prev_days_late": "above", "conf_late_24m": "above", "gaz1_24m": "above",
            "tm01_24m": "above", "ad01_24m": "above", "aud_24m": "above", "mr01_24m": "above", "cash_left_m": "below"}   # as v4's export
SHOW = list(dict.fromkeys(SHOW + list(RISK_DIR)))
sectors = {}
for s, g in final.groupby("sector"):
    num = g[[c for c in SHOW if c in g]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    q = lambda c, p: None if num[c].notna().sum() == 0 else float(num[c].quantile(p))
    tp = R["test_primary"][s]
    sectors[s] = {"n_train": int(len(g)), "failed_train": int(g["label"].sum()),
                  "pct": [float(x) for x in np.quantile(g["_s"].values, np.linspace(0, 1, 101))],
                  "high": R["sector_cuts"][s]["high"], "medium": R["sector_cuts"][s]["medium"],
                  "median": {c: q(c, .5) for c in num}, "lo": {c: q(c, .01) for c in num}, "hi": {c: q(c, .99) for c in num},
                  "risk_quarter": {c: {"dir": dd, "value": q(c, .25 if dd == "below" else .75)} for c, dd in RISK_DIR.items() if c in num and num[c].notna().any()},
                  "test": {"rows": tp["rows"], "companies": tp["companies"], "failed": tp["failed"], "auc": tp[AUC_KEY], "auc_v4": tp["auc_v4_baseline"]},
                  "shipped": s in R["ship_sectors"]}
site = {"version": "5", "horizon_months": 12, "features": cols, "ensembles": ensembles, "combine": "mean_probability",
        "sectors": sectors, "sector_order": SECTOR_ORDER, "new_sectors": NEW_SECTORS, "sector_sics": SECTORS, "ship_sectors": R["ship_sectors"],
        "min_total_assets": MIN_TOTAL_ASSETS, "vd_names": VD_NAMES, "test": R["test_primary"], "rows": R["rows"], "max_walk_diff": diff,
        "variant": R.get("chosen_variant", "without_bank_rate")}
if set(ECON) & set(cols):   # amendment 3: the Bank Rate version shipped, so the page needs the rate table (ship_site.py adds later changes)
    site["bank_rate"] = [[a.isoformat(), b] for a, b in BANK_RATE]
json.dump(site, open(f"{ROOT}/site_v5.json", "w"), separators=(",", ":"))

# ---- parity rows: up to 80 test companies per sector
rng = np.random.default_rng(7); pick = []
for s, g in te.groupby("sector"): pick += list(rng.choice(g.index.values, min(80, len(g)), replace=False))
pr = te.loc[pick]; Xp = rawX(pr); pp = predict(pr)
contrib = np.mean([m.booster_.predict(Xp, pred_contrib=True) for m in models], axis=0)
IN = ["company_number", "name", "sector", "created", "made_up", "filed", "kind", "fixed", "current", "stocks", "debtors", "cash", "cl", "cd",
      "prov", "equity", "reserve", "cash_prior", "raised", "days_late", "prev_days_late", "sh01_24m", "mr01_24m", "tm01_24m",
      "conf_late_24m", "aud_24m", "ad01_24m", "gaz1_24m", "ds_withdrawn_24m", "sh01_dates", "n_directors", "vd_lender", "iuk_grant", "iuk_total",
      "d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta", "turnover_ta",
      "margin", "roa", "gc_heading", "gc_mu", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts",
      "aa01_24m", "petition_24m", "label"]
def jv(v):
    if isinstance(v, (list, tuple, np.ndarray)): return [jv(x) for x in v]
    if v is None or (isinstance(v, float) and np.isnan(v)): return None
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating, float)): return None if np.isnan(v) else (1e12 if v == np.inf else -1e12 if v == -np.inf else float(v))
    if hasattr(v, "isoformat"): return v.isoformat()
    return v
with open(f"{ROOT}/parity_v5.jsonl", "w") as fh:
    for k, (ix, r) in enumerate(pr.iterrows()):
        fh.write(json.dumps({"in": {c: jv(r.get(c)) for c in IN}, "x": [jv(v) for v in Xp.iloc[k].values], "p": float(pp[k]),
                             "contrib": [float(v) for v in contrib[k]]}) + "\n")
import os
for f in ("site_v5.json", "parity_v5.jsonl"): print(f, f"{os.path.getsize(f'{ROOT}/{f}') / 1e6:.2f} MB")
print("RUNWAY_V5_EXPORT_DONE", flush=True)
