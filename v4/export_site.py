# Runway v4: export the shipped model for the website. Run after defining runway_v4.py's functions
# (STAGE = "export"; exec(runway_v4.py); exec(this file)). Writes, next to model_v4.pkl:
#   site_v4.json    the LightGBM trees in a compact form, the input list, per-sector score percentiles, cut-offs,
#                   typical values and test results, so the browser scores exactly as Python does
#   parity_v4.jsonl test companies with their inputs, the model's feature values, its score and its per-input
#                   contributions (TreeSHAP), for the website's parity test
#   iuk_v4.json     Innovate UK grant offers by company number and by normalised name (the model's grant inputs)  (then run v4/split_iuk.py to split it for the check page)
import json, pickle, numpy as np, pandas as pd

P = pickle.load(open(f"{ROOT}/model_v4.pkl", "rb")); cols = list(P["cols"]); m = P["model"]; b = m.booster_
R = json.load(open(f"{ROOT}/results_v4.json"))
d12 = pd.read_pickle(f"{ROOT}/features_12m.pkl")
final = pd.concat([split(d12, TRAIN), split(d12, VAL)]); te = split(d12, TEST)
def rawX(Z): return Z[cols].apply(pd.to_numeric, errors="coerce").replace(np.inf, 1e12).replace(-np.inf, -1e12)

# ---- trees: one flat node list per tree. Internal node: [feature, threshold, default_left, missing(0 none, 1 zero, 2 nan),
#      left, right, count]. Leaf: [-1, value, count]. Children are indices into the same list.
dm = b.dump_model()
assert dm["feature_names"] == cols, (dm["feature_names"], cols)
MT = {"None": 0, "Zero": 1, "NaN": 2}
def flat(node, out):
    i = len(out); out.append(None)
    if "leaf_index" in node or "split_index" not in node:
        out[i] = [-1, node["leaf_value"], node.get("leaf_count", 0)]; return i
    assert node["decision_type"] == "<=", node["decision_type"]
    l = flat(node["left_child"], out); r = flat(node["right_child"], out)
    out[i] = [node["split_feature"], node["threshold"], int(node["default_left"]), MT[node["missing_type"]], l, r, node["internal_count"]]
    return i
trees = []
for t in dm["tree_info"]:
    out = []; flat(t["tree_structure"], out); trees.append(out)

def raw_score(x):   # the same walk the browser does
    s = 0.0
    for t in trees:
        n = t[0]
        while n[0] != -1:
            v = x[n[0]]; f, thr, dl, mt = n[0], n[1], n[2], n[3]
            if mt == 2 and np.isnan(v): go_left = bool(dl)
            elif mt == 1 and (np.isnan(v) or abs(v) <= 1e-35): go_left = bool(dl)
            else:
                if np.isnan(v): v = 0.0
                go_left = v <= thr
            n = t[n[4] if go_left else n[5]]
        s += n[1]
    return s
X_te = rawX(te).values.astype(float)
p_py = m.predict_proba(rawX(te))[:, 1]
p_walk = 1 / (1 + np.exp(-np.array([raw_score(x) for x in X_te])))
print("tree walk vs LightGBM, max abs diff:", float(np.max(np.abs(p_walk - p_py))))
assert np.max(np.abs(p_walk - p_py)) < 1e-9

# ---- per-sector figures from the training companies (train + validation, the data the shipped model was fit on)
sc_final = m.predict_proba(rawX(final))[:, 1]; final = final.assign(_s=sc_final)
SHOW = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51", "cash_change", "days_late", "prev_days_late", "age", "raised_ta",
        "months_since_raise", "cash_left_m", "n_directors"]
RISK_DIR = {"X2": "above", "X3": "below", "X4": "below", "X6": "below", "X8": "below", "X10": "below", "X40": "below", "X51": "above",
            "cash_change": "below", "days_late": "above", "prev_days_late": "above", "conf_late_24m": "above", "gaz1_24m": "above",
            "tm01_24m": "above", "ad01_24m": "above", "aud_24m": "above", "mr01_24m": "above", "cash_left_m": "below"}
