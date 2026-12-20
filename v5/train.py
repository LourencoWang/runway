# Runway v5: training and the one-time test, exactly as v5/PREREGISTRATION_v5.md says. No API calls.
# Run once collection has finished (RUNWAY_V5_DONE), after re-reading every filing with the fixed reader:
#   STAGE = "export"; exec(runway_v4.py from branch reader-fixes-v5); exec(v5/phase1_inputs.py); exec(v5/reread.py)
#   counts = reread_all(); exec(v5/train.py)
# Reads under ROOT: v5_records_<sector>.jsonl, v5_people_<sector>.jsonl, v5_sample_<sector>.json (v5 collection);
# records_*.jsonl, people_*.jsonl, iuk_*.xlsx (v4); v5/phase1_features.pkl and v5/gazette.jsonl (phase 1).
# Writes: v5_features.pkl, model_v5.pkl, results_v5.json; prints RUNWAY_V5_TRAIN lines.
import os, json, math, pickle, datetime as dt, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score

OUT = {}
def say(k, v): OUT[k] = v; print("RUNWAY_V5_TRAIN:" + json.dumps({k: v}, default=str), flush=True)
P1 = f"{ROOT}/v5"
FIT_TO, VAL_FROM, VAL_TO = dt.date(2022, 12, 31), dt.date(2023, 1, 1), dt.date(2023, 12, 31)
SEEDS = (1, 2, 3)
PARAMS = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20,
              subsample=0.8, subsample_freq=1, class_weight="balanced", verbose=-1)          # pre-registered settings
V4_PARAMS = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=50, subsample=0.8, subsample_freq=1,
                 colsample_bytree=0.8, reg_lambda=1.0, class_weight="balanced", random_state=42, verbose=-1)   # v4's own (fit(), "lgbm")
V4_COLS = RATIOS + SIGNALS + FUND + BACK + PEOP + GRNT + ECON + SECT     # v4's inputs, as shipped
P1_GROUPS = {"trend": ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors"], "staff": ["employees", "g_emp"], "tax": ["tax_ta", "tax_cl", "g_tax"],
             "director_loans": ["dirloan_ta"], "profit_turnover": ["turnover_ta", "margin", "roa"], "going_concern": ["gc_heading", "gc_mu"],
             "filing_behaviour": ["delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m"],
             "petitions": ["petition_24m"]}
P1_COLS = [c for g in P1_GROUPS.values() for c in g]
V5_COLS = [c for c in V4_COLS if c not in ECON] + P1_COLS                 # Bank Rate out, phase 1 in
# Amendment 3: v5 is also trained with Bank Rate added back, and v4 is also refit without it (an extra, labelled comparison).
V5_BR_COLS = V5_COLS + ECON
V4_NOBR_COLS = [c for c in V4_COLS if c not in ECON]
PETITION_CODES = ["2450"]
V5_SECTORS = globals().get("V5_SECTORS", ["tech_young", "tech", "info_comm", "wholesale_retail", "construction", "professional"])
# Amendment 4: with V5_EARLY_TECH = True, fit once on the training rows collected so far and score only the fresh tech test set
# (tech companies incorporated 2020 to 2022, file v5_*_tech_young), then stop. Without it, the fresh set is never scored.
EARLY = bool(globals().get("V5_EARLY_TECH", False))
# v5 amendment 5: the early tech result may train on tech rows only (V5_SECTORS = tech_young + tech, V4_SECTORS = tech); the final run never
assert EARLY or (not globals().get("V4_SECTORS") and set(V5_SECTORS) >= {"tech", "info_comm", "wholesale_retail", "construction", "professional"}), "the final run trains on every sector"
import hashlib
def is_test(num): return int(hashlib.sha256(num.encode()).hexdigest(), 16) % 5 == 0   # same rule as v5/collect.py

# ---------------------------------------------------------------- rows
NOT_REREAD = []
# v5.1 (v5_1/PREREGISTRATION_v5_1.md), with V51 = True: a company processed again with the AA01 fix (v51_fix_<sector>.jsonl)
# replaces its v5 record, and the fresh test companies (v51_records_<sector>.jsonl) are added. Off for v5 itself.
V51 = bool(globals().get("V51", False))
def _v51_recs(sec, base):
    if not V51: return base
    fp = f"{ROOT}/v51_fix_{sec}.jsonl"
    fix = {r["company_number"]: r for r in jsonl(fp) if r.get("aa01_fixed") and not r.get("error")} if os.path.exists(fp) else {}
    out = [fix.get(r.get("company_number"), r) for r in base]
    fr = f"{ROOT}/v51_records_{sec}.jsonl"
    return out + (list(reversed(jsonl(fr))) if os.path.exists(fr) else [])
