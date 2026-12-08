# Runway v3, step 2: build features, choose on 2023 validation, test once (follows v3/PREREGISTRATION_v3.md).
# Run inside the v2.1 notebook after section 10 and after collect_v3.py has finished (no new downloads: reads the Drive cache).
#   V3_SMOKE = False
#   exec(requests.get("<raw URL of this file>").text)
import os, json, re, math, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor

V3_SMOKE = globals().get("V3_SMOKE", True)
# New responses are cached on the Colab machine's own disk (Drive times out with this many small files);
# existing Drive cache files are still read. Progress files (jsonl) stay on Drive, so a disconnect loses at most 200 companies.
if "_cache_path_drive" not in globals():
    _cache_path_drive = _cache_path
    os.makedirs("/content/v3cache", exist_ok=True)
    def _cache_path(key, ext):
        p = _cache_path_drive(key, ext)
        try:
            if os.path.exists(p): return p
        except OSError: pass
        return "/content/v3cache/" + os.path.basename(p)
V3 = f"{ROOT}/v3_smoke" if V3_SMOKE else f"{ROOT}/v3"
t0 = time.time()
def _log(m): print(f"[{(time.time() - t0) / 60:5.1f} min] {m}", flush=True)
def _jsonl(path):
    out = []
    if os.path.exists(path):
        for l in open(path):
            try: out.append(json.loads(l))
            except Exception: pass
    return out
if "fmt" not in globals():
    sig = lambda d: "significant" if d[1] > 0 or d[2] < 0 else "not significant"
    fmt = lambda a: f"{a[0]:.3f} (95% CI {a[1]:.3f} to {a[2]:.3f})"
    fmtd = lambda d: f"{d[0]:+.3f} (95% CI {d[1]:+.3f} to {d[2]:+.3f}) -> {sig(d)}"
import joblib
D_ = lambda s: dt.date.fromisoformat(str(s)[:10]) if s and str(s) not in ("nan", "None", "NaT") else None

# ---------- fixed inputs ----------
VD_NAMES = ["silicon valley bank", "svb", "hsbc innovation", "kreos", "columbia lake", "harbert", "hercules capital",
            "claret capital", "atempo", "bootstrap europe", "triple point", "espresso capital", "viola credit", "pemberton",
            "blackrock venture", "trinity capital", "runa capital credit", "fasanara", "boost&co", "boost capital",
            "calm waters", "arrow global venture", "beechbrook", "shard credit"]
BANK_RATE = [("2009-03-05", .5), ("2016-08-04", .25), ("2017-11-02", .5), ("2018-08-02", .75), ("2020-03-11", .25), ("2020-03-19", .1),
             ("2021-12-16", .25), ("2022-02-03", .5), ("2022-03-17", .75), ("2022-05-05", 1.0), ("2022-06-16", 1.25), ("2022-08-04", 1.75),
             ("2022-09-22", 2.25), ("2022-11-03", 3.0), ("2022-12-15", 3.5), ("2023-02-02", 4.0), ("2023-03-23", 4.25), ("2023-05-11", 4.5),
             ("2023-06-22", 5.0), ("2023-08-03", 5.25), ("2024-08-01", 5.0), ("2024-11-07", 4.75), ("2025-02-06", 4.5), ("2025-05-08", 4.25),
             ("2025-08-07", 4.0)]
BANK_RATE = [(dt.date.fromisoformat(a), b) for a, b in BANK_RATE]
def bank_rate(d):
    r = BANK_RATE[0][1]
    for a, b in BANK_RATE:
        if a <= d: r = b
    return r
CAP_ALIASES = ["CalledUpShareCapital", "ShareCapital", "CalledUpShareCapitalPaid", "ShareCapitalIssuedFullyPaid"]
PREM_ALIASES = ["SharePremium", "SharePremiumAccount", "SharePremiumReserve"]
F = ["raised_ta", "months_since_raise", "never_raised", "cash_left_m"]
B = ["vd_lender", "investor_director"]
P = ["n_directors", "max_prior_cos", "prior_failure"]
G = ["iuk_grant", "iuk_total"]
M = ["bank_rate", "bank_rate_chg"]
for c in F + B + P + G + M + ["accounts_overdue"]: MONO[c] = 0

