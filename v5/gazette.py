# Runway v5: every corporate insolvency notice in The Gazette since 2011, with company numbers and dates. Free, no
# Companies House calls. One file per month (resumable), combined into gazette.jsonl. Needs P1 (a folder) defined.
# Each row: id, code (Gazette notice code), category (its name), published (date), company_number, title.
import os, re, json, time, threading, requests, datetime as dt
from concurrent.futures import ThreadPoolExecutor
GDIR = f"{P1}/gazette"; os.makedirs(GDIR, exist_ok=True)
BASE = "https://www.thegazette.co.uk/all-notices/notice/data.json"
H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}
# 2410 administrators appointed, 2421 receivers appointed, 2431 members' (solvent) winding-up resolutions, kept only to exclude them,
# 2441 creditors' winding-up resolutions, 2450 winding-up petitions, 2452 winding-up orders, 2461 petitions dismissed
CODES = globals().get("GAZETTE_CODES", "2410,2421,2431,2441,2450,2452,2461")
NUM = re.compile(r"Company\s*(?:Registration\s*)?(?:Number|No\.?)\s*[:.]?\s*([A-Z]{0,2}\d{5,8})", re.I)
def page(start, end, k, size=100):
    for attempt in range(6):
        try:
            r = requests.get(BASE, params={"noticetypes": CODES, "start-publish-date": start, "end-publish-date": end,
                                           "results-page-size": size, "results-page": k}, headers=H, timeout=60)
            if r.status_code == 200:
                try: return r.json()
                except ValueError: return json.loads(r.text, strict=False)   # a few notices hold a raw line break inside a string
        except Exception: pass
        time.sleep(5 * (attempt + 1))
    return None
def rows_of(j):
    out = []
    for e in (j or {}).get("entry", []) or []:
        content = str(e.get("content") or ""); cat = e.get("category") or {}
        nums = sorted(set(n.upper().zfill(8) if n.isdigit() else n.upper() for n in NUM.findall(content)))
        base = {"id": str(e.get("id", "")).rstrip("/").split("/")[-1], "code": str(e.get("f:notice-code", "")),
                "category": cat.get("@term") if isinstance(cat, dict) else str(cat), "published": str(e.get("published", ""))[:10],
                "title": str(e.get("title", ""))[:120]}
        for n in nums or [None]: out.append({**base, "company_number": n})
    return out
def month(y, m):
    path = f"{GDIR}/{y}_{m:02d}.jsonl"
    if os.path.exists(path): return path, "cached"
    start = dt.date(y, m, 1); end = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    rows, k, seen = [], 1, set()
    while True:
        j = page(start.isoformat(), end.isoformat(), k)
        if j is None: return path, "failed"
        batch = rows_of(j); ids = {r["id"] for r in batch}
        if not batch or ids <= seen: break                     # no more pages (or the page number is being ignored)
        seen |= ids; rows += batch; k += 1
        total = int(j.get("f:total") or 0)
        if len(seen) >= total: break
    with open(path + ".tmp", "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    os.replace(path + ".tmp", path); return path, f"{len(seen)} notices"
# check the feed answers as expected before the long run
j1, j2 = page("2023-01-01", "2023-01-31", 1, 5), page("2023-01-01", "2023-01-31", 2, 5)
ids1, ids2 = {r["id"] for r in rows_of(j1)}, {r["id"] for r in rows_of(j2)}
print("RUNWAY_GZ:" + json.dumps({"check": {"total_jan_2023": (j1 or {}).get("f:total"), "pages_differ": bool(ids1 and ids2 and not ids1 & ids2),
                                           "codes": sorted({r["code"] + " " + str(r["category"]) for r in rows_of(j1)})}}), flush=True)
months = globals().get("GAZETTE_MONTHS") or [(y, m) for y in range(2011, 2027) for m in range(1, 13) if dt.date(y, m, 1) <= dt.date(2026, 11, 1)]
done = 0
with ThreadPoolExecutor(4) as pool:
    for (path, status), (y, m) in zip(pool.map(lambda ym: month(*ym), months), months):
        done += 1
        if m == 12 or status == "failed": print(f"gazette {y}-{m:02d}: {status} ({done}/{len(months)})", flush=True)
with open(f"{P1}/gazette.jsonl", "w") as out:
    for y, m in months:
        p = f"{GDIR}/{y}_{m:02d}.jsonl"
        if os.path.exists(p): out.write(open(p).read())
import pandas as pd
gz = pd.read_json(f"{P1}/gazette.jsonl", lines=True)
print("RUNWAY_GZ:" + json.dumps({"rows": len(gz), "with_company_number": int(gz["company_number"].notna().sum()),
                                 "companies": int(gz["company_number"].nunique()),
                                 "by_code": gz.groupby(["code", "category"]).size().sort_values(ascending=False).head(25).reset_index().values.tolist()}, default=str), flush=True)
print("RUNWAY_GZ_DONE", flush=True)