def v5_rows():
    rows = []
    for sec in V5_SECTORS:
        p = f"{ROOT}/v5_reread_{sec}.jsonl"                    # written by v5/reread.py with the fixed reader
        if not os.path.exists(p): p = f"{ROOT}/v5_records_{sec}.jsonl"; NOT_REREAD.append(sec)
        if not os.path.exists(p): continue
        for r in _v51_recs(sec, list(reversed(jsonl(p)))):   # newest line wins
            if r.get("error") or r.get("drop"): continue
            co = {k: r.get(k) for k in ("company_number", "sector", "name", "created", "sh01_dates", "status", "stratum", "test", "fail_date", "case_type")}
            co["young"] = bool(r.get("young_tech_test")); co["fresh"] = bool(r.get("fresh_v51"))
            for o in r["obs"]:
                if o.get("drop"): continue
                rows.append({**co, **o, "label": o["label12"], "source": "v5"})
    d = pd.DataFrame(rows)
    return d.drop_duplicates(["company_number", "made_up", "filed"], keep="first") if len(d) else d

def v4_rows():
    V4S = list(globals().get("V4_SECTORS") or SECTOR_ORDER)            # amendment 5: tech only for the early tech result
    recs = [r for r in gather("records") if r.get("sector") in V4S and r.get("sector") in SECTOR_ORDER and not r.get("drop")]
    d = pd.DataFrame(recs)
    if not len(d): return d
    d = d[pd.to_datetime(d["filed"]).dt.date <= VAL_TO].copy()          # v4 training and validation companies only, never v4's test
    d["test"], d["source"], d["stratum"] = False, "v4", None
    RR = f"{ROOT}/v4_reread.pkl" if set(V4S) >= set(SECTOR_ORDER) else f"{ROOT}/v4_reread_{'_'.join(sorted(V4S))}.pkl"   # re-read with the fixed reader (v5/reread.py)
    if os.path.exists(RR):
        rr = pd.read_pickle(RR); d = d.drop(columns=[c for c in rr.columns if c in d and c not in ("company_number", "made_up", "filed")])
        return d.merge(rr, on=["company_number", "made_up", "filed"], how="left")
    NOT_REREAD.append("v4")
    FP = f"{P1}/phase1_features.pkl"
    if os.path.exists(FP):
        X1 = pd.read_pickle(FP).drop(columns=["p1_miss"], errors="ignore")
        d = d.merge(X1, on=["company_number", "made_up", "filed"], how="left")
    return d

def add_petitions(d):
    GZ = f"{P1}/gazette.jsonl"
    if not os.path.exists(GZ): d["petition_24m"] = np.nan; return d
    gz = pd.read_json(GZ, lines=True)
    pet = gz[gz["code"].astype(str).isin(PETITION_CODES)][["company_number", "published"]].dropna()
    pet["published"] = pd.to_datetime(pet["published"]).dt.date
    pm = pet.groupby("company_number")["published"].apply(list).to_dict()
    d["petition_24m"] = [sum(1 for p in pm.get(c, []) if f - dt.timedelta(days=731) <= p < f) for c, f in zip(d["company_number"], d["filed_d"])]
    return d

raw = pd.concat([v5_rows(), v4_rows()], ignore_index=True)
say("not_reread", NOT_REREAD)   # should be empty in the real run: amendments 1 and 2
for c in P1_COLS:
    if c not in raw: raw[c] = np.nan
_PF = ["v5_people"] + (["v51_people", "v51_fixpeople"] if V51 else [])
PEOPLE = {r["company_number"]: r for r in gather("people") + [x for s in V5_SECTORS for f in _PF for x in (jsonl(f"{ROOT}/{f}_{s}.jsonl") if os.path.exists(f"{ROOT}/{f}_{s}.jsonl") else [])] if not r.get("error")}
d = add_v3_features(filters(build(raw)), PEOPLE, {}, load_grants())
d = add_petitions(d)
for c in P1_COLS: d[c] = pd.to_numeric(d[c], errors="coerce")
d["test"] = d["test"].fillna(False).astype(bool)
d["young"] = d["young"].fillna(False).astype(bool) if "young" in d else False
d["fresh"] = d["fresh"].fillna(False).astype(bool) if "fresh" in d else False
assert not (d["fresh"] & ~d["test"]).any(), "a fresh v5.1 company is marked as training"
assert not (d["young"] & ~d["test"]).any(), "a fresh tech company is marked as training"

