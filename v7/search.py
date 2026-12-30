# Runway v7: the week-long search (v7/PLAN.md). No API calls. Kaggle, no key needed:
#   import sys, types; m = types.ModuleType("kaggle_secrets"); m.UserSecretsClient = lambda: types.SimpleNamespace(get_secret=lambda k: ""); sys.modules["kaggle_secrets"] = m
#   STAGE = "export"; exec(v4/runway_v4.py); exec(v5/phase1_inputs.py); exec(v7/cues.py); exec(v7/search.py)
# Carries on from the last session's v7_state.json when attached. Prints RUNWAY_V7 lines; writes v7_state.json and v7_model.pkl.
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
def _src(path): return open(f"{REPO_DIR}/{path}").read() if globals().get("REPO_DIR") else requests.get(GH + path, timeout=120).text
HOURS = globals().get("HOURS", 10.5); left = lambda: HOURS - (time.time() - T0) / 3600
V51 = True; _t = _src("v5/train.py"); exec(_t[:_t.index("# ---------------------------------------------------------------- amendment 4: the early tech result")], globals())
from scipy import stats as sst
R7 = {}
def say7(k, v): R7[k] = v; print("RUNWAY_V7:" + json.dumps({k: v}, default=str), flush=True)
sp = next(iter(sorted(glob.glob("/kaggle/input/**/v7_state.json", recursive=True), key=os.path.getmtime, reverse=True)), None) or (f"{ROOT}/v7_state.json" if os.path.exists(f"{ROOT}/v7_state.json") else None)
S = json.load(open(sp)) if sp else {"session": 0, "keep": [], "tried": {}, "params": None, "blend": None, "log": []}
S["session"] += 1; SES = S["session"]; RNG = np.random.default_rng(7000 + SES)

# ---------------------------------------------------------------- rows: what we had, plus the open part of the new companies
new, lock_n = [], 0
for r in reversed(jsonl(f"{ROOT}/v7_records.jsonl")):
    if r.get("error") or r.get("drop"): continue
    if r.get("locked"): lock_n += 1; continue                                   # the locked box: never read past this line
    new += [{**{k: r.get(k) for k in ("company_number", "sector", "name", "created", "sh01_dates", "status", "stratum", "cohort", "fail_date", "case_type")}, **o, "label": o["label12"], "source": "v7"} for o in r["obs"] if not o.get("drop")]
if new:
    n7 = pd.DataFrame(new).drop_duplicates(["company_number", "made_up", "filed"]); P7 = people7()
    n7 = add_petitions(add_v3_features(filters(build(n7)), P7, {}, load_grants())); n7["test"] = False; n7["young"] = False; n7["fresh"] = False
    for c in P1_COLS:
        if c not in n7: n7[c] = np.nan
        n7[c] = pd.to_numeric(n7[c], errors="coerce")
    dc = director_cues(n7, P7, f"{P1}/gazette.jsonl"); DIR_COLS = list(dc.columns); n7 = pd.concat([n7, dc], axis=1)
    assert not set(n7["company_number"]) & set(d["company_number"]), "a new company was already known"
    d = pd.concat([d, n7], ignore_index=True)
assert not any(locked_(n) for n in d.loc[d["source"] == "v7", "company_number"]) if (locked_ := (lambda n: int(hashlib.sha256(("v7-lock|" + n).encode()).hexdigest(), 16) % 10 < 3)) else True
d = d.reset_index(drop=True); ALLP = {**PEOPLE, **(P7 if new else {})}; LREF = lender_ref(d, ALLP); lc = lender_cues(d, ALLP, LREF); LEND_COLS = list(lc.columns) + SPREAD_COLS; d = pd.concat([d, lc, spread_cues(d, f"{P1}/gazette.jsonl", sics7(d.loc[d["source"] == "v7", "company_number"]))], axis=1)
d["cohort"] = d["cohort"].fillna("mid") if "cohort" in d else "mid"; d.loc[d["young"], "cohort"] = "new"
C = cues_for(d); cue_cols = [c for c in C.columns if c not in ("company_number", "made_up", "filed", "cue_error")] if len(C) else []
d["made_up"], d["filed"] = d["made_up"].astype(str).str[:10], d["filed"].astype(str).str[:10]
if cue_cols:
    cue_cols += LEND_COLS
    if new: cue_cols += DIR_COLS
    say7("clue_errors", C["cue_error"].value_counts().head(5).to_dict() if "cue_error" in C else {})
    d = d.merge(C[[c for c in C.columns if c != "cue_error"]].dropna(subset=["made_up"]).drop_duplicates(["company_number", "made_up", "filed"]), on=["company_number", "made_up", "filed"], how="left")
    say7("spread_cover", {c: [round(float(d[c].notna().mean()), 3), round(float((d[c] > 0).mean()), 4)] for c in SPREAD_COLS})
    if new: say7("directors_known", round(float(n7["n_sisters"].notna().mean()), 3))
    say7("clue_cover", {s: round(float(g["h_total"].notna().mean()), 3) for s, g in d.groupby("source")})
