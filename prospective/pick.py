# Prospective log, step 1: choose which companies to check today. See prospective/README.md.
# Needs WORK/sector_map.tsv.gz (v5/sector_map.py) and WORK/archive/*.jsonl.gz (newest days of the accounts archive).
# Writes WORK/todo.json. On the first run it also fixes the frozen group (prospective/frozen_cohort.json), which never changes.
# Usage: python prospective/pick.py WORK [FROZEN_PER_DAY] [NEW_PER_DAY]
import datetime as dt, glob, gzip, hashlib, json, os, sys

WORK = sys.argv[1]
FROZEN_PER_DAY = int(sys.argv[2]) if len(sys.argv) > 2 else 100
NEW_PER_DAY = int(sys.argv[3]) if len(sys.argv) > 3 else 150
FROZEN_SIZE = 2000
ADDED_SIZE = 500
HERE = os.path.dirname(os.path.abspath(__file__))
model = lambda f: json.load(open(os.path.join(HERE, "..", "model", f)))
RATED_V4 = set(model("model.json")["ship_sectors"])          # the sectors rated on the first day, which fixed the frozen group
# every sector the website rates today: some (wholesale and retail) are rated only by the newer models
RATED = RATED_V4.union(*(model(f)["ship_sectors"] for f in ("model_tech.json", "model_v5.json", "model_v51.json")))
today = dt.datetime.now(dt.timezone.utc).date().isoformat()
h = lambda s: hashlib.sha256(s.encode()).hexdigest()

# companies the site rates: active private limited companies in a rated sector
sector, snapshot = {}, ""
with gzip.open(f"{WORK}/sector_map.tsv.gz", "rt", encoding="utf-8") as f:
    snapshot = f.readline().lstrip("# ").strip(); next(f)
    for line in f:
        num, sec, status, cat, inc = line.rstrip("\n").split("\t")
        if sec in RATED and status == "Active" and cat == "Private Limited Company": sector[num] = sec
print(f"rated companies on the register ({snapshot}): {len(sector):,}")

# what has already been logged, by group
done = {"frozen": set(), "frozen_added": set(), "new_filing": set()}
for p in glob.glob(os.path.join(HERE, "log", "*.jsonl")):
    for line in open(p):
        r = json.loads(line); key = r["company_number"] if r["cohort"].startswith("frozen") else (r["company_number"], r.get("archive_made_up"))
        done.setdefault(r["cohort"], set()).add(key)

# 1. the frozen group: chosen once, by a rule anyone can re-run (lowest SHA-256 of "runway-frozen|" + number)
FP = os.path.join(HERE, "frozen_cohort.json")
if not os.path.exists(FP):
    pick = sorted((n for n in sector if sector[n] in RATED_V4), key=lambda n: h("runway-frozen|" + n))[:FROZEN_SIZE]
    json.dump({"chosen_on": today, "register_snapshot": snapshot, "size": len(pick),
               "rule": f"active private limited companies in the rated sectors {sorted(RATED_V4)}; the {FROZEN_SIZE} with the lowest SHA-256 of 'runway-frozen|' + company number",
               "companies": [{"company_number": n, "sector": sector[n]} for n in pick]}, open(FP, "w"), indent=0)
FROZEN = json.load(open(FP))
todo = [{"company_number": c["company_number"], "cohort": "frozen", "sector": c["sector"]}
        for c in FROZEN["companies"] if c["company_number"] not in done["frozen"]][:FROZEN_PER_DAY]

# 1b. sectors the website started rating later get their own frozen group, chosen once by the same rule. The first group is
# never touched, and the two are never mixed: each line says which one it belongs to.
AP = os.path.join(HERE, "frozen_added.json"); later = RATED - RATED_V4
if later and not os.path.exists(AP):
    pick = sorted((n for n in sector if sector[n] in later), key=lambda n: h("runway-frozen|" + n))[:ADDED_SIZE]
    json.dump({"chosen_on": today, "register_snapshot": snapshot, "size": len(pick),
               "rule": f"active private limited companies in the sectors rated since the first group was chosen {sorted(later)}; the {ADDED_SIZE} with the lowest SHA-256 of 'runway-frozen|' + company number",
               "companies": [{"company_number": n, "sector": sector[n]} for n in pick]}, open(AP, "w"), indent=0)
if os.path.exists(AP):
    todo += [{"company_number": c["company_number"], "cohort": "frozen_added", "sector": c["sector"]}
             for c in json.load(open(AP))["companies"] if c["company_number"] not in done["frozen_added"]][:FROZEN_PER_DAY // 2]

# 2. new filings: companies in the rated sectors whose accounts appeared in the newest archived days
new = {}
for p in sorted(glob.glob(f"{WORK}/archive/*.jsonl.gz")):
    day = os.path.basename(p)[len("accounts-"):-len(".jsonl.gz")]
    for line in gzip.open(p, "rt", encoding="utf-8"):
        r = json.loads(line); n = r.get("company")
        if n in sector and (n, r.get("made_up")) not in done["new_filing"]: new[n] = (day, r.get("made_up"))
order = sorted(new, key=lambda n: h(today + "|" + n))[:NEW_PER_DAY]
todo += [{"company_number": n, "cohort": "new_filing", "sector": sector[n], "archive_day": new[n][0], "archive_made_up": new[n][1]} for n in order]

json.dump({"date": today, "register_snapshot": snapshot, "todo": todo}, open(f"{WORK}/todo.json", "w"))
print(f"today: {sum(t['cohort'] == 'frozen' for t in todo)} from the frozen group "
      f"({len(done['frozen'])} of {FROZEN['size']} already logged), {sum(t['cohort'] == 'frozen_added' for t in todo)} from the added group, {sum(t['cohort'] == 'new_filing' for t in todo)} new filings")
