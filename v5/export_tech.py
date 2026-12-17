# Runway v5, amendments 4 and 5: export the tech model that passed the early tech result, for the website.
# Run in the same session after v5/train.py with V5_EARLY_TECH = True and V5_NO_FIT = True (rows rebuilt, nothing refit),
# so the exported model is exactly the one that was tested (model_v5_tech.pkl from that run). Writes under ROOT:
#   site_v5_tech.json     the three tree sets, inputs, tech percentiles, cut-offs, typical values and the test result
#   parity_v5_tech.jsonl  fresh tech companies with their inputs, model inputs, score and per-input contributions
#   results_v5_tech_site.json  amendment 4's extra line: the v4 model exactly as on the website, on the same companies
import json, pickle, os, numpy as np, pandas as pd, requests
assert EARLY and globals().get("V5_NO_FIT"), "run after train.py with V5_EARLY_TECH = True and V5_NO_FIT = True"
M = pickle.load(open(f"{ROOT}/model_v5_tech.pkl", "rb")); cols = list(M["cols"]); models = M["models"]
assert M["passed"] and M["variant"] == "without_bank_rate", (M["passed"], M["variant"])
E = json.load(open(f"{ROOT}/results_v5_tech_young.json")); RES = E["early_tech"]
def rawX(Z): return Z[cols].apply(pd.to_numeric, errors="coerce").replace(np.inf, 1e12).replace(-np.inf, -1e12)
def predict(Z): return np.mean([m.predict_proba(rawX(Z))[:, 1] for m in models], axis=0)

# the rows rebuilt in this session must be the ones the tested model was scored on: same companies, same AUC
g = yt.assign(s_v5=predict(yt))
assert len(g) == RES["rows"] and g["company_number"].nunique() == RES["companies"] and int(g["label"].sum()) == RES["failed"]
a = round(auc(g["label"], g["s_v5"]), 4); assert a == RES["auc_v5"][0], (a, RES["auc_v5"])

MT = {"None": 0, "Zero": 1, "NaN": 2}
def flat(node, out):
    i = len(out); out.append(None)
    if "leaf_index" in node or "split_index" not in node:
        out[i] = [-1, node["leaf_value"], node.get("leaf_count", 0)]; return i
    assert node["decision_type"] == "<=", node["decision_type"]
    l = flat(node["left_child"], out); r = flat(node["right_child"], out)
    out[i] = [node["split_feature"], node["threshold"], int(node["default_left"]), MT[node["missing_type"]], l, r, node["internal_count"]]
    return i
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
ensembles = []
for m in models:
    dm = m.booster_.dump_model(); assert dm["feature_names"] == cols
    ensembles.append([(lambda o: (flat(t["tree_structure"], o), o)[1])([]) for t in dm["tree_info"]])
Xt = rawX(g).values.astype(float)
diff = float(np.max(np.abs(np.array([np.mean([1 / (1 + np.exp(-walk(T, x))) for T in ensembles]) for x in Xt]) - g["s_v5"].values)))
print("tree walk vs LightGBM, max abs diff:", diff); assert diff < 1e-9

# per-sector figures (tech only) from the training rows the model was fit on
tr = final[final["sector"] == "tech"].assign(_s=lambda z: predict(z))
SHOW = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51", "cash_change", "days_late", "prev_days_late", "age", "raised_ta",
        "months_since_raise", "cash_left_m", "n_directors", "employees", "tax_ta", "dirloan_ta", "delay_days", "margin", "roa"]
RISK_DIR = {"X2": "above", "X3": "below", "X4": "below", "X6": "below", "X8": "below", "X10": "below", "X40": "below", "X51": "above",
            "cash_change": "below", "days_late": "above", "prev_days_late": "above", "conf_late_24m": "above", "gaz1_24m": "above",
            "tm01_24m": "above", "ad01_24m": "above", "aud_24m": "above", "mr01_24m": "above", "cash_left_m": "below"}
