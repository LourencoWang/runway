# Does winning public-sector contracts help predict insolvency? A new input built from free Contracts Finder data
# (Open Contracting Partnership bulk files), no Companies House API requests. Study on v4's training (2017-2022) and 2023
# check companies only; the test companies are not touched. Contracts Finder starts in 2015, so rows filed before 2017
# (less than two years of contract history) are left out of both sides of the comparison.
# Input, using only awards dated before the filing date: contracts won in the previous 24 months, their log total value,
# and whether the company had ever won one before.
# The bulk files start in 2020, so only filings with a complete look-back window can be compared fairly: set START and WIN
# (days) before running, e.g. START = dt.date(2021, 1, 1); WIN = 365 (train 2021-2022, check 2023).
# Run in Colab (Drive mounted): exec(requests.get(GH + "v5/contracts_study.py").text). Writes ROOT/v5/contracts_study.json
import os, re, gzip, json, pickle, datetime as dt, requests, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score
ROOT = "/content/drive/MyDrive/runway_v4"; P1 = f"{ROOT}/v5"; OUT = {}
START = globals().get("START", dt.date(2017, 1, 1)); WIN = globals().get("WIN", 730)
def say(k, v): OUT[k] = v; print("RUNWAY_CF:" + json.dumps({k: v}, default=str), flush=True)
AW = f"{P1}/contracts_awards.parquet"
def norm(x):
    x = re.sub(r"[^A-Z0-9]", "", str(x).upper())
    return x.zfill(8) if x.isdigit() and len(x) <= 8 else (x if re.fullmatch(r"[A-Z]{2}\d{6}", x) else None)
if not os.path.exists(AW):
    rows = []
    for y in range(2015, dt.date.today().year + 1):
        url = f"https://data.open-contracting.org/en/publication/128/download?name={y}.jsonl.gz"; fn = f"/content/cf_{y}.jsonl.gz"
        r = requests.get(url, stream=True, timeout=600)
        if r.status_code != 200: say(f"year_{y}", f"http {r.status_code}"); continue
        with open(fn, "wb") as f:
            for ch in r.iter_content(1 << 20): f.write(ch)
        n0 = len(rows)
        with gzip.open(fn, "rt") as f:
            for line in f:
                try: rel = json.loads(line)
                except Exception: continue
                parties = {}
                for p in rel.get("parties") or []:
                    ids = [p.get("identifier") or {}] + (p.get("additionalIdentifiers") or [])
                    co = next((norm(i.get("id")) for i in ids if "COH" in str(i.get("scheme", "")).upper() and i.get("id")), None)
                    if co is None and str(p.get("id", "")).upper().startswith("GB-COH-"): co = norm(str(p["id"])[7:])
                    if co: parties[p.get("id")] = co
                for a in rel.get("awards") or []:
                    d = str(a.get("date") or rel.get("date") or "")[:10]
                    v = (a.get("value") or {}).get("amount")
                    for s in a.get("suppliers") or []:
                        co = parties.get(s.get("id")) or (norm(str(s.get("id"))[7:]) if str(s.get("id", "")).upper().startswith("GB-COH-") else None)
                        if co and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d): rows.append((co, d, float(v) if isinstance(v, (int, float)) else np.nan))
        os.remove(fn); say(f"year_{y}", {"awards_to_company_numbers": len(rows) - n0})
    aw = pd.DataFrame(rows, columns=["company_number", "date", "value"]).drop_duplicates()
    aw.to_parquet(AW)
aw = pd.read_parquet(AW); aw["date"] = pd.to_datetime(aw["date"]).dt.date
say("awards", {"rows": len(aw), "companies": int(aw["company_number"].nunique()), "first": str(aw["date"].min()), "last": str(aw["date"].max())})

d = pd.read_pickle(f"{ROOT}/features_12m.pkl"); d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
d = d[(d["filed_d"] <= dt.date(2023, 12, 31)) & (d["filed_d"] >= START)]
X1 = pd.read_pickle(f"{P1}/phase1_features.pkl").drop(columns=["p1_miss"], errors="ignore")
df = d.merge(X1, on=["company_number", "made_up", "filed"], how="left").reset_index(drop=True)
by = {k: g.sort_values("date") for k, g in aw.groupby("company_number")}
def feats(c, f):
    g = by.get(c)
    if g is None: return 0, 0.0, 0
    past = g[g["date"] < f]; rec = past[past["date"] >= f - dt.timedelta(days=WIN)]
    return len(rec), float(np.log1p(rec["value"].fillna(0).clip(lower=0).sum())), int(len(past) > 0)
F = [feats(str(c).zfill(8) if str(c).isdigit() else str(c), f) for c, f in zip(df["company_number"], df["filed_d"])]
df["cf_awards_24m"], df["cf_value_24m"], df["cf_ever"] = zip(*F)
tr = df[df["filed_d"] <= dt.date(2022, 12, 31)].reset_index(drop=True); va = df[df["filed_d"] > dt.date(2022, 12, 31)].reset_index(drop=True)
say("coverage", {"start": str(START), "window_days": WIN, "rows_train": len(tr), "rows_check": len(va), "share_with_award_24m_train": round(float((tr["cf_awards_24m"] > 0).mean()), 4),
                 "share_with_award_24m_check": round(float((va["cf_awards_24m"] > 0).mean()), 4),
                 "fail_rate_with_award": round(float(df.loc[df["cf_awards_24m"] > 0, "label"].mean()), 4) if (df["cf_awards_24m"] > 0).any() else None,
                 "fail_rate_without": round(float(df.loc[df["cf_awards_24m"] == 0, "label"].mean()), 4)})
V4 = [c for c in pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))["cols"] if c not in ("bank_rate", "bank_rate_chg")]
P1C = ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta",
       "turnover_ta", "margin", "roa", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m"]
base = [c for c in V4 + P1C if c in df]; plus = base + ["cf_awards_24m", "cf_value_24m", "cf_ever"]
P = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20, subsample=0.8, subsample_freq=1, class_weight="balanced")
Xf = lambda z, c: z[c].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
sc = lambda cols: np.mean([lgb.LGBMClassifier(**P, verbose=-1, random_state=s).fit(Xf(tr, cols), tr["label"]).predict_proba(Xf(va, cols))[:, 1] for s in (1, 2, 3)], axis=0)
a, b = sc(base), sc(plus); y = va["label"].values
r = np.random.default_rng(0); pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]; diffs = []
for _ in range(1000):
    i = np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))]; diffs.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
say("result", {"auc_base": round(float(roc_auc_score(y, a)), 4), "auc_plus_contracts": round(float(roc_auc_score(y, b)), 4),
               "gain": round(float(roc_auc_score(y, b) - roc_auc_score(y, a)), 4), "gain_95": [round(float(np.percentile(diffs, 2.5)), 4), round(float(np.percentile(diffs, 97.5)), 4)],
               "univariate_auc_awards": round(float(roc_auc_score(y, -va["cf_awards_24m"])), 4)})
json.dump(OUT, open(f"{P1}/contracts_study_{START}_{WIN}.json", "w"), indent=1, default=str)
print("RUNWAY_CF_DONE")
