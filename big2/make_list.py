# Chooses the companies for big2/PLAN.md. Usage: python3 big2/make_list.py WORK SHARDS FIRST.jsonl.gz [EARLIER.jsonl.gz ...]
# FIRST is the first study's collection; the others are earlier collections whose companies must not be used either.
import collections, csv, glob, gzip, hashlib, io, json, os, re, sys, urllib.request, zipfile
FAIL = {"2410", "2421", "2441", "2452"}; TYPES = ("FULL", "GROUP", "MEDIUM", "AUDIT EXEMPTION SUBSIDIARY"); NC = 3
h = lambda n, t="big-order|": hashlib.sha256((t + n).encode()).hexdigest()   # the first study's order, so its cut can be found again
def norm_name(s):   # copied from v5/gazette_warnings.py
    s = str(s or "").lower().replace("&", " and "); s = re.sub(r"\(.*?\)", " ", s); s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s); return re.sub(r"[^a-z0-9]", "", s)
SKIP = {"the", "limited", "ltd", "plc", "llp", "and", "uk", "group", "holdings", "company", "co", "of", "a"}
def family(name, postcode):   # what sister companies are likely to share: the first two words, or the first word and the postcode
    w = [x for x in re.sub(r"[^a-z0-9 ]", " ", str(name).lower().replace("'", "")).split() if x not in SKIP]
    return {k for k in ((" ".join(w[:2]) if len(w) > 1 else None), (w[0] + "|" + postcode.replace(" ", "") if w and postcode else None)) if k}
two_years = lambda d: str(int(d[:4]) - 2) + d[4:]

def read_register(reader, G, GN):
    """every company in scope: failed (with its first notice) or going (none of the four notices, still Active)"""
    hd = [c.strip() for c in next(reader)]; ix = {k: hd.index(k) for k in ("CompanyNumber", "CompanyStatus", "Accounts.AccountCategory", "Accounts.LastMadeUpDate", "IncorporationDate", "CompanyName", "RegAddress.PostCode")}
    prevn = [k for k, c in enumerate(hd) if c.endswith("CompanyName") and c.startswith("PreviousName")]; sic = [k for k, c in enumerate(hd) if c.startswith("SICCode.SicText")]; fails, pools, fam = [], collections.defaultdict(list), {}
    for r in reader:
        if len(r) < len(hd): continue
        num = r[ix["CompanyNumber"]].strip().upper(); num = num.zfill(8) if num.isdigit() else num; sics = [r[k].split(" ")[0].strip() for k in sic if r[k].strip()]; s0 = sics[0] if sics else ""
        fam[num] = (r[ix["CompanyName"]], r[ix["RegAddress.PostCode"]].strip())
        cat, made = r[ix["Accounts.AccountCategory"]].strip(), "-".join(reversed(r[ix["Accounts.LastMadeUpDate"]].split("/"))); inc = "-".join(reversed(r[ix["IncorporationDate"]].split("/")))
        if cat not in TYPES or len(made) != 10 or not s0 or s0[:2] in ("64", "65", "66", "68", "84", "94") or s0 in ("74990", "98000", "99999"): continue
        st = r[ix["CompanyStatus"]].strip(); row = {"company": num, "set": "big", "category": cat, "month": made[:7], "ind": s0[0], "sics": sics, "inc": inc, "reg_status": st}
        nn = {norm_name(r[k]) for k in [ix["CompanyName"], *prevn] if r[k].strip()}; byname = [x for q in nn if len(q) > 5 for x in GN.get(q, []) if x[0] in FAIL]; bynum = [x for x in G.get(num, []) if x[0] in FAIL]
        if byname and st == "Active" and max(x[1] for x in byname) < "2026-09-01": continue   # probably a namesake's notice: used for neither side, as before
        f = sorted(x[1] for x in bynum + byname)
        if f and f[0] >= "2025-01-01" and inc < two_years(f[0]): fails.append({**row, "y": 1, "fail": f[0]})
        elif not f and st in ("Active", "Active - Proposal to Strike off"): pools[(cat, s0[0])].append({**row, "late": made < "2025-01-01" or st != "Active" or num in G})   # late: the first study's rules shut it out
    return fails, pools, fam

