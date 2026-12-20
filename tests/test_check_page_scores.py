# Scores a set of synthetic companies through the real check page (single lookups, the batch check and a restored
# session) and writes what the page shows, so a change to how the page loads its data can be checked for identical output.
# Run from the repo root: python3 tests/test_check_page_scores.py OUT.json   (serves the repo on a local port)
#   or: python3 tests/test_check_page_scores.py --check   (compares scores and bands with tests/fixtures/check_page_scores.json)
import json, sys, os, threading, http.server, functools, random
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
IUK = json.load(open(f"{ROOT}/assets/data/iuk_v4.json"))
random.seed(7)
crn = [k for k in IUK["crn"] if k.isdigit()]
picks = random.sample(crn, 25) + ["00000001", "12345678", "99999999"]
names = random.sample(list(IUK["name"]), 12)
cos = [{"number": n, "name": f"COMPANY {n} LIMITED"} for n in picks]
cos += [{"number": f"{1000000 + k:08d}", "name": nm.upper() + " LIMITED"} for k, nm in enumerate(names)]
def body(c):
    return {"company": {"name": c["name"], "number": c["number"], "status": "active", "sics": ["62012"], "sh01Dates": []},
            "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0,
                       "tm01": 0, "mr01": 0, "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0},
            "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000,
                             "credLong": 5000, "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
            "notes": [], "history": [], "people": {"directors": [{"on": "2016-03-01", "off": None}], "charges": []}}
BY = {c["number"]: c for c in cos}
if sys.argv[1:] == ["--companies"]:   # the same lookups for tests/test_score_core.mjs, which scores them in Node
    print(json.dumps([body(c) for c in cos])); sys.exit(0)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8123), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
out = {"single": {}, "batch": None, "restored": None}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []; got = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("request", lambda r: got.append(r.url.split("8123")[-1]) if "/assets/data/" in r.url else None)
    def route(r):
        u = r.request.url; num = u.split("company=")[1].split("&")[0]
        r.fulfill(status=200, content_type="application/json", body=json.dumps(body(BY[num])), headers={"Access-Control-Allow-Origin": "*"})
    pg.route("**/lookup?**", route)
    pg.goto("http://127.0.0.1:8123/check.html"); pg.wait_for_timeout(600)
    for c in cos:
        pg.fill("#cn", c["number"]); pg.click("#cnGo"); pg.wait_for_function("!document.querySelector('#cnGo').disabled"); pg.wait_for_timeout(250)
        out["single"][c["number"]] = {k: pg.inner_text("#" + k) for k in ("bigScore", "band", "drivers")}
    pg.fill("#batchIn", " ".join(c["number"] for c in cos[:20])); pg.click("#batchGo")
    pg.wait_for_function("!document.querySelector('#batchGo').disabled", timeout=120000)
    out["batch"] = pg.inner_text("#batchTbl")
    pg.reload(); pg.wait_for_timeout(1500)   # the last single lookup is restored from the saved session
    out["restored"] = {k: pg.inner_text("#" + k) for k in ("bigScore", "band", "drivers")}
    out["errors"] = errs; out["data_requests"] = sorted(set(got))
    b.close()
srv.shutdown()
print(len(out["single"]), "companies | errors:", errs, "| data files fetched:", len(out["data_requests"]))
if sys.argv[1] == "--check":
    fx = json.load(open(f"{ROOT}/tests/fixtures/check_page_scores.json")); bad = []
    for k, v in fx["single"].items():
        got = {f: out["single"][k][f] for f in ("bigScore", "band")}
        if got != v: bad.append((k, v, got))
    if {f: out["restored"][f] for f in ("bigScore", "band")} != fx["restored"]: bad.append(("restored", fx["restored"], out["restored"]))
    if out["batch"] != fx["batch"]: bad.append(("batch", "table differs", ""))
    if errs: bad.append(("page errors", errs, ""))
    print("differences:", bad[:5]); print("PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
json.dump(out, open(sys.argv[1], "w"), indent=1)