# ---------- raw sources ----------
PEOPLE = {r["company_number"]: r for r in _jsonl(f"{V3}/people.jsonl") if not r.get("error")}
OTHER = {r["company_number"]: D_(r.get("start")) for r in _jsonl(f"{V3}/other_insolvency.jsonl")}
xrecs = pd.DataFrame(_jsonl(f"{V3}/x_records.jsonl") or [{"company_number": None, "drop": "none"}])
FAIL = dict(zip(recs["company_number"], recs["fail_date"]))
FAIL.update({r["company_number"]: r.get("fail_date") for _, r in xrecs.iterrows() if r.get("company_number")})
_log(f"Loaded people for {len(PEOPLE):,} companies, {len(OTHER):,} other insolvent companies, {len(xrecs):,} neighbouring-sector records")

def _norm(s): return re.sub(r"\b(limited|ltd)\b|[^a-z0-9]", "", str(s).lower())
IUK_CRN, IUK_NAME, iuk_ok = {}, {}, False
_iuk_files = sorted(f for f in os.listdir(ROOT) if f.startswith("v3_iuk_") and not re.fullmatch(r"v3_iuk_\d\.xlsx", f))   # named after the source file, so none is read twice
for i, fn in enumerate(_iuk_files):
    p = f"{ROOT}/{fn}"
    try:
        x = pd.read_excel(p)
        cols = {c.lower(): c for c in x.columns}
        crn = next((cols[c] for c in cols if "registration" in c or c in ("crn", "company number")), None)
        nm = next((cols[c] for c in cols if "participant name" in c), None)
        st = next((cols[c] for c in cols if "start" in c and "date" in c), None)
        amt = next((cols[c] for c in cols if "grant offered" in c), None) or next((cols[c] for c in cols if "grant" in c and "offer" in c), None)
        _log(f"Innovate UK file {i + 1}: {len(x):,} rows; columns used: number={crn}, name={nm}, start={st}, amount={amt}")
        if st is None or (crn is None and nm is None): continue
        for _, r in x.iterrows():
            d = pd.to_datetime(r[st], errors="coerce")
            if pd.isna(d): continue
            v = (d.date(), float(pd.to_numeric(r[amt], errors="coerce") or 0) if amt else 0.0)
            if crn is not None and pd.notna(r[crn]) and str(r[crn]).strip():
                k = re.sub(r"\D", "", str(r[crn]).split(".")[0]) if str(r[crn]).split(".")[0].isdigit() else str(r[crn]).strip().upper()
                IUK_CRN.setdefault(k.zfill(8), []).append(v)
            elif nm is not None and pd.notna(r[nm]):
                IUK_NAME.setdefault(_norm(r[nm]), []).append(v)
        iuk_ok = True
    except Exception as e:
        _log(f"Innovate UK file {i + 1} unreadable: {type(e).__name__} {e}")
_log(f"Grants: {len(IUK_CRN):,} companies by number, {len(IUK_NAME):,} by name")

# ---------- per-company context (all from cache) ----------
def context(num):
    prof = api_get(f"/company/{num}") or {}
    filings = [{k: f.get(k) for k in ("type", "date", "category", "description", "description_values", "links")} for f in all_filings(num)]
    accts = []
    for f in filings:
        if f.get("category") != "accounts": continue
        mu = (f.get("description_values") or {}).get("made_up_date")
        if not mu or not f.get("date"): continue
        accts.append({"made_up": D_(mu), "filed": D_(f["date"]), "meta": (f.get("links") or {}).get("document_metadata"), "kind": acc_kind(f.get("description"))})
    sh01 = sorted(D_(f["date"]) for f in filings if f.get("type") == "SH01" and f.get("date"))
    return num, {"num": num, "created": D_(prof.get("date_of_creation")), "name": prof.get("company_name", ""), "filings": filings, "accts": accts, "sh01": sh01}

