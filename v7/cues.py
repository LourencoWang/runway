# Runway v7: new clues from the filing history and the accounts document, as they stood on the filing day. No API calls: reads the saved downloads.
# Needs v4's functions and v5/phase1_inputs.py. cue_row(num, made_up, filed, filings, content, meta) is pure, so it can be tested and copied to the website.
import bisect, glob
import collections, multiprocessing as mp
TAGS = {   # money lines most models ignore; each becomes a share of total assets and its change on last year
    "bank": ["BankBorrowingsOverdrafts", "BankLoansOverdrafts", "BankOverdrafts", "BankBorrowings", "OtherLoansBankLoans"], "trade_cr": ["TradeCreditorsTradePayables", "TradeCreditors"],
    "other_cr": ["OtherCreditors", "OtherCreditorsIncludingTaxationSocialSecurityBalanceSheetSubtotal"], "corp_tax": ["CorporationTaxPayable", "CorporationTaxRecoverable"],
    "accruals": ["AccruedLiabilitiesDeferredIncome", "AccruedLiabilities", "AccrualsDeferredIncome"], "hire": ["FinanceLeaseLiabilitiesPresentValueTotal", "ObligationsUnderFinanceLeasesHirePurchaseContracts"],
    "group_cr": ["AmountsOwedToGroupUndertakings", "AmountsOwedToRelatedParties", "AmountsOwedToGroupUndertakingsOtherParticipatingInterests"],
    "group_dr": ["AmountsOwedByGroupUndertakings", "AmountsOwedByRelatedParties", "AmountsOwedByDirectors"], "trade_dr": ["TradeDebtorsTradeReceivables"], "other_dr": ["OtherDebtors", "OtherDebtorsBalanceSheetSubtotal"],
    "ppe": ["PropertyPlantEquipment", "TangibleFixedAssets"], "intang": ["IntangibleAssets", "IntangibleAssetsNetGoodwill"], "depn": ["DepreciationExpensePropertyPlantEquipment", "IncreaseFromDepreciationChargeForYearPropertyPlantEquipment", "DepreciationTangibleFixedAssetsExpense"],
    "additions": ["AdditionsOtherThanThroughBusinessCombinationsPropertyPlantEquipment", "TangibleFixedAssetsAdditions"], "disposals": ["DisposalsPropertyPlantEquipment", "OtherDisposalsPropertyPlantEquipment"],
    "wages": ["StaffCostsEmployeeBenefitsExpense", "WagesSalaries"], "interest": ["InterestPayableSimilarChargesFinanceCosts", "InterestPayableSimilarCharges"], "dividends": ["DividendsPaid", "DividendsPaidClassifiedAsFinancingActivities"],
    "leases_ahead": ["FutureMinimumLeasePaymentsUnderNon-cancellableOperatingLeases"], "capital": ["CalledUpShareCapital", "ShareCapital"], "secured": ["TotalBorrowings", "SecuredDebts", "BorrowingsSecured"]}
WORDS = {   # plain words in the accounts
    "w_support": r"continued? (financial )?support|will continue to support|letter of support", "w_ceased": r"ceased? (to )?trad|cessation of trad|no longer trad|other than (the |a )?going concern|not (been )?prepared on (a|the) going concern",
    "w_covid_loan": r"bounce ?back loan|cbils|coronavirus business interruption", "w_hmrc": r"time to pay|hm revenue|hmrc", "w_after": r"(events?|happen\w*) (after|since) the (reporting|balance sheet|year end|end of)|post balance sheet event",
    "w_contingent": r"contingent liabilit", "w_secured": r"secured (by|on|against)|fixed and floating charge|debenture", "w_overdraft": r"overdraft", "w_factoring": r"factor(ing|ed debt)|invoice (discounting|finance)",
    "w_dirloan": r"directors?['’]? (loan|advance|current account)|advances? (and credits )?to directors?", "w_related": r"related part", "w_prefs": r"preference share", "w_uncertain": r"uncertaint", "w_doubt": r"significant doubt",
    "w_loss": r"net liabilit|net current liabilit|loss for the (year|period)|losses", "w_restate": r"restate|prior (year|period) (error|adjust)", "w_covid": r"covid|coronavirus|pandemic", "w_audit": r"independent auditor", "w_accountant": r"chartered (certified )?accountant|accountants['’]? report",
    "w_litigation": r"litigation|legal (claim|proceeding)", "w_invest": r"convertible loan|seis|enterprise investment scheme", "w_deferred_pay": r"deferred consideration", "w_grant": r"government grant|furlough|job retention"}
