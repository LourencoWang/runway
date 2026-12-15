"""v5's new inputs: the website (worker/worker.js v5Raw + model/engine.js v5Inputs) must compute exactly what training
computes (extra_for in v5/phase1_inputs.py) on the same accounts and filing history. Made-up documents cover prior-year
figures or none, staff, tax, director loans, turnover and profit, going-concern wording, late and changed filing patterns,
plus one real filing (the current / non-current one). Run from the repo root: python3 tests/test_v5_inputs_parity.py"""
import json, os, random, subprocess, sys, datetime as dt, math
REPO = os.path.abspath(os.path.dirname(__file__) + "/.."); os.chdir(REPO)
src = open("v4/runway_v4.py").read().split("\n")
sec = lambda a, b: "\n".join(src[a - 1:b - 1])
L = {l.split("=")[-1].strip(): i + 1 for i, l in enumerate(src) if l.startswith("# =====")}
starts = sorted(i + 1 for i, l in enumerate(src) if l.startswith("# ====="))
def section(title):
    a = next(i for i in starts if title in src[i - 1]); b = next((j for j in starts if j > a), len(src) + 1); return sec(a, b)
g = {"STAGE": "export"}
exec(sec(1, starts[0]), g)                                        # imports and flags
g["D"] = lambda s: dt.date.fromisoformat(str(s)[:10]) if s and str(s)[:4].isdigit() else None
for t in ("settings", "reading accounts", "one company"): exec(section(t), g)
exec(open("v5/phase1_inputs.py").read(), g)

def ctx(i, date, member=None, dim="EquityClassesDimension", start=None):
    seg = f'<xbrli:segment><xbrldi:explicitMember dimension="core:{dim}">core:{member}</xbrldi:explicitMember></xbrli:segment>' if member else ""
    per = f"<xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{date}</xbrli:endDate>" if start else f"<xbrli:instant>{date}</xbrli:instant>"
    return f'<xbrli:context id="{i}"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>{seg}</xbrli:entity><xbrli:period>{per}</xbrli:period></xbrli:context>'