import pickle, threading
_DOCP = f"{V3}/doc_memo.pkl"; _DOCL = threading.Lock()
try: DOCMEMO = pickle.load(open(_DOCP, "rb"))
except Exception: DOCMEMO = {}
def _save_docs():
    import shutil
    with _DOCL:
        for _ in range(5):
            try:
                snap = dict(DOCMEMO); pickle.dump(snap, open("/content/doc_memo.tmp", "wb")); shutil.copy("/content/doc_memo.tmp", _DOCP); return
            except RuntimeError: time.sleep(0.5)   # the dict changed while copying; try again
            except OSError as e: _log(f"checkpoint not saved ({type(e).__name__}); carrying on"); return
def doc_facts(ctx, made_up, filed):
    k = (ctx.get("num"), str(made_up), str(filed))
    if k in DOCMEMO: return DOCMEMO[k]
    v = _doc_facts(ctx, made_up, filed); DOCMEMO[k] = v
    if len(DOCMEMO) % 1500 == 0 and not _DOCL.locked(): _save_docs(); _log(f"documents read: {len(DOCMEMO):,} (checkpoint saved)")
    return v
def _doc_facts(ctx, made_up, filed):
    a = next((x for x in ctx["accts"] if x["made_up"] == made_up and x["filed"] == filed and x["meta"]), None)
    if a is None: return None
    meta = api_get(a["meta"])
    if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): return None
    content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
    return (parse_ixbrl(content), equity_facts(content)) if content else None

def equity_facts(content):
    # Share capital, share premium and shares issued, including the dimensioned "Equity" columns FRS 102 accounts use.
    # Returns {"bal": {date: {"cap": v, "prem": v}}, "issued": {end_date: v}}
    try:
        root = etree.fromstring(content, etree.XMLParser(recover=True, huge_tree=True))
    except Exception:
        return None
    if root is None: return None
    ctx = {}
    for c in root.iter("{*}context"):
        dims = " ".join(m.text or "" for m in c.iter("{*}explicitMember"))
        inst = c.find(".//{*}instant"); end = c.find(".//{*}endDate")
        d = (inst.text if inst is not None else end.text if end is not None else "") or ""
        ctx[c.get("id")] = (d.strip()[:10], dims, inst is not None)
    bal, issued, issued_dim = {}, {}, {}
    for el in root.iter():
        if not isinstance(el.tag, str) or not el.tag.endswith("nonFraction"): continue
        name = (el.get("name") or "").split(":")[-1]; c = ctx.get(el.get("contextRef"))
        if not c: continue
        v = _num(el)
        if v is None: continue
        d, dims, inst = c
        comp = "cap" if re.search(r"ShareCapital(?!.*Premium)|CalledUpShareCapital", dims) and "Premium" not in dims else ("prem" if "SharePremium" in dims else None)
        if inst:
            if name in CAP_ALIASES and not dims: bal.setdefault(d, {}).setdefault("cap", v)
            elif name in PREM_ALIASES and not dims: bal.setdefault(d, {}).setdefault("prem", v)
            elif name == "Equity" and comp: bal.setdefault(d, {}).setdefault(comp, v)
        elif re.search(r"IssueOfEquityInstruments|IssueOfShares|SharesIssued.*Value|IncreaseDecreaseThroughIssueOfShares", name) and not re.search(r"Number|Cost", name):
            if not dims: issued.setdefault(d, v)
            elif comp: issued_dim.setdefault(d, {}).setdefault(comp, v)
    for d, comps in issued_dim.items():
        issued.setdefault(d, sum(comps.values()))
    return {"bal": bal, "issued": issued}

