# Runway reader audit: runs both balance-sheet readers (the website's JavaScript one and the model's Python one) on
# thousands of real, already-downloaded iXBRL accounts and checks every result against the accounts' own arithmetic.
# Run in the Colab session after the v2.1 notebook cells (it uses that session's api_get and the Drive cache, so it
# makes no new Companies House requests for documents already saved):
#   AUDIT_N = 3000; exec(requests.get("https://raw.githubusercontent.com/LourencoWang/runway/<commit>/v4/audit_reader.py").text)
import os, re, json, time, pickle, random, shutil, subprocess, collections, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import requests
from lxml import etree

AUDIT_N = globals().get("AUDIT_N", 3000)
COMMIT = globals().get("AUDIT_COMMIT", "main")
RAW = f"https://raw.githubusercontent.com/LourencoWang/runway/{COMMIT}"
OUT = globals().get("AUDIT_OUT", "/content/drive/MyDrive/runway_v2/reader_audit"); WORK = globals().get("AUDIT_WORK", "/content/reader_audit")
os.makedirs(OUT, exist_ok=True); os.makedirs(f"{WORK}/docs", exist_ok=True)
T0 = time.time()
def say(m): print(f"[{(time.time() - T0) / 60:5.1f} min] {m}", flush=True)

# ---- the model's reader: the "reading accounts" section of v4/runway_v4.py, exactly as the pipeline uses it
src = requests.get(f"{RAW}/v4/runway_v4.py", timeout=60).text
sec = src[src.index("# ======================================================================= reading accounts"):src.index("# ======================================================================= one company")]
PY = {"re": re, "dt": dt, "etree": etree}; exec(sec, PY)