SHOW = list(dict.fromkeys(SHOW + list(RISK_DIR)))
num = tr[[c for c in SHOW if c in tr]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
q = lambda c, p: None if num[c].notna().sum() == 0 else float(num[c].quantile(p))
cut = M["sector_cuts"]["tech"]
tech = {"n_train": int(len(tr)), "failed_train": int(tr["label"].sum()),
        "pct": [float(x) for x in np.quantile(tr["_s"].values, np.linspace(0, 1, 101))], "high": cut["high"], "medium": cut["medium"],
        "median": {c: q(c, .5) for c in num}, "lo": {c: q(c, .01) for c in num}, "hi": {c: q(c, .99) for c in num},
        "risk_quarter": {c: {"dir": dd, "value": q(c, .25 if dd == "below" else .75)} for c, dd in RISK_DIR.items() if c in num and num[c].notna().any()},
        "test": {"rows": RES["rows"], "companies": RES["companies"], "failed": RES["failed"], "auc": RES["auc_v5"], "auc_v4": RES["auc_v4_baseline"],
                 "set": "fresh tech companies incorporated 2020 to 2022 (v5 amendments 4 and 5)"}, "shipped": True}
site = {"version": "5", "scope": "tech", "horizon_months": 12, "features": cols, "ensembles": ensembles, "combine": "mean_probability",
        "sectors": {"tech": tech}, "sector_order": SECTOR_ORDER, "new_sectors": NEW_SECTORS, "sector_sics": SECTORS, "ship_sectors": ["tech"],
        "min_total_assets": MIN_TOTAL_ASSETS, "vd_names": VD_NAMES, "early_tech": RES, "max_walk_diff": diff, "variant": M["variant"]}
json.dump(site, open(f"{ROOT}/site_v5_tech.json", "w"), separators=(",", ":"))

# parity rows: 120 fresh tech companies, one row each
rng = np.random.default_rng(7); first = g.drop_duplicates("company_number")
pr = g.loc[rng.choice(first.index.values, min(120, len(first)), replace=False)]; Xp = rawX(pr); pp = predict(pr)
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
with open(f"{ROOT}/parity_v5_tech.jsonl", "w") as fh:
    for k, (ix, r) in enumerate(pr.iterrows()):
        fh.write(json.dumps({"in": {c: jv(r.get(c)) for c in IN}, "x": [jv(v) for v in Xp.iloc[k].values], "p": float(pp[k]),
                             "contrib": [float(v) for v in contrib[k]]}) + "\n")

# amendment 4: the v4 model exactly as on the website (model/model.json on main), on the same companies
V4 = json.loads(requests.get("https://raw.githubusercontent.com/LourencoWang/runway/main/model/model.json", timeout=60).text)
xv = X(g, V4["features"]).values.astype(float)
g["s_v4_site"] = [1 / (1 + np.exp(-walk(V4["trees"], x))) for x in xv]
cb = cluster_boot(g, [g["s_v4_site"].values, g["s_v5"].values])
site_line = {"auc_v4_as_on_site": cb["auc"][0], "auc_v5": cb["auc"][1], "diff_v5_minus_v4_as_on_site": cb["diff_vs_first"][0],
             "failures_caught_in_riskiest_10pct": {"v5": caught_top10(g["label"], g["s_v5"]), "v4_as_on_site": caught_top10(g["label"], g["s_v4_site"])}}
assert cb["auc"][1][0] == RES["auc_v5"][0]
json.dump(site_line, open(f"{ROOT}/results_v5_tech_site.json", "w"))
print("RUNWAY_V5_TECH_SITE:" + json.dumps(site_line), flush=True)
for f in ("site_v5_tech.json", "parity_v5_tech.jsonl"): print(f, f"{os.path.getsize(f'{ROOT}/{f}') / 1e6:.2f} MB")
print("RUNWAY_V5_TECH_EXPORT_DONE", flush=True)
