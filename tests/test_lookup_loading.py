"""While a lookup runs, the page shows only the loading ring: never the company looked at before.

A held-back (slow) lookup is answered by hand, so the loading state can be checked while it is pending.
"""
from playwright.sync_api import sync_playwright
import json, os

def co(name, number):
    return {"company": {"name": name, "number": number, "status": "active", "sics": ["62012"]},
            "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2017-08-21", "kind": "full", "prevDaysLate": 0,
                       "tm01": 0, "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0},
            "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 20000,
                             "credLong": 0, "provisions": None, "equity": 31000, "reserve": -5000, "cashPrior": 60000},
            "notes": [], "history": []}

OLD, NEW = co("OLD CO LTD", "11111111"), co("NEW CO LTD", "22222222")
PAGE = "file://" + os.path.abspath("check.html")
H = {"Access-Control-Allow-Origin": "*"}

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    held = []
    def route(r):
        u = r.request.url
        if "22222222" in u or "search?" in u: held.append(r); return   # answered later, by hand
        r.fulfill(status=200, content_type="application/json", body=json.dumps(OLD), headers=H)
    pg.route("**/lookup?**", route); pg.route("**/search?**", route)
    pg.route("**/gazette/**", lambda r: r.fulfill(status=404, body="", headers=H))

    # 1. look up the old company so it is saved in this browser
    pg.goto(PAGE); pg.wait_for_timeout(400)
    pg.fill("#cn", "11111111"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    assert "OLD CO" in pg.inner_text("#coName"), "setup failed"

    # 2. type a new number: while it loads, only the ring and the message show
    pg.fill("#cn", "22222222"); pg.click("#cnGo"); pg.wait_for_timeout(400)
    assert held, "lookup was not held"
    vis = lambda sel: pg.is_visible(sel)
    print("typed lookup, pending: loader", vis(".loader"), "| old name visible", vis("#coName"), "| msg", pg.inner_text("#cnMsg"))
    assert vis(".loader") and not vis("#coName") and not vis("#tool"), "FAIL: old company shown while loading"
    assert "22222222" in pg.inner_text("#cnMsg")
    held.pop().fulfill(status=200, content_type="application/json", body=json.dumps(NEW), headers=H); pg.wait_for_timeout(800)
    assert not vis(".loader") and "NEW CO" in pg.inner_text("#coName"), "FAIL: new company not shown after loading"

    # 3. a shared link opened in a browser that last saw another company
    pg.fill("#cn", "11111111"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    pg.goto(PAGE + "?company=22222222"); pg.wait_for_timeout(400)
    print("shared link, pending: loader", vis(".loader"), "| old name visible", vis("#coName"))
    assert vis(".loader") and not vis("#coName"), "FAIL: shared link showed the old company"
    held.pop().abort(); pg.wait_for_timeout(600)   # the lookup fails
    name = pg.inner_text("#coName")
    print("shared link, failed lookup shows:", name)
    assert "OLD CO" not in name and not vis(".loader"), "FAIL: failed shared link fell back to the old company"

    # 4. a name search shows the ring too
    pg.fill("#cn", "new co"); pg.click("#cnGo"); pg.wait_for_timeout(400)
    assert vis(".loader") and 'new co' in pg.inner_text("#cnMsg"), "FAIL: no loader for a name search"
    held.pop().fulfill(status=200, content_type="application/json", body=json.dumps({"items": [{"name": "NEW CO LTD", "number": "22222222", "status": "active"}]}), headers=H)
    pg.wait_for_timeout(500)
    assert not vis(".loader") and "NEW CO LTD" in pg.inner_text("#cnMsg")
    print("name search with a list: old company visible", vis("#coName"), "| dashboard visible", vis("#tool"))
    assert not vis("#coName") and not vis("#tool"), "FAIL: the company from before shows under the 'Which one?' list"
    pg.screenshot(path="/tmp/after_search.png")
    pg.click(".pick"); pg.wait_for_timeout(300)
    held.pop().fulfill(status=200, content_type="application/json", body=json.dumps(NEW), headers=H); pg.wait_for_timeout(800)
    assert vis("#coName") and "NEW CO" in pg.inner_text("#coName"), "FAIL: picked company not shown"

    # 5. accounts that couldn't be read: no "Scored on" in the timing box, since there is no score
    blank = co("BLANK LTD", "33333333"); blank["balanceSheet"] = None
    pg.unroute("**/lookup?**"); pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(blank), headers=H))
    pg.fill("#cn", "33333333"); pg.click("#cnGo"); pg.wait_for_timeout(900)
    win = pg.inner_text("#win")
    print("unreadable accounts, band:", pg.inner_text("#band"), "| timing box:", win.replace(chr(10), " ")[:120])
    assert pg.inner_text("#band") == "Waiting" and "Scored on" not in win and "Latest accounts filed" in win, "FAIL: timing box says scored with no score"
    print("errors:", errs); assert not errs
    print("PASS")
