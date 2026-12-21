# Runway v5.1: export the model that passed its test (v5_1/PREREGISTRATION_v5_1.md, "What ships") for the website.
# Run on Kaggle with the v5_1/train.py run's output attached (it holds model_v51.pkl, results_v51.json, v51_features.pkl):
#   STAGE = "export"; exec(v4/runway_v4.py); exec(v5_1/export_site.py)
# No API calls and no refit: it loads the tested model, checks that it gives exactly the scores reported in results_v51.json,
# and writes under ROOT:
#   site_v51.json     the three tree sets, inputs, per-sector percentiles, cut-offs, typical values and the v5.1 test results
#   parity_v51.jsonl  fresh test companies with their inputs, the model's input values, score and per-input contributions
import json, pickle, os, numpy as np, pandas as pd

M = pickle.load(open(f"{ROOT}/model_v51.pkl", "rb")); cols = list(M["cols"]); models = M["models"]
assert M["version"] == "5.1" and M["variant"] == "without_bank_rate" and len(models) == 3
R = json.load(open(f"{ROOT}/results_v51.json"))
SHIP = list(R["ship_sectors"]); assert SHIP and "tech" not in SHIP, SHIP
assert not R["scores_without_electronic_details"], "this export assumes the fallback for typed-in figures stays (as tested)"
d = pd.read_pickle(f"{ROOT}/v51_features.pkl")
trn = d[~d["test"]]; final = trn[trn["filed_d"] <= dt.date(2023, 12, 31)]          # v5/train.py: fit to 2022 + check 2023
te = d[d["fresh"]].reset_index(drop=True)                                            # v5.1's fresh test companies
def rawX(Z): return Z[cols].apply(pd.to_numeric, errors="coerce").replace(np.inf, 1e12).replace(-np.inf, -1e12)
def predict(Z): return np.mean([m.predict_proba(rawX(Z))[:, 1] for m in models], axis=0)

# ---- the same model and rows as the test: every reported v5.1 test score is reproduced
ts = pd.DataFrame(R["test_scores"])     # written from the same te, in the same order (v5_1/train.py)
assert len(ts) == len(te) and list(ts["company_number"]) == list(te["company_number"]), "test rows differ from the test run"
same_scores = float(np.max(np.abs(predict(te) - ts["s_v51"].astype(float).values))); print("v5.1 test scores vs the test run, max abs diff:", same_scores)
assert same_scores < 1e-9

# ---- cut-offs are the ones the test reported (70th and 90th percentiles of the training rows' scores)
final = final.assign(_s=predict(final))
for s, c in R["sector_cuts"].items():
    g = final.loc[final["sector"] == s, "_s"]
    assert abs(g.quantile(.9) - c["high"]) < 1e-9 and abs(g.quantile(.7) - c["medium"]) < 1e-9, s

# ---- trees, in v4's flat form: internal [feature, threshold, default_left, missing(0 none, 1 zero, 2 nan), left, right, count],
#      leaf [-1, value, count] (as v5/export_site.py)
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

# ---- per-sector figures from the training rows the model was fit on (as v5/export_site.py); test figures from the v5.1 test
SHOW = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51", "cash_change", "days_late", "prev_days_late", "age", "raised_ta",
        "months_since_raise", "cash_left_m", "n_directors", "employees", "tax_ta", "dirloan_ta", "delay_days", "margin", "roa"]
RISK_DIR = {"X2": "above", "X3": "below", "X4": "below", "X6": "below", "X8": "below", "X10": "below", "X40": "below", "X51": "above",
            "cash_change": "below", "days_late": "above", "prev_days_late": "above", "conf_late_24m": "above", "gaz1_24m": "above",
            "tm01_24m": "above", "ad01_24m": "above", "aud_24m": "above", "mr01_24m": "above", "cash_left_m": "below"}
SHOW = list(dict.fromkeys(SHOW + list(RISK_DIR)))
TP, TS2 = R["test_primary"], R["test_secondary"]
sectors = {}
for s in SHIP:
    g = final[final["sector"] == s]
    num = g[[c for c in SHOW if c in g]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    q = lambda c, p: None if num[c].notna().sum() == 0 else float(num[c].quantile(p))
    tp = TP[s]
    sectors[s] = {"n_train": int(len(g)), "failed_train": int(g["label"].sum()),
                  "pct": [float(x) for x in np.quantile(g["_s"].values, np.linspace(0, 1, 101))],
                  "high": R["sector_cuts"][s]["high"], "medium": R["sector_cuts"][s]["medium"],
                  "median": {c: q(c, .5) for c in num}, "lo": {c: q(c, .01) for c in num}, "hi": {c: q(c, .99) for c in num},
                  "risk_quarter": {c: {"dir": dd, "value": q(c, .25 if dd == "below" else .75)} for c, dd in RISK_DIR.items() if c in num and num[c].notna().any()},
                  "test": {"rows": tp["rows"], "companies": tp["companies"], "n": tp["companies"], "failed": tp["failed"],
                           "auc": tp["auc_v51"], "auc_v5": tp["auc_v5"],
                           "caught_top10": TS2[s]["failures_caught_in_riskiest_10pct"]["v51"]},
                  "shipped": True}
site = {"version": "5.1", "horizon_months": 12, "features": cols, "ensembles": ensembles, "combine": "mean_probability",
        "sectors": sectors, "sector_order": SECTOR_ORDER, "new_sectors": NEW_SECTORS, "sector_sics": SECTORS, "ship_sectors": SHIP,
        "min_total_assets": MIN_TOTAL_ASSETS, "vd_names": VD_NAMES, "test": TP, "rows": R["rows"], "max_walk_diff": diff,
        "variant": "without_bank_rate", "scope": "v5.1 (v5_1/PREREGISTRATION_v5_1.md): replaces v5 in the sectors listed in ship_sectors"}
json.dump(site, open(f"{ROOT}/site_v51.json", "w"), separators=(",", ":"))

# ---- parity rows: up to 80 fresh test companies per shipped sector
rng = np.random.default_rng(7); pick = []
for s, g in te[te["sector"].isin(SHIP)].groupby("sector"): pick += list(rng.choice(g.index.values, min(80, len(g)), replace=False))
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
with open(f"{ROOT}/parity_v51.jsonl", "w") as fh:
    for k, (ix, r) in enumerate(pr.iterrows()):
        fh.write(json.dumps({"in": {c: jv(r.get(c)) for c in IN}, "x": [jv(v) for v in Xp.iloc[k].values], "p": float(pp[k]),
                             "contrib": [float(v) for v in contrib[k]]}) + "\n")
for f in ("site_v51.json", "parity_v51.jsonl"): print(f, f"{os.path.getsize(f'{ROOT}/{f}') / 1e6:.2f} MB")
print("RUNWAY_V51_EXPORT:" + json.dumps({"ship_sectors": SHIP, "test_scores_max_diff": same_scores, "walk_max_diff": diff}), flush=True)
print("RUNWAY_V51_EXPORT_DONE", flush=True)