WRE = {k: re.compile(v) for k, v in WORDS.items()}
APPROVED = re.compile(r"(?:approved|authori[sz]ed|signed)[^.]{0,120}?(\d{1,2})(?:st|nd|rd|th)? (january|february|march|april|may|june|july|august|september|october|november|december) (20\d\d)")
MON = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
FT = {"apoint": ("AP01", "AP02", "288a"), "psc": ("PSC",), "paid_charge": ("MR04", "MR05", "403a"), "capital_cut": ("SH19", "SH20", "SH03", "SH06"), "rename": ("CERTNM", "NM01"), "amended": ("AAMD",), "saved_strike": ("DISS40", "DISS16", "SOAS"),
      "fixed_mistake": ("RP04", "RP05", "RP02"), "secretary_left": ("TM02",), "director_left": ("TM01",), "moved": ("AD01",), "new_charge": ("MR01", "MR02", "395"), "shares": ("SH01",), "articles": ("MA", "RESOLUTIONS", "CC04"), "details": ("CH01", "CH03", "PSC04", "PSC05")}
_n = lambda v: float(v) if v is not None else np.nan

def cue_row(num, made_up, filed, filings, content, created=None):
    o = {}; mu, fd = D(made_up), D(filed)
    past = sorted(((D(f.get("date")), f) for f in filings if D(f.get("date")) and D(f.get("date")) <= fd and f.get("category") != "insolvency"), key=lambda x: x[0])
    accts, aa01 = accounts_list([f for _, f in past]); me = next((a for a in accts if a["made_up"] == mu and a["filed"] == fd), None)
    if me is None: return None
    ago = lambda d: (fd - d).days
    for k, codes in FT.items():
        ds = [d for d, f in past if (f.get("type") or "").startswith(codes)]
        o[f"h_{k}_6m"] = sum(ago(d) <= 183 for d in ds); o[f"h_{k}_24m"] = sum(ago(d) <= 731 for d in ds); o[f"h_{k}_since"] = min(120.0, ago(ds[-1]) / 30.4) if ds else np.nan
    ds = [d for d, _ in past]; before = [d for d in ds if d < fd]
    o["h_all_12m"] = sum(ago(d) <= 365 for d in ds); o["h_pace"] = o["h_all_12m"] / max(1.0, sum(365 < ago(d) <= 1096 for d in ds) / 2)
    o["h_quiet"] = ago(before[-1]) if before else np.nan; o["h_total"] = len(ds); o["h_paper"] = float(np.mean([bool(f.get("paper_filed")) for _, f in past[-12:]])) if past else np.nan
    # how close to the deadline this set and every earlier one was filed
    late = [(a["filed"] - due_date(a, accts, created, aa01)).days for a in accts if a["filed"] <= fd]; prev = [(a["filed"] - due_date(a, accts, created, aa01)).days for a in accts if a["made_up"] < mu]
    o["d_margin"] = (fd - due_date(me, accts, created, aa01)).days; o["d_prev_mean"] = float(np.mean(prev)) if prev else np.nan; o["d_prev_max"] = max(prev) if prev else np.nan
    o["d_late_share"] = float(np.mean([x > 0 for x in prev])) if prev else np.nan; o["d_vs_usual"] = o["d_margin"] - float(np.median(prev)) if prev else np.nan; o["d_last_day"] = int(-3 <= o["d_margin"] <= 0)
    o["d_weekend"] = int(fd.weekday() >= 5); o["d_yearend_month"] = mu.month
    cs = [(d, D((f.get("description_values") or {}).get("made_up_date"))) for d, f in past if f.get("type") in ("CS01", "AR01") and (f.get("description_values") or {}).get("made_up_date")]
    o["d_conf_wait"] = (cs[-1][0] - cs[-1][1]).days if cs and cs[-1][1] else np.nan; o["d_conf_age"] = ago(cs[-1][0]) if cs else np.nan
    if not content: return o
    doc = read_doc(content); bs = balance_sheet(doc, mu) if doc else None
    if not bs: return o
    F, d = doc["facts"], bs["date"]; pr = [x for x in sorted(F) if x and x < d and (D(d) - D(x)).days > 200]; f1, f0 = F.get(d, {}), F.get(pr[-1], {}) if pr else {}
    ta = (bs["fixed"] or 0) + (bs["current"] or 0); ta = ta if ta > 0 else np.nan
    for k, names in TAGS.items():
        a, b = next((f1[x] for x in names if x in f1), None), next((f0[x] for x in names if x in f0), None)
        o[f"m_{k}"] = _n(a) / ta if a is not None else np.nan; o[f"m_{k}_chg"] = (_n(a) - _n(b)) / ta if a is not None and b is not None else np.nan
    o["m_lines"] = len(f1); o["m_log_assets"] = math.log10(ta) if ta == ta else np.nan
    g = lambda k: _n(bs.get(k)); wc = g("current") - (g("cl") if bs["cl"] is not None else 0)
    o["m_cash_cl"] = g("cash") / g("cl") if bs["cash"] is not None and bs["cl"] else np.nan; o["m_fixed_share"] = (bs["fixed"] or 0) / ta
    o["m_quick_gap"] = ((bs["cash"] or 0) + (bs["debtors"] or 0) - (bs["cl"] or 0)) / ta; o["m_neg_wc"] = int(wc < 0); o["m_neg_eq"] = int((bs["equity"] or 0) < 0); o["m_reserve_gap"] = (g("reserve") - g("equity")) / ta if bs["reserve"] is not None and bs["equity"] is not None else np.nan
    bp = balance_sheet(doc, D(pr[-1])) if pr else None
    if bp:
        t0 = (bp["fixed"] or 0) + (bp["current"] or 0)
        for k in ("cash", "debtors", "stocks", "cl", "cd", "reserve", "fixed"):
            if bs.get(k) is not None and bp.get(k) is not None: o[f"m_d_{k}"] = (bs[k] - bp[k]) / ta
        o["m_flip_eq"] = int((bp["equity"] or 0) >= 0 > (bs["equity"] or 0)); o["m_flip_wc"] = int((bp["current"] or 0) - (bp["cl"] or 0) >= 0 > wc); o["m_shrunk"] = int(t0 > 0 and ta < .6 * t0)
        # Altman-type months of cover: how long the year's fall in reserves could go on
        if bs["reserve"] is not None and bp["reserve"] is not None: fall = bp["reserve"] - bs["reserve"]; o["m_years_left"] = float(np.clip((bs["equity"] or 0) / fall, -5, 20)) if fall > 0 else 20.0
    # round numbers: made-up looking accounts
    v = [abs(int(x)) for x in f1.values() if abs(x) >= 1000]; o["m_round"] = float(np.mean([x % 100 == 0 for x in v])) if len(v) >= 5 else np.nan
    try: text = re.sub(r"\s+", " ", " ".join(etree.fromstring(content, PARSER).itertext()).lower())
    except Exception: return o
    o["t_len"] = math.log10(max(10, len(text))); o["t_notes"] = len(re.findall(r"\bnotes? to the\b", text))
    for k, r in WRE.items(): o[k] = min(9, len(r.findall(text)))
    s = [dt.date(int(y), MON[m], min(28, int(dd))) for dd, m, y in APPROVED.findall(text)]; s = [x for x in s if mu <= x <= fd]
    o["t_sign_wait"] = (max(s) - mu).days if s else np.nan; o["t_post_wait"] = (fd - max(s)).days if s else np.nan
    return o

