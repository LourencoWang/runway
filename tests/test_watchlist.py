# The watchlist in the portfolio check: save, come back, see what changed, stop watching. Fake lookup answers only.
# Run from the repo root: python3 tests/test_watchlist.py
import json, os, threading, http.server, functools, copy
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
def body(num, name):
    return {"company": {"name": name, "number": num, "status": "active", "sics": ["62012"], "sh01Dates": [], "accountsOverdue": False},
            "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0,
                       "tm01": 0, "mr01": 0, "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0},
            "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000,
                             "credLong": 5000, "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2016-03-01", "off": None}], "charges": []}}
CO = {"11111111": body("11111111", "ALPHA TEST LIMITED"), "22222222": body("22222222", "BETA TEST LIMITED"), "33333333": body("33333333", "GAMMA TEST LIMITED")}
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8124), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond: bad.append(what)
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        num = r.request.url.split("company=")[1].split("&")[0]
        r.fulfill(status=200, content_type="application/json", body=json.dumps(CO[num]), headers={"Access-Control-Allow-Origin": "*"})
    ctx.route("**/lookup?**", route)
    def run():
        pg.click("#batchGo"); pg.wait_for_function("!document.querySelector('#batchGo').disabled", timeout=60000); pg.wait_for_timeout(200)
    pg.goto("http://127.0.0.1:8124/check.html"); pg.wait_for_timeout(500)
    check(pg.is_hidden("#watchNote") and pg.is_hidden("#watchSave") and pg.is_hidden("#watchDrop"), "no watchlist at first: nothing shown")
    pg.fill("#batchIn", "11111111, 22222222"); run()
    check(pg.is_visible("#watchSave"), "after a check, Save as watchlist is offered")
    check("Changed since" not in pg.inner_text("#batchTbl") and "No change" not in pg.inner_text("#batchTbl"), "no change notes before anything is watched")
    pg.click("#watchSave")
    check(pg.is_hidden("#watchSave") and pg.is_visible("#watchDrop") and "2 companies" in pg.inner_text("#watchNote"), "saved: note and Stop watching shown")
    saved = json.loads(pg.evaluate("localStorage.getItem('runway-watchlist')"))
    check([x["number"] for x in saved["items"]] == ["11111111", "22222222"], "the browser keeps the two numbers")
    # time passes: Alpha files new accounts and goes into liquidation; Beta's balance sheet gets much worse; snapshots dated earlier
    for x in saved["items"]: x["at"] = "2026-12-01"
    pg.evaluate("s => localStorage.setItem('runway-watchlist', s)", json.dumps(saved))
    CO["11111111"]["company"]["status"] = "liquidation"; CO["11111111"]["filing"]["filed"] = "2026-12-10"
    CO["22222222"]["balanceSheet"].update({"cash": 500, "equity": -60000, "credShort": 90000, "reserve": -80000, "cashPrior": 60000})
    pg.reload(); pg.wait_for_timeout(500)
    check(pg.input_value("#batchIn").replace(" ", "") == "11111111,22222222", "coming back: the watched numbers are filled in")
    check("last checked 1 Dec 2026" in pg.inner_text("#watchNote"), "coming back: says when they were last checked")
    run(); t = pg.inner_text("#batchTbl")
    check("Changed since 1 Dec 2026" in t and "status now liquidation (was active)" in t and "new accounts filed 10 Dec 2026" in t, "Alpha: status and new accounts reported")
    beta = pg.inner_text("#batchTbl tr[data-n='22222222']")
    check("Changed since" in beta and ("band" in beta or "score" in beta), "Beta: score or band change reported")
    later = json.loads(pg.evaluate("localStorage.getItem('runway-watchlist')"))
    check(all(x["at"] != "2026-12-01" for x in later["items"]) and later["items"][0]["status"] == "liquidation", "after the check, the snapshot moves to today")
    run(); check(pg.inner_text("#batchTbl").count("No change since") == 2, "checking again straight away: no change on either")
    csv = pg.evaluate("""() => new Promise(res => { const o = URL.createObjectURL; URL.createObjectURL = blob => { blob.text().then(res); URL.createObjectURL = o; return 'blob:x'; }; document.querySelector('#batchCsv').click(); })""")
    check(csv.splitlines()[0].endswith("changed_since_last_check,model_version") and csv.count("no change") == 2, "CSV has the change column")
    pg.fill("#batchIn", "11111111, 22222222, 33333333"); run()
    check(pg.is_visible("#watchSave") and pg.inner_text("#watchSave") == "Save these as my watchlist", "a different list can replace the watchlist")
    check("No change" not in pg.inner_text("#batchTbl tr[data-n='33333333']"), "an unwatched company gets no change note")
    pg.click("#watchDrop")
    check(pg.evaluate("localStorage.getItem('runway-watchlist')") is None and pg.is_hidden("#watchNote"), "Stop watching removes it from the browser")
    pg.reload(); pg.wait_for_timeout(400)
    check(pg.input_value("#batchIn") == "" and pg.is_hidden("#watchNote"), "after stopping, nothing is filled in")
    check(not errs, "no page errors " + "; ".join(errs[:2]))
    b.close()
print("PASS" if not bad else "FAIL")
raise SystemExit(1 if bad else 0)
