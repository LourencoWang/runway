# Runway v7: new clues from the filing history and the accounts document, as they stood on the filing day. No API calls: reads the saved downloads.
# Needs v4's functions and v5/phase1_inputs.py. cue_row(num, made_up, filed, filings, content, meta) is pure, so it can be tested and copied to the website.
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