# ---------- improved balance sheet reader (v3 change log, 8 Dec 2026) ----------
EXTRA_CL = ["AccrualsDeferredIncome", "AccrualsAndDeferredIncome", "AccruedLiabilitiesDeferredIncome"]
EXTRA_LT = ["NetDefinedBenefitPensionLiability", "PensionLiabilitiesNet", "DefinedBenefitPensionLiability", "NoncontrollingInterests", "MinorityInterests"]
_balance_sheet_v21 = globals().get("_balance_sheet_v21") or balance_sheet
BAL_STATS = {"rows": 0, "balanced_before": 0, "balanced_after": 0}
def balance_sheet(facts, made_up):
    bs = _balance_sheet_v21(facts, made_up)
    if not bs or bs.get("current") is None: return bs
    f = facts.get(bs["date"], {})
    ta = (bs.get("fixed") or 0) + bs["current"]
    gap = lambda b: None if b.get("equity") is None or b.get("cl") is None else ta - b["cl"] - (b.get("cd") or 0) - (b.get("prov") or 0) - b["equity"]
    ok = lambda g: g is not None and abs(g) <= max(1000, abs(ta) * 0.01)
    BAL_STATS["rows"] += 1; BAL_STATS["balanced_before"] += int(ok(gap(bs)))
    if not ok(gap(bs)):
        # current liabilities: the filing's own net current assets line includes every current liability
        if bs.get("nca") is not None: bs["cl"] = bs["current"] - bs["nca"]
        elif _pick(f, EXTRA_CL) is not None: bs["cl"] = (bs.get("cl") or 0) + _pick(f, EXTRA_CL)
    if not ok(gap(bs)) and bs.get("talcl") is not None and bs.get("equity") is not None:
        bs["cd"] = max(bs["talcl"] - bs["equity"] - (bs.get("prov") or 0), 0.0)   # long-term liabilities implied by the filing's own totals
    if not ok(gap(bs)) and _pick(f, EXTRA_LT) is not None:
        bs["prov"] = (bs.get("prov") or 0) + _pick(f, EXTRA_LT)
    g = gap(bs)
    if g is not None and not ok(g):
        # last resort: an untagged line. Missing liabilities go to provisions/other, missing assets to fixed assets.
        if g > 0: bs["prov"] = (bs.get("prov") or 0) + g
        else: bs["fixed"] = (bs.get("fixed") or 0) - g
        bs["plugged"] = abs(g)
    BAL_STATS["balanced_after"] += int(ok(gap(bs)))
    return bs

def _pick(f, names):
    for n in names:
        if n in f: return f[n]
    return None

def funding_from_doc(both, made_up):
    # returns (raised amount or None, prior balance sheet dict or None, prior date or None)
    facts, eqf = both if both else (None, None)
    if not facts: return None, None, None
    dates = sorted(d for d in facts if d)
    d = made_up.isoformat() if made_up.isoformat() in facts else (max(dates) if dates else None)
    prior = [x for x in dates if d and x < d and (pd.Timestamp(d) - pd.Timestamp(x)).days > 200]
    if not d or not prior: return None, None, None
    fc, fp = facts[d], facts[prior[-1]]
    cap_c, cap_p, pr_c, pr_p = _pick(fc, CAP_ALIASES), _pick(fp, CAP_ALIASES), _pick(fc, PREM_ALIASES), _pick(fp, PREM_ALIASES)
    raised = None
    eb = (eqf or {}).get("bal", {}); iss = (eqf or {}).get("issued", {})
    if d in iss: raised = iss[d]                       # shares issued in the year, as tagged
    if cap_c is None: cap_c, pr_c = (eb.get(d) or {}).get("cap"), (eb.get(d) or {}).get("prem", pr_c)
    if cap_p is None: cap_p, pr_p = (eb.get(prior[-1]) or {}).get("cap"), (eb.get(prior[-1]) or {}).get("prem", pr_p)
    if raised is None and cap_c is not None and cap_p is not None:
        raised = (cap_c + (pr_c or 0)) - (cap_p + (pr_p or 0))   # a premium line tagged in only one year counts as 0 in the other
    if raised is None:
        eq_c, eq_p = pick(fc, "equity"), pick(fp, "equity"); re_c, re_p = pick(fc, "reserve"), pick(fp, "reserve")
        if None not in (eq_c, eq_p, re_c, re_p): raised = (eq_c - eq_p) - (re_c - re_p)
    pbs = balance_sheet({prior[-1]: fp}, prior[-1])
    return raised, pbs, D_(prior[-1])