# ---------------------------------------------------------------- sets: fixed by company, test never touched until the end
test_cos = set(d.loc[d["test"], "company_number"]); v4_cos = set(d.loc[d["source"] == "v4", "company_number"])
young_cos = set(d.loc[d["young"], "company_number"]); fresh_cos = set(d.loc[d["fresh"], "company_number"])
assert not (test_cos & v4_cos), "a v4 company is in the v5 test set"
assert not (fresh_cos & (v4_cos | set(d.loc[~d["fresh"], "company_number"]))), "a fresh v5.1 company was sampled before"
assert all(is_test(c) for c in test_cos - young_cos - fresh_cos) and not any(is_test(c) for c in set(d.loc[~d["test"] & (d["source"] == "v5"), "company_number"]))
trn = d[~d["test"]]
fit_rows = trn[trn["filed_d"] <= FIT_TO].reset_index(drop=True)
val_rows = trn[(trn["filed_d"] >= VAL_FROM) & (trn["filed_d"] <= VAL_TO)].reset_index(drop=True)
final = pd.concat([fit_rows, val_rows], ignore_index=True)
te = d[d["test"] & ~d["young"] & ~d["fresh"]].reset_index(drop=True)      # the fresh tech set is scored only in the early tech step
if V51: te = d[d["fresh"]].reset_index(drop=True)              # v5.1 is tested only on its fresh companies; v5's test companies aren't used
yt = d[d["young"]].reset_index(drop=True)
assert not (set(final["company_number"]) & test_cos) and not (set(te["company_number"]) & young_cos)
say("rows", {n: {"rows": int(len(x)), "companies": int(x["company_number"].nunique()), "failed": int(x["label"].sum()),
                 "by_sector": {s: [int(len(g)), int(g["label"].sum())] for s, g in x.groupby("sector")}}
             for n, x in (("fit_to_2022", fit_rows), ("check_2023", val_rows), ("test", te))})
say("coverage", {c: round(float(final[c].notna().mean()), 3) for c in P1_COLS})

