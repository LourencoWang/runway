# Runway v7: the live score (v7/PLAN.md, amendment of 29 December 2026). No API calls. Uses search.py's rows, folds and leak checks, then asks:
# on any day after the accounts were filed, does knowing what has happened since rank failures better than the score from the filing day?
_q = _src7("v7/search.py"); exec(_q[:_q.index("# ---------------------------------------------------------------- 1. which clues earn their place")], globals())
# why does search.py's shuffle check read a little below 0.50? Guess: shuffling inside each sector and year keeps their different failure rates, and the model learns those.
# If so, shuffling over all rows at once (no rates left to learn), marked against the same real answers, gives 0.50, and the "rates only" answers alone give the low reading.
def _why(make):
    out = []
    for _ in range(8):
        sh, cs = make(), []
        for Y, (tr, te) in F.items(): cs += cells(te, fit_lgb(tr, BASE + cue_cols, BASEP, 1, sh).predict_proba(M.loc[te, BASE + cue_cols])[:, 1])
        out.append(round(total(cs), 3))
    return [round(float(np.mean(out)), 3), out]
_rate = pd.Series(y).groupby(d["key"].values).transform("mean").values
say7("why_low", {"shuffled_over_all_rows": _why(lambda: RNG.permutation(y)), "only_the_rates_of_each_sector_and_year": _why(lambda: (RNG.random(len(y)) < _rate).astype(int))})
pets = {}
if os.path.exists(f"{P1}/gazette.jsonl"):
    z_ = pd.read_json(f"{P1}/gazette.jsonl", lines=True, dtype={"company_number": str, "code": str}); z_ = z_[z_["code"].isin(PETITION_CODES)].dropna(subset=["company_number", "published"])
    for n, x in zip(z_["company_number"], z_["published"]): pets.setdefault(n, []).append(str(x)[:10])
SN = live_rows(d, pets, "2025-11-30"); SC = [c for c in SN if c.startswith("s_")]
key_ = ["company_number", "made_up", "filed"]; d["_i"] = np.arange(len(d)); SN = SN.merge(d[key_ + ["_i", "sector", "w", "source"]].drop_duplicates(key_), on=key_); SN["yr"] = SN["day"].str[:4].astype(int); SN["k"] = SN["sector"] + "_" + SN["yr"].astype(str)
say7("live_rows", {"rows": len(SN), "companies": int(SN["company_number"].nunique()), "failed": int(SN["failed"].sum()), "by_days_since_filing": {int(a): [int(len(g)), round(float(g["failed"].mean()), 3)] for a, g in SN.groupby("s_days")}})
XL = pd.concat([M.loc[SN["_i"].values, BASE].reset_index(drop=True), SN[SC].astype("float32")], axis=1); ly = SN["failed"].values; lc_ = SN["company_number"]; ld = pd.to_datetime(SN["day"]).values
def lcells(i, s, y_=None):
    out = []; y_ = ly if y_ is None else y_
    for k, g in pd.DataFrame({"k": SN["k"].values[i], "s": s, "y": y_[i], "w": SN["w"].values[i]}).groupby("k"):
        if 12 <= g["y"].sum() < len(g):
            m = g["w"].notna(); out.append((k, int(g["y"].sum()), roc_auc_score(g["y"], g["s"]), roc_auc_score(g["y"][m], g["s"][m], sample_weight=g["w"][m]) if 8 <= g["y"][m].sum() < m.sum() else np.nan))
    return out
LF = {}
for Y in (2019, 2020, 2021, 2022, 2023, 2024):
    te = np.where(SN["yr"].values == Y)[0]; tr = np.where((ld < np.datetime64(f"{Y - 1}-01-01")) & ~lc_.isin(set(lc_.iloc[te])).values)[0]        # outcomes of every training row known before the year scored
    if ly[te].sum() >= 10 and ly[tr].sum() >= 50: LF[Y] = (tr, te)
def lfit(tr, cols, seed, y_=None, P=None):
    w = 1.0 / lc_.iloc[tr].groupby(lc_.iloc[tr].values).transform("size").values
    return lgb.LGBMClassifier(**{**BASEP, **(P or {})}, random_state=seed).fit(XL.loc[tr, cols], (ly if y_ is None else y_)[tr], sample_weight=w)
def lrun(cols, day0=False, seeds=(1, 2), y_=None, P=None):
    cs, by = [], {}
    for Y, (tr, te) in LF.items():
        t = tr[SN["s_days"].values[tr] == 0] if day0 else tr; s = np.mean([lfit(t, cols, sd, y_, P).predict_proba(XL.loc[te, cols])[:, 1] for sd in seeds], axis=0); cs += lcells(te, s, y_); by[Y] = s
    return cs, by
old, os_ = lrun(BASE, day0=True); say7("score_stuck_on_filing_day", round(total(old), 4))
age, _ = lrun(BASE + ["s_days", "s_age"]); say7("plus_age_of_accounts", {"score": round(total(age), 4), "gain_z_share": [round(x, 4) for x in compare(old, age)]})
liv, ls_ = lrun(BASE + SC); say7("live_score", {"score": round(total(liv), 4), "gain_z_share_over_stuck": [round(x, 4) for x in compare(old, liv)], "gain_over_age_alone": [round(x, 4) for x in compare(age, liv)]})
# is the gain there at every age of the accounts, or only from very old ones?
say7("by_days_since_filing", {int(a): {"stuck": round(total([c for Y, (tr, te) in LF.items() for c in lcells(te[SN["s_days"].values[te] == a], os_[Y][SN["s_days"].values[te] == a])]), 4), "live": round(total([c for Y, (tr, te) in LF.items() for c in lcells(te[SN["s_days"].values[te] == a], ls_[Y][SN["s_days"].values[te] == a])]), 4)} for a in STEPS})
gone = {}
for g in ("s_accounts", "s_conf", "s_petition", "s_strike_off", "s_director_left", "s_new_charge", "s_quiet", "s_moved"):
    c_, _ = lrun([c for c in BASE + SC if not c.startswith(g)], seeds=(1,)); gone[g] = round(compare(c_, liv)[0], 4)
say7("lost_without", gone)
sh2 = ly.copy()
for _, i in pd.Series(np.arange(len(ly))).groupby(SN["k"].values): sh2[i.values] = RNG.permutation(sh2[i.values])
bad_, _ = lrun(BASE + SC, seeds=(1,), y_=sh2); say7("live_shuffled_answers", round(total(bad_), 3))
pickle.dump({"models": [lfit(np.arange(len(SN)), BASE + SC, s) for s in (1, 2, 3)], "cols": BASE + SC, "static": [lfit(np.where(SN["s_days"].values == 0)[0], BASE, s) for s in (1, 2, 3)], "static_cols": BASE}, open(f"{ROOT}/v7_live_model.pkl", "wb"))
json.dump(R7, open(f"{ROOT}/v7_live_results.json", "w"), default=str); print("RUNWAY_V7_LIVE_DONE", flush=True)