def people_feats(num, d):
    out = {k: np.nan for k in B + P}
    r = PEOPLE.get(num)
    if not r: return out
    out["vd_lender"] = int(any(D_(c.get("created_on")) and D_(c["created_on"]) <= d and any(v in str(n).lower() for n in c.get("entitled") or [] for v in VD_NAMES)
                               for c in r.get("charges") or []))
    serving = [o for o in r.get("officers") or [] if D_(o.get("on")) and D_(o["on"]) <= d and (not D_(o.get("off")) or D_(o["off"]) > d)]
    if not serving: return out
    out["n_directors"] = len(serving)
    conc, prior_cos, fail = [], [], 0
    for o in serving:
        apps = [a for a in o.get("apps") or [] if a.get("company_number") and a["company_number"] != num]
        conc.append(sum(1 for a in apps if D_(a.get("on")) and D_(a["on"]) <= d and (not D_(a.get("off")) or D_(a["off"]) > d)))
        before = {a["company_number"] for a in apps if D_(a.get("on")) and D_(a["on"]) < d}
        prior_cos.append(len(before))
        if any(OTHER.get(c) and OTHER[c] < d for c in before): fail = 1
    out["investor_director"] = int(max(conc) >= 5); out["max_prior_cos"] = max(prior_cos); out["prior_failure"] = fail
    return out

def grant_feats(num, name, d):
    if not iuk_ok: return {"iuk_grant": np.nan, "iuk_total": np.nan}
    g = [v for v in IUK_CRN.get(str(num).zfill(8), []) + IUK_NAME.get(_norm(name), []) if v[0] <= d]
    return {"iuk_grant": int(bool(g)), "iuk_total": math.log1p(sum(a for _, a in g))}

def money_feats(ctx, d, made_up, cash, cash_prior, ta, raised):
    last = [s for s in ctx["sh01"] if s <= d]
    out = {"raised_ta": raised / ta if raised is not None and ta and ta > 0 else np.nan,
           "never_raised": int(not last),
           "months_since_raise": months_between(last[-1], d) if last else (months_between(ctx["created"], d) if ctx["created"] else np.nan)}
    if pd.isna(cash) or pd.isna(cash_prior): out["cash_left_m"] = np.nan
    else:
        burn = (cash_prior - cash) / 12
        out["cash_left_m"] = 60.0 if burn <= 0 else float(np.clip(cash / burn - months_between(made_up, d), -24, 60))
    out["bank_rate"] = bank_rate(d)
    out["bank_rate_chg"] = bank_rate(d) - bank_rate(d - dt.timedelta(days=365))
    return out

def signals_at(ctx, a, d):
    # v2.1 filing signals recomputed with the window ending on date d (a = the accounts being scored)
    fl = ctx["filings"]
    s = {"sh01_24m": count_before(fl, {"SH01"}, d), "mr01_24m": count_before(fl, {"MR01"}, d), "tm01_24m": count_before(fl, {"TM01", "TM02"}, d)}
    s.update(new_signals(fl, {"filed": d, "made_up": a["made_up"]}, ctx["accts"]))
    return s

# ---------- build all rows ----------
xb = filters(build(xrecs)) if "label" in xrecs and xrecs["label"].notna().any() else pd.DataFrame(columns=list(data.columns))
nums = sorted(set(data["company_number"]) | set(data24["company_number"]) | set(xb["company_number"].dropna()))   # only companies whose filings are already cached
if V3_SMOKE: nums = [n for n in nums if n in PEOPLE][:60]
_CTXP = f"{V3}/ctx.pkl"
try: CTX = pickle.load(open(_CTXP, "rb"))
except Exception: CTX = {}
todo = [n for n in nums if n not in CTX]
with ThreadPoolExecutor(16) as pool:
    for i, (n, c) in enumerate(pool.map(context, todo), 1):
        CTX[n] = c
        if i % 2000 == 0 or i == len(todo):
            _log(f"context {i:,}/{len(todo):,}"); pickle.dump(CTX, open("/content/ctx.tmp", "wb")); import shutil; shutil.copy("/content/ctx.tmp", _CTXP)
_log(f"Context ready for {len(CTX):,} companies")

