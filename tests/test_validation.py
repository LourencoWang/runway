"""Regression tests for the reviewer's cases: the rating, band, explanation and warnings are checked together.
Run from the repo root: python3 tests/test_validation.py"""
from playwright.sync_api import sync_playwright
import json, os

def co(num, name, status, madeUp, bs):
    return {"company": {"name": name, "number": num, "status": status, "sics": ["62012"], "sh01Dates": []},
            "filing": {"madeUp": madeUp, "filed": madeUp[:4] + "-09-30" if madeUp[5:7] < "07" else str(int(madeUp[:4]) + 1) + "-03-30",
                       "incorporated": "2016-01-01", "kind": "small", "prevDaysLate": 0, "tm01": 0, "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0},
            "balanceSheet": bs, "notes": [], "history": []}
OK_BS = {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 20000, "credLong": 0, "provisions": None, "equity": 31000, "reserve": -5000, "cashPrior": 60000}
LOOKUPS = {
    "11111111": co("11111111", "FINE CO LTD", "active", "2026-03-31", OK_BS),
    "22222222": co("22222222", "OLD ACCOUNTS LTD", "active", "2023-03-31", OK_BS),
    "33333333": co("33333333", "WOUND UP LTD", "liquidation", "2025-12-31", OK_BS),
    "44444444": co("44444444", "BAD READ LTD", "active", "2026-03-31", dict(OK_BS, cash=90000)),
}
LOOKUPS["06759752"] = co("06759752", "FEED IT BACK LIMITED", "administration", "2023-11-30", {"fixed": 5418, "current": 340071, "stocks": None, "debtors": 63634, "cash": 276437,
    "credShort": 3504756, "credLong": 287749, "provisions": None, "equity": -3447016, "reserve": None, "cashPrior": 65964, "balanced": True})   # the demo looks it up live
GAPPY = co("55555555", "GAPPY LTD", "active", "2025-01-31", OK_BS)
GAPPY["history"] = [{"filing": dict(GAPPY["filing"], madeUp="2024-01-31", filed="2024-07-30"), "balanceSheet": OK_BS},
                    {"filing": dict(GAPPY["filing"], madeUp="2022-03-31", filed="2022-11-30"), "balanceSheet": OK_BS}]
LOOKUPS["55555555"] = GAPPY
FIELDS = ["fixed", "current", "stocks", "debtors", "cash", "credShort", "credLong", "provisions", "equity", "reserve", "cashPrior"]
fails = []
def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond: fails.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    HELD = []   # lookups for SLOW numbers wait here until the test releases them
    SLOW = {"03659980": co("03659980", "COMPLEAT SOFTWARE LIMITED", "active", "2026-03-31", dict(OK_BS, fixed=4791)),
            "10603314": co("10603314", "CODEBASE SOFTWARE LIMITED", "active", "2026-03-31", dict(OK_BS, current=53506))}
    def route(r):
        n = r.request.url.split("company=")[1].split("&")[0]
        if n in SLOW: HELD.append((r, n)); return
        r.fulfill(status=200, content_type="application/json", body=json.dumps(LOOKUPS[n]), headers={"Access-Control-Allow-Origin": "*"})
    pg.route("**/lookup?**", route)
    pg.goto("file://" + os.path.abspath("check.html")); pg.wait_for_timeout(500)

    def enter(vals, madeUp="", filed=""):
        pg.click('[data-p="clear"]')
        pg.evaluate("v => { for (const [k, x] of Object.entries(v)) document.getElementById(k).value = x; document.getElementById('f').dispatchEvent(new Event('input', { bubbles: true })); }", vals)
        if madeUp: pg.fill("#madeUp", madeUp)
        if filed: pg.fill("#filed", filed)
        pg.wait_for_timeout(150)
        return pg.inner_text("#band"), pg.text_content("#score"), pg.inner_text("#cards"), pg.is_visible("#duty")

    base = {"fixed": "10,000", "current": "20,000", "credShort": "5,000", "credLong": "0", "equity": "25,000"}
    # 1. cash above, equal to and below current assets
    band, score, cards, duty = enter(dict(base, cash="50,000"))
    check("Check the figures" in band and "Low" not in band and "more than current assets" in score and not duty, f"cash > current withholds the rating ({band!r})")
    band, *_ = enter(dict(base, cash="20,000")); check("risk" in band, f"cash = current is rated ({band!r})")
    band, *_ = enter(dict(base, cash="5,000")); check("risk" in band, f"cash < current is rated ({band!r})")
    # 2. all-zero balance sheet
    band, score, cards, duty = enter({k: "0" for k in ["fixed", "current", "cash", "credShort", "credLong", "equity"]})
    check("Check the figures" in band and "isn't enough financial information" in score and not duty and "bridge" not in cards.lower(), f"all-zero accounts: no rating, no insolvency advice ({band!r}, duty={duty})")
    # 3. trading company with zero cash and debts, no earlier cash figure: rated, but no runway advice
    band, score, cards, duty = enter({"fixed": "5,000", "current": "30,000", "debtors": "30,000", "cash": "0", "credShort": "40,000", "credLong": "0", "equity": "(5,000)"})
    check("risk" in band and "Short cash runway" not in cards and "can't tell whether the company has been burning cash" in cards, f"zero cash without evidence of burn: no runway card ({band!r})")
    # ...and with an earlier positive cash figure it is a burn: runway card shown
    band, score, cards, duty = enter({"fixed": "5,000", "current": "30,000", "debtors": "30,000", "cash": "0", "cashPrior": "80,000", "credShort": "40,000", "credLong": "0", "equity": "(5,000)"})
    check("Short cash runway" in cards, "zero cash after a fall from £80,000: runway card shown")
    # 4. impossible dates
    band, score, *_ = enter(dict(base, cash="5,000"), madeUp="2030-12-31", filed="2020-01-01")
    check("Check the figures" in band and "filing date is before" in score, f"filed before the balance sheet date withholds the rating ({band!r})")
    band, *_ = enter(dict(base, cash="5,000"), madeUp="2024-12-31", filed="2025-08-01"); check("risk" in band, "fixing the dates brings the rating back")
    # 5. £1m equity against £25k of net assets
    band, score, *_ = enter(dict(base, equity="1,000,000"))
    check("Check the figures" in band and "doesn't add up" in score, f"grossly unbalanced sheet withholds the rating ({band!r})")
    # 6. a mismatch over 2% withholds the rating (a misread figure could move the score); within 2% (here £1,000 of
    #    £30,000 of assets, under the £1,000 floor) it is rated
    band, score, cards, _ = enter(dict(base, equity="23,000"))
    check("Check the figures" in band and "doesn't add up" in score, f"mismatch over 2% withholds the rating ({band!r})")
    band, score, cards, _ = enter(dict(base, equity="24,000"))
    check("risk" in band, f"mismatch within tolerance is rated ({band!r})")
    # 6b. the retest's sequence: reversed dates, then Clear, then a fresh balance sheet (repeated, with and without pauses,
    #     and with a half-typed date left in a box), must leave no date warning and give a rating
    seq_ok = True
    for rep in range(12):
        enter(dict(base, cash="5,000"), madeUp="2030-12-31", filed="2020-01-01")
        if rep % 3 == 2:
            pg.click("#madeUp"); pg.keyboard.type("3112")   # leaves an unfinished date in the box
        pg.click('[data-p="clear"]')
        if rep % 2: pg.wait_for_timeout(200)
        for k, v in {"fixed": "200,000", "current": "300,000", "cash": "100,000", "credShort": "80,000", "credLong": "0", "equity": "420,000"}.items(): pg.fill("#" + k, v)
        pg.wait_for_timeout(120)
        st = (pg.input_value("#madeUp"), pg.input_value("#filed"), pg.evaluate("document.getElementById('madeUp').validity.badInput"),
              pg.inner_text("#band"), pg.inner_text("#check"), pg.text_content("#score"))
        if st[0] or st[1] or st[2] or "risk" not in st[3] or "before the balance sheet" in st[4] + st[5]: seq_ok = False; print("   sequence failed:", rep, st)
    check(seq_ok, "reversed dates, Clear, fresh figures (12 repeats): dates cleared, no date warning, rating shown")
    # 6c. a half-typed date is pointed out, not silently ignored
    pg.click('[data-p="clear"]'); pg.click("#madeUp"); pg.keyboard.type("3112"); pg.click("#fixed"); pg.wait_for_timeout(100)
    check("balance sheet date isn't complete" in pg.inner_text("#check"), "half-typed balance sheet date is flagged")
    pg.click('[data-p="clear"]'); pg.wait_for_timeout(100)
    check("isn't complete" not in pg.inner_text("#check"), "Clear removes the half-typed date message")
    # 6d. the third review: how a number is typed must not change the answer silently
    cash_base = {"fixed": "10,000", "current": "20,000", "credShort": "5,000", "credLong": "0", "equity": "25,000", "cashPrior": "24000"}
    for typed in ["12,000.00", "12000", "£12,000", "12,000"]:
        band, score, cards, _ = enter(dict(cash_base, cash=typed))
        check("about 12 months" in cards and "Short cash runway" in cards, f"cash typed as {typed!r}: 12-month runway warning shown")
    for typed in ["12.000,00", "12k", "oops", "1,2000", "12.000"]:
        band, score, cards, _ = enter(dict(cash_base, cash=typed))
        check("Check the figures" in band and "cash at bank" in score and "Nothing stands out" not in cards and "runway" not in cards.lower(),
              f"cash typed as {typed!r}: no rating, the box is named, no runway or 'nothing stands out' text")
    pg.click('[data-p="clear"]'); pg.fill("#cash", "12000"); pg.click("#fixed"); pg.wait_for_timeout(100)
    check(pg.input_value("#cash") == "12,000", "leaving a box shows the amount Runway understood (12000 -> 12,000)")
    # dates that can't be right
    band, score, *_ = enter(dict(base, cash="5,000"), madeUp="2024-12-31", filed="2025-04-01")
    pg.fill("#incorporated", "2026-01-01"); pg.wait_for_timeout(120)
    check("Check the figures" in pg.inner_text("#band") and "incorporated after its balance sheet date" in pg.text_content("#score"), "incorporated after the balance sheet date: no rating")
    band, score, *_ = enter(dict(base, cash="5,000"), madeUp="2030-12-31", filed="2031-04-01")
    check("Check the figures" in band and "in the future" in score, "future dates: no rating")
    # filing counts must be whole numbers
    pg.click('[data-p="seed"]') if pg.query_selector('[data-p="seed"]') else None
    pg.evaluate("document.getElementById('counts').open = true"); pg.fill("#tm01", "0.5"); pg.wait_for_timeout(120)
    check("Check the figures" in pg.inner_text("#band") and "whole number" in pg.text_content("#score"), "0.5 directors leaving: no rating")
    pg.fill("#tm01", "1"); pg.wait_for_timeout(120); check("risk" in pg.inner_text("#band"), "a whole number restores the rating")
    # 6e. the fourth review
    for typed in ["-5,000", "(5,000)"]:
        band, score, cards, _ = enter({"fixed": "0", "current": "20,000", "cash": "15,000", "credShort": typed, "credLong": "0", "equity": "25,000"})
        check("Check the figures" in band and "positive number" in score and "Nothing stands out" not in cards, f"short-term creditors {typed}: no rating, asks for a positive amount owed")
    band, score, cards, _ = enter({"fixed": "0", "current": "20,000", "cash": "-15,000", "credShort": "5,000", "credLong": "0", "equity": "15,000"})
    check("Check the figures" in band and "overdrawn" in score and "no cash at bank" not in cards.lower(), "negative cash: no rating, explains overdrafts")
    pg.select_option("#goingConcern", "yes"); pg.click('[data-p="clear"]'); pg.wait_for_timeout(100)
    check(pg.input_value("#goingConcern") == "unknown", "Clear resets the going-concern answer to Not disclosed")
    pg.fill("#cn", "55555555"); pg.click("#cnGo"); pg.wait_for_timeout(900)
    tn = pg.inner_text("#trendNote")
    check("between 31 Mar 2022 and 31 Jan 2024" in tn and "31 Jan 2025" not in tn.split("between")[-1], f"gap notice names the right interval: {tn!r}")
    # 6f. the fifth review: a slow lookup must not undo a newer action
    def release():
        for r, n in HELD: r.fulfill(status=200, content_type="application/json", body=json.dumps(SLOW[n]), headers={"Access-Control-Allow-Origin": "*"})
        HELD.clear(); pg.wait_for_timeout(400)
    # While a lookup runs, only the loading ring shows, so the form can't be reached by hand; the actions below are
    # sent straight to the page to prove the race logic still holds if anything does trigger them mid-lookup.
    def typed(k, v): pg.evaluate("([k, v]) => { const e = document.getElementById(k); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", [k, v])
    pg.fill("#cn", "03659980"); pg.click("#cnGo"); pg.wait_for_timeout(200)
    check(pg.is_visible(".loader") and not pg.is_visible("#tool") and not pg.is_visible("#coName"), "mid-lookup: only the loading ring shows, never the previous result")
    pg.dispatch_event('[data-p="clear"]', "click"); typed("fixed", "12,345"); pg.wait_for_timeout(100)
    release()
    check(pg.input_value("#fixed") == "12,345" and "COMPLEAT" not in pg.inner_text("body").upper(), f"Clear then typing survives a late lookup (fixed={pg.input_value('#fixed')!r})")
    pg.fill("#cn", "10603314"); pg.click("#cnGo"); pg.wait_for_timeout(200)
    pg.dispatch_event('[data-p="seed"]', "click"); pg.wait_for_timeout(100); seed_band = pg.inner_text("#band")
    release()
    check(pg.input_value("#current") == "1,840,000" and "CODEBASE" not in pg.inner_text("body").upper() and pg.inner_text("#band") == seed_band, "an example chosen mid-lookup survives the late reply")
    pg.fill("#cn", "10603314"); pg.click("#cnGo"); pg.wait_for_timeout(200)
    pg.click("button.demo[data-demo]"); pg.wait_for_timeout(100)
    release()
    check(pg.input_value("#current") == "340,071" and "Feed It Back" in pg.inner_text("#cnMsg"), "the demo chosen mid-lookup survives the late reply")
    pg.fill("#cn", "03659980"); pg.click("#cnGo"); pg.wait_for_timeout(200)
    typed("debtors", "7,000"); pg.wait_for_timeout(100)
    msg = pg.inner_text("#cnMsg"); release()
    check("Lookup stopped" in msg and pg.input_value("#debtors") == "7,000" and pg.input_value("#fixed") != "4,791" and not pg.is_disabled("#cnGo"), "typing a figure mid-lookup stops it")
    pg.fill("#cn", "03659980"); pg.click("#cnGo"); pg.wait_for_timeout(100); release()
    check(pg.input_value("#fixed") == "4,791", "a lookup left alone still fills the form")
    # 6g. first accounts: no yearly burn from a previous-year cash figure
    one = {"fixed": "0", "current": "12,000", "cash": "12,000", "credShort": "2,000", "credLong": "0", "equity": "10,000"}
    def first(extra):
        pg.click('[data-p="clear"]')
        for k, v in dict(one, **extra).items(): pg.fill("#" + k, v)
        pg.fill("#incorporated", "2024-12-01"); pg.fill("#madeUp", "2024-12-31"); pg.fill("#filed", "2025-04-01"); pg.wait_for_timeout(150)
        return pg.text_content("#score"), pg.inner_text("#cards")
    s1, c1 = first({"cashPrior": "24,000"}); s0, c0 = first({})
    check("first accounts" in c1 and "bridge" not in c1.lower() and "Short cash runway" not in c1 and "months" not in c1.split("first accounts")[0], "30-day-old company: previous-year cash ignored, no runway advice")
    check(s1.split("Score ")[1][:4] == s0.split("Score ")[1][:4], f"30-day-old company scores the same with or without previous-year cash ({s1.split('Score ')[1][:4]} vs {s0.split('Score ')[1][:4]})")
    # 6h. audit fixes (9 Dec 2026): dated cash estimate, prediction window, first-accounts deadline, funded-startup note
    def case(vals):
        pg.click('[data-p="clear"]')
        pg.evaluate("v => { for (const [k, x] of Object.entries(v)) document.getElementById(k).value = x; document.getElementById('f').dispatchEvent(new Event('input', { bubbles: true })); }", vals)
        pg.wait_for_timeout(150)
        return pg.text_content("#score") + " " + pg.inner_text("#win"), pg.inner_text("#cards"), pg.inner_text("#hzn")
    bs = {"fixed": "20,000", "current": "400,000", "credShort": "150,000", "credLong": "0", "equity": "270,000", "cash": "200,000"}
    s, c, h = case(dict(bs, cashPrior="600,000", incorporated="2018-03-01", madeUp="2024-12-31", filed="2025-06-01"))
    check("in the year to 31 Dec 2024" in c and "run out around Jun 2025" in c and "newer financial information is needed" in c and "probably raised" not in c and "rough guide" in c, "cash estimate is dated, says when it runs out and that it is a rough guide")
    check("from 31 Dec 2024" in c, "cash card title is dated")
    check("12 months to 1 Jun 2026" in s and "scored year has ended" in s and h.startswith("period ended"), "the scored window is shown as dates, and says it has ended")
    s, c, h = case(dict(bs, incorporated="2023-01-10", madeUp="2023-03-31", filed="2024-10-05"))
    check("days after their deadline of 31 Dec 2023" in c, "short first period: normal 9-month deadline (Companies House rule)")
    s, c, h = case(dict(bs, incorporated="2023-01-10", madeUp="2024-06-30", filed="2025-08-20"))
    check("314 days after their deadline of 10 Oct 2024" in c, "long first period: due 21 months after incorporation, so later than the 9-month rule suggests")
    s, c, h = case({"fixed": "3,000", "current": "6,000", "credShort": "159,000", "credLong": "0", "equity": "-150,000", "cash": "3,500", "cashPrior": "9,000", "sh01": "3", "incorporated": "2021-05-01", "madeUp": "2025-12-31", "filed": "2026-08-20"})
    check("issued new shares 3 times" in c and "below £10,000" in c, "funded-startup note and small-company applicability note show")
    # 6i. financial health and evidence quality panels
    pg.click('[data-p="burn"]'); pg.wait_for_timeout(150)
    hl, ev = pg.inner_text("#health"), pg.inner_text("#evid")
    check(hl.startswith("Weak") and "separate from failure risk" in hl and "0.85x" in hl, "health panel: cash-strapped example is Weak, labelled separate from risk")
    check("Prediction expired" not in ev and "Made-up example" in ev and "not been independently verified" in ev, f"evidence panel: the example's dates stay recent, so it is not expired ({pg.input_value('#filed')})")
    pg.evaluate("v => { for (const [k, x] of Object.entries(v)) document.getElementById(k).value = x; document.getElementById('f').dispatchEvent(new Event('input', { bubbles: true })); }",
                {"incorporated": "2018-03-12", "madeUp": "2023-12-31", "filed": "2024-11-14"}); pg.wait_for_timeout(150)
    ev = pg.inner_text("#evid")
    check("Prediction expired" in ev and "Limited" in ev and "not been independently verified" in ev, "evidence panel: expiry shown as its own status, evidence rated Limited with its reasons")
    pg.click('[data-p="burn"]'); pg.wait_for_timeout(150)
    s_, c_, h_ = case({"fixed": "0", "current": "100,000", "credShort": "0", "credLong": "0", "equity": "100,000", "cash": "50", "cashPrior": "100", "incorporated": "2021-05-01", "madeUp": "2025-12-31", "filed": "2026-08-20"})
    hl = pg.inner_text("#health")
    check("None reported" in hl and "Strong" not in hl.split("Liquidity")[1].split("Capital")[0], "health: no short-term debt is 'None reported', not Strong")
    check("Little change" in hl and "Falling fast" not in hl, "health: £100 to £50 cash is little change, not falling fast")
    # 7. the two examples and an empty form still behave
    pg.click('[data-p="burn"]'); pg.wait_for_timeout(150); check("High" in pg.inner_text("#band"), "cash-strapped example is still High")
    pg.click('[data-p="clear"]'); pg.wait_for_timeout(150); check("Waiting" in pg.inner_text("#band"), "empty form shows Waiting")
    # 8. lookup, then a manual edit keeps the attribution
    pg.fill("#cn", "11111111"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    check("risk" in pg.inner_text("#band"), "tagged lookup is rated")
    check("Companies House" in pg.inner_text("#evid"), "evidence panel: a lookup is sourced from Companies House")
    pg.fill("#debtors", "9,000"); pg.wait_for_timeout(150)
    check("edited by you" in pg.inner_text("body"), "manual edit after a lookup is attributed")
    # 9. portfolio rows carry the same checks and the warnings
    pg.evaluate("document.getElementById('batch').open = true")
    pg.fill("#batchIn", "11111111, 22222222, 33333333, 44444444"); pg.evaluate("window.setTimeout = ((st) => (f, ms) => st(f, Math.min(ms, 50)))(window.setTimeout)")
    pg.click("#batchGo"); pg.wait_for_function("document.getElementById('batchMsg').textContent.startsWith('Done')", timeout=20000)
    rows = {r.split("\t")[0].split("\n")[0]: r for r in pg.inner_text("#batchTbl tbody").split("\n\n")} if False else pg.inner_text("#batchTbl tbody")
    check("accounts over 18 months old" in rows, "portfolio: stale accounts flagged in the row")
    check("historical score: the company is now in liquidation" in rows, "portfolio: insolvent company's score labelled historical")
    check("don't add up" in rows, "portfolio: impossible figures get no score")
    check(pg.inner_text("#batchMsg").startswith("Done: 3 of 4 scored"), "portfolio: 3 of 4 scored")
    check(not errs, f"no page errors {errs}")
    b.close()
print("PASS" if not fails else f"{len(fails)} FAILED")
