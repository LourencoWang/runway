# Runway v7: the one exam (v7/PLAN.md). Opens the locked box ONCE. Kaggle notebook 2, after the last search:
#   ... exec(v7/cues.py); exec(v7/final.py)       Needs the frozen v7_model.pkl, and the v5, v5.1 and tech models as on the website.
# Writes v7_final.json; refuses to run again once that exists.
import requests, pickle
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
def _src(p): return open(f"{REPO_DIR}/{p}").read() if globals().get("REPO_DIR") else requests.get(GH + p, timeout=120).text
prior = glob.glob("/kaggle/input/**/v7_final.json", recursive=True) + glob.glob(f"{ROOT}/v7_final.json"); assert not prior, "the exam has been taken"
V51 = True; _t = _src("v5/train.py"); exec(_t[:_t.index("# ---------------------------------------------------------------- amendment 4: the early tech result")], globals())
MP = sorted(glob.glob("/kaggle/input/**/v7_model.pkl", recursive=True) + glob.glob(f"{ROOT}/v7_model.pkl"), key=os.path.getmtime)[-1]; NEW = pickle.load(open(MP, "rb"))
rows = []; ALL7 = [r for r in jsonl(f"{ROOT}/v7_records.jsonl") if not r.get("error")]; seen_ = set()
for r in reversed(ALL7):
    if r.get("drop") or not r.get("locked") or r["company_number"] in seen_: continue
    seen_.add(r["company_number"]); rows += [{**{k: r.get(k) for k in ("company_number", "sector", "name", "created", "sh01_dates", "status", "stratum", "cohort", "fail_date", "case_type")}, **o, "label": o["label12"]} for o in r["obs"] if not o.get("drop")]
assert not seen_ & set(d["company_number"]), "a locked company was seen before"
P7 = people7()
L = add_petitions(add_v3_features(filters(build(pd.DataFrame(rows).drop_duplicates(["company_number", "made_up", "filed"]))), P7, {}, load_grants()))
for c in P1_COLS: L[c] = pd.to_numeric(L[c], errors="coerce") if c in L else np.nan
L["made_up"], L["filed"] = L["made_up"].astype(str).str[:10], L["filed"].astype(str).str[:10]
L = L.merge(cues_for(L).drop(columns=["cue_error"], errors="ignore").drop_duplicates(["company_number", "made_up", "filed"]), on=["company_number", "made_up", "filed"], how="left").reset_index(drop=True); L["year"] = pd.to_datetime(L["filed"]).dt.year
# clues made of others: built exactly as in search.py, against earlier years of the open companies only
d["year"] = pd.to_datetime(d["filed"]).dt.year
def combos(z, ref_d):
    n = lambda c: pd.to_numeric(z[c], errors="coerce").fillna(0).values.astype(float) if c in z else 0
    out = {"x_alarms": (n("d_margin") > 0) * 1. + (n("gaz1_24m") > 0) + (n("m_neg_eq") > 0) + (n("m_flip_wc") > 0) + (n("w_hmrc") > 0) + (n("h_director_left_6m") > 0) + (n("gc_mu") > 0) + (n("conf_late_24m") > 0) + (n("petition_24m") > 0) + (n("m_shrunk") > 0),
           "x_late_thin": np.clip(n("d_margin"), 0, 400) * (1 - np.clip(n("X10"), -1, 1)), "x_debt_growth": n("g_cl") - n("g_ta")}
    for c in [k[2:] for k in NEW["cols"] if k.startswith("r_")]:
        v = pd.to_numeric(z[c], errors="coerce").values.astype(float); r = np.full(len(v), np.nan)
        for (s, Y), idx in z.groupby(["sector", "year"]).groups.items():
            q = ref_d[(ref_d["sector"] == s) & (ref_d["year"] == Y - 1)]; ref = np.sort(pd.to_numeric(q[c], errors="coerce").dropna().values) if c in q else []; idx = np.array(idx)
            if len(ref) >= 80: r[idx] = np.where(np.isnan(v[idx]), np.nan, np.searchsorted(ref, v[idx]) / len(ref))
        out[f"r_{c}"] = r
    return out
if any(k.startswith("r_") for k in NEW["cols"]): CD = cues_for(d); d["made_up"], d["filed"] = d["made_up"].astype(str).str[:10], d["filed"].astype(str).str[:10]; d = d.merge(CD.drop(columns=["cue_error"], errors="ignore").drop_duplicates(["company_number", "made_up", "filed"]), on=["company_number", "made_up", "filed"], how="left")
for k, v in combos(L, d).items(): L[k] = v
L = pd.concat([L, director_cues(L, P7, f"{P1}/gazette.jsonl")], axis=1)
L = pd.concat([L, lender_cues(L, P7, NEW["lender_ref"])], axis=1)
L = pd.concat([L, spread_cues(L, f"{P1}/gazette.jsonl", sics7(L["company_number"]))], axis=1)
Z = lambda cols: L.reindex(columns=cols).apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12]).astype("float32")
L["new"] = np.mean([m.predict_proba(Z(NEW["cols"]))[:, 1] for m in NEW["models"]], axis=0)
live = {}
for f, secs in (("model_v5.pkl", ["info_comm", "professional"]), ("model_v51.pkl", ["wholesale_retail", "construction"]), ("model_v5_tech.pkl", ["tech"])):
    m = pickle.load(open(f"{ROOT}/{f}", "rb"))
    if "sets" in m or "variants" in m: m = (m.get("sets") or m.get("variants"))["without_bank_rate"]
    p = np.mean([k.predict_proba(X(L, m["cols"]))[:, 1] for k in m["models"]], axis=0)
    for s in secs: live[s] = p
