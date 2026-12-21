# Job offer page (job.html): search by number, name, website or LinkedIn link; shows age, rating (from RunwayScore, here a
# test double), cash direction with the amounts from the accounts, staff, directors leaving, filings, Gazette notices, what the
# record can't tell you and questions to ask; Copy link; works when the scoring code is missing; phone width and keyboard.
# Network mocked. Run from the repo root: python3 tests/test_job_page.py
import json, os, re, sys, socket, threading, http.server, functools, datetime as dt
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
DOUBLE = open(os.path.join(ROOT, "tests/fixtures/score_core_double.js")).read()
TODAY = dt.date.today()
iso = lambda d: d.isoformat()
LEFT = iso(TODAY - dt.timedelta(days=60))
H = {"Access-Control-Allow-Origin": "*"}

def company(num, name="EXAMPLE APPS LIMITED", status="active"):
    return {"company": {"name": name, "number": num, "status": status, "sics": ["62012"], "incorporated": "2019-03-04",
                        "accountsDue": iso(TODAY + dt.timedelta(days=120)), "accountsOverdue": False,
                        "confirmationDue": iso(TODAY - dt.timedelta(days=10)), "confirmationOverdue": True,
                        "accountsLink": "https://find-and-update.company-information.service.gov.uk/x",
                        "since": [{"kind": "shares", "date": iso(TODAY - dt.timedelta(days=30))}], "strikeOff": None},
            "filing": {"madeUp": "2025-03-31", "filed": "2026-01-20", "incorporated": "2019-03-04", "kind": "small", "daysLate": 20, "confLate": 1,
                       "v5": {"read": True, "employees": 12, "employees_prior": 15}},
            "balanceSheet": {"date": "2025-03-31", "cash": 45000, "cashPrior": 118000, "fixed": 1000, "current": 60000, "credShort": 40000},
            "history": [{"filing": {"madeUp": "2024-03-31", "v5": {"employees": 15}}, "balanceSheet": {"date": "2024-03-31", "cash": 120000}}],
            "notes": [], "people": {"directors": [{"on": "2019-03-04", "off": None}, {"on": "2020-01-01", "off": LEFT}, {"on": "2015-01-01", "off": "2018-01-01"}], "charges": []}}

SEEN = []
def api(route):
    u = route.request.url; SEEN.append(u)
    if "/lookup?" in u:
        num = re.search(r"company=([^&]+)", u).group(1)
        b = company(num) if num != "00000404" else {"error": "No company with that number on Companies House."}
        return route.fulfill(status=200 if num != "00000404" else 404, content_type="application/json", headers=H, body=json.dumps(b))
    if "/search?" in u:
        items = [{"number": "11111167", "name": "ACME TOOLS LIMITED", "status": "active", "created": "2012-01-01", "address": "1 High St"},
                 {"number": "22222267", "name": "ACME LIMITED", "status": "dissolved", "created": "2001-01-01", "address": ""}]
        return route.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"items": items, "more": False}))
    if "/resolve?" in u:
        if "url=E.ON" in u:   # a name with a dot that isn't a website
            return route.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"error": "RunwayCheck couldn't open that website."}))
        if "old.example.com" in u:   # a lookup service that doesn't have /resolve yet
            return route.fulfill(status=404, content_type="application/json", headers=H, body='{"error":"Not found"}')
        if "linkedin" in u:
            b = {"from": "linkedin", "query": "acme tools", "choices": [{"number": "11111167", "name": "ACME TOOLS LIMITED", "status": "active", "created": "2012-01-01", "address": ""}]}
        else: b = {"number": "33333367", "name": "ACME WEB LTD", "status": "active", "found_on": "https://acme.example.co.uk/"}
        return route.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(b))
    route.fulfill(status=404, headers=H, body="{}")

def gazette(route):   # the shard for numbers ending 67: a winding-up petition for 12345667
    route.fulfill(status=200, content_type="application/json", body=json.dumps({"12345667": [["2450", iso(TODAY - dt.timedelta(days=40)), "9999001"]],
        "22345667": [["2450", iso(TODAY - dt.timedelta(days=60)), "9999002"], ["2461", iso(TODAY - dt.timedelta(days=30)), "9999003"]]}))

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
PORT = free_port()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}"
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))

