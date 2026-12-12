# Runway v5, phase 1: new inputs from what v4 already downloaded, tested on 2023 validation. No API calls (the key is blanked,
# so a cache miss is recorded as missing), and no 2024-25 test companies: only accounts filed up to 31 Dec 2023 are read.
# Run in Colab after defining v4's functions:
#   STAGE = "export"; exec(runway_v4.py); exec(v5/phase1.py)
# Writes v5/phase1_features.pkl and v5/phase1_results.json under ROOT, and prints RUNWAY_P1 lines.
import os, re, json, math, datetime as dt, numpy as np, pandas as pd, lightgbm as lgb
from lxml import etree
from sklearn.metrics import roc_auc_score
API_KEY = ""                                   # cache only
P1 = f"{ROOT}/v5"; os.makedirs(P1, exist_ok=True)
def say(k, v): print("RUNWAY_P1:" + json.dumps({k: v}, default=str), flush=True); RES[k] = v
RES = {}

# ---------- facts the v4 reader ignores
PAT = {"employees": r"^(AverageNumberEmployeesDuringPeriod|AverageNumberOfEmployees|EmployeesTotal)$",
       "tax_ss": r"^(TaxationSocialSecurityPayable|OtherTaxationSocialSecurityPayable|TaxationSocialSecurity|OtherTaxesSocialSecurityPayable)$",
       "dir_loans": r"^(AmountsOwedToDirectors|DirectorsLoanAccounts?|LoansFromDirectors|DirectorsCurrentAccounts?|AmountsOwedToDirectorsCurrent)$",
       "turnover": r"^(TurnoverRevenue|Turnover|Revenue)$",
       "profit": r"^(ProfitLoss|ProfitLossOnOrdinaryActivitiesBeforeTax|ProfitLossBeforeTax)$",
       "op_profit": r"^(OperatingProfitLoss)$"}
PARSER = etree.XMLParser(recover=True, huge_tree=True)
def read_extra(content):
    try: root = etree.fromstring(content, PARSER)
    except Exception: return {}, {}
    if root is None: return {}, {}
    ctx = {}
    for c in root.iter("{*}context"):
        dims = " ".join(m.text or "" for m in c.iter("{*}explicitMember"))
        inst = c.find(".//{*}instant"); end = c.find(".//{*}endDate")
        ctx[c.get("id")] = (((inst.text if inst is not None else end.text if end is not None else "") or "").strip()[:10], dims)
    vals = {}
    for el in root.iter():
        if not isinstance(el.tag, str) or not el.tag.endswith("nonFraction"): continue
        name = (el.get("name") or "").split(":")[-1]
        for k, pat in PAT.items():
            if re.search(pat, name):
                c = ctx.get(el.get("contextRef")); v = _num(el)
                if not c or v is None: break
                key = (k, c[0]); old = vals.get(key)
                if old is None or (old[1] and not c[1]): vals[key] = (v, c[1])   # undimensioned wins
                break
    text = " ".join(root.itertext()).lower(); text = re.sub(r"\s+", " ", text)
    gc = {"gc_heading": int("material uncertainty related to going concern" in text),
          "gc_mu": int(bool(re.search(r"material uncertaint", text)) and "going concern" in text
                       and not re.search(r"(not identified|no|not aware of any) material uncertaint", text))}
    return {k: v[0] for k, v in vals.items()}, gc

