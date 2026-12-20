# Runway v5.1: fit and the one-time test, exactly as v5_1/PREREGISTRATION_v5_1.md says. No API calls.
# Run after v5_1/collect.py has finished (RUNWAY_V51_DONE):
#   STAGE = "export"; exec(v4/runway_v4.py); exec(v5_1/train.py)
# Uses v5/train.py's rows, models and statistics (with V51 = True: AA01 fixes in, the fresh test set as the test), the v5
# model exactly as on the website (model/model_v5.json, scored by the same tree walk as v5/export_site.py) as the baseline.
# Writes: model_v51.pkl, results_v51.json; prints RUNWAY_V51_TRAIN lines.
import json, pickle, numpy as np, pandas as pd
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
def _src(path):   # the repo's file: from a local copy in the dry run (REPO_DIR), else from GitHub at GH
    if globals().get("REPO_DIR"): return open(f"{REPO_DIR}/{path}").read()
    return requests.get(GH + path, timeout=120).text
V51 = True
_t = _src("v5/train.py"); exec(_t[:_t.index("# ---------------------------------------------------------------- amendment 4")], globals())
OUT51 = {}
def say51(k, v): OUT51[k] = v; print("RUNWAY_V51_TRAIN:" + json.dumps({k: v}, default=str), flush=True)
SHIP_SECTORS = ["info_comm", "wholesale_retail", "construction", "professional"]

# ---- the v5 model exactly as on the site (the final run's trees; tech's own model isn't part of v5.1)
SITE = json.loads(_src("model/model_v5.json"))
assert SITE["variant"] == "without_bank_rate" and SITE["combine"] == "mean_probability"
def _walk(trees, x):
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
def p_v5(z):
    Xz = X(z, SITE["features"]).values.astype(float)
    return np.array([np.mean([1 / (1 + np.exp(-_walk(T, x))) for T in SITE["ensembles"]]) for x in Xz])

# ---- training rows: the AA01 fix is in the rows already; blank every new input together for a random 1 in 5 of them
say51("rows", {"train": {"rows": int(len(final)), "companies": int(final["company_number"].nunique()), "failed": int(final["label"].sum())},
               "test": {"rows": int(len(te)), "companies": int(te["company_number"].nunique()), "failed": int(te["label"].sum()),
                        "by_sector": {s: [int(len(g)), int(g["label"].sum()), int(g["company_number"].nunique())] for s, g in te.groupby("sector")}}})
say51("aa01_fixed_training_companies", int(final.loc[final["company_number"].isin(
    {r["company_number"] for s in V5_SECTORS for r in (jsonl(f"{ROOT}/v51_fix_{s}.jsonl") if os.path.exists(f"{ROOT}/v51_fix_{s}.jsonl") else [])
     if r.get("aa01_fixed") and not r.get("drop")}), "company_number"].nunique()))
blank = np.random.default_rng(51).random(len(final)) < 0.2
fin = final.copy(); fin.loc[blank, P1_COLS] = np.nan
say51("blanked_training_rows", {"rows": int(blank.sum()), "share": round(float(blank.mean()), 4)})
p51, models51, cols51 = fit_v5(fin)

# ---- the one test: both models on the same fresh companies; then with the new inputs blanked on the test rows
def blanked(z): z = z.copy(); z[P1_COLS] = np.nan; return z
teb = blanked(te)
te = te.assign(s_v51=p51(te), s_v5=p_v5(te), b_v51=p51(teb), b_v5=p_v5(teb))
cuts51 = {}; sc = pd.Series(p51(final), index=final.index)
for s, g in final.groupby("sector"): cuts51[s] = {"high": float(sc[g.index].quantile(.9)), "medium": float(sc[g.index].quantile(.7))}
def band(v, c): return np.where(v >= c["high"], 2, np.where(v >= c["medium"], 1, 0))
shares = {}
for s in SHIP_SECTORS:
    p = f"{ROOT}/v51_sample_{s}.json"
    if os.path.exists(p): shares[s] = {k: v["universe"] / max(v["drawn"], 1) for k, v in json.load(open(p))["shares"].items()}