# ---------------------------------------------------------------- run over many companies from the saved downloads
_C = None
def _get(url, params=None, accept=None, raw=False):
    full = url if url.startswith("http") else API + url
    r = _C.execute("SELECT v FROM c WHERE k=?", (full + "?" + json.dumps(params or {}, sort_keys=True) + str(accept),)).fetchone()
    if r is None: return None
    b = r[0]; b = zlib.decompress(b[2:]) if isinstance(b, bytes) and b[:2] == b"Z:" else b
    if raw: return b or None
    x = json.loads(b); return None if isinstance(x, dict) and x.get("__404__") else x
def _open():
    global _C; _C = sqlite3.connect(f"file:{DB_LOCAL}?mode=ro", uri=True, timeout=60)
def _company(t):
    num, created, obs = t; out = []
    try:
        fl, start = [], 0
        while True:
            pg = _get(f"/company/{num}/filing-history", {"items_per_page": 100, "start_index": start})
            if not pg: break
            b = pg.get("items") or []; fl += b; start += len(b)
            if not b or start >= int(pg.get("total_count", 0) or 0) or start >= 500: break
        if not fl: return []
        A = accounts_list(fl)[0]
        for mu, fd in obs:
            a = next((x for x in A if x["made_up"].isoformat() == mu and x["filed"].isoformat() == fd), None); c = None
            if a:
                m = _get(a["meta"]); link = ((m or {}).get("links") or {}).get("document")
                if link: c = _get(link, accept="application/xhtml+xml", raw=True)
            o = cue_row(num, mu, fd, fl, c, D(created))
            if o: out.append({"company_number": num, "made_up": mu, "filed": fd, **o})
    except Exception as e: out.append({"company_number": num, "cue_error": f"{type(e).__name__}: {e}"[:120]})
    return out