KIND = {"micro": 0, "small": 1, "full": 2}
lg = lambda x: math.copysign(math.log1p(abs(x)), x) if x is not None and not (isinstance(x, float) and math.isnan(x)) else np.nan
def ratio(a, b): return a / b if a is not None and b not in (None, 0) else np.nan
def extra_for(r):
    o = {"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"]}
    try: filings = all_filings(r["company_number"])
    except Exception: o["p1_miss"] = "filings"; return o
    accts, aa01 = accounts_list(filings)
    i = next((k for k, a in enumerate(accts) if a["made_up"].isoformat() == r["made_up"] and a["filed"].isoformat() == r["filed"]), None)
    if i is None: o["p1_miss"] = "no match"; return o
    a, prev = accts[i], [x for x in accts[:i] if x["filed"] <= accts[i]["filed"]]
    # filing behaviour, all known on the filing date
    delay = (a["filed"] - a["made_up"]).days; pdl = [(p["filed"] - p["made_up"]).days for p in prev[-2:]]
    o.update(delay_days=delay, delay_prev=float(np.mean(pdl)) if pdl else np.nan, delay_trend=delay - pdl[-1] if pdl else np.nan,
             period_m=months_between(prev[-1]["made_up"], a["made_up"]) if prev else np.nan, n_prev_accts=len(prev),
             kind_down=int(KIND[a["kind"]] < KIND[prev[-1]["kind"]]) if prev else np.nan,
             aa01_24m=sum(1 for d in aa01 if d and a["filed"] - dt.timedelta(days=731) <= d <= a["filed"]))
    o["period_odd"] = int(abs(o["period_m"] - 12) > 1.5) if prev else np.nan
    # the accounts document
    try:
        meta = api_get(a["meta"]); content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
    except Exception: o["p1_miss"] = "document"; return o
    doc = read_doc(content) if content else None
    bs = balance_sheet(doc, a["made_up"]) if doc else None
    if not bs: o["p1_miss"] = "unreadable"; return o
    d = bs["date"]; dates = sorted(x for x in doc["facts"] if x)
    prior = [x for x in dates if x < d and (dt.date.fromisoformat(d) - dt.date.fromisoformat(x)).days > 200]
    p = prior[-1] if prior else None
    bp = balance_sheet(doc, dt.date.fromisoformat(p)) if p else None
    ta = (bs["fixed"] or 0) + bs["current"]
    if bp:
        tp = (bp["fixed"] or 0) + bp["current"]
        o.update(d_equity_ta=ratio((bs["equity"] or 0) - (bp["equity"] or 0), ta) if bs["equity"] is not None and bp["equity"] is not None else np.nan,
                 g_ta=lg(ta) - lg(tp), g_current=lg(bs["current"]) - lg(bp["current"]),
                 g_cl=lg(bs["cl"]) - lg(bp["cl"]) if bs["cl"] is not None and bp["cl"] is not None else np.nan,
                 g_debtors=lg(bs["debtors"]) - lg(bp["debtors"]) if bs["debtors"] is not None and bp["debtors"] is not None else np.nan)
    vals, gc = read_extra(content); o.update(gc)
    g = lambda k, day: vals.get((k, day)) if day else None
    emp, emp_p = g("employees", d), g("employees", p)
    o.update(employees=emp if emp is not None else np.nan, g_emp=lg(emp) - lg(emp_p) if emp is not None and emp_p is not None else np.nan)
    tax, tax_p = g("tax_ss", d), g("tax_ss", p)
    o.update(tax_ta=ratio(abs(tax), ta) if tax is not None else np.nan, tax_cl=ratio(abs(tax), bs["cl"]) if tax is not None else np.nan,
             g_tax=lg(abs(tax)) - lg(abs(tax_p)) if tax is not None and tax_p is not None else np.nan)
    dl = g("dir_loans", d); o["dirloan_ta"] = ratio(abs(dl), ta) if dl is not None else np.nan
    tv = g("turnover", d); pr = g("profit", d) if g("profit", d) is not None else g("op_profit", d)
    o.update(turnover_ta=ratio(tv, ta) if tv is not None else np.nan, margin=ratio(pr, tv) if pr is not None and tv else np.nan,
             roa=ratio(pr, ta) if pr is not None else np.nan)
    return o

d12 = pd.read_pickle(f"{ROOT}/features_12m.pkl")
d12["filed_d"] = pd.to_datetime(d12["filed"]).dt.date
dv = d12[d12["filed_d"] <= dt.date(2023, 12, 31)].reset_index(drop=True)          # never the test period
FP = f"{P1}/phase1_features.pkl"
def run_rows(rows, workers=8):
    out = []
    with ThreadPoolExecutor(workers) as pool:
        for n, o in enumerate(pool.map(extra_for, rows), 1):
            out.append(o)
            if n % 1000 == 0 or n == len(rows): print(f"phase 1 inputs: {n:,}/{len(rows):,}", flush=True)
    return pd.DataFrame(out)
if os.path.exists(FP):
    X1 = pd.read_pickle(FP)
    redo = X1["p1_miss"].isin(["filings", "document"]) if "p1_miss" in X1 else pd.Series(False, index=X1.index)
    if redo.any():   # rows whose cached files Drive was too slow to serve last time
        print(f"retrying {int(redo.sum()):,} rows with a longer wait for Drive", flush=True)
        X1 = pd.concat([X1[~redo], run_rows(X1.loc[redo, ["company_number", "made_up", "filed"]].to_dict("records"), workers=16)], ignore_index=True)
        X1.to_pickle(FP)