# ---------------------------------------------------------------- models
def weights(x): return (1.0 / x.groupby("company_number")["company_number"].transform("size")).values   # each company counts once
def X(z, cols): return z[cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
def fit_v5(train, base=V5_COLS):
    cols = [c for c in base if train[c].notna().any()]
    ms = [lgb.LGBMClassifier(**PARAMS, random_state=s).fit(X(train, cols), train["label"], sample_weight=weights(train)) for s in SEEDS]
    return (lambda z: np.mean([m.predict_proba(X(z, cols))[:, 1] for m in ms], axis=0)), ms, cols
def fit_v4(train, base=V4_COLS):
    cols = [c for c in base if train[c].notna().any()]
    m = lgb.LGBMClassifier(**V4_PARAMS).fit(X(train, cols), train["label"])
    return (lambda z: m.predict_proba(X(z, cols))[:, 1]), m, cols

# ---------------------------------------------------------------- statistics: bootstrap over companies
def auc(y, s, w=None):
    y = np.asarray(y)
    return float(roc_auc_score(y, s, sample_weight=w)) if 0 < y.sum() < len(y) else np.nan
def cluster_boot(z, scores, n=2000, seed=5, w=None):
    """AUC of each score with a 95% interval, and paired differences against the first, resampling companies."""
    y = z["label"].values; cos = z["company_number"].values; uniq, inv = np.unique(cos, return_inverse=True)
    idx = [np.where(inv == k)[0] for k in range(len(uniq))]; rng = np.random.default_rng(seed)
    pts = [auc(y, s, w) for s in scores]; draws = []
    for _ in range(n):
        pick = np.concatenate([idx[k] for k in rng.integers(0, len(uniq), len(uniq))])
        draws.append([auc(y[pick], s[pick], None if w is None else w[pick]) for s in scores])
    dr = np.array(draws, float)
    ci = lambda v: [round(float(np.nanpercentile(v, 2.5)), 4), round(float(np.nanpercentile(v, 97.5)), 4)]
    out = {"auc": [[round(pts[k], 4)] + ci(dr[:, k]) for k in range(len(scores))]}
    out["diff_vs_first"] = [[round(pts[k] - pts[0], 4)] + ci(dr[:, k] - dr[:, 0]) for k in range(1, len(scores))]
    return out
def caught_top10(y, s):
    y, s = np.asarray(y), np.asarray(s); k = max(1, int(round(len(s) * 0.10)))
    return round(float(y[np.argsort(-s)[:k]].sum() / max(y.sum(), 1)), 3)
def deciles(y, s, w):
    q = pd.qcut(pd.Series(s).rank(method="first"), 10, labels=False)
    return [{"mean_score": round(float(np.average(s[q == k], weights=w[q == k])), 4), "failure_rate": round(float(np.average(y[q == k], weights=w[q == k])), 4),
             "rows": int((q == k).sum())} for k in range(10)]

# ---------------------------------------------------------------- amendment 4: the early tech result on the fresh tech set
def early_tech():
    say("early_rows", {"train_rows": int(len(final)), "train_companies": int(final["company_number"].nunique()), "train_failed": int(final["label"].sum()),
                       "train_by_sector": {s: [int(len(g)), int(g["label"].sum())] for s, g in final.groupby("sector")},
                       "fresh_tech_rows": int(len(yt)), "fresh_tech_companies": int(yt["company_number"].nunique()), "fresh_tech_failed": int(yt["label"].sum())})
    if min(final["label"].sum(), yt["label"].sum()) < 2: say("stopped", "too few failures to fit or test"); return
    p5, m5, c5 = fit_v5(final); p5b, m5b, c5b = fit_v5(final, V5_BR_COLS); p4, m4, c4 = fit_v4(final); p4n, _, _ = fit_v4(final, V4_NOBR_COLS)
    g = yt.assign(s_v5=p5(yt), s_v5b=p5b(yt), s_v4=p4(yt), s_v4n=p4n(yt))
    cb = cluster_boot(g, [g["s_v4"].values, g["s_v5"].values, g["s_v5b"].values, g["s_v4n"].values])
    cn = cluster_boot(g, [g["s_v4n"].values, g["s_v5"].values, g["s_v5b"].values])
    res = {"rows": int(len(g)), "companies": int(g["company_number"].nunique()), "failed": int(g["label"].sum()),
           "auc_v5": cb["auc"][1], "auc_v4_baseline": cb["auc"][0], "diff_v5_minus_v4": cb["diff_vs_first"][0],
           "auc_v5_bank_rate": cb["auc"][2], "diff_v5_bank_rate_minus_v4": cb["diff_vs_first"][1],
           "auc_v4_no_bank_rate": cb["auc"][3], "diff_v5_minus_v4_no_bank_rate": cn["diff_vs_first"][0],
           "diff_v5_bank_rate_minus_v4_no_bank_rate": cn["diff_vs_first"][1],
           "failures_caught_in_riskiest_10pct": {"v5": caught_top10(g["label"], g["s_v5"]), "v5_bank_rate": caught_top10(g["label"], g["s_v5b"]), "v4": caught_top10(g["label"], g["s_v4"])}}
    ok = lambda k: bool(res[k][1] == res[k][1] and res[k][1] > 0.60 and res[k][0] >= res["auc_v4_baseline"][0])
    passes = {"without_bank_rate": ok("auc_v5"), "with_bank_rate": ok("auc_v5_bank_rate")}
    chosen = "without_bank_rate" if passes["without_bank_rate"] else "with_bank_rate" if passes["with_bank_rate"] else None
    say("early_tech", res); say("early_tech_passes", passes); say("early_tech_ships", chosen or "no: tech keeps v4")
    sc = pd.Series((p5 if chosen != "with_bank_rate" else p5b)(final), index=final.index)
    cuts = {s: {"high": float(sc[x.index].quantile(.9)), "medium": float(sc[x.index].quantile(.7))} for s, x in final.groupby("sector")}
    ms, cs = (m5, c5) if chosen != "with_bank_rate" else (m5b, c5b)
    pickle.dump({"models": ms, "cols": cs, "params": PARAMS, "seeds": SEEDS, "variant": chosen or "without_bank_rate", "scope": "tech, amendment 4",
                 "passed": chosen is not None, "sector_cuts": cuts, "v4_baseline": {"model": m4, "cols": c4}}, open(f"{ROOT}/model_v5_tech.pkl", "wb"))
    # the fresh tech companies' inputs in the website's v4 order, so the v4 model as on the site can score them (model/engine.js)
    xv = X(g, V4_COLS)
    with open(f"{ROOT}/young_v4_rows.jsonl", "w") as fh:
        for k in range(len(g)):
            fh.write(json.dumps({"company_number": g.at[k, "company_number"], "label": int(g.at[k, "label"]), "features": V4_COLS,
                                 "x": [None if v != v else float(v) for v in xv.iloc[k].tolist()]}) + "\n")
    json.dump({"amendment": 4, **{k: OUT[k] for k in OUT if k.startswith("early") or k == "not_reread"}}, open(f"{ROOT}/results_v5_tech_young.json", "w"), default=str)
    print("RUNWAY_V5_EARLY_TECH_DONE", flush=True)

if EARLY:
    if not globals().get("V5_NO_FIT"): early_tech()     # V5_NO_FIT: rebuild the rows only, for v5/export_tech.py (the tested model is reused)
else:
    # 1. fit on filings up to 2022, check on 2023 (informational: nothing is chosen on it, the settings were fixed in advance)
    if min(fit_rows["label"].sum(), val_rows["label"].sum(), te["label"].sum()) < 2:
        say("stopped", "too few failures to fit (expected only in the dry run with tiny data)")
    else:
        s5, _, _ = fit_v5(fit_rows); s4, _, _ = fit_v4(fit_rows)
        s5b, _, _ = fit_v5(fit_rows, V5_BR_COLS); s4n, _, _ = fit_v4(fit_rows, V4_NOBR_COLS)          # amendment 3
        say("check_2023", {s: {"v5": round(auc(g["label"], s5(g)), 4), "v4_refit": round(auc(g["label"], s4(g)), 4),
                               "v5_with_bank_rate": round(auc(g["label"], s5b(g)), 4), "v4_refit_without_bank_rate": round(auc(g["label"], s4n(g)), 4),
                               "rows": int(len(g))}
                           for s, g in [("pooled", val_rows)] + list(val_rows.groupby("sector"))})
        # 2. refit on both, score the test companies once
        p5, models, cols5 = fit_v5(final); p4, m4, cols4 = fit_v4(final)
        p5b, models_b, cols5b = fit_v5(final, V5_BR_COLS); p4n, m4n, cols4n = fit_v4(final, V4_NOBR_COLS)   # amendment 3
        te = te.assign(s_v5=p5(te), s_v4=p4(te), s_v5b=p5b(te), s_v4n=p4n(te))
        shares = {}
        for s in V5_SECTORS:
            p = f"{ROOT}/v5_sample_{s}.json"
            if os.path.exists(p): shares[s] = {k: v["universe"] / max(v["drawn"], 1) for k, v in json.load(open(p))["shares"].items()}
        te["w_universe"] = [shares.get(s, {}).get(k, 1.0) for s, k in zip(te["sector"], te["stratum"])] * weights(te)
        primary, secondary, secondary_br = {}, {}, {}
        for s, g in [("pooled", te)] + list(te.groupby("sector")):
            g = g.reset_index(drop=True); y = g["label"].values
            cb = cluster_boot(g, [g["s_v4"].values, g["s_v5"].values, g["s_v5b"].values, g["s_v4n"].values])
            cn = cluster_boot(g, [g["s_v4n"].values, g["s_v5"].values, g["s_v5b"].values])        # same seed, so the same resamples
            primary[s] = {"rows": int(len(g)), "companies": int(g["company_number"].nunique()), "failed": int(y.sum()),
                          "auc_v5": cb["auc"][1], "auc_v4_baseline": cb["auc"][0], "diff_v5_minus_v4": cb["diff_vs_first"][0],
                          # amendment 3: v5 with Bank Rate, and the extra comparison against v4 refit without Bank Rate
                          "auc_v5_bank_rate": cb["auc"][2], "diff_v5_bank_rate_minus_v4": cb["diff_vs_first"][1],
                          "auc_v4_no_bank_rate": cb["auc"][3], "diff_v5_minus_v4_no_bank_rate": cn["diff_vs_first"][0],
                          "diff_v5_bank_rate_minus_v4_no_bank_rate": cn["diff_vs_first"][1]}
            secondary_br[s] = {"auc_reweighted_to_universe": round(auc(y, g["s_v5b"].values, g["w_universe"].values), 4),
                               "failures_caught_in_riskiest_10pct": caught_top10(y, g["s_v5b"].values),
                               "calibration_deciles": deciles(y, g["s_v5b"].values, g["w_universe"].values)}
            dis = g[(g["label"] == 1) | (g["stratum"] == "dissolved")]
            l24 = g[g["label24"].notna()] if "label24" in g else g.iloc[0:0]
            secondary[s] = {
                "auc_v5_reweighted_to_universe": round(auc(y, g["s_v5"].values, g["w_universe"].values), 4),
                "failures_caught_in_riskiest_10pct": {"v5": caught_top10(y, g["s_v5"].values), "v4": caught_top10(y, g["s_v4"].values)},
                "calibration_deciles_v5": deciles(y, g["s_v5"].values, g["w_universe"].values),
                "auc_struck_off_vs_failures": round(auc(dis["label"].values, dis["s_v5"].values), 4) if len(dis) else None,
                "auc_24m_outcome": round(auc(l24["label24"].astype(int).values, l24["s_v5"].values), 4) if len(l24) else None}
        say("test_primary", primary); say("test_secondary", secondary); say("test_secondary_v5_bank_rate", secondary_br)
        # 3. the shipping rule, fixed in advance (amendment 3: applied to both versions; Bank Rate ships only if it passes in more sectors)
        def passes(k): return {s: bool(v[k][1] == v[k][1] and v[k][1] > 0.60 and v[k][0] >= v["auc_v4_baseline"][0])
                               for s, v in primary.items() if s != "pooled"}
        ship_by = {"without_bank_rate": passes("auc_v5"), "with_bank_rate": passes("auc_v5_bank_rate")}
        # Amendment 6 (20 December 2026, written after the final results were known; see PREREGISTRATION_v5.md): amendment 4
        # took tech out of the final run (tech is decided by its own early fit, on the fresh tech set), but the count below
        # still counted the final run's tech row. The version is now chosen, and sectors shipped, on the four other sectors only.
        RULE_SECTORS = [s for s in ship_by["without_bank_rate"] if s not in ("tech", "tech_young")]
        n_all = {k: sum(v.values()) for k, v in ship_by.items()}
        n_pass = {k: sum(v[s] for s in RULE_SECTORS) for k, v in ship_by.items()}
        say("amendment_6_version_count", {"sectors_counted": RULE_SECTORS, "passes": n_pass, "passes_counting_tech_row": n_all,
                                          "choice_counting_tech_row": "with_bank_rate" if n_all["with_bank_rate"] > n_all["without_bank_rate"] else "without_bank_rate"})
        ship_by = {k: {s: v[s] for s in RULE_SECTORS} for k, v in ship_by.items()}
        chosen = "with_bank_rate" if n_pass["with_bank_rate"] > n_pass["without_bank_rate"] else "without_bank_rate"
        FORCE = globals().get("V5_FORCE_VARIANT")      # dry run only, to test the Bank Rate path on the website end to end
        if FORCE: assert "v5dry_" in ROOT, "V5_FORCE_VARIANT is for the made-up-data dry run only"; chosen = FORCE; say("forced_variant_dry_run_only", FORCE)
        ship = ship_by[chosen]
        say("ship_by_version", ship_by); say("chosen_variant", chosen)
        say("ship_sectors", [s for s, ok in ship.items() if ok]); say("ship_detail", ship)
        if chosen == "with_bank_rate": p5, models, cols5 = p5b, models_b, cols5b
        sc = pd.Series(p5(final), index=final.index)
        cuts = {s: {"high": float(sc[g.index].quantile(.9)), "medium": float(sc[g.index].quantile(.7))} for s, g in final.groupby("sector")}
        say("sector_cuts", cuts)
        pickle.dump({"models": models, "cols": cols5, "params": PARAMS, "seeds": SEEDS, "variant": chosen, "v4_baseline": {"model": m4, "cols": cols4}},
                    open(f"{ROOT}/model_v5.pkl", "wb"))
        OUT["test_scores"] = te[["company_number", "sector", "made_up", "filed", "label", "s_v5", "s_v4", "s_v5b", "s_v4n"]].to_dict("records")
if not EARLY:
    d.to_pickle(f"{ROOT}/v5_features.pkl")
    json.dump(OUT, open(f"{ROOT}/results_v5.json", "w"), default=str)
    print("RUNWAY_V5_TRAIN_DONE", flush=True)