d["year"] = pd.to_datetime(d["filed"]).dt.year; d = d.reset_index(drop=True); d["key"] = d["sector"].astype(str) + "_" + d["year"].astype(str)
# register weights from the shares drawn (rows without a stratum, v4's, only count in the plain half of the score)
W = {}
for s in ["tech_young"] + SECTOR_ORDER:
    for pre in ("v5", "v51"):
        p = f"{ROOT}/{pre}_sample_{s}.json"
        if os.path.exists(p):
            for k, v in json.load(open(p))["shares"].items(): W[(pre, "tech" if s == "tech_young" else s, "new" if s == "tech_young" else "mid", k)] = v["universe"] / max(1, v["drawn"])
if new:
    cnt = pd.DataFrame([{"s": r["sector"], "c": r["cohort"], "k": r["stratum"]} for r in jsonl(f"{ROOT}/v7_records.jsonl") if not r.get("error") and r.get("cohort")]).value_counts()
    for (s, c, k), n in cnt.items():
        p = f"{ROOT}/v7_cell_{s}_{c}.json"
        if os.path.exists(p): W[("v7", s, c, k)] = json.load(open(p))[k]["universe"] / max(1, n)
d["w"] = [W.get(("v51" if f else src, s, c, k)) for f, src, s, c, k in zip(d["fresh"], d["source"], d["sector"], d["cohort"], d["stratum"])]; d["w"] = pd.to_numeric(d["w"], errors="coerce")
say7("rows", {"session": SES, "accounts": len(d), "companies": int(d["company_number"].nunique()), "failed": int(d["label"].sum()), "new_open": int((d["source"] == "v7").sum()), "locked_companies_untouched": lock_n, "clues": len(cue_cols)})

# ---------------------------------------------------------------- backtest
YEARS = [2019, 2020, 2021, 2022, 2023]; filed = pd.to_datetime(d["filed"]).values; cos = d["company_number"].values; y = d["label"].values.astype(int)
def fold(Y):
    te = np.where((d["year"] == Y).values)[0]; cut = np.datetime64(f"{Y - 1}-01-01")          # 12 full months before the year scored
    tr = np.where((filed < cut) & ~d["company_number"].isin(set(cos[te])).values)[0]; assert not set(cos[tr]) & set(cos[te]); assert filed[tr].max() < cut
    return tr, te
F = {Y: fold(Y) for Y in YEARS if ((d["year"] == Y) & (d["label"] == 1)).sum() >= 10}
def cells(te, s):
    """AUC inside each sector and year: plain, and weighted to the register."""
    out = []
    for k, g in pd.Series(te).groupby(d["key"].values[te]):
        i = g.values; pos = np.searchsorted(te, i) if np.all(np.diff(te) > 0) else np.array([np.where(te == j)[0][0] for j in i]); ss = s[pos]; yy = y[i]
        if not 12 <= yy.sum() < len(yy): continue
        w = d["w"].values[i]; m = ~np.isnan(w); reg = roc_auc_score(yy[m], ss[m], sample_weight=w[m]) if 8 <= yy[m].sum() < m.sum() else np.nan
        out.append((k, int(yy.sum()), roc_auc_score(yy, ss), reg))
    return out
def total(cs):
    if not cs: return np.nan
    n = np.array([c[1] for c in cs], float); a = np.array([c[2] for c in cs]); r = np.array([c[3] for c in cs]); r = np.where(np.isnan(r), a, r)
    return float(np.average((a + r) / 2, weights=n))
