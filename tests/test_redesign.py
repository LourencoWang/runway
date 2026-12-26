# Redesign (20 Dec 2026): the score box leads with a plain sentence, a "How reliable" line and the date and version it was
# scored, with the rest under "More about this score"; on a phone the score is in the top half of the first screen; a name
# search lists the exact name first and can show more matches; a shared link opened later says when it was shared.
# Run from the repo root: python3 tests/test_redesign.py
import json, os, sys, threading, http.server, functools, datetime as dt
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
V5 = {"read": True, "delay_days": 290, "delay_prev": 250, "delay_trend": 40, "period_m": 12, "n_prev_accts": 6, "kind_down": 0, "aa01_24m": 0,
      "gc_heading": 1, "gc_mu": 1, "prior": {"fixed": 30000, "current": 220000, "equity": 15000, "cl": 180000, "debtors": 120000}}
def body(num):
    f = {"madeUp": "2025-09-30", "filed": "2026-07-20", "incorporated": "2015-05-12", "kind": "small", "prevDaysLate": 30, "tm01": 1, "mr01": 1,
         "sh01": 0, "confLate": 1, "ad01": 1, "gaz1": 1, "aud": 0, "dsWithdrawn": 0, "daysLate": 20, "v5": V5}
    return {"company": {"name": "EXAMPLE BUILDERS LIMITED", "number": num, "status": "active", "sics": ["41201"], "sh01Dates": []}, "filing": f,
            "balanceSheet": {"fixed": 25000, "current": 140000, "stocks": None, "debtors": 110000, "cash": 12000, "credShort": 210000, "credLong": 20000,
                             "provisions": None, "equity": -65000, "reserve": -66000, "cashPrior": 70000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2015-05-12", "off": None}], "charges": []}}
NAMES = ["EXAMPLE BAKERY (LONDON) LIMITED", "EXAMPLE BAKERY SERVICES LTD", "EXAMPLE BAKERY LIMITED", "NEW EXAMPLE BAKERY LIMITED"] + [f"EXAMPLE BAKERY {k} LIMITED" for k in range(30)]
def route(r):
    u = r.request.url
    if "/search?" in u:
        start = int(u.split("start=")[1].split("&")[0]) if "start=" in u else 0
        items = [{"number": f"{9100000 + k:08d}", "name": n, "status": "dissolved" if k == 1 else "active", "created": "2010-01-01", "address": ""}
                 for k, n in list(enumerate(NAMES))[start:start + 20]]
        b = {"items": items, "more": start + 20 < len(NAMES)}
    else: b = body(u.split("company=")[1].split("&")[0])
    r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(b))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8127), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    pg = b.new_page(viewport=dict(width=1280, height=860)); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/lookup?**", route); pg.route("**/search?**", route)
    pg.goto("http://127.0.0.1:8127/check.html?company=41000001&on=2026-12-01"); pg.wait_for_timeout(2500)
    vis = pg.inner_text("#score")
    check("warning signs" in vis and "How reliable" in vis and "times in 100" in vis and "picked at random" in vis, "plain sentence and reliability line in view (construction: with the ordinary-mix caution)")
    check("Scored " in vis and "by RunwayCheck version 5" in vis and "accounts filed 20 Jul 2026" in vis, "date and version stamp in view")
    check("AUC" not in vis and "More about this score" in vis, "figures and caveats folded away")
    pg.click("#ov details.more summary"); pg.wait_for_timeout(200)
    check("AUC 0.77" in pg.inner_text("#score"), "the figures are there when opened (construction: version 5.1)")
    msg = pg.inner_text("#cnMsg")
    check("This link was shared on 1 Dec 2026" in msg, "a shared link opened later says when it was shared")
    check("company=41000001" in pg.url and "on=" not in pg.url, "the address bar drops the shared date")
    pg.fill("#cn", "example bakery"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    first = pg.inner_text(".pick >> nth=0"); n = pg.locator(".pick").count()
    check(first.startswith("EXAMPLE BAKERY LIMITED") and n == 20, f"exact name first, 20 shown ({first.splitlines()[0]}, {n})")
    check("Dissolved" in pg.inner_text(".picks") and pg.is_visible("#moreResults"), "closed companies tagged, Show more offered")
    pg.click("#moreResults"); pg.wait_for_timeout(1200)
    check(pg.locator(".pick").count() == len(NAMES) and not pg.locator("#moreResults").count(), "Show more adds the rest")
    ph = b.new_page(viewport=dict(width=390, height=844)); ph.on("pageerror", lambda e: errs.append(str(e)))
    ph.route("**/lookup?**", route); ph.goto("http://127.0.0.1:8127/check.html?company=41000001"); ph.wait_for_timeout(2500)
    y = ph.locator("#bigScore").bounding_box()["y"]
    check(y < 844 / 2, f"phone: the score is in the top half of the first screen (y={y:.0f})")
    check(ph.is_visible(".tnav"), "phone: the menu links are shown")
    b.close()
srv.shutdown()
check(not errs, f"no page errors {errs}")
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
