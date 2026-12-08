# Runway v3, step 1: collect the new data (follows v3/PREREGISTRATION_v3.md).
# Run inside the v2.1 notebook after section 9 (needs api_get, process, search_range, data, data24, universe, ROOT):
#   V3_SMOKE = True   # first time: a quick check on a few companies; then set False for the full run
#   exec(requests.get("<raw URL of this file>").text)
# Everything is cached in Drive (ROOT/cache), so a disconnect loses nothing: just run the same two lines again.
import os, re, json, time, random, datetime as dt
from concurrent.futures import ThreadPoolExecutor

V3_SMOKE = globals().get("V3_SMOKE", True)
# New responses are cached on the Colab machine's own disk (Drive times out with this many small files);
# existing Drive cache files are still read. Progress files (jsonl) stay on Drive, so a disconnect loses at most 200 companies.
if "_cache_path_drive" not in globals():
    _cache_path_drive = _cache_path
    os.makedirs("/content/v3cache", exist_ok=True)
    def _cache_path(key, ext):
        p = _cache_path_drive(key, ext)
        try:
            if os.path.exists(p): return p
        except OSError: pass
        return "/content/v3cache/" + os.path.basename(p)
V3 = f"{ROOT}/v3_smoke" if V3_SMOKE else f"{ROOT}/v3"
os.makedirs(V3, exist_ok=True)
DIRECTOR_ROLES = {"director", "corporate-director", "nominee-director", "corporate-nominee-director"}
X_SICS = ["62020", "62090", "63990", "58290", "72190"]
t_start = time.time()

def _log(msg):
    print(f"[{(time.time() - t_start) / 60:5.1f} min | API calls {stats['calls']:,}, cached {stats['cached']:,}] {msg}", flush=True)

# ---------- 1. Innovate UK grants (two spreadsheets, downloaded once) ----------
IUK_URLS = ["https://www.ukri.org/wp-content/uploads/2022/03/IUK-181126-FundedProjectsBetween2004FinancialYear2015To2016.xlsx",
            "https://www.ukri.org/wp-content/uploads/2022/03/IUK-271126-FundedProjectsFinancialYear2016To2017ToPresent.xlsx"]
try:
    _pg = requests.get("https://www.ukri.org/publications/innovate-uk-funded-projects-since-2004/", timeout=60, headers={"User-Agent": "Mozilla/5.0"}).text
    _found = sorted(set(re.findall(r'https://www\.ukri\.org/wp-content/uploads/[^"\']+\.xlsx', _pg)))
    if any("unded" in u for u in _found): IUK_URLS = [u for u in _found if "unded" in u]
    _log(f"Innovate UK links found on the page: {_found}")
except Exception as e:
    _log(f"Could not read the UKRI page: {type(e).__name__}")
for i, u in enumerate(IUK_URLS):
    p = f"{ROOT}/v3_iuk_" + os.path.basename(u)
    if not os.path.exists(p) or os.path.getsize(p) < 100_000:
        try:
            r = requests.get(u, timeout=600, headers={"User-Agent": "Mozilla/5.0 (research)"})
            if r.status_code == 200 and len(r.content) > 100_000:
                open(p, "wb").write(r.content); _log(f"Innovate UK file {i + 1} saved ({len(r.content) / 1e6:.0f} MB)")
            else:
                _log(f"Innovate UK file {i + 1}: HTTP {r.status_code}, {len(r.content)} bytes. Grants will be skipped unless it downloads.")
        except Exception as e:
            _log(f"Innovate UK file {i + 1} failed: {type(e).__name__}. Grants will be skipped unless it downloads.")

# ---------- 2. Neighbouring sectors, training only (route 2) ----------
x_rec_path = f"{V3}/x_records.jsonl"
x_uni_path = f"{V3}/x_universe.csv"
if os.path.exists(x_uni_path):
    x_uni = pd.read_csv(x_uni_path, dtype=str)
else:
    rows = []
    years = [(f"{y}-01-01", f"{y}-12-31") for y in range(2008, 2020)]
    for sic in (X_SICS[:1] if V3_SMOKE else X_SICS):
        for a, b in (years[6:7] if V3_SMOKE else years):
            for it in search_range(sic, a, b, None):
                rows.append({"company_number": it.get("company_number"), "status": it.get("company_status"), "sic_hit": sic})
        _log(f"Sector {sic}: {len(rows):,} companies found so far")
    x_uni = pd.DataFrame(rows, columns=["company_number", "status", "sic_hit"]).drop_duplicates("company_number")
    x_uni = x_uni[~x_uni["company_number"].isin(set(universe["company_number"]) | V1_NUMBERS)]   # never overlap the main study
    x_uni.to_csv(x_uni_path, index=False)
rng = random.Random(SEED)
xi = sorted(x_uni[x_uni["status"].isin(INSOLVENT_STATUSES)]["company_number"]); rng.shuffle(xi)
xd = sorted(x_uni[x_uni["status"] == "dissolved"]["company_number"]); rng.shuffle(xd)
xa = sorted(x_uni[x_uni["status"] == "active"]["company_number"]); rng.shuffle(xa)
x_sample = (xi[:15] + xd[:10] + xa[:5]) if V3_SMOKE else (xi[:4000] + xd[:3200] + xa[:800])
_log(f"Neighbouring sectors: {len(x_uni):,} companies not in the main study; sampling {len(x_sample):,} "
     f"({min(len(xi), 4000)} insolvent-status, {min(len(xd), 3200)} dissolved, {min(len(xa), 800)} active)")

