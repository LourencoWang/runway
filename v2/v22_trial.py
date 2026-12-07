# v2.2 trial: does knowing how a company changed since the previous year help?
# Run inside the v2.1 notebook after section 10 (no new downloads: every document is already in the Drive cache):
#   exec(requests.get("<raw URL of this file>").text)
#
# Rules, written before any result was seen (7 Dec 2026, 01:00):
# - New inputs, from the prior-year comparatives printed in the same filed accounts (so only information available on
#   the filing date): change in working capital / assets and change in equity / assets since the previous year-end,
#   plus a flag for "no usable prior-year figures". v2.1 already has cash change and the previous accounts' lateness,
#   so this tests whether working capital and equity changes add anything beyond what v2.1 knows.
#   Companies without prior figures stay in every split; their changes are missing (filled with the training median
#   inside the model, with the flag carrying the difference), never treated as "no change".
# - Candidates: RS (v2.1 as is), RSD (RS plus the change inputs, logistic regression), GBD (gradient boosting, depth 3,
#   200 iterations, on the same inputs). Fit on train (filed to 2022), chosen on 2023 validation by AUC.
# - The chosen model is refit on train plus validation and scored once on the 2024-2025 test set. This is a SECOND look at
#   that test set (v2.1 was scored on it first), so the result is reported as provisional.
# - High = top 10% of out-of-fold training scores, as on the website.
# - Population check: test companies are reweighted by how they were sampled (every insolvent-status company,
#   60,000 of the dissolved and 15,000 of the active ones) to estimate real-world rates.
from concurrent.futures import ThreadPoolExecutor
from sklearn.model_selection import StratifiedKFold

def _prior(num, made_up, filed):
    try:
        acc = None
        for f in all_filings(num):
            if f.get("category") != "accounts": continue
            mu = ((f.get("description_values") or {}).get("made_up_date") or "")[:10]
            if mu == made_up and (f.get("date") or "")[:10] == filed and (f.get("links") or {}).get("document_metadata"):
                acc = f; break
        if acc is None: return None
        meta = api_get(acc["links"]["document_metadata"])
        if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): return None
        content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
        facts = parse_ixbrl(content) if content else None
        if not facts: return None
        dates = sorted(d for d in facts if d)
        d = made_up if made_up in facts else (max(dates) if dates else None)
        prior = [x for x in dates if d and x < d and (pd.Timestamp(d) - pd.Timestamp(x)).days > 200]
        if not prior: return None
        bs = balance_sheet({prior[-1]: facts[prior[-1]]}, prior[-1])
        return {k: bs.get(k) for k in ["fixed", "current", "stocks", "debtors", "cl", "cd", "prov", "equity", "reserve"]} if bs else None
    except RuntimeError: raise
    except Exception: return None

keys = set()
for df_ in (data, data24):
    for n, m, f in zip(df_["company_number"], df_["made_up"], df_["filed"]):
        keys.add((n, str(m)[:10], str(f)[:10]))
keys = sorted(keys)
print(f"Reading prior-year figures for {len(keys):,} sets of accounts from the cache...")
t0 = time.time(); PRIOR = {}
with ThreadPoolExecutor(16) as pool:
    for i, (k, v) in enumerate(zip(keys, pool.map(lambda k: _prior(*k), keys)), 1):
        PRIOR[k] = v
        if i % 1000 == 0: print(f"  {i:,}/{len(keys):,} ({time.time() - t0:.0f}s), API calls so far {stats['calls']}")
print(f"Done in {time.time() - t0:.0f}s. Prior-year figures found for {sum(v is not None for v in PRIOR.values()):,}.")

DCOLS = ["d_wc", "d_eq", "no_prior"]
def add_changes(df):
    d = df.copy()
    p = pd.DataFrame([PRIOR.get((n, str(m)[:10], str(f)[:10])) or {} for n, m, f in zip(d["company_number"], d["made_up"], d["filed"])], index=d.index)
    for c in ["fixed", "current", "stocks", "debtors", "cl", "cd", "prov", "equity", "reserve"]:
        p[c] = pd.to_numeric(p.get(c), errors="coerce")
    ta_p = p["fixed"].fillna(0) + p["current"]
    tl_p = p["cl"] + p["cd"].fillna(0) + p["prov"].fillna(0)
    ok = (ta_p > 0)
    sdiv = lambda a, b: (a / b.where(b != 0)).replace([np.inf, -np.inf], np.nan)
    X3p, X10p, X2p, X4p = sdiv(p["current"] - p["cl"], ta_p), sdiv(p["equity"], ta_p), sdiv(tl_p, ta_p), sdiv(p["current"], p["cl"])
    cur = lambda c: d[c].replace([np.inf, -np.inf], np.nan)
    d["d_wc"] = (cur("X3") - X3p).where(ok)
    d["d_eq"] = (cur("X10") - X10p).where(ok)
    d["no_prior"] = (~ok).astype(int)
    # left missing where there are no prior figures; fit_rules/clean impute the training median and clip to the 1st-99th percentile
    return d

D = add_changes(data); D24 = add_changes(data24)
tr2, va2, te2 = split(D, TRAIN), split(D, VAL), split(D, TEST)
for c in DCOLS: MONO[c] = 0
res_cov = {"train": round(1 - tr2.no_prior.mean(), 3), "validation": round(1 - va2.no_prior.mean(), 3), "test": round(1 - te2.no_prior.mean(), 3)}
print(f"Prior-year figures available: train {1 - tr2.no_prior.mean():.0%}, validation {1 - va2.no_prior.mean():.0%}, test {1 - te2.no_prior.mean():.0%}")