def choose(fails, pools, fam, first, seen):
    old_f = [t for t in first if t["y"]]; cut = max(h(t["company"]) for t in old_f); known = {t["company"] for t in first} | set(seen); order = lambda f, key: sorted(pools[key], key=lambda x: h(f + x["company"], "ctrl|")); used, todo, displaced = set(known), [], []
    todo += [{**{k: v for k, v in t.items() if k != "r"}, "src": "reread"} for t in first if t["category"] == "GROUP"]   # read again
    # repair: the three matches of each old set drawn again without the 2025 rule; each company it had shut out takes one place
    mates = collections.defaultdict(list)
    for t in first:
        if not t["y"]: mates[t["match"]].append(t["company"])
    for f in sorted(old_f, key=lambda t: h(t["company"])):
        got = []
        for p in order(f["company"], (f["category"], f["ind"])):
            if len(got) == NC: break
            if p["inc"] >= two_years(f["fail"]) or (p["late"] and p["company"] in used): continue
            if not p["late"] and p["company"] in used and p["company"] not in mates[f["company"]]: continue
            got.append(p)
        late = [p for p in got if p["late"]]; used |= {p["company"] for p in late}
        todo += [{**p, "y": 0, "fail": None, "match": f["company"], "before": f["fail"], "src": "repair", "group": "train"} for p in late]
        displaced += sorted(mates[f["company"]], key=lambda c: h(f["company"] + c, "ctrl|"))[NC - len(late):] if late else []
    # fresh: beyond the first study's cut, never seen, no likely sisters
    fams = set().union(*(family(*fam[c]) for c in known if c in fam)) if known else set(); ok = lambda c: c not in known and not (family(*fam[c]) & fams); N = collections.Counter(); fresh = []
    for f in sorted(fails, key=lambda t: h(t["company"])):
        if h(f["company"]) <= cut: continue
        N["failed beyond the cut"] += 1
        if f["company"] in known: N["left out: seen before"] += 1; continue
        if not ok(f["company"]): N["left out: likely sister"] += 1; continue
        fresh.append(f)
    for f in fresh:
        c = []
        for p in order(f["company"], (f["category"], f["ind"])):
            if p["company"] in used or p["inc"] >= two_years(f["fail"]) or not ok(p["company"]): continue
            c.append(p)
            if len(c) == NC: break
        used |= {p["company"] for p in c}; todo.append({**f, "match": f["company"], "before": f["fail"], "src": "fresh", "group": "fresh"})
        todo += [{**p, "y": 0, "fail": None, "match": f["company"], "before": f["fail"], "src": "fresh", "group": "fresh"} for p in c]
    N["failed in all"] = len(fails); N.update(f"to read: {t['src']}, {'failed' if t['y'] else 'going'}" for t in todo); N["going shut out before, in the fresh list"] = sum(bool(t.get("late")) for t in todo if t["src"] == "fresh" and not t["y"]); N["old matches displaced"] = len(displaced)
    return todo, displaced, dict(N)

if __name__ == "__main__":
    WORK, SH, FILES = sys.argv[1], int(sys.argv[2]), sys.argv[3:]; os.makedirs(f"{WORK}/lists", exist_ok=True); G, GN = {}, {}
    for f in glob.glob("assets/data/gazette/*.json"):
        if f.endswith("meta.json"): continue
        for k, v in json.load(open(f)).items():
            if isinstance(v, list) and v and isinstance(v[0], list): (G if re.fullmatch(r"[A-Z0-9]{2}\d{6}", k) else GN)[k] = [(x[0], x[1]) for x in v]
    load = lambda f: [json.loads(l) for l in gzip.open(f, "rt", encoding="utf-8")]
    first = [{k: v for k, v in t.items() if k != "r"} for t in load(FILES[0]) if t["set"] == "big"]; seen = set(json.load(open("big2/seen.json"))) | {t["company"] for f in FILES[1:] for t in load(f)}
    H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}; page = urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html", headers=H), timeout=120).read().decode()
    name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0); print(name); z = f"{WORK}/{name}"; urllib.request.urlretrieve(f"https://download.companieshouse.gov.uk/{name}", z)
    with zipfile.ZipFile(z) as zf: fails, pools, fam = read_register(csv.reader(io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8", errors="replace")), G, GN)
    os.remove(z); todo, displaced, N = choose(fails, pools, fam, first, seen); N["register"] = name; print(json.dumps(N, indent=1))
    todo.sort(key=lambda t: h(t["match"], "shuffle|"))   # matched sets stay together, so a run cut short is still balanced
    json.dump({"counts": N, "displaced": displaced}, open(f"{WORK}/lists/summary.json", "w"))
    for s in range(SH): json.dump([t for t in todo if int(h(t["match"], "shard|"), 16) % SH == s], open(f"{WORK}/lists/{s}.json", "w"))