def enrich(df, track="A"):
    rows = []
    def one(r):
        num = r["company_number"]; ctx = CTX.get(num)
        if ctx is None: return None
        made_up, filed = D_(r["made_up"]), D_(r["filed"])
        d = filed if track == "A" else filed + dt.timedelta(days=182)
        both = doc_facts(ctx, made_up, filed)
        raised, pbs, pdate = funding_from_doc(both, made_up)
        out = {"_idx": r["_idx"], "_prior_bs": pbs, "_prior_date": pdate.isoformat() if pdate else None,
               "_bs_new": balance_sheet(both[0], made_up.isoformat()) if both and both[0] else None}
        out.update(money_feats(ctx, d, made_up, r["cash"], r["cash_prior"], r["TA"], raised))
        out.update(people_feats(num, d)); out.update(grant_feats(num, ctx["name"], d))
        if track == "B":
            a = {"made_up": made_up, "filed": filed}
            out.update(signals_at(ctx, a, d))
            due = made_up + dt.timedelta(days=int(21 * 30.44))
            out["accounts_overdue"] = int(d > due and not any(x["made_up"] > made_up and x["filed"] <= d for x in ctx["accts"]))
        return out
    recs_ = df.reset_index(drop=True).assign(_idx=lambda x: range(len(x))).to_dict("records")
    with ThreadPoolExecutor(16) as pool:
        for o in pool.map(one, recs_):
            if o: rows.append(o)
    e = pd.DataFrame(rows).set_index("_idx")
    base = df.reset_index(drop=True)
    if track == "B": base = base.drop(columns=[c for c in e.columns if c in base.columns])
    return base.join(e, how="inner")