M = d.copy()
for c in set(V5_COLS + cue_cols): M[c] = pd.to_numeric(M[c], errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12]).astype("float32") if c in M else np.nan
BASEP = dict(PARAMS); BASEP["n_jobs"] = -1
CUEP = set(P1_COLS) | set(cue_cols)
def fit_lgb(tr, cols, P, seed, lab=None, half=None):
    X_ = M.loc[tr, cols].copy(); b = np.random.default_rng(100 + seed).random(len(tr)) < .2; X_.loc[b, [c for c in cols if c in CUEP]] = np.nan          # so it copes when details are missing
    w = 1.0 / pd.Series(cos[tr]).groupby(cos[tr]).transform("size").values
    if half: w = w * .5 ** ((filed[tr].max() - filed[tr]).astype("timedelta64[D]").astype(float) / 365 / half)
    return lgb.LGBMClassifier(**P, random_state=seed).fit(X_, (y if lab is None else lab)[tr], sample_weight=w)
def run(cols, P=None, seeds=(1,), half=None, lab=None, maker=None):
    """Backtest scores for every scored row, and the cells."""
    cs, sc = [], {}
    for Y, (tr, te) in F.items():
        s = np.mean([(maker or (lambda t, sd: fit_lgb(t, cols, P or BASEP, sd, lab, half)))(tr, sd).predict_proba(M.loc[te, cols])[:, 1] for sd in seeds], axis=0); sc[Y] = s; cs += cells(te, s)
    return cs, sc
def compare(a, b):
    """Gain of b over a across the sector-years: mean, z, share of cells better."""
    A, B = {c[0]: c for c in a}, {c[0]: c for c in b}; k = [x for x in A if x in B]; n = np.array([A[x][1] for x in k], float)
    q = lambda c: (c[2] + (c[3] if c[3] == c[3] else c[2])) / 2; dd = np.array([q(B[x]) - q(A[x]) for x in k]); m = np.average(dd, weights=n); v = np.sum(n ** 2 * (dd - m) ** 2) / n.sum() ** 2
    return float(m), float(m / math.sqrt(v + 1e-12)), float(np.mean(dd > 0))
BASE = [c for c in V5_COLS if c in M and M[c].notna().any()]

# ---------------------------------------------------------------- leak checks, every session
base_cs, base_sc = run(BASE, seeds=(1, 2)); b0 = total(base_cs)
by = lambda cs: {s: round(total([c for c in cs if c[0].rsplit("_", 1)[0] == s]), 4) for s in SECTOR_ORDER if any(c[0].rsplit("_", 1)[0] == s for c in cs)}
say7("live_recipe", {"score": round(b0, 4), "sectors": by(base_cs)})
g_ = [i.values for _, i in pd.Series(np.arange(len(y))).groupby(d["key"].values)]
def shuffled():
    sh = y.copy(); cs = []
    for i in g_: sh[i] = RNG.permutation(sh[i])
    for Y, (tr, te) in F.items(): cs += cells(te, fit_lgb(tr, BASE + cue_cols, BASEP, 1, sh).predict_proba(M.loc[te, BASE + cue_cols])[:, 1])
    return total(cs)
D7 = pd.DataFrame({"src": d["source"].astype("category").cat.codes, "coh": d["cohort"].astype("category").cat.codes, "inc": pd.to_datetime(d["created"], errors="coerce").dt.year, "no_cue": M[cue_cols[0]].isna().astype(int) if cue_cols else 0, "no_p1": M["delay_days"].isna().astype(int)})
def sampling():
    cs = []
    for Y, (tr, te) in F.items(): cs += cells(te, lgb.LGBMClassifier(num_leaves=7, n_estimators=80, verbose=-1).fit(D7.iloc[tr], y[tr]).predict_proba(D7.iloc[te])[:, 1])
    return total(cs)
SHF = [round(shuffled(), 3) for _ in range(8)]      # one shuffle alone swings by several points either way (0.43 to 0.50 in the first four sessions), so the average of eight
lk = {"shuffled_answers": round(float(np.mean(SHF)), 3), "each_shuffle": SHF, "sampling_only": round(sampling(), 3)}
one = {}
for c in BASE + cue_cols:
    v = M[c].fillna(M[c].median()).values; i = np.concatenate([F[Y][1] for Y in F]); i = np.sort(i); a = total(cells(i, v[i])) if np.isfinite(v[i]).all() else np.nan; one[c] = max(a, 1 - a) if a == a else np.nan
