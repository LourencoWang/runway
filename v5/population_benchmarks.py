# "Typical" balance-sheet figures for each sector, from ordinary companies rather than the model's training sample.
# The training sample deliberately holds many companies that failed, so its middle values are not what a typical company
# looks like. These come from every accounts filing in Runway's accounts archive (Companies House's free daily bulk files)
# by active private limited companies in the sector, one filing per company (the latest), read with the same reader and
# formulas as the model (v4/runway_v4.py: balance_sheet, build, filters).
# Needs WORK/sector_map.tsv.gz (v5/sector_map.py) and WORK/archive/accounts-*.jsonl.gz.
# Writes OUT (assets/data/benchmarks.js), which the check page uses for its "typical" figures.
# Usage: python v5/population_benchmarks.py WORK OUT
import datetime as dt, glob, gzip, json, os, sys, tempfile
WORK, OUT = sys.argv[1], sys.argv[2]
os.environ["RUNWAY_ROOT"] = tempfile.mkdtemp(prefix="bench_"); os.environ["CH_API_KEY"] = ""
g = {"STAGE": "export", "__name__": "bench"}
exec(open("v4/runway_v4.py").read(), g)
pd, np = g["pd"], g["np"]
M = json.load(open("model/model.json"))
KEYS = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51", "cash_change"]

sector, snapshot = {}, ""
with gzip.open(f"{WORK}/sector_map.tsv.gz", "rt", encoding="utf-8") as f:
    snapshot = f.readline().lstrip("# ").strip(); next(f)
    for line in f:
        num, sec, status, cat, inc = line.rstrip("\n").split("\t")
        if status == "Active" and cat == "Private Limited Company": sector[num] = (sec, inc)

latest, days = {}, []
for p in sorted(glob.glob(f"{WORK}/archive/accounts-*.jsonl.gz")):
    days.append(os.path.basename(p)[9:19])
    for line in gzip.open(p, "rt", encoding="utf-8"):
        r = json.loads(line); n = r.get("company")
        if n in sector and r.get("made_up") and (n not in latest or r["made_up"] > latest[n]["made_up"]): latest[n] = r
rows = []
for n, r in latest.items():
    try: bs = g["balance_sheet"](r["doc"], dt.date.fromisoformat(r["made_up"]))
    except Exception: bs = None
    if not bs: continue
    sec, inc = sector[n]
    age = (dt.date.fromisoformat(r["made_up"]) - dt.date.fromisoformat(inc)).days / 365.25 if inc else np.nan
    rows.append({"company_number": n, "sector": sec, "made_up": r["made_up"], "age": age, **{k: bs.get(k) for k in g["NUM_COLS"] if k in bs}})
d = pd.DataFrame(rows)
d = g["filters"](g["build"](d))          # same formulas and the same minimum size and data rules as the model
out = {"built": dt.date.today().isoformat(), "register_snapshot": snapshot, "archive_days": [days[0], days[-1]] if days else None,
       "n_archive_days": len(days), "note": "Middle values among active private limited companies in the sector whose accounts are in Runway's accounts archive (latest filing each).",
       "sectors": {}}
for s, x in d.groupby("sector"):
    med = {}
    for k in KEYS:
        v = x[k].replace([np.inf, -np.inf], np.nan).dropna()      # 'no debt' cases are left out of the middle value
        med[k] = round(float(v.median()), 4) if len(v) >= 200 else None
    out["sectors"][s] = {"companies": int(len(x)), "median": med}
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
open(OUT, "w").write("// Typical balance-sheet figures by sector from ordinary companies' accounts, not the model's failure-heavy training sample.\n"
                     "// Built by v5/population_benchmarks.py; used only for the check page's 'typical' figures, never for the score.\n"
                     "const BENCH = " + json.dumps(out, separators=(",", ":")) + ";\n")
print(json.dumps({k: v for k, v in out.items() if k != "sectors"}), json.dumps({s: v["companies"] for s, v in out["sectors"].items()}))