def cues_for(d, workers=None):
    T = [(n, str(g["created"].iloc[0]), [(str(a)[:10], str(b)[:10]) for a, b in zip(g["made_up"], g["filed"])]) for n, g in d.groupby("company_number")]
    with _dbl: _db.commit()
    t0 = time.time(); out = []
    with mp.get_context("fork").Pool(workers or os.cpu_count(), initializer=_open) as p:
        for i, r in enumerate(p.imap_unordered(_company, T, chunksize=50), 1):
            out += r
            if i % 10000 == 0: print(f"clues: {i:,}/{len(T):,} companies, {(time.time() - t0) / 60:.0f} min", flush=True)
    return pd.DataFrame(out)

# ---------------------------------------------------------------- the directors' other companies, as they stood on the filing day
def director_cues(z, PEOPLE_, gazette):
    """From officers' appointments (collected for version 7's companies only; blank elsewhere) and dated Gazette insolvency notices. Nothing from a company's
    present status: a sister company counts as failed only if its first notice came before the accounts were filed."""
    first = {}
    if os.path.exists(gazette):
        q = pd.read_json(gazette, lines=True, dtype={"company_number": str})[["company_number", "published"]].dropna(); first = {k: str(v)[:10] for k, v in q.groupby("company_number")["published"].min().items()}
    rows = []
    for num, fd in zip(z["company_number"], z["filed"].astype(str).str[:10]):
        p = PEOPLE_.get(num) or {}; o = dict.fromkeys(("n_sisters", "n_sisters_now", "n_failed_before", "n_failed_3y", "n_failed_share", "n_dir_new", "n_dir_tenure"), np.nan); rows.append(o)
        if not p.get("apps_fetched"): continue
        on = [x for x in p.get("officers") or [] if str(x.get("on") or "9") <= fd and str(x.get("off") or "9") > fd]
        A = [a for x in on for a in x.get("apps") or [] if a.get("company_number") and a["company_number"] != num and str(a.get("on") or "9")[:10] <= fd]
        cos_ = {a["company_number"] for a in A}; bad = [c for c in cos_ if first.get(c, "9") < fd]; y3 = (D(fd) - dt.timedelta(days=1096)).isoformat(); yrs = [(D(fd) - D(x["on"])).days / 365.25 for x in on if D(x.get("on"))]
        o.update(n_sisters=len(cos_), n_sisters_now=len({a["company_number"] for a in A if str(a.get("off") or "9") > fd}), n_failed_before=len(bad), n_failed_3y=sum(first[c] >= y3 for c in bad), n_failed_share=len(bad) / len(cos_) if cos_ else 0.0,
                 n_dir_new=sum(t < 1 for t in yrs), n_dir_tenure=max(yrs) if yrs else np.nan)
    return pd.DataFrame(rows, index=z.index)

