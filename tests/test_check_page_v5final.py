# v5 amendment 6, then v5.1 (21 Dec 2026, construction and wholesale and retail): the final run's model scores construction, information and communication, professional services and
# wholesale and retail when the lookup carries the facts behind v5's new inputs (filing.v5 with read: true). Without them,
# the first three fall back to v4 (saying so) and wholesale and retail, which v4 couldn't rate, gets no rating. Expected
# scores come from the browser engine run directly in Node. Run from the repo root: python3 tests/test_check_page_v5final.py
import json, os, subprocess, threading, http.server, functools, sys
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
V5 = {"read": True, "delay_days": 181, "delay_prev": 200, "delay_trend": -19, "period_m": 12, "n_prev_accts": 8, "kind_down": 0, "aa01_24m": 0,
      "gc_heading": 0, "gc_mu": 0, "prior": {"fixed": 1200, "current": 60000, "equity": 20000, "cl": 30000, "debtors": 9000}}
SIC = {"c": "41201", "w": "45111"}   # construction, wholesale and retail
def body(num):
    kind, mode = {"1": "c5", "2": "c4", "3": "cn", "4": "w5", "5": "w4", "6": "wn"}[num[0]]   # first digit: sector and what was read
    f = {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0, "tm01": 0, "mr01": 0,
         "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0}
    if mode == "5": f["v5"] = V5
    elif mode == "n": f["v5"] = {k: V5[k] for k in ("delay_days", "delay_prev", "delay_trend", "period_m", "n_prev_accts", "kind_down", "aa01_24m")}
    return {"company": {"name": f"COMPANY {num} LIMITED", "number": num, "status": "active", "sics": [SIC[kind]], "sh01Dates": []}, "filing": f,
            "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000, "credLong": 5000,
                             "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2016-03-01", "off": None}], "charges": []}}
node = """const fs=require("fs"),RE=require("%s/model/engine.js"),L=JSON.parse(fs.readFileSync("%s/model/levers.json"));
const b={fixed:1000,current:50000,debtors:10000,cash:40000,credShort:30000,credLong:5000,equity:16000,reserve:-9000,cashPrior:60000,madeUp:"2025-12-31",
filed:"2026-06-30",incorporated:"2016-03-01",kind:"small",prevDaysLate:0,daysLate:0,tm01:0,mr01:0,sh01:1,confLate:0,ad01:0,gaz1:0,aud:0,dsWithdrawn:0,
sh01Dates:[],nDirectors:1};
const V=RE(JSON.parse(fs.readFileSync("%s/model/model_v51.json")),L), F=RE(JSON.parse(fs.readFileSync("%s/model/model.json")),L), v5=%s;
console.log(JSON.stringify({c5:V.score({...b,sector:"construction",v5,petitions:0}).risk.toFixed(2), c4:F.score({...b,sector:"construction"}).risk.toFixed(2),
  w5:V.score({...b,sector:"wholesale_retail",v5,petitions:0}).risk.toFixed(2)}));""" % (ROOT, ROOT, ROOT, ROOT, json.dumps(V5))
want = json.loads(subprocess.run(["node", "-e", node], capture_output=True, text=True, check=True).stdout)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8125), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
             body=json.dumps(body(r.request.url.split("company=")[1].split("&")[0]))))
    pg.goto("http://127.0.0.1:8125/check.html"); pg.wait_for_timeout(600)
    def look(num):
        pg.fill("#cn", num); pg.click("#cnGo"); pg.wait_for_function("!document.querySelector('#cnGo').disabled"); pg.wait_for_timeout(1500)
        return pg.inner_text("#bigScore"), pg.inner_text("#band"), pg.text_content("#score"), pg.inner_text("#cnMsg")
    for num, score, words in (("10000001", want["c5"], "Version 5, which it replaced"), ("20000002", want["c4"], "Scored by version 4: the newer model"),
                              ("30000003", want["c4"], "Scored by version 4: the newer model"), ("40000004", want["w5"], "wholesale and retail companies: AUC 0.77")):
        got, band, txt, msg = look(num)
        ok = got == score and words in txt and band.split(" ")[0] in ("Low", "Medium", "Higher") and (num[0] not in "14" or ("RunwayCheck version 5.1" in txt and "picked at random" in txt and "picked at random from the register" in txt))
        print(num, "score", got, "expected", score, "| band", band, "| wording found:", words in txt)
        if not ok: bad.append(num)
    for num in ("50000005", "60000006"):   # wholesale without the electronic details: no rating, and the reason
        got, band, txt, msg = look(num)
        ok = band == "Not rated" and "only from accounts filed electronically" in msg
        print(num, "band", band, "| message says why:", "only from accounts filed electronically" in msg)
        if not ok: bad.append(num)
    # typed-in figures for a wholesale company can't be scored (no electronic details), and the page says so
    pg.goto("http://127.0.0.1:8125/check.html"); pg.wait_for_timeout(600)
    opt = pg.inner_text("#sector option[value=wholesale_retail]")
    pg.select_option("#sector", "wholesale_retail"); pg.wait_for_timeout(500)
    band, txt = pg.inner_text("#band"), pg.text_content("#score")
    print("typed-in wholesale:", band, "| option:", opt, "| reason given:", "Not rated from these figures" in txt)
    if band != "Not rated" or "Not rated from these figures" not in txt or "lookup only" not in opt: bad.append("typed")
    b.close()
srv.shutdown()
if errs: bad.append(errs)
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