lk["strongest_single_clues"] = dict(sorted(((k, round(v, 3)) for k, v in one.items() if v == v), key=lambda x: -x[1])[:8]); lk["over_0.80"] = [k for k, v in one.items() if v > .8]
lk["ok"] = bool(abs(lk["shuffled_answers"] - .5) < .04 and not lk["over_0.80"]); say7("leak_checks", lk)
if not lk["ok"]: print("RUNWAY_V7_STOP: a leak check failed; no search was run", flush=True)

# ---------------------------------------------------------------- 1. which clues earn their place
def add_ratios():
    """Combinations worth a try: each clue against its own sector that year (known on the day: earlier filings only)."""
    out = {}
    for c in ("X2", "X10", "X51", "d_margin", "m_quick_gap", "cash_change", "g_ta", "delay_days"):
        if c not in M: continue
        v = M[c].values.astype(float); r = np.full(len(v), np.nan)
        for (s, Y), idx in d.groupby(["sector", "year"]).groups.items():
            ref = np.sort(v[(d["sector"] == s).values & (d["year"] == Y - 1).values & ~np.isnan(v)]); idx = np.array(idx)
            if len(ref) >= 80: x = v[idx]; r[idx] = np.where(np.isnan(x), np.nan, np.searchsorted(ref, x) / len(ref))
        out[f"r_{c}"] = r
    n = lambda c: M[c].fillna(0).values.astype(float) if c in M else 0
    out["x_alarms"] = (n("d_margin") > 0) * 1. + (n("gaz1_24m") > 0) + (n("m_neg_eq") > 0) + (n("m_flip_wc") > 0) + (n("w_hmrc") > 0) + (n("h_director_left_6m") > 0) + (n("gc_mu") > 0) + (n("conf_late_24m") > 0) + (n("petition_24m") > 0) + (n("m_shrunk") > 0)
    out["x_late_thin"] = np.clip(n("d_margin"), 0, 400) * (1 - np.clip(n("X10"), -1, 1)); out["x_debt_growth"] = n("g_cl") - n("g_ta")
    return out
for k, v in add_ratios().items(): M[k] = np.asarray(v, "float32"); CUEP.add(k)
rel = [c for c in M if c.startswith(("r_", "x_")) and c in CUEP]
G = {}
for c in cue_cols + rel:
    if M[c].notna().mean() < .002 or M[c].nunique() < 2: continue
    k = c.split("_")[0] + ("_" + c.split("_")[1] if c[0] in "hm" and c.count("_") >= 1 else "") ; k = "words_" + c if c.startswith("w_") else re.sub(r"^m_d$", "m_change", k); G.setdefault(k, []).append(c)
keep = [c for c in S["keep"] if c in M]
if lk["ok"] and cue_cols:
    if not keep:                                                               # first session: does the lot help at all? then take away what doesn't
        full, _ = run(BASE + cue_cols + rel, seeds=(1, 2)); say7("all_clues_at_once", {"score": round(total(full), 4), "gain_z_share": [round(x, 4) for x in compare(base_cs, full)]})
    cur, _ = run(BASE + keep, seeds=(1, 2)); order = sorted((g for g in G if not set(G[g]) <= set(keep)), key=lambda g: (S["tried"].get(g, {}).get("n", 0), -S["tried"].get(g, {}).get("z", 0), RNG.random()))
    for rnd in range(2):
        for g in order:
            if left() < HOURS * .45: break
            if set(G[g]) <= set(keep): continue
            t, _ = run(BASE + keep + [c for c in G[g] if c not in keep], seeds=(1, 2)); m, z, sh_ = compare(cur, t); T_ = S["tried"].setdefault(g, {"n": 0}); T_.update(n=T_["n"] + 1, gain=round(m, 5), z=round(z, 2))
            if m > 0 and z > 1.5 and sh_ >= .55:                               # again, with fresh seeds, before it stays
                a, _ = run(BASE + keep, seeds=(11 + SES, 12 + SES)); b, _ = run(BASE + keep + [c for c in G[g] if c not in keep], seeds=(11 + SES, 12 + SES)); m2, z2, s2 = compare(a, b)
                if m2 > 0 and z2 > 1.0: keep += [c for c in G[g] if c not in keep]; cur = t; S["log"].append([SES, "keep", g, round(m2, 4), round(z2, 2)]); say7("kept_" + g, {"gain": round(m2, 4), "z": round(z2, 2), "score": round(total(cur), 4)})
        order = [g for g in order if S["tried"].get(g, {}).get("z", 0) > .5]
        json.dump({**S, "keep": keep}, open(f"{ROOT}/v7_state.json", "w"), default=str)
    for g in sorted({k for k in G if set(G[k]) & set(keep)}, key=lambda _: RNG.random()):      # does each kept one still earn it?
        if left() < HOURS * .38: break
        t, _ = run([c for c in BASE + keep if c not in G[g]], seeds=(21 + SES, 22 + SES)); a, _ = run(BASE + keep, seeds=(21 + SES, 22 + SES)); m, z, _s = compare(t, a)
        if m <= 0: keep = [c for c in keep if c not in G[g]]; S["log"].append([SES, "drop", g, round(m, 4)]); say7("dropped_" + g, round(m, 4))