# ---------------------------------------------------------------- who the company borrows from (charges registered and public by the filing day)
LENDERS = {"bank": r"barclays|hsbc|lloyds|natwest|national westminster|royal bank of scotland|santander|bank of scotland|tsb|clydesdale|yorkshire bank|co-operative bank|allied irish|bank of ireland|handelsbanken|virgin money",
           "invoice": r"invoice|factor|bibby|commercial finance|receivables|gener8|skipton business|\bigf\b|pulse cashflow|sonovate|cashflow finance|ultimate finance|working capital",
           "quick": r"funding circle|iwoca|youlend|liberis|esme|just ?cash ?flow|nucleus|fleximize|thincats|assetz|reward (finance|capital)|boost capital|merchant money|ezbob|365 finance|capify|spotcap|growth street|marketinvoice|caple|fundingcircle|bridging|together commercial|swishfund|cubefunder",
           "asset": r"asset finance|leasing|close brothers|aldermore|shawbrook|lombard|paragon|hitachi|novuna|investec|metro bank|secure trust|hampshire trust|allica|oaknorth", "trustee": r"trustee|security agent|agency services"}
LRE = {k: re.compile(v) for k, v in LENDERS.items()}; FIRM = re.compile(r"\b(ltd|limited|plc|llp|lp|bank|finance|funding|capital|council|inc|corporation|society|trustees?|pension|fund|partners|holdings|group|services|company)\b")
def _lname(n): return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]|\b(ltd|limited|plc|the|uk|company|as .*trustee.*|and its .*)\b", " ", str(n).lower())).strip()
def lender_ref(z, PEOPLE_):
    """(lender, company, day filed, failed): what later rows may learn from, once those outcomes were known."""
    out = []
    for num, fd, lab in zip(z["company_number"], z["filed"].astype(str).str[:10], z["label"]):
        for n in {_lname(n) for c in (PEOPLE_.get(num) or {}).get("charges") or [] if D(c.get("created_on")) and charge_public(D(c["created_on"])).isoformat() <= fd for n in c.get("entitled") or []}: out.append((n, num, fd, int(lab)))
    return out