sectors = {}
for s, g in final.groupby("sector"):
    num = g[list(dict.fromkeys(SHOW + list(RISK_DIR)))].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    tb = R["test_by_sector"][s]
    sectors[s] = {
        "n_train": int(len(g)), "failed_train": int(g["label"].sum()),
        "pct": [float(x) for x in np.quantile(g["_s"].values, np.linspace(0, 1, 101))],
        "high": R["sector_cuts"][s]["high"], "medium": R["sector_cuts"][s]["medium"],
        "median": {c: (None if pd.isna(num[c].median()) else float(num[c].median())) for c in num},
        "lo": {c: (None if pd.isna(num[c].quantile(.01)) else float(num[c].quantile(.01))) for c in num},
        "hi": {c: (None if pd.isna(num[c].quantile(.99)) else float(num[c].quantile(.99))) for c in num},
        "risk_quarter": {c: {"dir": d, "value": float(num[c].quantile(.25 if d == "below" else .75))} for c, d in RISK_DIR.items() if num[c].notna().any()},
        "test": {"n": tb["n"], "failed": tb["failed"], "auc": tb["auc"], "auc_baseline": tb["auc_lr_base"]},
        "shipped": s in R["ship_sectors"],
    }
site = {"version": "4", "chosen": R["chosen"], "horizon_months": 12, "features": cols, "trees": trees, "sigmoid": 1.0,
        "sectors": sectors, "sector_order": SECTOR_ORDER, "sector_sics": SECTORS, "ship_sectors": R["ship_sectors"],
        "new_sectors": NEW_SECTORS, "min_total_assets": MIN_TOTAL_ASSETS, "vd_names": VD_NAMES,
        "bank_rate": [[a.isoformat(), r] for a, r in BANK_RATE],
        "test_new_sectors": R["test_new_sectors"], "test_new_sectors_24m": R.get("test_new_sectors_24m"),
        "recall_at_10pct_fpr": R.get("exploratory_recall_at_10pct_fpr"), "rows": R["rows"]}
json.dump(site, open(f"{ROOT}/site_v4.json", "w"), separators=(",", ":"))

# ---- parity rows: up to 80 test companies per sector, with the site's inputs, the model's inputs, score and contributions
rng = np.random.default_rng(7); pick = []
for s, g in te.groupby("sector"): pick += list(rng.choice(g.index.values, min(80, len(g)), replace=False))
pr = te.loc[pick]; Xp = rawX(pr)
contrib = b.predict(Xp, pred_contrib=True); pp = m.predict_proba(Xp)[:, 1]
IN = ["company_number", "name", "sector", "created", "made_up", "filed", "kind", "fixed", "current", "stocks", "debtors", "cash", "cl", "cd",
      "prov", "equity", "reserve", "cash_prior", "raised", "days_late", "prev_days_late", "sh01_24m", "mr01_24m", "tm01_24m",
      "conf_late_24m", "aud_24m", "ad01_24m", "gaz1_24m", "ds_withdrawn_24m", "sh01_dates", "n_directors", "vd_lender", "iuk_grant", "iuk_total", "label"]
def jv(v):
    if isinstance(v, (list, tuple, np.ndarray)): return [jv(x) for x in v]
    if v is None or (isinstance(v, float) and np.isnan(v)): return None
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating, float)): return None if np.isnan(v) else (1e12 if v == np.inf else -1e12 if v == -np.inf else float(v))
    if hasattr(v, "isoformat"): return v.isoformat()
    return v
with open(f"{ROOT}/parity_v4.jsonl", "w") as fh:
    for k, (ix, r) in enumerate(pr.iterrows()):
        fh.write(json.dumps({"in": {c: jv(r.get(c)) for c in IN}, "x": [jv(v) for v in Xp.iloc[k].values], "p": float(pp[k]),
                             "contrib": [float(v) for v in contrib[k]]}) + "\n")

# ---- grants: the same lookups load_grants() gives the model
crn, nm = load_grants()
iuk = {"crn": {k: [[d.isoformat(), a] for d, a in v] for k, v in crn.items()}, "name": {k: [[d.isoformat(), a] for d, a in v] for k, v in nm.items()}}
json.dump(iuk, open(f"{ROOT}/iuk_v4.json", "w"), separators=(",", ":"))
import os
for f in ("site_v4.json", "parity_v4.jsonl", "iuk_v4.json"): print(f, f"{os.path.getsize(f'{ROOT}/{f}') / 1e6:.2f} MB")
print("trees", len(trees), "nodes", sum(len(t) for t in trees), "| parity rows", len(pr), "| iuk crn", len(crn), "names", len(nm))
print("RUNWAY_V4_EXPORT_DONE")
