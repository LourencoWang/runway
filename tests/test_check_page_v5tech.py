# The check page scores a tech company with v5 when the lookup carries the facts behind v5's new inputs (filing.v5), and
# with v4 when it doesn't (typed-in figures, older saved lookups), saying so. Expected scores come from the browser engine
# run directly in Node on the same inputs. Run from the repo root: python3 tests/test_check_page_v5tech.py
import json, os, subprocess, threading, http.server, functools, sys
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
V5 = {"read": True, "delay_days": 181, "delay_prev": 200, "delay_trend": -19, "period_m": 12, "n_prev_accts": 8, "kind_down": 0, "aa01_24m": 0,
      "gc_heading": 0, "gc_mu": 0, "prior": {"fixed": 1200, "current": 60000, "equity": 20000, "cl": 30000, "debtors": 9000}}
def body(num, v5):
    f = {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0, "tm01": 0, "mr01": 0,
         "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0}
    if v5 == "noread": f["v5"] = {k: V5[k] for k in ("delay_days", "delay_prev", "delay_trend", "period_m", "n_prev_accts", "kind_down", "aa01_24m")}
    elif v5: f["v5"] = V5
    return {"company": {"name": f"COMPANY {num} LIMITED", "number": num, "status": "active", "sics": ["62012"], "sh01Dates": []}, "filing": f,
            "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000, "credLong": 5000,
                             "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2016-03-01", "off": None}], "charges": []}}
node = """const fs=require("fs"),RE=require("%s/model/engine.js"),L=JSON.parse(fs.readFileSync("%s/model/levers.json"));
const b={fixed:1000,current:50000,debtors:10000,cash:40000,credShort:30000,credLong:5000,equity:16000,reserve:-9000,cashPrior:60000,madeUp:"2025-12-31",
filed:"2026-06-30",incorporated:"2016-03-01",kind:"small",prevDaysLate:0,daysLate:0,tm01:0,mr01:0,sh01:1,confLate:0,ad01:0,gaz1:0,aud:0,dsWithdrawn:0,
sh01Dates:[],nDirectors:1,sector:"tech"};
const e5=RE(JSON.parse(fs.readFileSync("%s/model/model_tech.json")),L).score({...b,v5:%s,petitions:0}), e4=RE(JSON.parse(fs.readFileSync("%s/model/model.json")),L).score(b);
console.log(JSON.stringify([e5.risk.toFixed(2),e4.risk.toFixed(2)]));""" % (ROOT, ROOT, ROOT, json.dumps(V5), ROOT)
want5, want4 = json.loads(subprocess.run(["node", "-e", node], capture_output=True, text=True, check=True).stdout)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8124), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
             body=json.dumps(body(r.request.url.split("company=")[1].split("&")[0], {"1": True, "4": "noread"}.get(r.request.url.split("company=")[1][0], False)))))
    pg.goto("http://127.0.0.1:8124/check.html"); pg.wait_for_timeout(600)
    for num, want, words in (("10000001", want5, "young tech companies it had never seen"), ("20000002", want4, "Scored by version 4"),
                             ("40000004", want4, "Scored by version 4")):   # filing facts only, accounts not read electronically
        pg.fill("#cn", num); pg.click("#cnGo"); pg.wait_for_function("!document.querySelector('#cnGo').disabled"); pg.wait_for_timeout(1500)
        got, txt = pg.inner_text("#bigScore"), pg.inner_text("#score")
        print(num, "score", got, "expected", want, "| wording found:", words in txt)
        if got != want or words not in txt: bad.append(num)
    # a session saved before v5 (no filing.v5) is looked up again on the next visit, so a tech company gets the v5 score
    pg.unroute("**/lookup?**"); mode = {"v5": False}
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
             body=json.dumps(body("30000003", mode["v5"]))))
    pg.fill("#cn", "30000003"); pg.click("#cnGo"); pg.wait_for_function("!document.querySelector('#cnGo').disabled"); pg.wait_for_timeout(1200)
    old = "Scored by version 4" in pg.inner_text("#score")
    mode["v5"] = True; pg.goto("http://127.0.0.1:8124/check.html"); pg.wait_for_timeout(2500)
    got, txt = pg.inner_text("#bigScore"), pg.inner_text("#score")
    print("saved session: old visit on version 4:", old, "| next visit score", got, "expected", want5, "| v5 wording:", "young tech companies it had never seen" in txt)
    if not old or got != want5 or "young tech companies it had never seen" not in txt: bad.append("restore")
    b.close()
srv.shutdown()
if errs: bad.append(errs)
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