def lender_cues(z, PEOPLE_, ref):
    by = {}
    for n, num, fd, lab in ref: by.setdefault(n, []).append((fd, num, lab))
    for v in by.values(): v.sort()
    allr = sorted((fd, lab) for v in by.values() for fd, _, lab in v); days = [a for a, _ in allr]; cum = np.concatenate([[0], np.cumsum([b for _, b in allr])]); import bisect
    rows = []
    for num, fd in zip(z["company_number"], z["filed"].astype(str).str[:10]):
        o = {}; rows.append(o); p = PEOPLE_.get(num)
        if not p: continue
        C_ = [(D(c["created_on"]), [str(n).lower() for n in c.get("entitled") or []]) for c in p.get("charges") or [] if D(c.get("created_on")) and charge_public(D(c["created_on"])).isoformat() <= fd]
        names = [n for _, e in C_ for n in e]; f = D(fd)
        for k, r in LRE.items(): o[f"l_{k}"] = sum(bool(r.search(n)) for n in names)
        o["l_person"] = sum(not FIRM.search(n) for n in names); o["l_count"] = len(C_); o["l_12m"] = sum((f - a).days <= 365 for a, _ in C_); o["l_lenders"] = len({_lname(n) for n in names})
        firsts = {}
        for a, e in sorted(C_, key=lambda x: x[0]):
            for n in e: firsts.setdefault(_lname(n), a)
        o["l_new_lender_24m"] = sum((f - a).days <= 731 for a in firsts.values()); o["l_switch"] = int(len(firsts) > 1 and (f - max(firsts.values())).days <= 731)
        # how other companies with the same lenders did, using only outcomes already known a year before this filing
        cut = (f - dt.timedelta(days=367)).isoformat(); i = bisect.bisect_left(days, cut); base = (cum[i] + 1) / (i + 10); worst = []
        for n in firsts:
            v = [lab for a, c, lab in by.get(n, []) if a < cut and c != num]
            worst.append((sum(v) + 20 * base) / (len(v) + 20) / base)
        o["l_record"] = max(worst) if worst else np.nan; o["l_record_mean"] = float(np.mean(worst)) if worst else np.nan
    return pd.DataFrame(rows, index=z.index).reindex(columns=[f"l_{k}" for k in LRE] + ["l_person", "l_count", "l_12m", "l_lenders", "l_new_lender_24m", "l_switch", "l_record", "l_record_mean"]).astype(float)

# ---------------------------------------------------------------- failures spreading: a corporate owner that has failed, and how the company's own line of business is doing
GONE = {"2410", "2421", "2441", "2452"}; _SP = {}
def _oname(n): n = _lname(re.sub(r"\(.*?\)", " ", str(n))); return n if len(n) > 5 else ""
def spread_setup(gazette, sics=None):
    """Dated insolvency notices by company name, and per activity code by month: register size from the saved company lists."""
    _SP.clear(); _SP.update(first={}, days={}, size={}, code={})
    for p in glob.glob(f"{ROOT}/universe_*.csv"):
        for n, c in pd.read_csv(p, dtype=str)[["company_number", "sic"]].dropna().itertuples(index=False): _SP["code"][n] = c.split(",")[0]
    for n, c in (sics or {}).items():
        if c: _SP["code"].setdefault(n, c)
    if not os.path.exists(gazette): return
    q = pd.read_json(gazette, lines=True, dtype={"company_number": str, "code": str}); q = q[q["code"].isin(GONE)]; q["published"] = q["published"].astype(str).str[:10]
    for t, x in zip(q.get("title", []), q["published"]):
        k = _oname(t)
        if k and x < _SP["first"].get(k, "9"): _SP["first"][k] = x
    inlist = set()
    for p in glob.glob(f"{ROOT}/universe_*.csv"): inlist |= set(pd.read_csv(p, dtype=str)["company_number"].dropna())
    for n in inlist: c = _SP["code"].get(n); _SP["size"][c] = _SP["size"].get(c, 0) + 1
    for n, x in q.dropna(subset=["company_number"]).groupby("company_number")["published"].min().items():
        if n in inlist: _SP["days"].setdefault(_SP["code"].get(n), []).append(x)
    for v in _SP["days"].values(): v.sort()