S["keep"] = keep; COLS = BASE + keep; cur, _ = run(COLS, seeds=(1, 2)); say7("clues_done", {"kept": len(keep), "score": round(total(cur), 4), "gain_z_share": [round(x, 4) for x in compare(base_cs, cur)]})

# ---------------------------------------------------------------- 2. settings: small steps from the best so far, confirmed on fresh seeds
SP = {"num_leaves": [7, 11, 15, 23, 31, 47], "n_estimators": [250, 400, 600, 900, 1300], "learning_rate": [.015, .02, .03, .05], "min_child_samples": [40, 80, 150, 200, 350], "colsample_bytree": [.2, .3, .4, .5, .7], "reg_lambda": [1, 5, 20, 60], "subsample": [.6, .8, 1.0], "half": [None, 3, 5, 8]}
best = S["params"] or {**{k: PARAMS[k] for k in SP if k in PARAMS}, "half": None}
def go(q, seeds): q = dict(q); h = q.pop("half"); return run(COLS, {**BASEP, **q}, seeds, h)
bcs, bsc = go(best, (1,)); n_t = 0
while lk["ok"] and left() > HOURS * .18:
    q = dict(best)
    for k in RNG.choice(list(SP), RNG.integers(1, 4), replace=False): q[k] = SP[k][RNG.integers(len(SP[k]))]
    if q == best: continue
    n_t += 1; t, _ = go(q, (1,)); m, z, _s = compare(bcs, t)
    if m > .0005 and z > 1:
        a, _ = go(best, (31 + n_t, 32 + n_t)); b, _ = go(q, (31 + n_t, 32 + n_t)); m2, z2, _s = compare(a, b)
        if m2 > 0 and z2 > .7: best, bcs = q, t; S["log"].append([SES, "settings", str(q), round(m2, 4)]); json.dump({**S, "params": best}, open(f"{ROOT}/v7_state.json", "w"), default=str)
S["params"] = {k: (v.item() if hasattr(v, "item") else v) for k, v in best.items()}; say7("settings", {"tried": n_t, "best": S["params"], "score": round(total(bcs), 4)})

# ---------------------------------------------------------------- 3. does mixing different kinds of model help?
SEEDF = (1, 2, 3); _, L = go(best, SEEDF); models = {"trees": L}
lin = [c for c in COLS if M[c].notna().mean() > .3]
def lr_scores():
    out = {}
    for Y, (tr, te) in F.items():
        med, lo, hi = M.loc[tr, lin].median(), M.loc[tr, lin].quantile(.01), M.loc[tr, lin].quantile(.99); f = lambda i: M.loc[i, lin].clip(lo, hi, axis=1).fillna(med).fillna(0)
        m = Pipeline([("s", StandardScaler()), ("m", LogisticRegression(class_weight="balanced", C=.05, max_iter=2000))]).fit(f(tr), y[tr]); out[Y] = m.predict_proba(f(te))[:, 1]
    return out