def _jsonl(path):
    out = []
    if os.path.exists(path):
        for l in open(path):
            try: out.append(json.loads(l))
            except Exception: pass
    return out

def _run_batch(items, fn, path, key, label):
    done = {r.get(key) for r in _jsonl(path)}
    todo = [x for x in items if x not in done]
    _log(f"{label}: {len(done):,} done, {len(todo):,} to go")
    buf = []
    def safe(x):
        try: return fn(x)
        except RuntimeError: raise
        except Exception as e: return {key: x, "error": type(e).__name__}
    with ThreadPoolExecutor(16) as pool:
        for i, rec in enumerate(pool.map(safe, todo), 1):
            buf.append(json.dumps(rec, default=str) + "\n")
            if i % 200 == 0 or i == len(todo):
                with open(path, "a") as fh: fh.writelines(buf)
                buf = []
                _log(f"{label}: {i:,}/{len(todo):,}")

_run_batch(x_sample, process, x_rec_path, "company_number", "Neighbouring-sector companies")

# ---------- 3. Charges, directors and their other appointments (routes F, B, P) ----------
def _pages(url, per=100, cap=500):
    items, start = [], 0
    while True:
        page = api_get(url, {"items_per_page": per, "start_index": start})
        if not page: break
        batch = page.get("items", []) or []
        items += batch; start += len(batch)
        if not batch or start >= int(page.get("total_results", page.get("total_count", 0)) or 0) or start >= cap: break
    return items

# Only directors serving at some point between 2 years before the earliest scoring date and 7 months after the
# latest are looked up in detail: every v3 feature uses directors serving on a scoring date, so this changes no feature.
WINDOW = {}
def _win(num, d):
    d = dt.date.fromisoformat(str(d)[:10]); lo, hi = WINDOW.get(num, (d, d)); WINDOW[num] = (min(lo, d), max(hi, d))
for _df in (data, data24):
    for _n, _f in zip(_df["company_number"], _df["filed"]): _win(_n, _f)
for _r in _jsonl(x_rec_path):
    if _r.get("filed"): _win(_r["company_number"], _r["filed"])
def _overlaps(num, on, off):
    if num not in WINDOW: return True
    lo, hi = WINDOW[num]; lo, hi = lo - dt.timedelta(days=731), hi + dt.timedelta(days=214)
    on = dt.date.fromisoformat(on[:10]) if on else None; off = dt.date.fromisoformat(off[:10]) if off else None
    return (on is None or on <= hi) and (off is None or off >= lo)

def people(num):
    charges = [{"created_on": c.get("created_on"), "delivered_on": c.get("delivered_on"),
                "entitled": [p.get("name") for p in (c.get("persons_entitled") or [])]} for c in _pages(f"/company/{num}/charges")]
    officers = []
    for o in _pages(f"/company/{num}/officers"):
        if o.get("officer_role") not in DIRECTOR_ROLES: continue
        link = ((o.get("links") or {}).get("officer") or {}).get("appointments")
        apps = []
        if link and _overlaps(num, o.get("appointed_on"), o.get("resigned_on")):
            page = api_get(link, {"items_per_page": 50}) or {}
            for a in page.get("items", []) or []:
                to = a.get("appointed_to") or {}
                apps.append({"company_number": to.get("company_number"), "status": to.get("company_status"),
                             "role": a.get("officer_role"), "on": a.get("appointed_on") or a.get("appointed_before"),
                             "off": a.get("resigned_on")})
        officers.append({"name": o.get("name"), "role": o.get("officer_role"), "on": o.get("appointed_on"),
                         "off": o.get("resigned_on"), "apps": apps})
    return {"company_number": num, "charges": charges, "officers": officers}

main_nums = sorted(set(data["company_number"]) | set(data24["company_number"]))
x_kept = [r["company_number"] for r in _jsonl(x_rec_path) if not r.get("drop") and r.get("label") is not None]
if V3_SMOKE: main_nums = main_nums[:40]
people_path = f"{V3}/people.jsonl"
_run_batch(main_nums + sorted(set(x_kept)), people, people_path, "company_number", "Charges and directors")

# ---------- 4. Insolvency dates for directors' other companies that are now insolvent ----------
others = set()
for r in _jsonl(people_path):
    for o in r.get("officers", []) or []:
        for a in o.get("apps", []) or []:
            if a.get("status") in INSOLVENT_STATUSES and a.get("company_number") != r["company_number"]:
                others.add(a["company_number"])
def other_case(num):
    d, t = insolvency_start(num)
    return {"company_number": num, "start": d.isoformat() if d else None, "type": t}
_run_batch(sorted(others), other_case, f"{V3}/other_insolvency.jsonl", "company_number", "Directors' other insolvent companies")

summary = {"smoke": V3_SMOKE, "minutes": round((time.time() - t_start) / 60, 1), "api_calls": stats["calls"],
           "x_universe": len(x_uni), "x_sampled": len(x_sample), "x_kept": len(set(x_kept)),
           "people_rows": len(_jsonl(people_path)), "other_insolvent": len(others),
           "iuk_files": sorted(f for f in os.listdir(ROOT) if f.startswith("v3_iuk_"))}
json.dump(summary, open(f"{V3}/collect_summary.json", "w"))
print("RUNWAY_V3_COLLECT:" + json.dumps(summary))