def owners(filings, day):
    """Companies named as owner (PSC02) or corporate director (AP02) in filings made by that day, less those since removed: name -> day filed."""
    out = {}
    for x in sorted((x for x in filings if x.get("date") and str(x["date"])[:10] <= day), key=lambda x: str(x["date"])):
        v = x.get("description_values") or {}; t = x.get("type") or ""; k = _oname(v.get("psc_name") or v.get("officer_name") or "")
        if not k: continue
        if t in ("PSC02", "AP02"): out[k] = str(x["date"])[:10]
        elif t in ("PSC07", "TM01"): out.pop(k, None)
    return out
def _spread(t):
    num, obs = t; fl, start, out = [], 0, []
    try:
        while True:
            pg = _get(f"/company/{num}/filing-history", {"items_per_page": 100, "start_index": start})
            if not pg: break
            b = pg.get("items") or []; fl += b; start += len(b)
            if not b or start >= int(pg.get("total_count", 0) or 0) or start >= 500: break
    except Exception: fl = []
    c = _SP["code"].get(num); days, size = _SP["days"].get(c, []), _SP["size"].get(c, 0)
    for mu, fd in obs:
        o = {"company_number": num, "made_up": mu, "filed": fd}
        if fl:
            w = owners(fl, fd); y2 = (D(fd) - dt.timedelta(days=731)).isoformat()
            o.update(p_owner=len(w), p_owner_new=sum(a >= y2 for a in w.values()), p_owner_failed=sum(_SP["first"].get(k, "9") < fd for k in w))
        if size >= 200:
            y1, y0 = [(D(fd) - dt.timedelta(days=k)).isoformat() for k in (365, 730)]; b1, b0, be = bisect.bisect_left(days, y1), bisect.bisect_left(days, y0), bisect.bisect_left(days, fd)
            o.update(p_code_rate=(be - b1) / size * 1000, p_code_trend=(be - b1 + 5) / (b1 - b0 + 5))
        out.append(o)
    return out
SPREAD_COLS = ["p_owner", "p_owner_new", "p_owner_failed", "p_code_rate", "p_code_trend"]
def spread_cues(z, gazette, sics=None, workers=None):
    spread_setup(gazette, sics); K = [z["company_number"], z["made_up"].astype(str).str[:10], z["filed"].astype(str).str[:10]]
    T = [(n, list(zip(g["a"], g["b"]))) for n, g in pd.DataFrame({"n": K[0], "a": K[1], "b": K[2]}).groupby("n")]
    with _dbl: _db.commit()
    with mp.get_context("fork").Pool(workers or os.cpu_count(), initializer=_open) as p: out = [r for x in p.imap_unordered(_spread, T, chunksize=50) for r in x]
    m = pd.DataFrame(out).drop_duplicates(["company_number", "made_up", "filed"]).set_index(["company_number", "made_up", "filed"]).reindex(columns=SPREAD_COLS)
    r = m.reindex(pd.MultiIndex.from_arrays(K)); r.index = z.index; return r.astype(float)
def sics7(nums):
    """Activity code of version 7's companies (nothing else is read from the record)."""
    nums = set(nums); return {r["company_number"]: (r.get("sics") or [None])[0] for r in jsonl(f"{ROOT}/v7_records.jsonl") if r.get("company_number") in nums}
def people7():
    """Directors and charges; the first companies' directors' other companies were fetched later, into a second file."""
    return {r["company_number"]: r for f in ("v7_people", "v7_people_apps") for r in jsonl(f"{ROOT}/{f}.jsonl") if not r.get("error")}