te["w_universe"] = [shares.get(s, {}).get(k, 1.0) for s, k in zip(te["sector"], te["stratum"])] * weights(te)
primary, secondary, ship, ship_blank = {}, {}, {}, {}
for s, g in [("pooled", te)] + list(te.groupby("sector")):
    g = g.reset_index(drop=True); y = g["label"].values
    cb = cluster_boot(g, [g["s_v5"].values, g["s_v51"].values])
    primary[s] = {"rows": int(len(g)), "companies": int(g["company_number"].nunique()), "failed": int(y.sum()),
                  "auc_v51": cb["auc"][1], "auc_v5": cb["auc"][0], "diff_v51_minus_v5": cb["diff_vs_first"][0]}
    c51 = cuts51.get(s); c5 = SITE["sectors"].get(s) if s != "pooled" else None
    secondary[s] = {"mean_abs_change_when_blanked": {"v51": round(float(np.mean(np.abs(g["b_v51"] - g["s_v51"]))), 4),
                                                     "v5": round(float(np.mean(np.abs(g["b_v5"] - g["s_v5"]))), 4)},
                    "mean_change_when_blanked": {"v51": round(float(np.mean(g["b_v51"] - g["s_v51"])), 4), "v5": round(float(np.mean(g["b_v5"] - g["s_v5"])), 4)},
                    "share_changing_band_when_blanked": None if not c51 else {"v51": round(float(np.mean(band(g["b_v51"], c51) != band(g["s_v51"], c51))), 4),
                                                                             "v5": None if not c5 else round(float(np.mean(band(g["b_v5"], c5) != band(g["s_v5"], c5))), 4)},
                    "auc_v51_blanked": round(auc(y, g["b_v51"].values), 4), "auc_v5_blanked": round(auc(y, g["b_v5"].values), 4),
                    "failures_caught_in_riskiest_10pct": {"v51": caught_top10(y, g["s_v51"].values), "v5": caught_top10(y, g["s_v5"].values)},
                    "auc_v51_reweighted_to_universe": round(auc(y, g["s_v51"].values, g["w_universe"].values), 4),
                    "calibration_deciles_v51": deciles(y, g["s_v51"].values, g["w_universe"].values),
                    "auc_24m_outcome": (lambda l: round(auc(l["label24"].astype(int).values, l["s_v51"].values), 4) if len(l) else None)(g[g["label24"].notna()] if "label24" in g else g.iloc[0:0])}
    if s in SHIP_SECTORS:
        a51, a5 = primary[s]["auc_v51"], primary[s]["auc_v5"]
        decided = primary[s]["failed"] >= 50
        ship[s] = bool(decided and a51[1] == a51[1] and a51[1] > 0.60 and a51[0] >= a5[0] - 0.01)
        ship_blank[s] = bool(ship[s] and secondary[s]["mean_abs_change_when_blanked"]["v51"] < 0.03)
        if not decided: secondary[s]["not_decided"] = "fewer than 50 failed observations"
say51("test_primary", primary); say51("test_secondary", secondary)
say51("ship_sectors", [s for s in SHIP_SECTORS if ship.get(s)]); say51("ship_detail", ship)
say51("scores_without_electronic_details", [s for s in SHIP_SECTORS if ship_blank.get(s)])
say51("sector_cuts", cuts51)
pickle.dump({"models": models51, "cols": cols51, "params": PARAMS, "seeds": SEEDS, "variant": "without_bank_rate", "version": "5.1",
             "blank_share": 0.2, "blank_seed": 51, "sector_cuts": cuts51}, open(f"{ROOT}/model_v51.pkl", "wb"))
d.to_pickle(f"{ROOT}/v51_features.pkl")
OUT51["test_scores"] = te[["company_number", "sector", "made_up", "filed", "label", "s_v51", "s_v5", "b_v51", "b_v5"]].to_dict("records")
json.dump(OUT51, open(f"{ROOT}/results_v51.json", "w"), default=str)
print("RUNWAY_V51_TRAIN_DONE", flush=True)
