# Runway site data (not a model input): recent corporate insolvency notices from The Gazette, split into small files so
# the check page can warn about a company that already has a winding-up petition, an administration or a liquidation
# on the public record, weeks before its next accounts would show anything. Also lists the postcodes that insolvency
# practitioners use (from liquidation and administration notices), so the page can say when a company has recently
# moved its registered office to one of them. Free data, no Companies House calls. Run daily by
# .github/workflows/gazette-warnings.yml.
#
# Monthly files (one JSON row per notice, with postcodes) live in the "gazette-warnings-data" release; this script
# fetches only the months it is told to refresh and reads the rest from MONTHS_DIR.
#
#   python v5/gazette_warnings.py --months-dir data --refresh 2 --window 24 --out assets/data/gazette
import os, re, json, time, argparse, datetime as dt, collections, requests

BASE = "https://www.thegazette.co.uk/all-notices/notice/data.json"
H = {"User-Agent": "Mozilla/5.0 (Runway site warnings; runwaycheck.co.uk)"}
# 2410 administrators appointed, 2421 receivers appointed, 2431 members' (solvent) winding-up resolutions,
# 2441 creditors' winding-up resolutions, 2450 winding-up petitions, 2452 winding-up orders, 2461 petitions dismissed
CODES = "2410,2421,2431,2441,2450,2452,2461"
NUM = re.compile(r"Company\s*(?:Registration\s*)?(?:Number|No\.?)\s*[:.]?\s*([A-Z]{0,2}\d{5,8})", re.I)
POSTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[ABD-HJLNP-UW-Z]{2})\b")
IP_CODES = {"2410", "2421", "2441"}     # notices that name an office holder (liquidator, administrator or receiver)


def norm_name(s):
    """Company names as both Companies House and The Gazette write them: no case, punctuation or Ltd/Limited."""
    s = str(s or "").lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)                                     # "(in liquidation)", "(formerly ...)"
    s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def norm_number(n):
    n = str(n or "").upper().strip()
    if not n: return ""
    return n.zfill(8) if n.isdigit() else n


def page(start, end, k, size=100):
    for attempt in range(6):
        try:
            r = requests.get(BASE, params={"noticetypes": CODES, "start-publish-date": start, "end-publish-date": end,
                                           "results-page-size": size, "results-page": k}, headers=H, timeout=60)
            if r.status_code == 200: return r.json()
        except Exception: pass
        time.sleep(5 * (attempt + 1))
    return None


def rows_of(j):
    out = []
    for e in (j or {}).get("entry", []) or []:
        content = re.sub(r"<[^>]+>", " ", str(e.get("content") or ""))
        cat = e.get("category") or {}
        code = str(e.get("f:notice-code", ""))
        nums = sorted({norm_number(n) for n in NUM.findall(content)})
        pcs = sorted({a + " " + b for a, b in POSTCODE.findall(content.upper())}) if code in IP_CODES else []
        out.append({"id": str(e.get("id", "")).rstrip("/").split("/")[-1], "code": code,
                    "category": cat.get("@term") if isinstance(cat, dict) else str(cat),
                    "published": str(e.get("published", ""))[:10], "title": str(e.get("title", ""))[:160],
                    "numbers": nums, "postcodes": pcs})
    return out


def fetch_month(y, m):
    start = dt.date(y, m, 1); end = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    rows, k, seen = [], 1, set()
    while True:
        j = page(start.isoformat(), end.isoformat(), k)
        if j is None: return None
        batch = [r for r in rows_of(j) if r["id"] not in seen]
        if not batch: break                                   # no more pages (or the page number is being ignored)
        seen |= {r["id"] for r in batch}; rows += batch; k += 1
        if len(seen) >= int(j.get("f:total") or 0): break
    return rows


def months_back(today, n):
    t, out = today.replace(day=1), []
    for _ in range(n):
        out.append((t.year, t.month)); t = (t - dt.timedelta(days=1)).replace(day=1)
    return sorted(out)