def xgb_scores():
    import xgboost as xgb; out = {}
    for Y, (tr, te) in F.items(): out[Y] = xgb.XGBClassifier(max_depth=5, n_estimators=500, learning_rate=.03, min_child_weight=20, subsample=.8, colsample_bytree=.4, reg_lambda=20, scale_pos_weight=float((y[tr] == 0).sum() / y[tr].sum()), n_jobs=-1, random_state=1).fit(M.loc[tr, COLS], y[tr]).predict_proba(M.loc[te, COLS])[:, 1]
    return out
def cat_scores():
    from catboost import CatBoostClassifier; out = {}
    for Y, (tr, te) in F.items(): out[Y] = CatBoostClassifier(depth=6, iterations=700, learning_rate=.04, l2_leaf_reg=20, auto_class_weights="Balanced", verbose=0, random_seed=1, allow_writing_files=False).fit(M.loc[tr, COLS], y[tr]).predict_proba(M.loc[te, COLS])[:, 1]
    return out
for nm, fn in (("line", lr_scores), ("xgb", xgb_scores), ("cat", cat_scores)):
    try: models[nm] = fn(); say7("model_" + nm, round(total([c for Y in F for c in cells(F[Y][1], models[nm][Y])]), 4))
    except Exception as e: say7("model_" + nm, f"failed: {type(e).__name__}")
rk = lambda s: pd.Series(s).rank(pct=True).values; names = list(models)
def mix(w, Ys=None): return [c for Y in (Ys or F) for c in cells(F[Y][1], sum(a * rk(models[n][Y]) for n, a in zip(names, w)))]
grid = [w for w in RNG.dirichlet(np.ones(len(names)), 150)] + [np.eye(len(names))[0]]
nest = [c for Y in F for c in mix(max(grid, key=lambda w: total(mix(w, [q for q in F if q != Y]))), [Y])]; alone = mix(np.eye(len(names))[0])      # weights chosen without the year they are judged on
S["blend"] = dict(zip(names, [round(float(x), 2) for x in max(grid, key=lambda w: total(mix(w)))])); say7("mix", {"weights": S["blend"], "score_judged_on_unseen_years": round(total(nest), 4), "gain_z_share_over_trees": [round(x, 4) for x in compare(alone, nest)]})
bestcs = [c for Y in F for c in cells(F[Y][1], models["trees"][Y])]; say7("result", {"live_recipe": round(b0, 4), "now": round(total(bestcs), 4), "gain_z_share": [round(x, 4) for x in compare(base_cs, bestcs)], "sectors_live": by(base_cs), "sectors_now": by(bestcs)})

# ---------------------------------------------------------------- the check years (2024 and 2025): shown, never used to choose
tr = np.where(filed < np.datetime64("2023-01-01"))[0]; q = dict(best); h = q.pop("half"); chk = {}
for nm, cols, P, hh in (("live_recipe", BASE, BASEP, None), ("now", COLS, {**BASEP, **q}, h)):
    cs = []
    for Y in (2024, 2025):
        te = np.where((d["year"] == Y).values)[0]; t = tr[~d["company_number"].isin(set(cos[te])).values[tr]]
        if len(te): cs += cells(te, np.mean([fit_lgb(t, cols, P, s, half=hh).predict_proba(M.loc[te, cols])[:, 1] for s in SEEDF], axis=0))
    chk[nm] = cs
say7("check_years", {k: round(total(v), 4) for k, v in chk.items()} | {"gain_z_share": [round(x, 4) for x in compare(*chk.values())] if all(chk.values()) else None})
allr = np.arange(len(d)); pickle.dump({"models": [fit_lgb(allr, COLS, {**BASEP, **q}, s, half=h) for s in SEEDF], "cols": COLS, "params": best, "rel": rel, "state": S, "session": SES, "lender_ref": LREF, "trained_on": int(len(d))}, open(f"{ROOT}/v7_model.pkl", "wb"))
S["log"].append([SES, "score", round(total(bestcs), 4), "check", chk and {k: round(total(v), 4) for k, v in chk.items()}]); json.dump(S, open(f"{ROOT}/v7_state.json", "w"), default=str); json.dump(R7, open(f"{ROOT}/v7_results_{SES}.json", "w"), default=str)
print("RUNWAY_V7_SEARCH_DONE", flush=True)
