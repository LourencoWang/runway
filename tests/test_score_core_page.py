# The shared rating logic (assets/score-core.js) gives the same answer as the check page, on companies chosen to reach every
# branch: v5 and v4 tech, wholesale and retail with and without the v5 facts, sectors that aren't rated, no SIC code, dormant
# accounts, no balance sheet, figures that don't add up, accounts in dollars, a risky company, first accounts, pence in the figures.
# Each company is looked up on the real check page (lookups mocked) and scored in Node with RunwayScore.fromLookup; the two must
# match, and both must match tests/fixtures/score_core_cases.json (which tests/test_score_core.mjs also checks in Node alone).
# Run from the repo root: python3 tests/test_score_core_page.py   (--write rewrites the fixture from the page)
import json, os, sys, subprocess, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
V5 = {"read": True, "delay_days": 181, "delay_prev": 200, "delay_trend": -19, "period_m": 12, "n_prev_accts": 8, "kind_down": 0, "aa01_24m": 0,
      "gc_heading": 0, "gc_mu": 0, "prior": {"fixed": 1200, "current": 60000, "equity": 20000, "cl": 30000, "debtors": 9000}}
def base(num, sics, **kw):
    d = {"company": {"name": f"CASE {num} LIMITED", "number": num, "status": "active", "sics": sics, "sh01Dates": [], "accountsDue": "2027-09-30"},
         "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0,
                    "tm01": 0, "mr01": 0, "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0},
         "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000,
                          "credLong": 5000, "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
         "notes": [], "history": [], "people": {"directors": [{"on": "2016-03-01", "off": None}, {"on": "2018-01-01", "off": "2026-09-01"}], "charges": []}}
    for k, v in kw.items():
        if v is None: d[k] = None
        else: d[k].update(v) if isinstance(d.get(k), dict) else d.__setitem__(k, v)
    return d
RISKY = {"fixed": 0, "current": 21000, "debtors": 18000, "cash": 3000, "credShort": 160000, "credLong": 40000, "equity": -179000, "reserve": -420000, "cashPrior": 95000}
CASES = [
    ("tech, v5 facts", base("70000001", ["62012"], filing={"v5": V5})),
    ("tech, no v5 facts", base("70000002", ["62012"])),
    ("wholesale, v5 facts", base("70000003", ["46900"], filing={"v5": V5})),
    ("wholesale, no v5 facts", base("70000004", ["46900"])),
    ("real estate", base("70000005", ["68100"])),
    ("farming, outside the sectors", base("70000006", ["01110"])),
    ("no SIC code", base("70000007", [])),
    ("dormant", base("70000008", ["62012"], filing={"dormant": True})),
    ("no balance sheet", base("70000009", ["62012"], balanceSheet=None)),
    ("doesn't add up", base("70000010", ["41201"], balanceSheet={"equity": 90000})),
    ("in dollars", base("70000011", ["62012"], balanceSheet={"currency": "USD"})),
    ("risky tech", base("70000012", ["62012"], balanceSheet=RISKY, filing={"daysLate": 120, "prevDaysLate": 60, "confLate": 2, "tm01": 3, "gaz1": 1})),
    ("risky construction", base("70000013", ["41201"], balanceSheet=RISKY, filing={"daysLate": 45, "tm01": 2, "mr01": 1})),
    ("risky professional, v5", base("70000014", ["69201"], balanceSheet=RISKY, filing={"v5": V5, "daysLate": 30, "tm01": 2})),
    ("first accounts", base("70000015", ["62012"], filing={"incorporated": "2025-03-01"})),
    ("pence in the figures", base("70000016", ["58210"], balanceSheet={"fixed": 1000.6, "current": 50000.4, "cash": 39999.5, "equity": 16000.49})),
    ("info and comm, v5", base("70000017", ["58210"], filing={"v5": V5, "sh01": 0})),
    ("missing equity", base("70000018", ["62012"], balanceSheet={"equity": None})),
    ("no filing", base("70000019", ["62012"], filing=None, balanceSheet=None)),
    ("liquidation", base("70000020", ["62012"], company={"status": "liquidation"})),
]
BY = {d["company"]["number"]: d for _, d in CASES}
FIX = f"{ROOT}/tests/fixtures/score_core_cases.json"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8131), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
page = {}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                                                 body=json.dumps(BY[r.request.url.split("company=")[1].split("&")[0]])))
    pg.goto("http://127.0.0.1:8131/check.html"); pg.wait_for_timeout(600)
    for label, d in CASES:
        n = d["company"]["number"]
        pg.fill("#cn", n); pg.click("#cnGo"); pg.wait_for_function("!document.querySelector('#cnGo').disabled"); pg.wait_for_timeout(200)
        page[n] = {"label": label, "bigScore": pg.inner_text("#bigScore"), "band": pg.inner_text("#band")}
        if label == "liquidation":   # the page covers a Low or Medium with a red headline for a failed company; the shared core keeps the model's own band
            assert page[n]["band"] == "Serious warning", page[n]; page[n]["band"] = "Low risk"
    b.close()
srv.shutdown()
# the same companies in Node
js = """const RS = require(%s), fs = require("fs"), path = require("path"), ROOT = %s;
const get = u => Promise.resolve(fs.existsSync(path.join(ROOT, u)) ? new Response(fs.readFileSync(path.join(ROOT, u))) : new Response("", { status: 404 }));
(async () => { const out = {};
  for (const d of %s) { const DS = RS.dataStore(get); await DS.load(d.company.number, d.company.name);
    const o = RS.fromLookup(d, { data: DS }); out[d.company.number] = { bigScore: o.score_text || "-", band: RS.bandLabel(o), state: o.state, model: o.model, why: o.why_not_rated }; }
  console.log(JSON.stringify(out)); })();""" % (json.dumps(ROOT + "/assets/score-core.js"), json.dumps(ROOT), json.dumps([d for _, d in CASES]))
core = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
bad = []
for n, v in page.items():
    c = core[n]; same = c["bigScore"] == v["bigScore"] and c["band"] == v["band"]
    print(("ok   " if same else "FAIL ") + f"{v['label']}: page {v['bigScore']} {v['band']} | core {c['bigScore']} {c['band']} (model {c['model']}){' | ' + c['why'] if c['why'] else ''}")
    if not same: bad.append(n)
states = {c["state"] for c in core.values()}
if not {"scored", "uncovered", "dormant", "waiting", "blocked"} <= states: bad.append("not every state reached: " + str(states))
if len({v["band"] for v in page.values() if "risk" in v["band"]}) < 3: bad.append("cases don't reach all three bands")
if errs: bad.append("page errors " + "; ".join(errs[:2]))
if "--write" in sys.argv:
    json.dump({"note": "Written by tests/test_score_core_page.py from the real check page; checked in Node by tests/test_score_core.mjs",
               "cases": [{"label": l, "lookup": d, "page": {"bigScore": page[d["company"]["number"]]["bigScore"], "band": page[d["company"]["number"]]["band"]}} for l, d in CASES]},
              open(FIX, "w"), indent=1)
    print("wrote", FIX)
else:
    fx = {c["lookup"]["company"]["number"]: c["page"] for c in json.load(open(FIX))["cases"]}
    for n, v in page.items():
        if fx.get(n) != {"bigScore": v["bigScore"], "band": v["band"]}: bad.append(f"{v['label']}: page differs from the fixture {fx.get(n)}")
print("differences:", bad[:5]); print("PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