def build(rows, today, window_months, out_dir, min_ip_companies=5):
    y0, m0 = months_back(today, window_months)[0]; lo = dt.date(y0, m0, 1).isoformat()
    rows = [r for r in rows if r["published"] >= lo]
    by_num, by_name = collections.defaultdict(list), collections.defaultdict(list)
    seen = set()
    for r in sorted(rows, key=lambda r: (r["published"], r["id"])):
        if r["id"] in seen: continue
        seen.add(r["id"])
        item = [r["code"], r["published"], r["id"]]
        if r["numbers"]:
            for n in r["numbers"]: by_num[n].append(item)
        else:
            nm = norm_name(r["title"])
            if len(nm) >= 3: by_name[nm].append(item)
    shards = collections.defaultdict(dict)
    for n, items in by_num.items(): shards["c" + n[-2:]][n] = items
    for nm, items in by_name.items(): shards["n" + nm[0]][nm] = items
    # postcodes named in liquidation, administration and receivership notices of at least min_ip_companies companies
    pc_companies = collections.defaultdict(set)
    for r in rows:
        if r["code"] in IP_CODES:
            who = tuple(r["numbers"]) or (norm_name(r["title"]),)
            for p in r["postcodes"]: pc_companies[p.replace(" ", "")].add(who)
    ip = {p: len(c) for p, c in sorted(pc_companies.items()) if len(c) >= min_ip_companies}
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if f.endswith(".json"): os.remove(os.path.join(out_dir, f))
    for sid, d in shards.items():
        with open(os.path.join(out_dir, sid + ".json"), "w") as fh: json.dump(d, fh, separators=(",", ":"), sort_keys=True)
    with open(os.path.join(out_dir, "ip.json"), "w") as fh: json.dump(ip, fh, separators=(",", ":"), sort_keys=True)
    meta = {"built": today.isoformat(), "from": lo, "notices": len(seen), "companies_by_number": len(by_num),
            "names_without_number": len(by_name), "ip_postcodes": len(ip), "shards": sorted(shards)}
    with open(os.path.join(out_dir, "meta.json"), "w") as fh: json.dump(meta, fh, separators=(",", ":"))
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--months-dir", default="gazette_months")
    ap.add_argument("--refresh", type=int, default=2, help="months to fetch again, counting back from this one")
    ap.add_argument("--window", type=int, default=24, help="months of notices the site sees")
    ap.add_argument("--out", default="assets/data/gazette")
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    os.makedirs(a.months_dir, exist_ok=True)
    want = months_back(today, a.window)
    fresh = set(months_back(today, a.refresh))
    changed = []
    for y, m in want:
        path = os.path.join(a.months_dir, f"{y}_{m:02d}.jsonl")
        if (y, m) in fresh or not os.path.exists(path):
            rows = fetch_month(y, m)
            if rows is None:
                print(f"gazette {y}-{m:02d}: fetch failed", flush=True)
                if not os.path.exists(path): raise SystemExit(f"no data for {y}-{m:02d}")
                continue
            with open(path + ".tmp", "w") as fh:
                for r in rows: fh.write(json.dumps(r) + "\n")
            os.replace(path + ".tmp", path); changed.append(os.path.basename(path))
            print(f"gazette {y}-{m:02d}: {len(rows)} notices", flush=True)
    rows = [json.loads(l) for y, m in want for l in open(os.path.join(a.months_dir, f"{y}_{m:02d}.jsonl"))]
    with_pc = [r for r in rows if r["code"] in IP_CODES]
    meta = build(rows, today, a.window, a.out)
    meta["months_fetched"] = changed
    meta["ip_notices_with_postcode"] = round(sum(bool(r["postcodes"]) for r in with_pc) / max(1, len(with_pc)), 3)
    meta["share_with_number"] = round(sum(bool(r["numbers"]) for r in rows) / max(1, len(rows)), 3)
    print("RUNWAY_GW:" + json.dumps(meta), flush=True)
    with open(os.path.join(a.months_dir, "changed.txt"), "w") as fh: fh.write("".join(c + "\n" for c in changed))