def fact(n, r, v, sign=False): return f'<ix:nonFraction name="core:{n}" contextRef="{r}" unitRef="GBP" decimals="0"{" sign=\"-\"" if sign else ""}>{v:,}</ix:nonFraction>'
rng = random.Random(3)
def make_doc(d, p, opts):
    cs = [ctx("c", d), ctx("d", d, start=(dt.date.fromisoformat(d) - dt.timedelta(days=364)).isoformat())]
    fs = []
    def bs(r, scale):
        cur = int(80000 * scale); cl = int(50000 * scale * opts["lev"]); fx = int(20000 * scale)
        fs.extend([fact("FixedAssets", r, fx), fact("CurrentAssets", r, cur), fact("Debtors", r, int(cur * .4)), fact("CashBankOnHand", r, int(cur * .5)),
                   fact("NetCurrentAssetsLiabilities", r, abs(cur - cl), cur - cl < 0), fact("TotalAssetsLessCurrentLiabilities", r, abs(fx + cur - cl), fx + cur - cl < 0),
                   fact("NetAssetsLiabilities", r, abs(fx + cur - cl), fx + cur - cl < 0), fact("Equity", r, abs(fx + cur - cl), fx + cur - cl < 0)])
        cs.append(ctx(r + "w", r == "c" and d or p, "WithinOneYear", "MaturitiesOrExpirationPeriodsDimension"))
        fs.append(fact("Creditors", r + "w", cl))
    bs("c", 1.0)
    if p:
        cs += [ctx("p", p), ctx("pd", p, start=(dt.date.fromisoformat(p) - dt.timedelta(days=364)).isoformat())]; bs("p", opts["growth"])
    if opts["emp"]: fs.append(fact("AverageNumberEmployeesDuringPeriod", "d", opts["emp"]));
    if opts["emp"] and p: fs.append(fact("AverageNumberEmployeesDuringPeriod", "pd", opts["emp"] + 3))
    if opts["tax"]: fs.append(fact("TaxationSocialSecurityPayable", "c", opts["tax"], opts["tax_neg"]))
    if opts["tax"] and p: fs.append(fact("OtherTaxationSocialSecurityPayable", "p", opts["tax"] // 2))
    if opts["dl"]:
        cs.append(ctx("cdl", d, "Director1", "DirectorsDimension")); fs.append(fact("AmountsOwedToDirectors", "cdl", opts["dl"] * 3)); fs.append(fact("AmountsOwedToDirectors", "c", opts["dl"]))
    if opts["tv"] is not None: fs.append(fact("TurnoverRevenue", "d", opts["tv"]))
    if opts["op"]: fs.append(fact("OperatingProfitLoss", "d", abs(opts["op"]), opts["op"] < 0))
    if opts["pl"]: fs.append(fact("ProfitLoss", "d", abs(opts["pl"]), opts["pl"] < 0))
    words = {0: "", 1: "<p>Material uncertainty related to going concern</p>", 2: "<p>There is a material uncertainty which may cast doubt on the going concern basis.</p>",
             3: "<p>The directors have not identified any material uncertainties relating to going concern.</p>"}[opts["gc"]]
    return ('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"><body>'
            + "".join(cs) + words + "".join(fs) + "</body></html>")
cases = []
for k in range(40):
    d = dt.date(2025, rng.choice([3, 6, 12]), 28 if rng.random() < .5 else 30 if rng.random() < .5 else 15)
    p = (d - dt.timedelta(days=rng.choice([365, 366, 180, 400]))) if rng.random() < .8 else None
    opts = {"lev": rng.choice([.3, .9, 1.6]), "growth": rng.choice([.7, 1.0, 1.4]), "emp": rng.choice([0, 4, 25]), "tax": rng.choice([0, 1200, 9000]),
            "tax_neg": rng.random() < .3, "dl": rng.choice([0, 0, 2500]), "tv": rng.choice([None, 0, 150000]), "op": rng.choice([0, 12000, -8000]),
            "pl": rng.choice([0, 0, 5000, -3000]), "gc": rng.choice([0, 0, 1, 2, 3])}
    doc = make_doc(d.isoformat(), p.isoformat() if p else None, opts)
    num = f"{10000000 + k}"; filed = d + dt.timedelta(days=rng.choice([60, 250, 300, 400]))
    hist = [{"category": "accounts", "type": "AA", "date": filed.isoformat(), "description": rng.choice(["accounts-with-accounts-type-micro-entity", "accounts-with-accounts-type-small", "accounts-with-accounts-type-full"]),
             "description_values": {"made_up_date": d.isoformat()}, "links": {"document_metadata": f"/meta/{num}/0"}}]
    for j in range(rng.choice([0, 1, 2, 4])):
        md = d - dt.timedelta(days=365 * (j + 1) + rng.choice([0, 30, -40])); fd = md + dt.timedelta(days=rng.choice([100, 270, 330]))
        hist.append({"category": "accounts", "type": "AA", "date": fd.isoformat(), "description": rng.choice(["accounts-with-accounts-type-micro-entity", "accounts-with-accounts-type-small", "accounts-with-accounts-type-full"]),
                     "description_values": {"made_up_date": md.isoformat()}, "links": {"document_metadata": f"/meta/{num}/{j + 1}"}})
    for j in range(rng.choice([0, 0, 1, 2])):
        hist.append({"category": "accounts", "type": "AA01", "date": (filed - dt.timedelta(days=rng.choice([30, 500, 800]))).isoformat(), "description": "change-account-reference-date"})
    hist.sort(key=lambda f: f["date"], reverse=True)
    cases.append({"num": num, "made_up": d.isoformat(), "filed": filed.isoformat(), "doc": doc, "filings": hist})
eos = open("tests/fixtures/eos_fi_doc.xhtml").read()
cases.append({"num": "12174675", "made_up": "2026-03-31", "filed": "2026-12-08", "doc": eos, "filings": [
    {"category": "accounts", "type": "AA", "date": "2026-12-08", "description": "accounts-with-accounts-type-full", "description_values": {"made_up_date": "2026-03-31"}, "links": {"document_metadata": "/meta/eos/0"}},
    {"category": "accounts", "type": "AA", "date": "2025-12-20", "description": "accounts-with-accounts-type-small", "description_values": {"made_up_date": "2025-04-07"}, "links": {"document_metadata": "/meta/eos/1"}}]})

# ---- training's numbers
NAMES = ["delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m", "d_equity_ta", "g_ta", "g_current",
         "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta", "turnover_ta", "margin", "roa", "gc_heading", "gc_mu"]
py = []
for c in cases:
    g["all_filings"] = lambda n, c=c: c["filings"]
    g["api_get"] = lambda url, accept=None, raw=False, params=None, c=c: (c["doc"].encode() if raw else {"resources": {"application/xhtml+xml": {}}, "links": {"document": "/doc/" + url}})
    o = g["extra_for"]({"company_number": c["num"], "made_up": c["made_up"], "filed": c["filed"]})
    py.append({k: (None if (o.get(k) is None or (isinstance(o.get(k), float) and math.isnan(o[k]))) else float(o[k])) for k in NAMES} | {"_miss": o.get("p1_miss")})
json.dump([{k: c[k] for k in ("num", "made_up", "filed", "doc", "filings")} for c in cases], open("/tmp/v5par_cases.json", "w"))
js = r'''
import { parseIxbrl, balanceSheetFrom, v5Raw } from "./worker/worker.js";
import { createRequire } from "module"; import fs from "fs";
const RunwayEngine = createRequire(import.meta.url)("./model/engine.js");
const MODEL = JSON.parse(fs.readFileSync("model/model.json", "utf8"));
const E = RunwayEngine(MODEL, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
const day = s => new Date(s + "T00:00:00Z");
const kind = d => /micro/i.test(d) ? "micro" : /full|group/i.test(d) ? "full" : "small";
const out = [];
for (const c of JSON.parse(fs.readFileSync("/tmp/v5par_cases.json", "utf8"))) {
  const accts = c.filings.filter(f => f.category === "accounts" && f.description_values && f.description_values.made_up_date && f.links && f.links.document_metadata)
    .map(f => ({ madeUp: day(f.description_values.made_up_date), filed: day(f.date), kind: kind(f.description) })).sort((a, b) => b.filed - a.filed);
  const aa01 = c.filings.filter(f => f.type === "AA01" && f.date).map(f => day(f.date));
  const a = accts.find(x => x.madeUp.toISOString().slice(0, 10) === c.made_up && x.filed.toISOString().slice(0, 10) === c.filed);
  const facts = parseIxbrl(c.doc), bs = balanceSheetFrom(facts, c.made_up), r = v5Raw(a, accts, aa01, facts, bs);
  const n = v => v === null || v === undefined ? NaN : v;
  const ta = n(bs && bs.fixed) * 0 + ((bs && bs.fixed) || 0) + n(bs && bs.current);
  const f = E.v5Inputs(r, ta, n(bs && bs.current), n(bs && bs.credShort), n(bs && bs.equity), n(bs && bs.debtors), NaN);
  out.push(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, Number.isNaN(v) ? null : v])));
}
console.log(JSON.stringify(out));
'''
open("/tmp/v5par.mjs", "w").write(js.replace("./worker/", REPO + "/worker/").replace("./model/engine.js", REPO + "/model/engine.js").replace('"model/model.json"', f'"{REPO}/model/model.json"'))
res = json.loads(subprocess.run(["node", "/tmp/v5par.mjs"], capture_output=True, text=True, check=True).stdout)
bad = 0
for c, p, j in zip(cases, py, res):
    for k in NAMES:
        a, b = p[k], j.get(k)
        same = (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 1e-9 * max(1, abs(a)))
        if not same:
            bad += 1
            if bad <= 15: print(f"FAIL {c['num']} {k}: training {a} website {b}  (python note: {p['_miss']})")
print(f"{len(cases)} filings x {len(NAMES)} inputs: {bad} differences")
filled = {k: sum(p[k] is not None for p in py) for k in NAMES}
print("inputs present (training):", filled)
print("PASS" if bad == 0 and all(v > 0 for v in filled.values()) else "FAIL"); sys.exit(0 if bad == 0 else 1)