L["live"] = [live[s][i] for i, s in enumerate(L["sector"])]
cnt = collections.Counter((r["sector"], r["cohort"], r["stratum"]) for r in {q["company_number"]: q for q in ALL7}.values()); W = {k: json.load(open(f"{ROOT}/v7_cell_{k[0]}_{k[1]}.json"))[k[2]]["universe"] / n for k, n in cnt.items()}
L["w"] = [W[k] for k in zip(L["sector"], L["cohort"], L["stratum"])]
def stat(g, w):
    """AUC of both, and the gain with its 95% range, resampling companies; all sectors together = the average of the sectors' own, by failures."""
    S_ = [x.reset_index(drop=True) for _, x in g.groupby("sector")]; S_ = [x for x in S_ if 0 < x["label"].sum() < len(x)]; rng = np.random.default_rng(7)
    def one(xs): n = np.array([x["label"].sum() for x in xs], float); return [float(np.average([roc_auc_score(x["label"], x[c], sample_weight=x["w"] if w else None) for x in xs], weights=n)) for c in ("live", "new")]
    a = one(S_); idx = [list(x.groupby("company_number").indices.values()) for x in S_]; B = []
    for _ in range(1000):
        xs = [x.iloc[np.concatenate([i[j] for j in rng.integers(0, len(i), len(i))])] for x, i in zip(S_, idx)]
        if all(0 < x["label"].sum() < len(x) for x in xs): B.append(np.diff(one(xs))[0])
    return {"live": round(a[0], 4), "new": round(a[1], 4), "gain": [round(a[1] - a[0], 4)] + [round(float(q), 4) for q in np.percentile(B, [2.5, 97.5])], "accounts": int(len(g)), "companies": int(g["company_number"].nunique()), "failed": int(g["label"].sum())}
out = {"all": {"study_mix": stat(L, False), "register_mix": stat(L, True)}, "sectors": {s: {"study_mix": stat(g, False), "register_mix": stat(g, True)} for s, g in L.groupby("sector") if g["label"].sum() > 1}}
ok = out["all"]["study_mix"]["gain"][1] > 0; out["passes"] = {s: bool(ok and v["study_mix"]["failed"] >= 50 and v["study_mix"]["gain"][0] >= -.01 and v["register_mix"]["gain"][0] >= 0) for s, v in out["sectors"].items()}
# does the score mean what it says? real failure rate, on the register mix, in ten steps from lowest score to highest, for both models
out["failure_rate_by_step"] = {c: deciles(L["label"].values, L[c].values, L["w"].values) for c in ("live", "new")}
# the live score against the filing-day score: same locked companies, same later days (PLAN.md, 29 December)
LP = sorted(glob.glob("/kaggle/input/**/v7_live_model.pkl", recursive=True) + glob.glob(f"{ROOT}/v7_live_model.pkl"), key=os.path.getmtime)
if LP:
    LM = pickle.load(open(LP[-1], "rb")); pt = {}
    if os.path.exists(f"{P1}/gazette.jsonl"):
        z_ = pd.read_json(f"{P1}/gazette.jsonl", lines=True, dtype={"company_number": str, "code": str}); z_ = z_[z_["code"].isin(PETITION_CODES)].dropna(subset=["company_number", "published"])
        for n, x in zip(z_["company_number"], z_["published"]): pt.setdefault(n, []).append(str(x)[:10])
    L["_i"] = np.arange(len(L)); K_ = ["company_number", "made_up", "filed"]; LS = live_rows(L, pt, "2025-11-30").merge(L[K_ + ["_i", "sector", "w"]].drop_duplicates(K_), on=K_)
    ZL = pd.concat([Z([c for c in LM["cols"] if not c.startswith("s_")]).iloc[LS["_i"].values].reset_index(drop=True), LS[[c for c in LM["cols"] if c.startswith("s_")]].astype("float32")], axis=1)
    LS["live"] = np.mean([m.predict_proba(ZL[LM["static_cols"]])[:, 1] for m in LM["static"]], axis=0); LS["new"] = np.mean([m.predict_proba(ZL[LM["cols"]])[:, 1] for m in LM["models"]], axis=0); LS["label"] = LS["failed"]
    two = lambda g: {"study_mix": stat(g, False), "register_mix": stat(g, True)}; q_ = two(LS)
    out["live_score"] = {"note": "live = score stuck on the filing day; new = score kept up to date", "all": q_, "sectors": {s: two(g) for s, g in LS.groupby("sector") if g["label"].sum() > 1}, "by_days_since_filing": {int(a): stat(g, False) for a, g in LS.groupby("s_days") if g["label"].sum() >= 20},
                         "failure_rate_by_step": deciles(LS["label"].values, LS["new"].values, LS["w"].values), "passes": bool(q_["study_mix"]["gain"][1] > 0 and q_["register_mix"]["gain"][1] > 0)}
out["model_session"] = NEW["session"]; json.dump(out, open(f"{ROOT}/v7_final.json", "w")); L[["company_number", "sector", "cohort", "stratum", "filed", "label", "live", "new", "w"]].to_csv(f"{ROOT}/v7_final_scores.csv", index=False)
print("RUNWAY_V7_FINAL:" + json.dumps(out), flush=True)
