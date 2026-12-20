# Check page: pasting a company website or a LinkedIn company page into the lookup box finds the company (through the lookup
# service's /resolve); a LinkedIn page lists the name matches; a link that leads nowhere says so plainly; web addresses never
# open the name suggestions; a plain name or number still works as before. Network mocked.
# Run from the repo root: python3 tests/test_check_resolve.py
import json, os, sys, threading, http.server, functools, socket
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
H = {"Access-Control-Allow-Origin": "*"}
def body(num):
    f = {"madeUp": "2025-09-30", "filed": "2026-07-20", "incorporated": "2015-05-12", "kind": "small", "prevDaysLate": 30, "tm01": 1, "mr01": 1,
         "sh01": 0, "confLate": 1, "ad01": 1, "gaz1": 1, "aud": 0, "dsWithdrawn": 0, "daysLate": 20}
    return {"company": {"name": "EXAMPLE BUILDERS LIMITED", "number": num, "status": "active", "sics": ["41201"], "sh01Dates": []}, "filing": f,
            "balanceSheet": {"fixed": 25000, "current": 140000, "stocks": None, "debtors": 110000, "cash": 12000, "credShort": 210000, "credLong": 20000,
                             "provisions": None, "equity": -65000, "reserve": -66000, "cashPrior": 70000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2015-05-12", "off": None}], "charges": []}}
SEEN = []
def route(r):
    u = r.request.url; SEEN.append(u)
    if "/resolve?" in u:
        if "partner.example" in u: return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"number": "41000004", "name": "SOME CHARITY LTD", "found_on": "https://partner.example/contact", "mismatch": True}))
        if "url=E.ON" in u: return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"error": "RunwayCheck couldn't open that website."}))
        if "nowhere.example" in u: return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"error": "That website doesn't show a UK company number."}))
        if "linkedin" in u:
            b = {"from": "linkedin", "query": "example builders", "choices": [{"number": "41000002", "name": "EXAMPLE BUILDERS LIMITED", "status": "active", "created": "2015-05-12", "address": ""}]}
        else: b = {"number": "41000001", "name": "EXAMPLE BUILDERS LIMITED", "found_on": "https://builders.example.co.uk/"}
        return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(b))
    if "/search?" in u:
        items = [{"number": "41000002", "name": "EXAMPLE BUILDERS LIMITED", "status": "active", "created": "2015-05-12", "address": ""}]
        return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"items": items, "more": False}))
    r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(body(u.split("company=")[1].split("&")[0])))
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    pg = b.new_page(viewport=dict(width=1280, height=860)); pg.on("pageerror", lambda e: errs.append(str(e)))
    for pat in ("**/lookup?**", "**/search?**", "**/resolve?**"): pg.route(pat, route)
    pg.goto(f"http://127.0.0.1:{PORT}/check.html"); pg.wait_for_timeout(800)
    check(pg.get_attribute("#cn", "placeholder") == "Company name, number or website", "the box says it takes a website too")
    # a website: typed slowly, no name suggestions are fetched; Look up finds the company and scores it
    pg.type("#cn", "https://builders.example.co.uk/about", delay=5); pg.wait_for_timeout(700)
    check(not any("/search?" in u for u in SEEN) and pg.is_hidden("#sugg"), "a web address never opens the name suggestions")
    pg.click("#cnGo"); pg.wait_for_timeout(2000)
    check(any("/resolve?url=https%3A%2F%2Fbuilders.example.co.uk%2Fabout" in u for u in SEEN), "the link is sent to the lookup service")
    check(any("/lookup?company=41000001" in u for u in SEEN) and pg.input_value("#cn") == "41000001", "the company behind the website is looked up")
    check("risk" in pg.text_content("#score"), "and scored")
    check("Found from the website you pasted (the number was on builders.example.co.uk)" in pg.inner_text("#cnMsg") and "Check this is the company you meant" in pg.inner_text("#cnMsg"), "the result says which website the number came from and asks to check it")
    # a LinkedIn company page: the name matches are listed to pick from
    SEEN.clear(); pg.fill("#cn", "linkedin.com/company/example-builders"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    check(any("/search?q=example%20builders" in u or "/search?q=example+builders" in u for u in SEEN), "a LinkedIn page searches the company's name")
    check("EXAMPLE BUILDERS LIMITED" in pg.inner_text("body"), "and lists the matches")
    # a link that leads nowhere: a plain message, nothing looked up
    SEEN.clear(); pg.fill("#cn", "www.nowhere.example"); pg.click("#cnGo"); pg.wait_for_timeout(1200)
    check("doesn't show a UK company number" in pg.inner_text("#cnMsg") and not any("/lookup?" in u for u in SEEN), "a link with no company says so")
    check(not pg.is_disabled("#cnGo"), "the Look up button works again afterwards")
    # a website whose number belongs to a different company (a charity partner): a clear warning
    pg.fill("#cn", "https://partner.example"); pg.click("#cnGo"); pg.wait_for_timeout(2000)
    check("Careful:" in pg.inner_text("#cnMsg") and "doesn't match the website" in pg.inner_text("#cnMsg"), "a number whose company doesn't match the website gets a clear warning")
    # a company name with a dot in it ("E.ON") that isn't a website: falls back to a name search instead of an error
    SEEN.clear(); pg.fill("#cn", "E.ON"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    check(any("/resolve?" in u for u in SEEN) and any("/search?q=E.ON" in u for u in SEEN), "a dotted name that isn't a website is searched by name")
    check("couldn't open that website" not in pg.inner_text("#cnMsg"), "and no website error is shown")
    # a plain company number still goes straight to the lookup
    SEEN.clear(); pg.fill("#cn", "41000003"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    check(not any("/resolve?" in u for u in SEEN) and any("/lookup?company=41000003" in u for u in SEEN), "a company number is looked up as before")
    check(not errs, f"no page errors {errs}")
    b.close()
srv.shutdown()
print("FAIL", bad) if bad else print("PASS"); sys.exit(1 if bad else 0)
