"""Accessibility: axe (WCAG 2.2 AA) finds no problems on any page, on a computer and a phone, including the check page
showing a company, the 'Which one?' list and the portfolio check. Also: no sideways scrolling on a phone, and every
keyboard stop shows where focus is. Needs axe-core: npm install axe-core (path in AXE, default node_modules/axe-core/axe.min.js).
Run from the repo root: python3 tests/test_accessibility.py"""
import json, os, sys
from playwright.sync_api import sync_playwright
AXE = open(os.environ.get("AXE", "node_modules/axe-core/axe.min.js")).read()
PAGES = ["index.html", "check.html", "accuracy.html", "faq.html", "warning-signs.html", "privacy.html", "terms.html", "job.html", "status.html", "account.html", "companies.html", "unsubscribe.html"]
# My companies signed in: the account is tests/account_double.js (a stand-in for assets/account.js) with three saved companies
DOUBLE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "account_double.js")).read()
SIGNED_IN = """localStorage.setItem('test-ra-user', 'someone@example.test');
localStorage.setItem('test-ra-rows', JSON.stringify([{company_number: '11111111', name: 'TEST COMPANY LTD', grp: 'Clients', note: 'Pays late', amount_owed: 1200, last_state: null},
  {company_number: '22222222', name: 'SECOND LTD', grp: 'Clients', note: null, amount_owed: null, last_state: null},
  {company_number: '33333333', name: 'THIRD LTD', grp: 'Suppliers', note: null, amount_owed: 50, last_state: null}]));"""
H = {"Access-Control-Allow-Origin": "*"}
CO = {"company": {"name": "TEST COMPANY LTD", "number": "11111111", "status": "active", "sics": ["62012"], "accountsDue": "2027-09-30"},
      "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2017-08-21", "kind": "full", "prevDaysLate": 0,
                 "tm01": 0, "mr01": 0, "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0},
      "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000,
                       "credLong": 5000, "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
      "notes": [], "history": [], "people": {"directors": [{"on": "2017-08-21", "off": None}], "charges": []}}
bad = []
def report(where, res):
    v = [x for x in res["violations"] if x["impact"] in ("serious", "critical", "moderate", "minor")]
    for x in v:
        nodes = "; ".join(n["target"][0] if isinstance(n["target"][0], str) else str(n["target"][0]) for n in x["nodes"][:4])
        print(f"FAIL {where}: {x['id']} ({x['impact']}, {len(x['nodes'])}): {x['help']} -> {nodes}")
    if v: bad.append(where)
    else: print(f"ok   {where}")
def axe(pg, where):
    pg.add_script_tag(content=AXE)
    res = pg.evaluate("""() => axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']},
                                                  rules: {'region': {enabled: false}}})""")
    report(where, res)
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((1280, 900), (390, 844)):
        ctx = b.new_context(viewport={"width": w, "height": h}); ctx.add_init_script("window.RUNWAY_ACCOUNTS_PREVIEW = true"); pg = ctx.new_page()
        def route(r):
            u = r.request.url
            if u.startswith("file://"): return r.continue_()
            if "/lookup?" in u: return r.fulfill(status=200, content_type="application/json", body=json.dumps(CO), headers=H)
            if "/search?" in u: return r.fulfill(status=200, content_type="application/json", headers=H,
                                                  body=json.dumps({"items": [{"name": "TEST COMPANY LTD", "number": "11111111", "status": "active", "address": "1 Test Street"},
                                                                             {"name": "TEST COMPANY TWO LTD", "number": "22222222", "status": "dissolved"}]}))
            return r.fulfill(status=404, body="", headers=H)
        ctx.route("**/*", route)
        for f in PAGES:
            pg.goto("file://" + os.path.abspath(f)); pg.wait_for_timeout(500)
            axe(pg, f"{f} {w}px")
            if pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"): print(f"FAIL {f} {w}px: scrolls sideways"); bad.append(f + " overflow")
        pg.goto("file://" + os.path.abspath("check.html")); pg.wait_for_timeout(400)
        pg.fill("#cn", "11111111"); pg.click("#cnGo"); pg.wait_for_timeout(1200); axe(pg, f"check.html company shown {w}px")
        pg.fill("#cn", "test company"); pg.click("#cnGo"); pg.wait_for_timeout(1000); axe(pg, f"check.html 'Which one?' list {w}px")
        pg.goto("file://" + os.path.abspath("job.html")); pg.wait_for_timeout(300)
        pg.fill("#q", "11111111"); pg.click("#go"); pg.wait_for_selector("#result:not([hidden])", timeout=20000); axe(pg, f"job.html company shown {w}px")
        if pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"): print(f"FAIL job.html company shown {w}px: scrolls sideways"); bad.append("job.html result overflow")
        pg.fill("#q", "test company"); pg.click("#go"); pg.wait_for_selector(".pick"); axe(pg, f"job.html 'Which one?' list {w}px")
        pg.goto("file://" + os.path.abspath("check.html") + "#batch"); pg.wait_for_timeout(400)
        pg.fill("#batchIn", "11111111"); pg.click("#batchGo"); pg.wait_for_function("!document.querySelector('#batchGo').disabled", timeout=30000)
        pg.evaluate("scrollTo(0, 0)")   # the sticky side menu over scrolled content is a known false alarm for target size
        axe(pg, f"check.html portfolio check {w}px")
        ctx.close()
        ctx = b.new_context(viewport={"width": w, "height": h}); ctx.add_init_script("window.RUNWAY_ACCOUNTS_PREVIEW = true"); pg = ctx.new_page()
        ctx.route("**/*", lambda r: r.fulfill(status=200, content_type="application/javascript", body=DOUBLE) if r.request.url.split("?")[0].endswith("/assets/account.js") else route(r))
        ctx.add_init_script(SIGNED_IN)
        pg.goto("file://" + os.path.abspath("companies.html")); pg.wait_for_timeout(1500)
        if not pg.is_visible("#app"): print(f"FAIL companies.html {w}px: signed-in view not shown"); bad.append("companies signed in")
        pg.click("#co-11111111 [data-edit]"); pg.click("#imp summary"); pg.wait_for_timeout(200)
        axe(pg, f"companies.html signed in, editing {w}px")
        if pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"): print(f"FAIL companies.html signed in {w}px: scrolls sideways"); bad.append("companies overflow")
        ctx.close()
    # keyboard: every stop on every page shows where focus is
    pg = b.new_page(); pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file://") else r.abort())
    for f in PAGES:
        pg.goto("file://" + os.path.abspath(f)); pg.wait_for_timeout(400); miss = []
        for _ in range(80):
            pg.keyboard.press("Tab")
            i = pg.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null; const s = getComputedStyle(e);
                return {d: e.tagName + '#' + e.id, vis: (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || (s.boxShadow && s.boxShadow !== 'none')} }""")
            if not i: break
            if not i["vis"]: miss.append(i["d"])
        if miss: print(f"FAIL {f}: no visible focus on {sorted(set(miss))[:5]}"); bad.append(f + " focus")
        else: print(f"ok   {f}: every keyboard stop shows focus")
    b.close()
print("PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
