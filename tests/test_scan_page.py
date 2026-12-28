"""Accounts that exist only as a scanned PDF: read, scored, refused, skipped, too big, in dollars, in a sector that isn't rated."""
from playwright.sync_api import sync_playwright
import json, os
PAGE = "file://" + os.path.abspath("check.html"); H = {"Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "X-Made-Up", "X-Made-Up": "2026-03-31"}
NOTE = "The latest accounts were filed as a PDF or on paper, without the tagged figures RunwayCheck reads, so the balance sheet can't be read automatically. Type the figures in from the accounts."
BS = {"fixed": 125430, "current": 316995, "stocks": 42100, "debtors": 210554, "cash": 64341, "credShort": 256670, "credLong": 45000, "provisions": 12666, "equity": 128089, "reserve": 127989, "prepaid": None, "cashPrior": 128130}
KIND = {"88888888": "Full", "99999999": "Full", "12121212": "Group", "13131313": "Full", "14141414": "Group", "15151515": "Group", "16161616": "Group"}
ELEC = {"13131313", "14141414", "15151515", "16161616"}   # filed electronically   # accounts types the big-company model was tested on
BIGBS = {"fixed": 9000000, "current": 6000000, "stocks": 2000000, "debtors": 3900000, "cash": 100000, "credShort": 11000000, "credLong": 3500000, "provisions": 0, "equity": 500000, "reserve": 400000, "cashPrior": 1500000}
DET = {"prior": {**BIGBS, "equity": 2900000}, "staff": None, "gc": 0, "pl": {"turnover": 21000000, "profit": -2300000}}
def look(n, sic):
    d = look0(n, sic)
    if n in ELEC:
        d["notes"] = []; d["balanceSheet"] = {**BIGBS, "currency": "GBP", "group": KIND[n] == "Group", "balanced": True} if n == "13131313" else {**BS, "currency": "GBP", "group": True, "balanced": True}; d["balanceSheet"].pop("prepaid", None)
        d["filing"]["v5"] = {"read": True, "prior": {"fixed": 9000000, "current": 6000000, "cl": 11000000, "debtors": 3900000, "equity": 2900000}, "turnover": 21000000, "profit": -2300000, "employees": 40, "employees_prior": 41, "delay_days": 234, "n_prev_accts": 5, "period_m": 12}
    return d
def look0(n, sic): return {"company": {"name": "SCAN CO LTD", "number": n, "status": "active", "sics": [sic]}, "balanceSheet": None, "notes": [NOTE], "history": [],
    "filing": {"madeUp": "2026-03-31", "filed": "2026-11-20", "incorporated": "2018-08-21", "kind": "full", "prevDaysLate": 0, "tm01": 0, "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "kindLabel": KIND.get(n)}}
def ok(**k): return {"ok": True, "balanceSheet": {**BS, **k.pop("bs", {})}, "currency": "GBP", "page": 5, "pages": 12, "text": "Balance sheet", **k}
CASES = {"11111111": ("43320", ok()), "22222222": ("43320", {"ok": False}), "33333333": ("43320", "never"), "44444444": ("43320", ok(bs={"fixed": 3e7, "equity": 30002659, "reserve": 30002559})),
         "55555555": ("43320", ok(currency="USD", bs={"fixed": 3e7})), "66666666": ("86210", "forbidden"), "77777777": ("47710", ok()),
         "88888888": ("25620", ok(bs=BIGBS, details=DET)), "99999999": ("68209", "forbidden"), "12121212": ("25620", ok(details=DET)),
         "13131313": ("25620", "forbidden"), "14141414": ("25620", ok(bs=BIGBS, details=DET)), "15151515": ("43320", ok(details=DET)), "16161616": ("25620", {"ok": False})}

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 800}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    asked = []
    pg.route("**/lookup?**", lambda r: (lambda n: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(look(n, CASES[n][0]))))(r.request.url.split("company=")[1][:8]))
    pg.route("**/accounts-pdf**", lambda r: (asked.append(r.request.url.split("company=")[1]), r.fulfill(status=200, headers=H, body="x")))
    pg.route("**/gazette/**", lambda r: r.fulfill(status=404, body="", headers=H))
    pg.goto(PAGE); pg.wait_for_timeout(300)
    def go(n):
        pg.evaluate("a => { window.RunwayPdf = { readPdf: () => a === 'never' ? new Promise(() => {}) : Promise.resolve(a) }; }", CASES[n][1])
        pg.fill("#cn", n); pg.click("#cnGo")
        if n == "33333333":
            pg.wait_for_selector("#scanSkip"); pg.wait_for_timeout(300); assert pg.is_visible("#scanStep") and not pg.is_visible("#tool"); pg.click("#scanSkip")
        pg.wait_for_function("!document.body.classList.contains('busy')"); pg.wait_for_timeout(300)
        return pg.inner_text("#band"), pg.inner_text("#score"), pg.inner_text("#cnMsg"), pg.inner_text("#src")
    band, score, msg, src = go("11111111"); assert "risk" in band and "Read from a scanned PDF (page 5 of 12)" in msg and "scanned PDF" in src and pg.input_value("#cash") == "64,341", (band, msg, src)
    band, score, msg, src = go("22222222"); assert band == "Waiting" and "isn't guessing" in msg and pg.input_value("#cash") == "", (band, msg)
    band, score, msg, src = go("33333333"); assert band == "Waiting" and "you skipped" in msg, (band, msg)
    band, score, msg, src = go("44444444"); assert band == "Not rated" and "Too big" in score and pg.input_value("#fixed") == "30,000,000", (band, score)
    band, score, msg, src = go("55555555"); assert band == "Check the figures" and "USD" in score, (band, score)
    band, score, msg, src = go("66666666"); assert band == "Not rated" and "66666666" not in asked, (band, asked)
    band, score, msg, src = go("77777777"); assert band == "Not rated" and pg.input_value("#cash") == "64,341" and "scanned PDF" in msg, (band, msg)
    # a big company in an industry the other models don't rate gets the big-company model; property and small ones in that industry don't
    band, score, msg, src = go("88888888"); assert band in ("Medium risk", "Higher risk") and "model for big companies" in score and "one big company" in score, (band, score, msg)
    t = pg.inner_text("#cards"); assert "Weak profit or a loss" in t and "Heavy debts" in t, t
    assert "Profit before tax / assets" in pg.inner_text("#ratios") or "Profit before tax / assets" in pg.text_content("#ratios"); assert "NaN" not in pg.text_content("body").split("const ")[0] and "undefined" not in pg.text_content("#tool")
    pg.fill("#current", "600,000"); pg.wait_for_timeout(200); assert "big companies" not in pg.inner_text("#score")   # edited figures: no longer the filed accounts
    band, score, msg, src = go("99999999"); assert band == "Not rated" and "99999999" not in asked, (band, asked)
    band, score, msg, src = go("12121212"); assert band == "Not rated" and "No score for this group" in score and "12121212" in asked, (band, score)   # too small a group
    # filed electronically: a big company is scored from those figures (the same score as from its PDF); a group's PDF is read for the whole group's
    # £4m to £7.5m: averaged with the small-company model where that covers the company, alone where it doesn't, and not used under £4m
    half = {k: v // 3 for k, v in BIGBS.items()}; CASES["18181818"] = ("43320", ok(bs=half, details=DET)); CASES["19191919"] = ("25620", ok(bs=half, details=DET)); CASES["20202020"] = ("25620", ok(bs={k: v // 4 for k, v in BIGBS.items()}, details=DET))
    for n in ("18181818", "19191919", "20202020"): KIND[n] = "Full"
    band, score, msg, src = go("18181818"); assert "averaged with its small-company model" in score and "risk" in band, (band, score)
    band, score, msg, src = go("19191919"); assert "model for big companies" in score and "averaged" not in score and "risk" in band, (band, score)
    band, score, msg, src = go("20202020"); assert band == "Not rated", (band, score)
    s88 = (go("88888888"), pg.inner_text("#bigScore"))[1]
    band, score, msg, src = go("13131313"); assert "model for big companies" in score and "13131313" not in asked and pg.inner_text("#bigScore") == s88, (band, score, s88)
    CASES["14141414"][1]["basis"] = "group"
    band, score, msg, src = go("14141414"); assert "model for big companies" in score and "14141414" in asked and pg.input_value("#fixed") == "9,000,000", (band, score)   # the whole group's page
    pg.evaluate("() => { const k = 'runway-scans-v15', s = JSON.parse(localStorage.getItem(k)); for (const x in s) if (x.startsWith('14141414')) delete s[x]; localStorage.setItem(k, JSON.stringify(s)); }"); CASES["14141414"][1]["basis"] = "company"
    band, score, msg, src = go("14141414"); assert band == "Not rated" and "No score for this group" in score, (band, score)   # the parent's own page is never enough
    for n in ("15151515", "16161616"):   # a small group, and one whose PDF can't be read
        band, score, msg, src = go(n); assert band == "Not rated" and "No score for this group" in score and n in asked, (n, band, score)
    go("15151515"); pg.fill("#current", "600,000"); pg.wait_for_timeout(200); assert pg.inner_text("#band") != "Not rated"   # a visitor can still try their own figures
    CASES["17171717"] = ("25620", {"ok": False}); KIND["17171717"] = "Full"
    band, score, msg, src = go("17171717"); assert band == "Not rated" and "couldn't be read" in score and "couldn't read" in msg, (band, score, msg)
    # Portfolio check reads PDFs too, and a company read before is not fetched again
    pg.evaluate("a => { window.RunwayPdf = { readPdf: () => Promise.resolve(a) }; }", CASES["11111111"][1]); before = asked.count("11111111")
    pg.evaluate("a => { window.RunwayPdf = { readPdf: () => Promise.resolve(a) }; }", CASES["11111111"][1]); pg.fill("#batchIn", "11111111, 44444444, 88888888"); pg.click("#batchGo"); pg.wait_for_function("document.querySelectorAll('#batchTbl tbody tr').length === 3 && !document.getElementById('batchGo').disabled", timeout=30000)
    t = pg.inner_text("#batchTbl"); assert "Medium" in t or "Low" in t or "High" in t, t; assert "too big" in t and ("Weak profit" in t or "Heavy debts" in t or "Little cash" in t or "Cash fell" in t or "Accounts took" in t) and asked.count("11111111") == before, (t, asked)
    # a big company read ahead of time: its score comes up without its PDF being read, unless it has filed newer accounts since; and why banks, property and holding companies have none
    pg.close(); pg = b.new_page(viewport={"width": 1280, "height": 800}); pg.on("pageerror", lambda e: errs.append(str(e)))
    V = {"v5": None, "big": {"group": False, "prior": None, "turnover": None, "profit": None}, "bs": {**{k: v for k, v in BIGBS.items() if k != "prepaid"}, "currency": "GBP", "group": False}, "basis": "company", "gc": 0, "page": 21, "pages": 90, "how": "helper"}
    ready = {"81818181": {"madeUp": "2026-03-31", "filed": "2026-11-20", "v": V}, "91919191": {"madeUp": "2025-03-31", "filed": "2025-11-20", "v": V}}
    pg.add_init_script("const f0 = window.fetch; window.fetch = (u, o) => String(u).includes('ready.json') ? Promise.resolve(new Response(%s)) : f0(u, o);" % json.dumps(json.dumps(ready)))
    pg.route("**/lookup?**", lambda r: (lambda n: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(look(n, CASES[n][0]))))(r.request.url.split("company=")[1][:8]))
    pg.route("**/accounts-pdf**", lambda r: (asked.append(r.request.url.split("company=")[1]), r.fulfill(status=200, headers=H, body="x"))); pg.route("**/gazette/**", lambda r: r.fulfill(status=404, body="", headers=H)); pg.goto(PAGE); pg.wait_for_timeout(300)
    for n in ("81818181", "91919191"): CASES[n] = ("25620", {"ok": False}); KIND[n] = "Full"
    band, score, msg, src = go("81818181"); assert "model for big companies" in score and "81818181" not in asked and "by an AI helper" in msg and "risk" in band, ("model for big companies" in score, asked, "by an AI helper" in msg)
    band, score, msg, src = go("91919191"); assert band == "Not rated" and "91919191" in asked, (band, msg)   # newer accounts: read afresh
    for n, sic, words in (("70202020", "64191", "Banks, insurers"), ("71212121", "68209", "Property companies"), ("72222223", "64209", "holding companies")):
        for kind in ("Full", "Group"):
            CASES[n] = (sic, "forbidden"); KIND[n] = kind; band, score, msg, src = go(n); assert band == "Not rated" and words in score and n not in asked, (n, band, score, msg)
    assert not errs, errs
    print("scanned accounts: read, refused, skipped, too big, dollars, unrated sector, retail and big companies all behave")
