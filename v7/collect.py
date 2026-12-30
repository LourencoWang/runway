# Runway v7: collect companies no version has seen (v7/PLAN.md). Kaggle, 12-hour sessions, each attached to the next:
#   STAGE = "v7"; exec(v4/runway_v4.py); exec(v5/phase1_inputs.py); exec(v7/collect.py)      (key: Kaggle secret CH_API_KEY)
import hashlib, random, time
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
V51_RUN = False
_s = requests.get(GH + "v5_1/collect.py", timeout=120).text; exec(_s, globals())     # v5's functions, the AA01 fix, SEEN51
for p in glob.glob(f"{ROOT}/v51_sample_*.json"): SEEN51 |= {n for n, _ in json.load(open(p))["companies"]}
# the website's lookups use the same allowance: take at most this many requests in any 5 minutes, and stop well before the daily refusal seen in v5
# (29 Dec: runs now follow each other, so the pace itself keeps any 24 hours under 52,000: 180 per 5 minutes; slower still until the first run's calls are a day old)
PER_5MIN, MAX_CALLS, SLOW_UNTIL = globals().get("PER_5MIN", 180), globals().get("MAX_CALLS", 52000), 1798588800
def _throttle():
    with _tl:
        now = time.time()
        while _calls and now - _calls[0] > 300: _calls.pop(0)
        if len(_calls) >= (60 if now < SLOW_UNTIL else PER_5MIN): time.sleep(300 - (now - _calls[0]) + 1)
        _calls.append(time.time())
COHORTS = {"old": (1990, 2007), "mid": (2008, 2019), "new": (2020, 2023)}
BLOCK = {"insolvent": 6, "dissolved": 4, "active": 5}; WAVE = globals().get("WAVE", 5)      # blocks per cell in one wave
# the directors' other companies (dates only are used: v7/cues.py, director_cues)
FETCH_APPOINTMENTS = True
_people0 = people
def people(num): r = _people0(num); r["apps_fetched"] = True; return r
# at this pace a batch of 1,000 could outlast Kaggle's 12 hours and lose everything: look at the clock, and save, every 100 companies
_batch0 = run_batch
def run_batch(items, fn, path, label, **k):
    items = list(items); done = {r.get("company_number") for r in jsonl(path) if not r.get("error")}; items = [x for x in items if x not in done]
    for i in range(0, len(items), 100): _batch0(items[i:i + 100], fn, path, label, **k)
def locked(num): return int(hashlib.sha256(("v7-lock|" + num).encode()).hexdigest(), 16) % 10 < 3
FAILED_STATUS = "liquidation,administration,receivership,insolvency-proceedings"

def cell(sec, co):
    """Every unseen company of a sector and age group by status, shuffled once; saved, so later sessions carry on in the same order."""
    path = f"{ROOT}/v7_cell_{sec}_{co}.json"
    if os.path.exists(path): return json.load(open(path))
    lo, hi = COHORTS[co]; got = {}
    for name, extra in (("insolvent", {"company_status": FAILED_STATUS}), ("active", {"company_status": "active"}),
                        ("dissolved", {"company_status": "dissolved", "dissolved_from": "2015-01-01"})):
        S, hits = set(), 0
        for sic in SECTORS[sec]:
            p = {"sic_codes": sic, "incorporated_from": f"{lo}-01-01", "incorporated_to": f"{hi}-12-31", "company_type": "ltd", "size": 5000, **extra}
            first = api_get("/advanced-search/companies", {**p, "start_index": 0}) or {}; n = int(first.get("hits", 0) or 0); hits += n; items = list(first.get("items", []))
            if n > 5000:                                   # a thin even slice of a very big list is enough: one page from each year
                for y in range(lo, hi + 1): items += (api_get("/advanced-search/companies", {**p, "incorporated_from": f"{y}-01-01", "incorporated_to": f"{y}-12-31", "start_index": 0}) or {}).get("items", [])
            S |= {i["company_number"] for i in items if sector_of(",".join(i.get("sic_codes") or [])) == sec}
        S = sorted(S - SEEN51 - V1_NUMBERS if isinstance(V1_NUMBERS, set) else S - SEEN51); random.Random(f"v7-{sec}-{co}-{name}").shuffle(S)
        got[name] = {"universe": max(hits, len(S)), "list": S[:9000]}
    json.dump(got, open(path, "w")); sync(force=True); log(f"cell {sec} {co}: " + json.dumps({k: [v["universe"], len(v["list"])] for k, v in got.items()})); return got

def wave(k):
    out = []
    for sec in SECTOR_ORDER:
        for co in COHORTS:
            c = cell(sec, co); lo = k * WAVE
            for b in range(lo, lo + WAVE):
                part = {s: c[s]["list"][b * n:(b + 1) * n] for s, n in BLOCK.items()}
                if all(len(part[s]) == n for s, n in BLOCK.items()): out += [(num, sec, co, s) for s in BLOCK for num in part[s]]
    return out
def v7_process(t):
    num, sec, co, s = t; rec = v5_process(num, sec, s)
    rec.update(test=False, cohort=co, locked=locked(num), stratum=s); return rec

try:
    # companies collected before the directors' other companies were being fetched: fill them in (the rest comes from the saved downloads)
    miss = [r["company_number"] for r in jsonl(f"{ROOT}/v7_people.jsonl") if not r.get("error") and not r.get("apps_fetched")]
    if miss: run_batch(miss, people, f"{ROOT}/v7_people_apps.jsonl", "v7 directors' other companies")
    k = 0
    while k < 400:
        W = wave(k)
        if not W: break
        T = {t[0]: t for t in W}
        if stats["calls"] > MAX_CALLS: raise OutOfTime(f"{stats['calls']:,} requests used, leaving the rest of today's allowance")
        run_batch(list(T), lambda n: v7_process(T[n]), f"{ROOT}/v7_records.jsonl", f"v7 wave {k}")
        kept = [r["company_number"] for r in jsonl(f"{ROOT}/v7_records.jsonl") if r["company_number"] in T and not r.get("drop")]
        run_batch(kept, people, f"{ROOT}/v7_people.jsonl", f"v7 wave {k} directors and charges"); k += 1
        if k % 5 == 0 or k == 1:
            R = [r for r in jsonl(f"{ROOT}/v7_records.jsonl") if not r.get("drop")]; o = [x for r in R if not r["locked"] for x in r["obs"] if not x.get("drop")]
            print("RUNWAY_V7_COLLECT:" + json.dumps({"waves": k, "companies": len(R), "locked": sum(r["locked"] for r in R), "open_accounts": len(o), "open_failed": sum(x["label12"] for x in o), "calls": stats["calls"]}), flush=True)
    print("RUNWAY_V7_COLLECT_DONE", flush=True)
except OutOfTime as e: sync(force=True); print(f"RUNWAY_V7_PAUSED: {e}", flush=True)
except RuntimeError as e:
    if "API key rejected" not in str(e): raise
    sync(force=True); print(f"RUNWAY_V7_PAUSED: key refused ({e})", flush=True)
R = [r for r in jsonl(f"{ROOT}/v7_records.jsonl") if not r.get("drop")]
print("RUNWAY_V7_TOTAL:" + json.dumps({"companies": len(R), "locked": sum(r["locked"] for r in R), "calls": stats["calls"], "hours": round((time.time() - T0) / 3600, 1)}), flush=True)