def new_page(b, w=1280, h=900, double=True, score=None):
    ctx = b.new_context(viewport={"width": w, "height": h}); ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
    pg = ctx.new_page(); pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    if score: pg.add_init_script(f"window.SCORE_DOUBLE = {json.dumps(score)};")
    pg.route("https://api.runwaycheck.co.uk/**", api)
    pg.route("**/assets/data/gazette/c67.json", gazette)
    pg.route("**/assets/account.js*", lambda r: r.fulfill(status=200, content_type="text/javascript", body=""))
    pg.route("**/assets/score-core.js*", (lambda r: r.fulfill(status=200, content_type="text/javascript", body=DOUBLE)) if double else (lambda r: r.fulfill(status=404, body="")))
    pg.route(re.compile(r"https://(fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.jsdelivr\.net)/.*"), lambda r: r.abort())
    return pg

DASHES = re.compile("[\u2013\u2014]")
with sync_playwright() as p:
    b = p.chromium.launch()
    # 1. A company opened from a link: every fact in plain words
    pg = new_page(b)
    pg.goto(f"{BASE}/job.html?company=12345667"); pg.wait_for_selector("#result:not([hidden])", timeout=20000)
    t = pg.inner_text("#result")
    yrs = (TODAY - dt.date(2019, 3, 4)).days * 100 // 36525
    check("EXAMPLE APPS LIMITED" in t and f"Set up {yrs} years ago, on 4 Mar 2019." in t, f"company age in plain words ({yrs} years)")
    check("Higher risk" in t and "for its sector" in t and "not a forecast" in t, "rating from RunwayScore, shown as 'Higher risk', with the caveat")
    check(pg.evaluate("RunwayScore.calls.length === 1 && RunwayScore.calls[0].hasData && RunwayScore.loads.length === 1"), "RunwayScore.fromLookup called once, with the grants and Gazette data loaded first (as the check page does)")
    check("Cash at bank went down: £120,000 on 31 Mar 2024, £45,000 on 31 Mar 2025" in t, "cash direction and the amounts from the two accounts")
    check("not how long its money will last" in t and not re.search(r"\d+(\.\d+)? months? (of cash )?left", t), "never shown as months left")
    check("About 12 people on average" in t and "down from 15" in t, "staff trend")
    check("1 director left in the last 12 months" in t and "1 director is in post now" in t, "directors leaving in the last 12 months")
    check("filed 20 days late" in t and "confirmation statement is overdue" in t, "late accounts and an overdue confirmation statement")
    check("asked a court to wind it up" in t and pg.locator("#facts a[href*='thegazette.co.uk/notice/9999001']").count() == 1, "Gazette petition with a link to the notice")
    check("Money raised since its last accounts" in t and "issued new shares since then" in t and "Revenue and profit" in t and "The team" in t, "what this can't tell you")
    ask = pg.inner_text("#ask")
    check("runway" in ask and "raise money" in ask and "directors left" in ask.lower(), "questions worth asking, including runway and funding")
    check(not re.search(r"will (fail|go bust|collapse)", t, re.I), "never claims the company will fail")
    check(not DASHES.search(pg.inner_text("body")), "no en or em dashes in the page text")
    check(pg.get_attribute("#fullLink", "href") == "/check.html?company=12345667", "link to the full result")
    pg.click("#copyLink"); pg.wait_for_timeout(200)
    clip = pg.evaluate("navigator.clipboard.readText()")
    check(clip == f"{BASE}/job.html?company=12345667" and "Link copied" in pg.inner_text("#copyMsg"), f"Copy link copies the page's link ({clip})")
    check(pg.evaluate("document.activeElement.id") == "copyLink", "focus stays put after copying")
    # 2. Name search -> "Which one?" -> pick
    pg.fill("#q", "acme"); pg.click("#go"); pg.wait_for_selector(".pick")
    check(pg.locator(".pick").count() == 2 and "Which one?" in pg.inner_text("#msg") and pg.evaluate("document.activeElement.classList.contains('pick')"), "name search lists matches and moves focus to the first")
    check(pg.inner_text(".pick >> nth=0").startswith("ACME LIMITED") and "dissolved" in pg.inner_text("#msg").lower(), "exact name first, closed companies tagged")
    pg.click(".pick >> nth=1"); pg.wait_for_selector("#result:not([hidden])")
    check("company=11111167" in pg.url, "picking a match opens it")
    # 3. A website link
    n0 = len(SEEN); pg.fill("#q", "https://acme.example.co.uk/careers"); pg.press("#q", "Enter")
    pg.wait_for_function("location.search.includes('33333367')", timeout=10000)
    check(any("/resolve?url=" + "https%3A%2F%2Facme.example.co.uk%2Fcareers" in u for u in SEEN[n0:]), "a website link goes to /resolve")
    check(pg.is_visible("#result") and "EXAMPLE APPS LIMITED" in pg.inner_text("#coName"), "the company behind the website is shown")
    pg.wait_for_timeout(300)
    check("Found from the website you pasted (the number was on acme.example.co.uk)" in pg.inner_text("#msg"), "it says which website the number came from and asks to check it")
    # 4. A LinkedIn link: the page asks which one
    pg.fill("#q", "https://www.linkedin.com/company/acme-tools/"); pg.press("#q", "Enter"); pg.wait_for_selector(".pick")
    check("From the LinkedIn address" in pg.inner_text("#msg") and pg.locator(".pick").count() == 1, "LinkedIn link gives a 'Which one?' list")
    check(not any("linkedin.com" in u and "/resolve" not in u for u in SEEN), "LinkedIn itself is never requested by the page")
    n0 = len(SEEN); pg.fill("#q", "E.ON"); pg.press("#q", "Enter"); pg.wait_for_selector(".pick")
    check(any("/search?q=E.ON" in u for u in SEEN[n0:]) and "couldn't open that website" not in pg.inner_text("#msg"), "a dotted name that isn't a website ('E.ON') falls back to a name search")
    pg.fill("#q", "https://old.example.com"); pg.press("#q", "Enter"); pg.wait_for_timeout(600)
    check("isn't available yet" in pg.inner_text("#msg"), "before the service has /resolve: a plain message, not 'Not found'")
    check(pg.evaluate("[RunwayResolve.looksLikeUrl('Acme Ltd'), RunwayResolve.looksLikeUrl('06759752'), RunwayResolve.looksLikeUrl('acme.io'), RunwayResolve.looksLikeUrl('www.acme.co.uk/jobs')]") == [False, False, True, True], "RunwayResolve tells links from names and numbers")
    # a winding-up petition that was later dismissed is for information, not "Serious" (as on the check page)
    pg.fill("#q", "22345667"); pg.click("#go"); pg.wait_for_selector("#result:not([hidden])"); pg.wait_for_timeout(500)
    t = pg.inner_text("#result")
    check("later dismissed" in t and "Serious" not in t, "a dismissed petition is shown as later dismissed, not Serious")
    # 5. Unknown number
    pg.fill("#q", "00000404"); pg.click("#go"); pg.wait_for_timeout(800)
    check("No company with that number" in pg.inner_text("#msg") and pg.is_hidden("#result"), "an unknown number says so")
    check(not pg.errs, f"no page errors {pg.errs}")
    pg.context.close()
    # 6. Scoring code missing: the page still works and links to the full result
    pg = new_page(b, double=False)
    pg.goto(f"{BASE}/job.html?company=12345667"); pg.wait_for_selector("#result:not([hidden])", timeout=20000)
    t = pg.inner_text("#facts")
    check("See the rating and the full result" in t and pg.locator("#facts a[href='/check.html?company=12345667']").count() >= 1, "without RunwayScore: links to the full result")
    check("Cash at bank went down" in t and "director left" in t, "without RunwayScore: the facts are still there")
    check(not pg.errs, f"no page errors without RunwayScore {pg.errs}")
    pg.context.close()
    # 7. Not rated
    pg = new_page(b, score={"rated": False, "band": None, "why_not_rated": "Runway doesn't rate real estate companies."})
    pg.goto(f"{BASE}/job.html?company=12345667"); pg.wait_for_selector("#result:not([hidden])", timeout=20000)
    check("Not rated" in pg.inner_text("#facts") and "doesn't rate real estate" in pg.inner_text("#facts"), "not rated, with the reason")
    pg.context.close()
    # 8. Phone, keyboard only
    pg = new_page(b, 390, 844)
    pg.goto(f"{BASE}/job.html"); pg.wait_for_timeout(300)
    check(pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "phone: no sideways scrolling before a lookup")
    for _ in range(8):
        pg.keyboard.press("Tab")
        if pg.evaluate("document.activeElement.id") == "q": break
    check(pg.evaluate("document.activeElement.id") == "q", "keyboard reaches the search box")
    pg.keyboard.type("12345667"); pg.keyboard.press("Enter"); pg.wait_for_selector("#result:not([hidden])", timeout=20000)
    check(pg.evaluate("document.activeElement.id") == "coName", "after a lookup, focus moves to the company's name")
    check(pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "phone: no sideways scrolling with a result")
    pg.keyboard.press("Tab"); check(pg.evaluate("document.activeElement.id") == "copyLink", "next Tab stop is Copy link")
    pg.context.close()
    b.close()
srv.shutdown()
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