# ---------------------------------------------------------------- the live score: what has happened since the accounts were filed, on any later day
STEPS = (0, 90, 180, 270, 365, 455, 545, 640)
def after_row(mu, fd, day, filings, created, petitions=()):
    """Clues known on `day` from everything filed after the accounts (fd) and by that day. None if newer accounts were already in."""
    m, f, t = D(mu), D(fd), D(day); past = [(D(x.get("date")), x) for x in filings if D(x.get("date")) and D(x["date"]) <= t and x.get("category") != "insolvency"]
    accts, aa01 = accounts_list([x for _, x in past])
    if any(a["made_up"] > m for a in accts): return None
    since = [(d, x) for d, x in past if d > f]; o = {"s_days": (t - f).days, "s_age": (t - m).days}
    for k, codes in FT.items():
        n = [d for d, x in since if (x.get("type") or "").startswith(codes)]; o[f"s_{k}"] = len(n)
    o["s_strike_off"] = sum((x.get("type") or "").startswith("GAZ1") for _, x in since); o["s_all"] = len(since); o["s_quiet"] = (t - max((d for d, _ in past), default=f)).days
    due = due_date({"made_up": add_months(m, 12), "filed": t}, accts, created, aa01); o["s_accounts_late"] = (t - due).days; o["s_accounts_overdue"] = int(t > due)
    cs = [D((x.get("description_values") or {}).get("made_up_date")) for _, x in past if x.get("type") in ("CS01", "AR01")]; cs = [c for c in cs if c]
    o["s_conf_late"] = (t - add_months(max(cs), 12)).days - 14 if cs else np.nan; o["s_conf_overdue"] = int(o["s_conf_late"] > 0) if cs else np.nan
    o["s_petition"] = sum(fd < q <= day for q in petitions)
    if _SP.get("first"): o["s_owner_failed"] = sum(_SP["first"].get(k, "9") <= day for k in owners([x for _, x in past], day))
    return o
def _after(t):
    num, created, obs, end, pet = t; out = []
    try:
        fl, start = [], 0
        while True:
            pg = _get(f"/company/{num}/filing-history", {"items_per_page": 100, "start_index": start})
            if not pg: break
            b = pg.get("items") or []; fl += b; start += len(b)
            if not b or start >= int(pg.get("total_count", 0) or 0) or start >= 500: break
        if not fl: return []
        # a company already closed or already in insolvency isn't there to be scored
        end = min([end] + [str(x["date"])[:10] for x in fl if x.get("date") and ((x.get("type") or "").startswith("GAZ2") or x.get("category") == "insolvency")])
        for mu, fd in obs:
            for k in STEPS:
                day = (D(fd) + dt.timedelta(days=k)).isoformat()
                if day >= end: break                                             # failed, closed, or the year after isn't over yet
                o = after_row(mu, fd, day, fl, D(created), pet)
                if o is None: break
                out.append({"company_number": num, "made_up": mu, "filed": fd, "day": day, **o})
    except Exception as e: out.append({"company_number": num, "cue_error": f"{type(e).__name__}: {e}"[:120]})
    return out
def live_rows(d, petitions, last_day, workers=None):
    """Every accounts row again on later days: day, clues since, and whether the company failed in the 12 months after that day."""
    T = []
    for n, g in d.groupby("company_number"):
        x = g.iloc[0]; ends = [last_day] + [str(x[c])[:10] for c in ("fail_date", "date_of_cessation") if c in g and str(x[c])[:4].isdigit()]
        T.append((n, str(x["created"]), [(str(a)[:10], str(b)[:10]) for a, b in zip(g["made_up"], g["filed"])], min(ends), tuple(petitions.get(n, ()))))
    with _dbl: _db.commit()
    out = []
    with mp.get_context("fork").Pool(workers or os.cpu_count(), initializer=_open) as p:
        for r in p.imap_unordered(_after, T, chunksize=50): out += r
    s = pd.DataFrame(out); s = s[s["day"].notna()]; fail = d.drop_duplicates("company_number").set_index("company_number")
    ok = fail["case_type"].isin(FAIL_CASE_TYPES); fd = fail["fail_date"].where(ok).to_dict()
    s["failed"] = [int(str(fd.get(n))[:4].isdigit() and (D(fd[n]) - D(day)).days <= 366) for n, day in zip(s["company_number"], s["day"])]; return s.reset_index(drop=True)