base = CANDIDATES["RS"][1]
CANDS = {"RS": ("LR", base, None), "RSD": ("LR", base + DCOLS, None), "GBD": ("GB", base + DCOLS, (3, 200))}
val = {k: boot(va2["label"], fit(*v, tr2)(va2)) for k, v in CANDS.items()}
for k, a in val.items(): print(f"Validation {k}: {fmt(a)}")
PICK = max(val, key=lambda k: val[k][0])
print("Chosen on validation:", PICK)

final = pd.concat([tr2, va2])
kind, cols, gb = CANDS[PICK]
s_new = fit(kind, cols, gb, final)(te2)
s_old = fit(*CANDS["RS"], final)(te2)
y = te2["label"].values
assert len(s_new) == len(s_old) == len(te2)   # both models scored on exactly the same companies
res = {"chosen": PICK, "prior_coverage": res_cov, "test_companies": int(len(te2)), "test_failed": int(y.sum()), "val": {k: [round(x, 4) for x in v] for k, v in val.items()},
       "test_auc_new": [round(x, 4) for x in boot(y, s_new)], "test_auc_old": [round(x, 4) for x in boot(y, s_old)],
       "test_diff": [round(x, 4) for x in pdiff(y, s_new, s_old)]}

def oof_scores(kind, cols, gb, df):
    o = np.zeros(len(df))
    for a, b in StratifiedKFold(5, shuffle=True, random_state=SEED).split(df, df["label"]):
        o[b] = fit(kind, cols, gb, df.iloc[a])(df.iloc[b])
    return o
def bands(s, oof):
    hi = np.percentile(oof, 90)
    f, sv = s[y == 1] >= hi, s[y == 0] >= hi
    out = {"failures_high": round(float(f.mean()), 3), "survivors_high": round(float(sv.mean()), 3)}
    # the same trade-off read off the curve: survivors flagged when 33% of failures are caught, failures caught when 10% of survivors are flagged
    t33 = np.quantile(s[y == 1], 1 - 0.33); out["survivors_at_33pct_caught"] = round(float((s[y == 0] >= t33).mean()), 3)
    t10 = np.quantile(s[y == 0], 0.90); out["failures_at_10pct_survivors"] = round(float((s[y == 1] >= t10).mean()), 3)
    hf = [(pd.Timestamp(fd) - pd.Timestamp(fl)).days / 30.44 for fd, fl, sc, lab in zip(te2["fail_date"], te2["filed"], s, y) if lab == 1 and sc >= hi and isinstance(fd, str)]
    out["median_months_high"] = round(float(np.median(hf)), 1) if hf else None
    return out
res["bands_new"] = bands(s_new, oof_scores(kind, cols, gb, final))
res["bands_old"] = bands(s_old, oof_scores(*CANDS["RS"], final))

# 24 months
tr24b, va24b = split(D24, TRAIN), split(D24, VAL); te24b = split(D24, (TEST[0], FOLLOW_END[24]))
if min(te24b.label.sum(), (te24b.label == 0).sum()) >= 2:
    f24 = pd.concat([tr24b, va24b])
    res["auc24_new"] = [round(x, 4) for x in boot(te24b["label"], fit(kind, cols, gb, f24)(te24b))]
    res["auc24_old"] = [round(x, 4) for x in boot(te24b["label"], fit(*CANDS["RS"], f24)(te24b))]

# Population check: reweight test companies by how they were sampled
st = universe.set_index("company_number")["status"]
n_ins = universe["status"].isin(INSOLVENT_STATUSES).sum(); n_dis = (universe["status"] == "dissolved").sum(); n_act = (universe["status"] == "active").sum()
w_of = lambda s: 1.0 if s in INSOLVENT_STATUSES else (n_dis / min(n_dis, N_DISSOLVED) if s == "dissolved" else (n_act / min(n_act, N_ACTIVE) if s == "active" else np.nan))
w = np.array([w_of(st.get(n)) for n in te2["company_number"]], float)
m = ~np.isnan(w)
pop_rate = float(np.sum(w[m] * y[m]) / np.sum(w[m]))
res["weighted_test_failure_rate"] = round(pop_rate, 4)
# the website's displayed probability for the v2.1 model (Platt on out-of-fold scores, shifted to 52.9 per 10,000)
lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
CAL = {"a": -2.1566218640378905, "b": 0.7729760114859054, "train_rate": 0.10280525377006648}
shown = 1 / (1 + np.exp(-(CAL["a"] + CAL["b"] * lg(s_old) + lg(0.00529) - lg(CAL["train_rate"]))))
rows = []
for lo, hi in [(0, .01), (.01, .03), (.03, .07), (.07, .13), (.13, 1)]:
    k = m & (shown >= lo) & (shown < hi)
    if k.sum():
        rows.append({"shown": f"{lo:.0%} to {hi:.0%}", "companies": int(k.sum()), "failed": int(y[k].sum()),
                     "mean_shown": round(float(shown[k].mean()), 4), "weighted_observed": round(float(np.sum(w[k] * y[k]) / np.sum(w[k])), 4)})
res["calibration_check"] = rows
print(json.dumps(res, indent=1, default=float))
print("RUNWAY_V22_JSON:" + json.dumps(res, separators=(",", ":"), default=float))