def prior_rows(df):
    # route 1: the prior-year balance sheet in each training company's accounts, observed when the previous accounts were filed
    rows = []
    for _, r in df.iterrows():
        ctx = CTX.get(r["company_number"]); pbs = r.get("_prior_bs"); pd_ = D_(r.get("_prior_date"))
        if ctx is None or not isinstance(pbs, dict) or pd_ is None: continue
        prev = [a for a in ctx["accts"] if abs((a["made_up"] - pd_).days) <= 7 and a["filed"] < D_(r["filed"])]
        if not prev: continue
        a = max(prev, key=lambda x: x["filed"]); d = a["filed"]
        if not (TRAIN[0] <= d <= TRAIN[1]): continue
        fd = D_(FAIL.get(r["company_number"]))
        row = {"company_number": r["company_number"], "made_up": a["made_up"].isoformat(), "filed": d.isoformat(), "kind": a["kind"],
               "label": int(fd is not None and d < fd and months_between(d, fd) <= 12),
               "age": months_between(ctx["created"], a["made_up"]) / 12 if ctx["created"] else None, "days_late": due_late(a)}
        row.update(signals_at(ctx, a, d))
        row.update({k: pbs.get(k) for k in ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve"]})
        row["cash_prior"] = None
        m = money_feats(ctx, d, a["made_up"], np.nan, np.nan, None, None); m["raised_ta"] = np.nan
        row.update(m); row.update(people_feats(r["company_number"], d)); row.update(grant_feats(r["company_number"], ctx["name"], d))
        rows.append(row)
    if not rows: return pd.DataFrame()
    p = pd.DataFrame(rows)
    extra = p[F + B + P + G + M + ["company_number", "filed"]]
    b = filters(build(p.drop(columns=F + B + P + G + M)))
    return b.merge(extra, on=["company_number", "filed"], how="left")

MONEY_COLS = ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve", "cash_prior"]
def reread(df):
    # replace balance-sheet figures with the improved reader's, recompute ratios with the v2.1 formulas, keep every row
    d = df.copy(); keep = d.columns.tolist()
    for i, b in zip(d.index, d["_bs_new"]):
        if isinstance(b, dict) and b.get("current") is not None:
            for c in MONEY_COLS: d.at[i, c] = b.get(c)
    out = build(d.assign(drop=None))
    return out[[c for c in keep if c in out.columns] + [c for c in out.columns if c not in keep]]
A12_old = enrich(data); _save_docs(); _log("12-month rows done"); A24_old = enrich(data24); _save_docs(); _log("24-month rows done")
A12, A24 = reread(A12_old), reread(A24_old)
_log(f"Improved reader: {BAL_STATS['balanced_before']:,} of {BAL_STATS['rows']:,} balance sheets balanced before, {BAL_STATS['balanced_after']:,} after")
_log(f"Main rows with v3 features: 12 months {len(A12):,}, 24 months {len(A24):,}")
X12 = reread(enrich(xb)) if len(xb) else xb
tr, va, te = split(A12, TRAIN), split(A12, VAL), split(A12, TEST)
x_tr = split(X12, TRAIN) if len(X12) else X12
aug_extra = pd.concat([prior_rows(tr), x_tr, prior_rows(x_tr) if len(x_tr) else pd.DataFrame()], ignore_index=True)
tr_aug = pd.concat([tr, aug_extra], ignore_index=True)
_log(f"Train {len(tr):,} ({int(tr.label.sum())} failed); augmented train {len(tr_aug):,} ({int(tr_aug.label.sum())} failed); "
     f"validation {len(va):,} ({int(va.label.sum())}); test {len(te):,} ({int(te.label.sum())})")

coverage = {}
for nm, d_ in [("train", tr), ("validation", va), ("test", te), ("aug_extra", aug_extra)]:
    if len(d_):
        coverage[nm] = {"rows": len(d_), "directors": round(float(d_["n_directors"].notna().mean()), 3),
                        "raised": round(float(d_["raised_ta"].notna().mean()), 3), "vd_lender": round(float(d_["vd_lender"].fillna(0).mean()), 3),
                        "investor_director": round(float(d_["investor_director"].fillna(0).mean()), 3),
                        "prior_failure": round(float(d_["prior_failure"].fillna(0).mean()), 3),
                        "grant": round(float(d_["iuk_grant"].fillna(0).mean()), 3)}
_log("Coverage: " + json.dumps(coverage))

# ---------- candidates, chosen on validation ----------
RS = RATIOS + SIGNALS
SETS = {"RS": RS, "RS+F": RS + F, "RS+FBP": RS + F + B + P, "RS+ALL": RS + F + B + P + G, "RS+ALL+M": RS + F + B + P + G + M}
CANDS = {}
for k, cols in SETS.items():
    CANDS[k] = ("LR", cols, None, "base"); CANDS[k + " aug"] = ("LR", cols, None, "aug")
CANDS["GB-ALL+M"] = ("GB", SETS["RS+ALL+M"], (3, 200), "base"); CANDS["GB-ALL+M aug"] = ("GB", SETS["RS+ALL+M"], (3, 200), "aug")
res = {"smoke": V3_SMOKE, "coverage": coverage, "val": {}}
ok = min(tr.label.sum(), va.label.sum(), te.label.sum()) >= 2
if not ok:
    _log("Too few failures to fit (expected in the smoke test). Features built without errors.")
else:
    for k, (kind, cols, gb, tset) in CANDS.items():
        a = boot(va["label"], fit(kind, cols, gb, tr if tset == "base" else tr_aug)(va))
        res["val"][k] = [round(x, 4) for x in a]; _log(f"Validation {k:16s} {fmt(a)}")
    PICK = max(res["val"], key=lambda k: res["val"][k][0]); res["chosen"] = PICK; _log(f"Chosen on validation: {PICK}")
    kind, cols, gb, tset = CANDS[PICK]
    final = pd.concat([tr if tset == "base" else tr_aug, va], ignore_index=True)
    y = te["label"].values
    s_new = fit(kind, cols, gb, final)(te); s_rs = fit("LR", RS, None, pd.concat([tr, va]))(te)
    res["test_n"], res["test_failed"] = int(len(te)), int(y.sum())
    res["test_auc_new"] = [round(x, 4) for x in boot(y, s_new)]; res["test_auc_rs"] = [round(x, 4) for x in boot(y, s_rs)]
    res["test_diff"] = [round(x, 4) for x in pdiff(y, s_new, s_rs)]
    to = split(A12_old, TEST); s_rs_old = fit("LR", RS, None, pd.concat([split(A12_old, TRAIN), split(A12_old, VAL)]))(to)
    res["test_auc_rs_old_reader"] = [round(x, 4) for x in boot(to["label"].values, s_rs_old)]
    res["reader"] = dict(BAL_STATS)
    _log(f"TEST (provisional, third look) {PICK}: {fmt(res['test_auc_new'])} | RS: {fmt(res['test_auc_rs'])} | difference {fmtd(res['test_diff'])}")
    abl = {}
    for gname, gcols in [("funding", F), ("backers", B), ("directors", P), ("grants", G), ("economy", M)]:
        if set(gcols) & set(cols):
            s_ab = fit(kind, [c for c in cols if c not in gcols], gb, final)(te)
            abl[gname] = [round(x, 4) for x in pdiff(y, s_new, s_ab)]
    res["ablation_test_exploratory"] = abl; _log("Exploratory ablation (chosen minus chosen without the group): " + json.dumps(abl))
    tr24, va24 = split(A24, TRAIN), split(A24, VAL); te24 = split(A24, (TEST[0], FOLLOW_END[24]))
    if min(te24.label.sum(), (te24.label == 0).sum()) >= 2:
        f24 = pd.concat([tr24, va24]); y24 = te24["label"].values
        a24n, a24o = fit(kind, cols, gb, f24)(te24), fit("LR", RS, None, f24)(te24)
        res["auc24_new"] = [round(x, 4) for x in boot(y24, a24n)]; res["auc24_rs"] = [round(x, 4) for x in boot(y24, a24o)]
        res["diff24"] = [round(x, 4) for x in pdiff(y24, a24n, a24o)]
        _log(f"24 months: {fmt(res['auc24_new'])} vs RS {fmt(res['auc24_rs'])}")
    # the model as it would ship: weights refit on everything up to 2023, saved for the website export
    joblib.dump({"kind": kind, "cols": cols, "gb": gb, "tset": tset, "final_rows": len(final)}, f"{V3}/chosen_spec.joblib")
    final.to_pickle(f"{V3}/final_train.pkl"); te.to_pickle(f"{V3}/test_rows.pkl")

# ---------- track B: scoring 6 months after filing (exploratory) ----------
try:
    b0 = data.copy()
    b0["_fd"] = b0["company_number"].map(lambda n: D_(FAIL.get(n)))
    b0["_pd"] = [D_(f) + dt.timedelta(days=182) for f in b0["filed"]]
    b0 = b0[[fd is None or fd >= p for fd, p in zip(b0["_fd"], b0["_pd"])]].copy()
    b0["label"] = [int(fd is not None and months_between(p, fd) <= 12) for fd, p in zip(b0["_fd"], b0["_pd"])]
    BB = enrich(b0, track="B")
    BB["filed_d"] = BB["_pd"]
    btr, bva, bte = split(BB, TRAIN), split(BB, VAL), split(BB, (TEST[0], dt.date(2025, 5, 31)))
    if min(btr.label.sum(), bva.label.sum(), bte.label.sum()) >= 2:
        RSB, ALLB = RS + ["accounts_overdue"], RS + ["accounts_overdue"] + F + B + P + G + M
        vb = {k: boot(bva["label"], fit("LR", c, None, btr)(bva)) for k, c in [("RS", RSB), ("RS+ALL+M", ALLB)]}
        pk = max(vb, key=lambda k: vb[k][0]); fb = pd.concat([btr, bva]); yb = bte["label"].values
        sb_new = fit("LR", RSB if pk == "RS" else ALLB, None, fb)(bte); sb_rs = fit("LR", RSB, None, fb)(bte)
        res["trackB"] = {"val": {k: [round(x, 4) for x in v] for k, v in vb.items()}, "chosen": pk, "test_n": int(len(bte)), "test_failed": int(yb.sum()),
                         "test_auc": [round(x, 4) for x in boot(yb, sb_new)], "test_auc_rs": [round(x, 4) for x in boot(yb, sb_rs)],
                         "diff": [round(x, 4) for x in pdiff(yb, sb_new, sb_rs)], "overdue_rate": round(float(BB["accounts_overdue"].mean()), 4)}
        _log("Track B (exploratory): " + json.dumps(res["trackB"]))
    else:
        _log(f"Track B: too few failures to fit (train {int(btr.label.sum())}, val {int(bva.label.sum())}, test {int(bte.label.sum())})")
except Exception as e:
    res["trackB_error"] = f"{type(e).__name__}: {e}"; _log("Track B failed: " + res["trackB_error"])

res["minutes"] = round((time.time() - t0) / 60, 1)
json.dump(res, open(f"{V3}/results_v3.json", "w"), default=float)
print("RUNWAY_V3_JSON:" + json.dumps(res, separators=(",", ":"), default=float))
