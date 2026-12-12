# Runway v5: the phase 1 inputs, read from one set of accounts and its filing history (no evaluation here).
# Needs v4's functions (exec runway_v4.py first). Used by v5/phase1.py (evaluation) and v5/collect.py (collection).
import os, re, json, math, datetime as dt, numpy as np, pandas as pd
from lxml import etree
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

