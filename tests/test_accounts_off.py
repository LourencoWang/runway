# Accounts, My companies and alerts can be switched off (ACCOUNTS_ON in assets/account.js). This checks the switched-off
# site: no Sign in link, no Save button on a result, the account pages say "coming soon", and nothing is fetched from Supabase or
# the supabase-js CDN. Network mocked. Run from the repo root: python3 tests/test_accounts_off.py
import json, os, sys, socket, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
H = {"Access-Control-Allow-Origin": "*"}
BODY = {"company": {"name": "EXAMPLE BUILDERS LIMITED", "number": "41000001", "status": "active", "sics": ["41201"], "sh01Dates": []},
        "filing": {"madeUp": "2025-09-30", "filed": "2026-07-20", "incorporated": "2015-05-12", "kind": "small", "prevDaysLate": 30, "tm01": 1, "mr01": 1,
                   "sh01": 0, "confLate": 1, "ad01": 1, "gaz1": 1, "aud": 0, "dsWithdrawn": 0, "daysLate": 20},
        "balanceSheet": {"fixed": 25000, "current": 140000, "stocks": None, "debtors": 110000, "cash": 12000, "credShort": 210000, "credLong": 20000,
                         "provisions": None, "equity": -65000, "reserve": -66000, "cashPrior": 70000},
        "notes": [], "history": [], "people": {"directors": [{"on": "2015-05-12", "off": None}], "charges": []}}
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))
with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (1280, 390):
        ctx = b.new_context(viewport={"width": w, "height": 860}); outside = []; errs = []
        ctx.add_init_script("window.RUNWAY_ACCOUNTS_OFF = true")
        ctx.route("**/*supabase*", lambda r: (outside.append(r.request.url), r.abort()))
        ctx.route("https://cdn.jsdelivr.net/**", lambda r: (outside.append(r.request.url), r.abort()))
        ctx.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(BODY)))
        for page in ("index.html", "faq.html", "privacy.html", "job.html", "status.html"):
            pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(f"http://127.0.0.1:{PORT}/{page}"); pg.wait_for_timeout(300)
            check(pg.locator("#acctLink").count() == 0 or not pg.is_visible("#acctLink"), f"{page} at {w}px: no Sign in link")
            check(pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{page} at {w}px: nothing scrolls sideways")
            pg.close()
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(f"http://127.0.0.1:{PORT}/check.html?company=41000001"); pg.wait_for_timeout(2500)
        check("risk" in pg.text_content("#score") and not pg.is_visible("#saveCo") and not pg.is_visible("#acctLink"), f"check page at {w}px: a result, with no Save button and no Sign in link")
        pg.close()
        for page in ("companies.html", "account.html"):
            pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(f"http://127.0.0.1:{PORT}/{page}"); pg.wait_for_timeout(500)
            t = pg.inner_text("main")
            check("Accounts are coming soon" in t and "check any company" in t, f"{page} at {w}px: says accounts are coming soon")
            pg.close()
        check(not outside, f"at {w}px: nothing fetched from Supabase or the sign-in code's CDN {outside[:3]}")
        check(not errs, f"at {w}px: no page errors {errs[:3]}")
        ctx.close()
    b.close()
srv.shutdown()
print("FAIL", bad) if bad else print("PASS"); sys.exit(1 if bad else 0)