else:
    X1 = run_rows(dv[["company_number", "made_up", "filed"]].to_dict("records")); X1.to_pickle(FP)
say("cache_misses", X1["p1_miss"].value_counts(dropna=False).to_dict() if "p1_miss" in X1 else {})
df = dv.merge(X1.drop(columns=["p1_miss"], errors="ignore"), on=["company_number", "made_up", "filed"], how="left")

# ---------- The Gazette: winding-up petitions published before the filing date (added if gazette.jsonl exists)
PETITION_CODES = globals().get("PETITION_CODES", ["2450"])   # Gazette notice code for petitions to wind up companies
GZ = f"{P1}/gazette.jsonl"
if os.path.exists(GZ):
    gz = pd.read_json(GZ, lines=True)
    pet = gz[gz["code"].astype(str).isin(PETITION_CODES)][["company_number", "published"]].dropna()
    pet["published"] = pd.to_datetime(pet["published"]).dt.date
    pm = pet.groupby("company_number")["published"].apply(list).to_dict()
    df["petition_24m"] = [sum(1 for p in pm.get(c, []) if f - dt.timedelta(days=731) <= p < f) for c, f in zip(df["company_number"], df["filed_d"])]

GROUPS = {"trend": ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors"], "staff": ["employees", "g_emp"], "tax": ["tax_ta", "tax_cl", "g_tax"],
          "director_loans": ["dirloan_ta"], "profit_turnover": ["turnover_ta", "margin", "roa"], "going_concern": ["gc_heading", "gc_mu"],
          "filing_behaviour": ["delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m"]}
if "petition_24m" in df: GROUPS["petitions"] = ["petition_24m"]
newc = [c for g in GROUPS.values() for c in g]
say("coverage", {c: round(float(pd.to_numeric(df[c], errors="coerce").notna().mean()), 3) for c in newc})
tr = df[df["filed_d"] <= dt.date(2022, 12, 31)].reset_index(drop=True); va = df[df["filed_d"] >= dt.date(2023, 1, 1)].reset_index(drop=True)
say("univariate_val_auc", {c: (lambda s: None if s.notna().sum() < 50 else round(float(roc_auc_score(va["label"][s.notna()], s[s.notna()])), 3))(pd.to_numeric(va[c], errors="coerce")) for c in newc})

import pickle
V4 = [c for c in pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))["cols"] if c not in ("bank_rate", "bank_rate_chg")]   # Bank Rate out (diagnostics)
PARAMS = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20,
              subsample=0.8, subsample_freq=1, class_weight="balanced", verbose=-1)
Xf = lambda z, c: z[c].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
def score(cols, train=tr, seeds=(1, 2, 3)):
    return np.mean([lgb.LGBMClassifier(**PARAMS, random_state=s).fit(Xf(train, cols), train["label"]).predict_proba(Xf(va, cols))[:, 1] for s in seeds], axis=0)
def per(s): return {"pooled": round(float(roc_auc_score(va["label"], s)), 4), **{k: round(float(roc_auc_score(g["label"], s[g.index])), 4) for k, g in va.groupby("sector")}}
def pdiff(a, b, n=1000):
    y = va["label"].values; r = np.random.default_rng(0); pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]; v = []
    for _ in range(n):
        i = np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))]; v.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
    return [round(float(roc_auc_score(y, b) - roc_auc_score(y, a)), 4), round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
base = score(V4); say("val_base_no_bank_rate", per(base))
for g, cs in GROUPS.items():
    s = score(V4 + cs); say(f"val_plus_{g}", {"auc": per(s), "gain_vs_base": pdiff(base, s)})
allc = V4 + newc; s_all = score(allc); say("val_plus_all", {"auc": per(s_all), "gain_vs_base": pdiff(base, s_all)})
clean = tr[~(tr["label"].eq(0) & tr["fail_date"].notna())]
s_clean = score(allc, train=clean); say("val_plus_all_clean_labels", {"auc": per(s_clean), "gain_vs_base": pdiff(base, s_clean)})
m = lgb.LGBMClassifier(**PARAMS, random_state=1).fit(Xf(tr, allc), tr["label"])
imp = pd.Series(m.booster_.feature_importance("gain"), index=allc); say("gain_share_new_inputs", {k: round(float(v / imp.sum()), 3) for k, v in imp[newc].sort_values(ascending=False).items()})
json.dump(RES, open(f"{P1}/phase1_results.json", "w"), default=str, indent=1)
print("RUNWAY_P1_DONE", flush=True)
