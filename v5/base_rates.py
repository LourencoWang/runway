# How often do companies in each of Runway's sectors actually become insolvent in a year? Needed to turn the model's
# ranking into honest real-world odds (results/calibration_study.md). Free data only, no Companies House API requests:
#   companies on the register by sector and status   <- Companies House free company data (monthly snapshot)
#   insolvency notices in the last 12 months          <- The Gazette (v5/gazette.py), members' voluntary liquidations excluded
# Rate = companies in the sector with a qualifying notice in the 12 months / companies in the sector that were active or
# entered insolvency in that time. An estimate: notices are matched by the company number printed in them (about half carry one).
# Usage: python v5/base_rates.py OUTDIR   (writes OUTDIR/base_rates.json)
import csv, datetime as dt, io, json, os, re, sys, urllib.request, zipfile
OUTDIR = sys.argv[1]; os.makedirs(OUTDIR, exist_ok=True)   # not "out": v5/gazette.py uses that name
M = json.load(open("model/model.json")); SICS = {s: set(M["sector_sics"][s]) for s in M["sector_order"]}
H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}
page = urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html", headers=H), timeout=120).read().decode()
name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0)
zpath = f"{OUTDIR}/{name}"
if not os.path.exists(zpath): urllib.request.urlretrieve(f"https://download.companieshouse.gov.uk/{name}", zpath)
# 1. Gazette notices for the last 12 full months
today = dt.date.today(); first = today.replace(day=1); months = []
t = first
for _ in range(12):
    t = (t - dt.timedelta(days=1)).replace(day=1); months.append((t.year, t.month))
P1 = OUTDIR; GAZETTE_MONTHS = sorted(months); GAZETTE_CODES = "2410,2421,2441,2450,2452"
exec(open("v5/gazette.py").read())
hit = set()
for y, m in GAZETTE_MONTHS:
    for line in open(f"{OUTDIR}/gazette/{y}_{m:02d}.jsonl"):
        r = json.loads(line)
        if r.get("company_number"): hit.add(r["company_number"])
# 2. Register snapshot: sector and status of every company
def sector(sics):
    for s in M["sector_order"]:
        if SICS[s] & sics: return s
    return None
counts = {s: {"active": 0, "insolvent_12m": 0, "register_rows": 0} for s in M["sector_order"]}
with zipfile.ZipFile(zpath) as z:
    f = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8", errors="replace")
    rd = csv.reader(f); hdr = [h.strip() for h in next(rd)]
    iN, iS = hdr.index("CompanyNumber"), hdr.index("CompanyStatus"); iSic = [k for k, h in enumerate(hdr) if h.startswith("SICCode.SicText")]
    for row in rd:
        sics = {row[k].split(" ")[0].strip() for k in iSic if k < len(row) and row[k]}
        s = sector(sics)
        if not s: continue
        c = counts[s]; c["register_rows"] += 1
        num = row[iN].strip().upper(); num = num.zfill(8) if num.isdigit() else num
        if num in hit: c["insolvent_12m"] += 1
        elif row[iS].strip().lower() == "active": c["active"] += 1
res = {"snapshot": name, "gazette_months": [f"{y}-{m:02d}" for y, m in GAZETTE_MONTHS], "notices_with_company_number": len(hit), "sectors": {}}
for s, c in counts.items():
    base = c["active"] + c["insolvent_12m"]
    res["sectors"][s] = {**c, "annual_rate": round(c["insolvent_12m"] / base, 5) if base else None, "one_in": round(base / c["insolvent_12m"]) if c["insolvent_12m"] else None}
json.dump(res, open(f"{OUTDIR}/base_rates.json", "w"), indent=1)
print(json.dumps(res, indent=1))
