# What is said first about a rating (audit, 22 Dec 2026): bad news since the accounts outranks a calm score, an expired or
# out-of-scope rating says so, a going concern mention is shown, and a worrying score always gets a reason.
import copy, functools, http.server, json, sys, threading
from playwright.sync_api import sync_playwright
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); bad.append(what) if not ok else None
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=".")); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
def walk(o):
    if isinstance(o, dict):
        if (o.get("filing") or {}).get("v5", {}) and (o["filing"]["v5"] or {}).get("read") and o.get("balanceSheet") and "company" in o: yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
G = {x["company"]["sics"][0]: x for x in walk(json.load(open("tests/fixtures/score_core_cases.json")))}
def mk(sic, num, inc="2018-05-01", filed="2026-06-30", **k):
    x = copy.deepcopy(G[sic]); c, f = x["company"], x["filing"]
    c.update(number=num, name=f"TEST {num} LTD", status=k.get("status", "active"), insolvencyHistory=False, strikeOff=None, since=[], incorporated=inc, accountsOverdue=k.get("over", False), accountsDue="2030-01-01")
    f.update(filed=filed, madeUp=k.get("madeUp", "2025-12-31"), incorporated=inc); f["v5"].update(gc_mu=k.get("gc", 0), gc_heading=0, gc_section=k.get("gc", 0)); x["history"] = []; return x
C = {"70000101": mk("62012", "70000101"), "70000102": mk("58210", "70000102", "1994-06-14", "2024-07-01", madeUp="2024-03-31"), "70000103": mk("62012", "70000103", gc=1, over=True), "70000105": mk("62012", "70000105"), "70000106": mk("62012", "70000106", status="administration")}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.clock.install(time="2026-12-22T12:00:00Z")
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(C[r.request.url.split("company=")[1].split("&")[0]])))
    pg.route("**/visit**", lambda r: r.fulfill(status=204, body="")); pg.route("https://*.supabase.co/**", lambda r: r.abort())
    pg.route("**/gazette/c01.json", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"70000101": [["2450", "2026-12-04", "1"]]})))
    page = open("check.html", encoding="utf-8").read(); assert page.count("const INT = new Set(") == 1   # let the test reach the page's own reasons text
    page = page.replace("const INT = new Set(", "window.__t = { push: pushList, last: () => last };\nconst INT = new Set(")
    pg.route("**/check.html**", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=page))
    def go(n):
        pg.goto(f"{base}/check.html?company={n}"); pg.wait_for_function("n => document.getElementById('coCells').textContent.includes(n) && document.getElementById('band').textContent !== '-'", arg=n); pg.clock.run_for(2000); pg.wait_for_timeout(600)
        return pg.inner_text("#band"), pg.inner_text("#score"), pg.evaluate("document.getElementById('band').style.color"), pg.inner_text("#win")
    t = go("70000101"); check(t[0] == "Serious warning" and "petition to wind it up" in t[1] and "matters more than the score" in t[1], "a petition since the accounts outranks a Low score")
    check("come through" not in t[3], "no 'come through' line beside a petition")
    t = go("70000102"); check(t[0] == "Low risk" and "Weak evidence" in t[1] and "ended on" in t[1] and "times in 100" not in t[1], "expired and older than the training companies: says so, no borrowed accuracy")
    t = go("70000103"); check("going concern" in t[1] and "accounts are overdue" in t[1] and t[0] == "Low risk", "going concern mention and overdue accounts are said beside the band")
    t = go("70000105"); check(t[0] == "Low risk" and "Weak" not in t[1] and "going concern" not in t[1] and "come through" in t[3], "a quiet company is unchanged")
    t = go("70000106"); check(t[0] == "Serious warning" and "is in administration" in t[1] and "Medium" not in t[0], "a company already in administration never shows a green Low")
    C["70000106"]["company"]["status"] = "liquidation"; C["70000106"]["filing"]["solventLiquidation"] = True
    t = go("70000106"); check(t[0] == "Low risk" and "closing it by choice" in t[1], "a solvent winding-up isn't shown as a failure")
    C["70000106"]["filing"]["solventLiquidation"] = False
    t = go("70000106"); check(t[0] == "Serious warning" and "is in liquidation" in t[1], "an insolvent liquidation still is")
    C["70000103"]["filing"]["v5"] = {**C["70000103"]["filing"]["v5"], "gc_section": 0}
    t = go("70000103"); check("going concern" not in t[1], "a clean auditor's report doesn't set off the going concern warning")
    w = pg.evaluate("""() => { const last = __t.last(), r = { band: "High", sector: "tech", S: last.S, raw: { ...last.raw, employees: 3 }, sv: Object.fromEntries(Object.keys(last.sv).map(k => [k, 0])) }; r.sv.employees = 1; return __t.push(r); }""")
    check("Staff: 3 employees" in w and "No single warning sign" in w, "a worrying score driven by staff numbers says so")
    check(not errs, f"no page errors {errs}"); b.close()
print("FAILED" if bad else "PASS"); sys.exit(1 if bad else 0)
