# The "On the public record" panel on check.html: Gazette insolvency notices (by company number, and by exact name when a
# notice prints no number), a strike-off under way, and a recent move of the registered office to an address insolvency
# practitioners use. Uses the real files in assets/data/gazette and mocked lookups. The panel must never change the score.
import json, glob, os, threading, functools, datetime as dt
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
G = os.path.join(ROOT, "assets/data/gazette")
today = dt.date.today()

def pick_number(code):
    for f in sorted(glob.glob(f"{G}/c*.json")):
        for k, v in json.load(open(f)).items():
            if k.isdigit() and [x[0] for x in v] == [code]: return k, v[0]
def pick_name(code):
    for f in sorted(glob.glob(f"{G}/n[a-z].json")):
        for k, v in json.load(open(f)).items():
            if k.isalpha() and len(k) > 10 and [x[0] for x in v] == [code] and v[0][1] >= "2025-06-01": return k, v[0]

pet_no, pet = pick_number("2450")
cvl_name, cvl = pick_name("2441")
ip = json.load(open(f"{G}/ip.json")); top_pc = max(ip, key=ip.get); pc = top_pc[:-3] + " " + top_pc[-3:]
recent = (today - dt.timedelta(days=40)).isoformat()

bs = {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 20000, "credLong": 0,
      "provisions": None, "equity": 31000, "reserve": -5000, "cashPrior": 60000}
filing = {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2017-08-21", "kind": "small", "prevDaysLate": 0, "tm01": 0,
          "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0}
def co(number, name, **kw):
    c = {"name": name, "number": number, "status": "active", "sics": ["62012"], "incorporated": "2017-08-21"}; c.update(kw)
    return {"company": c, "filing": filing, "balanceSheet": bs, "notes": [], "history": [], "people": {"directors": [], "charges": []}}
CASES = {
    pet_no: co(pet_no, "PETITION TEST LIMITED"),
    "22222222": co("22222222", cvl_name.upper() + " LIMITED"),                       # matched on the exact name only
    "33333333": co("33333333", "OFFICE MOVE TEST LTD", office={"postcode": pc, "careOf": True, "moved": recent}),
    "44444444": co("44444444", "STRIKE OFF TEST LTD", strikeOff={"proposed": recent, "voluntary": False, "stopped": None}),
    "55555555": co("55555555", "QUIET TEST LTD", office={"postcode": "ZZ9 9ZZ", "careOf": False, "moved": recent}),
    "66666666": co("66666666", cvl_name.upper() + " LIMITED", incorporated=(today - dt.timedelta(days=5)).isoformat()),   # same name, newer company
}

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = ThreadingHTTPServer(("127.0.0.1", 8124), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
ok = True
def check(cond, msg):
    global ok
    print(("PASS " if cond else "FAIL ") + msg); ok = ok and cond

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        n = r.request.url.split("company=")[1].split("&")[0]
        r.fulfill(status=200, content_type="application/json", body=json.dumps(CASES[n]), headers={"Access-Control-Allow-Origin": "*"})
    pg.route("**/lookup?**", route)
    pg.goto("http://127.0.0.1:8124/check.html"); pg.wait_for_timeout(600)
    check(pg.is_hidden("#alerts"), "hidden for the example")
    def look(n):
        pg.fill("#cn", n); pg.click("#cnGo"); pg.wait_for_timeout(1200)
        return (pg.is_visible("#alerts"), pg.inner_text("#alerts") if pg.is_visible("#alerts") else "", pg.inner_text("#bigScore"), pg.inner_text("#band"))
    v, t, s1, _ = look(pet_no)
    check(v and "petition to wind it up" in t.lower() and "serious" in t, f"petition by number shown ({pet_no})")
    check(f"/notice/{pet[2]}" in pg.inner_html("#alerts"), "links to the notice")
    v, t, s2, _ = look("22222222")
    check(v and "can't pay its debts" in t and "matched on the exact company name" in t, "name-only notice shown with the name caveat")
    v, t, _, _ = look("66666666")
    check(not v, "name-only notice older than the company is ignored")
    v, t, s3, _ = look("33333333")
    check(v and "insolvency practitioners use" in t and pc in t, "office moved to an insolvency practitioner postcode")
    v, t, _, _ = look("44444444")
    check(v and "proposed striking it off" in t, "compulsory strike-off under way")
    v, t, s5, _ = look("55555555")
    check(not v, "nothing shown for a quiet company")
    check(s1 == s2 == s3 == s5, f"score unchanged by the panel ({s1}, {s2}, {s3}, {s5})")
    pg.reload(); pg.wait_for_timeout(1500)
    check(not pg.is_visible("#alerts"), "restored quiet company stays quiet")
    look(pet_no); pg.reload(); pg.wait_for_timeout(1500)
    check(pg.is_visible("#alerts") and "petition" in pg.inner_text("#alerts"), "restored session shows the panel again")
    pg.click('[data-p="seed"]'); pg.wait_for_timeout(300)
    check(pg.is_hidden("#alerts"), "hidden again after choosing an example")
    pg.fill("#batchIn", f"55555555, {pet_no}"); pg.click("#batchGo"); pg.wait_for_timeout(5000)
    first = pg.inner_text("#batchTbl tbody tr:first-child")
    check("On the public record" in first and pet_no in first, "batch puts the company with a petition first")
    check(not errs, f"no page errors {errs}")
    b.close()
srv.shutdown()
print("PASS" if ok else "FAIL"); raise SystemExit(0 if ok else 1)