# ---- the website's reader: worker/worker.js run in Node
JS_OK = False
try:
    if not shutil.which("node") or int(subprocess.run(["node", "-v"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")[0]) < 16:
        subprocess.run("curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs", shell=True, capture_output=True)
    open(f"{WORK}/worker.mjs", "w").write(requests.get(f"{RAW}/worker/worker.js", timeout=60).text)
    open(f"{WORK}/run.mjs", "w").write('''import { parseIxbrl, balanceSheetFrom } from "./worker.mjs"; import fs from "fs";
const out = [];
for (const line of fs.readFileSync(process.argv[2], "utf8").trim().split("\\n")) { const j = JSON.parse(line);
  try { const doc = fs.readFileSync(j.path, "utf8"); out.push({ id: j.id, bs: balanceSheetFrom(parseIxbrl(doc), j.made_up) }); }
  catch (e) { out.push({ id: j.id, error: String(e).slice(0, 200) }); } }
fs.writeFileSync(process.argv[3], out.map(o => JSON.stringify(o)).join("\\n"));''')
    JS_OK = subprocess.run(["node", "-v"], capture_output=True).returncode == 0
except Exception as e: say(f"Node setup failed ({type(e).__name__}); the website reader will be skipped")
say(f"readers ready (website reader {'on' if JS_OK else 'OFF'})")

# ---- sample companies and their latest readable accounts (from the v3 context file: filings already downloaded)
CTXS = globals().get("CTX") or pickle.load(open("/content/drive/MyDrive/runway_v2/v3/ctx.pkl", "rb"))
nums = sorted(CTXS); random.Random(42).shuffle(nums)
def latest(ctx):
    acc = [a for a in ctx.get("accts", []) if a.get("meta") and a.get("made_up") and a.get("filed") and str(a["filed"]) <= "2025-11-30"]
    return max(acc, key=lambda a: a["filed"]) if acc else None
def fetch(num):
    a = latest(CTXS[num])
    if not a: return None
    try:
        meta = api_get(a["meta"])
        if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): return None
        content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
    except Exception: return None
    if not content: return None
    p = f"{WORK}/docs/{num}.html"; open(p, "wb").write(content)
    return {"id": num, "made_up": str(a["made_up"]), "path": p, "kind": a.get("kind")}
items, k = [], 0
with ThreadPoolExecutor(16) as pool:
    while len(items) < AUDIT_N and k < len(nums):
        batch = nums[k:k + 400]; k += 400
        items += [x for x in pool.map(fetch, batch) if x]
        say(f"documents: {len(items):,} readable of {k:,} companies tried")
items = items[:AUDIT_N]

# ---- run the website reader on all of them in one Node process
JS = {}
if JS_OK:
    open(f"{WORK}/in.jsonl", "w").write("\n".join(json.dumps(x) for x in items))
    r = subprocess.run(["node", f"{WORK}/run.mjs", f"{WORK}/in.jsonl", f"{WORK}/out.jsonl"], capture_output=True, text=True, cwd=WORK, timeout=3600)
    if r.returncode: say("website reader failed: " + r.stderr[-400:])
    else: JS = {j["id"]: j for j in map(json.loads, open(f"{WORK}/out.jsonl").read().strip().split("\n"))}
say(f"website reader done for {len(JS):,}")

# ---- known tags (anything else at the balance sheet date is reported, to find tags the readers don't use)
KNOWN = set(a for v in PY["ALIASES"].values() for a in v) | set(PY["CAP_ALIASES"] + PY["PREM_ALIASES"] + PY["EXTRA_CL"] + PY["EXTRA_LT"])
def near(x, d): return abs((dt.date.fromisoformat(x) - d).days) <= 7
def tol(ta): return max(1000, abs(ta) * 0.01)
def meta_of(content):
    s = content[:200000].decode("utf8", "ignore")
    gen = re.search(r'<meta[^>]+name="(?:generator|Generator|author)"[^>]+content="([^"]{1,60})', s) or re.search(r'(IRIS|Sage|CaseWare|TaxCalc|Taxfiler|BTCSoftware|Xero|FreeAgent|Capium|Acorah|Bright|Digita|Absolute|VT Final|Datatracks|Companies House)', s)
    tax = re.search(r'(frs-?10[25][^"/]*?-20\d\d|FRS-?10[25]|ifrs[^"/]{0,20}20\d\d|uk-gaap[^"/]{0,10})', s, re.I)
    return (gen.group(1).strip() if gen else "unknown"), (tax.group(1).lower() if tax else "unknown")

rows, examples = [], collections.defaultdict(list)
UNK_ALL, UNK_BAD = collections.Counter(), collections.Counter()
MEM_ALL, MEM_NORES = collections.Counter(), collections.Counter()   # dimension members, to spot new ways of tagging the reserve
for it in items:
    content = open(it["path"], "rb").read(); mu = dt.date.fromisoformat(it["made_up"])
    doc = PY["read_doc"](content); py = PY["balance_sheet"](doc, mu) if doc else None
    js = (JS.get(it["id"]) or {}).get("bs")
    gen, tax = meta_of(content)
    members = set(m.split(":")[-1] for m in re.findall(rb"explicitMember[^>]*>\s*([^<\s]+)\s*<", content[:3_000_000]) for m in [m.decode("utf8", "ignore")])
    r = {"id": it["id"], "gen": gen, "tax": tax, "py_read": py is not None, "js_read": js is not None}
    d = py["date"] if py else None
    f = (doc["facts"].get(d) or {}) if (doc and d) else {}
    if py:
        ta = (py["fixed"] or 0) + py["current"]
        r["py_balanced"] = bool(py["balanced_as_read"]); r["py_plugged"] = py.get("plugged") is not None
        parts = sum(v for v in (py.get("stocks"), py.get("debtors"), py.get("cash")) if v and v > 0)
        r["py_parts_ok"] = parts <= py["current"] * 1.02 + 1
        for fld in ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve", "cash_prior"]: r["py_has_" + fld] = py.get(fld) is not None
        # retained earnings present in the document (plain or as an equity component) but not picked up
        has_res = any(a in f for a in PY["ALIASES"]["reserve"]) or "res" in (doc["eqbal"].get(d) or {})
        r["reserve_missed"] = has_res and py.get("reserve") is None
        MEM_ALL.update(members)
        if py.get("reserve") is None: MEM_NORES.update(members)
        # share capital + premium + reserve should equal equity when all are tagged
        cap = PY["pick"](f, PY["CAP_ALIASES"]) if PY["pick"](f, PY["CAP_ALIASES"]) is not None else (doc["eqbal"].get(d) or {}).get("cap")
        prem = PY["pick"](f, PY["PREM_ALIASES"]) or (doc["eqbal"].get(d) or {}).get("prem") or 0
        if cap is not None and py.get("reserve") is not None and py.get("equity") is not None:
            other = py["equity"] - (cap + prem + py["reserve"])   # revaluation and other reserves make up any difference
            r["equity_components_ok"] = abs(other) <= tol(ta) or abs(other) < abs(py["equity"]) * 0.5
        nca = PY["pick"](f, "nca")
        if nca is not None and py.get("cl") is not None: r["nca_ok"] = abs((py["current"] - py["cl"]) - nca) <= tol(ta)
        unk = [n for n in f if n.split("|")[0] not in KNOWN]
        UNK_ALL.update(set(unk))
        if not r["py_balanced"]: UNK_BAD.update(set(unk))
    if py and js:
        pairs = {"fixed": "fixed", "current": "current", "stocks": "stocks", "debtors": "debtors", "cash": "cash", "equity": "equity", "reserve": "reserve", "cash_prior": "cashPrior"}
        if not r.get("py_plugged"): pairs.update({"cl": "credShort"})
        r["disagree"] = [k for k, j in pairs.items() if (py.get(k) is None) != (js.get(j) is None) or (py.get(k) is not None and abs(py[k] - js[j]) > 1)]
        jta = (js.get("fixed") or 0) + (js.get("current") or 0)
        if js.get("equity") is not None and js.get("credShort") is not None:
            r["js_balanced"] = abs(jta - js["credShort"] - (js.get("credLong") or 0) - (js.get("provisions") or 0) - js["equity"]) <= tol(jta)
    rows.append(r)
    for chk, bad in (("unbalanced", py and not r.get("py_balanced")), ("parts", py and not r.get("py_parts_ok", True)), ("reserve_missed", r.get("reserve_missed")),
                     ("nca", r.get("nca_ok") is False), ("disagree", bool(r.get("disagree"))), ("js_unbalanced", r.get("js_balanced") is False), ("unread", not py)):
        if bad and len(examples[chk]) < 25:
            examples[chk].append({"id": it["id"], "made_up": it["made_up"], "gen": gen, "tax": tax, "disagree": r.get("disagree"),
                                  "py": {k: py.get(k) for k in ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve", "cash_prior", "plugged"]} if py else None,
                                  "js": js, "facts_at_date": {k: v for k, v in list(f.items())[:60]},
                                  "dimensioned_equity": doc["eqbal"].get(d) if doc and d else None,
                                  "dates_in_doc": sorted(doc["facts"])[:12] if doc else None})

N = len(rows); pct = lambda key, base=None: round(100 * sum(1 for r in rows if r.get(key)) / max(1, sum(1 for r in rows if (base is None or r.get(base)))), 1)
read = [r for r in rows if r["py_read"]]
summ = {"documents": N, "py_read_pct": pct("py_read"), "js_read_pct": pct("js_read"), "website_reader_ran": JS_OK,
        "of_read": {"balanced_as_read_pct": round(100 * sum(r["py_balanced"] for r in read) / max(1, len(read)), 1),
                    "plugged_pct": round(100 * sum(r["py_plugged"] for r in read) / max(1, len(read)), 1),
                    "parts_ok_pct": round(100 * sum(r["py_parts_ok"] for r in read) / max(1, len(read)), 1),
                    "reserve_missed": sum(1 for r in read if r.get("reserve_missed")),
                    "nca_mismatch": sum(1 for r in read if r.get("nca_ok") is False),
                    "equity_components_off": sum(1 for r in read if r.get("equity_components_ok") is False),
                    "found_pct": {f: round(100 * sum(r["py_has_" + f] for r in read) / max(1, len(read)), 1) for f in ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve", "cash_prior"]}},
        "website_vs_model": {"compared": sum(1 for r in rows if "disagree" in r), "any_disagreement": sum(1 for r in rows if r.get("disagree")),
                             "by_field": dict(collections.Counter(x for r in rows for x in r.get("disagree", [])).most_common()),
                             "website_unbalanced": sum(1 for r in rows if r.get("js_balanced") is False)},
        "unbalanced_by_software": {g: [sum(1 for r in read if r["gen"] == g and not r["py_balanced"]), sum(1 for r in read if r["gen"] == g)] for g, _ in collections.Counter(r["gen"] for r in read).most_common(15)},
        "unbalanced_by_taxonomy": {t: [sum(1 for r in read if r["tax"] == t and not r["py_balanced"]), sum(1 for r in read if r["tax"] == t)] for t, _ in collections.Counter(r["tax"] for r in read).most_common(10)},
        "unknown_tags_in_unbalanced": [(t, UNK_BAD[t], UNK_ALL[t]) for t, _ in UNK_BAD.most_common(40)],
        "dimension_members_where_reserve_missing": [(m, MEM_NORES[m], MEM_ALL[m]) for m, _ in MEM_NORES.most_common(30)],
        "minutes": round((time.time() - T0) / 60, 1)}
json.dump(summ, open(f"{OUT}/audit_summary.json", "w"), indent=1, default=str)
json.dump(examples, open(f"{OUT}/audit_examples.json", "w"), default=str)
with open(f"{OUT}/audit_rows.jsonl", "w") as fh: fh.writelines(json.dumps(r, default=str) + "\n" for r in rows)
print("RUNWAY_AUDIT:" + json.dumps(summ, default=str)[:3000])
