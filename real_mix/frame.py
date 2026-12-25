# Picks the companies for real_mix/PLAN.md (amendment 1) from free bulk files. No Companies House API requests. Prints counts only.
# Usage: python real_mix/frame.py WORK   (WORK/gazette: monthly notices; WORK/used: earlier studies' data)
import collections, csv, glob, gzip, hashlib, io, json, os, re, sys, time, urllib.request, zipfile
W = sys.argv[1]; UA = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}; CH = "https://download.companieshouse.gov.uk/"
OLD = ["20260109114122", "20260109114104", "20260109114119", "20260109113934", "20260109193512", "20260109114108", "20260109114113"]   # Internet Archive copies of the register of 1 January 2026
DAY = "2026-01-01"; FAIL = {"2410", "2421", "2441", "2452"}; SECS = ("wholesale_retail", "construction")
CAPS = {"insolvent|wholesale_retail": 200, "going|wholesale_retail": 260, "quiet|wholesale_retail": 130, "insolvent|construction": 150, "going|construction": 200, "quiet|construction": 100}
h = lambda n: hashlib.sha256(("real-mix-1|" + n).encode()).hexdigest()
norm_no = lambda s: s.strip().upper().zfill(8) if s.strip().isdigit() else s.strip().upper()
iso = lambda d: "-".join(reversed(d.strip().split("/"))) if d.strip() else ""
def norm_name(s):   # as v5/gazette_warnings.py
    s = str(s or "").lower().replace("&", " and "); s = re.sub(r"\(.*?\)", " ", s); s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s); return re.sub(r"[^a-z0-9]", "", s)
def fetch(u, p):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=300) as r, open(p, "wb") as f:
                while b := r.read(1 << 22): f.write(b)
            if zipfile.ZipFile(p).testzip() is None: return
        except Exception as e: print("again:", u[-45:], repr(e)[:90], flush=True)
        time.sleep(60 * (k + 1))
    sys.exit("could not download " + u)
def rows(p):
    with zipfile.ZipFile(p) as zf:
        rd = csv.reader(io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8", errors="replace")); hd = [c.strip() for c in next(rd)]
        for r in rd:
            if len(r) == len(hd): yield dict(zip(hd, r))
sector_of = lambda sics, M: next((s for s in M["sector_order"] if set(M["sector_sics"][s]) & sics), None)   # the website's rule
names_of = lambda r: [v for k, v in r.items() if k.endswith("CompanyName") and v.strip()]
def notices(folder):
    num, nam = collections.defaultdict(list), collections.defaultdict(list)
    for p in glob.glob(f"{folder}/*.jsonl.gz"):
        for line in gzip.open(p, "rt", encoding="utf-8"):
            r = json.loads(line)
            for n in r["numbers"]: num[norm_no(n)].append((r["published"], r["code"]))
            if not r["numbers"] and len(norm_name(r["title"])) > 5: nam[norm_name(r["title"])].append((r["published"], r["code"]))
    return num, nam
def strata(old, now, num, nam, used, M):
    """old: rows of the register of 1 January 2026; now: {number: (status, last accounts made up to, names)} today"""
    S, cnt = collections.defaultdict(list), collections.Counter()
    for r in old:
        n = norm_no(r["CompanyNumber"]); inc, made = iso(r["IncorporationDate"]), iso(r["Accounts.LastMadeUpDate"])
        sec = sector_of({v.split(" ")[0].strip() for k, v in r.items() if k.startswith("SICCode.SicText") and v.strip()}, M)
        if sec not in SECS or r["CompanyCategory"].strip() != "Private Limited Company" or not r["CompanyStatus"].startswith("Active"): continue
        if not "2024-04-01" <= made < DAY or r["Accounts.AccountCategory"].strip() in ("DORMANT", "NO ACCOUNTS FILED", ""): cnt[f"{sec}: accounts missing, old or dormant"] += 1; continue
        if "2008-01-01" <= inc < "2020-01-01": cnt[f"{sec}: formed 2008 to 2019"] += 1; continue
        if n in used: cnt[f"{sec}: used before"] += 1; continue
        st, made_now, nn = now.get(n, ("gone", None, [])); hits, by = list(num.get(n, [])), "number"
        if not hits and not st.startswith("Active"): hits, by = [x for k in {norm_name(k) for k in names_of(r) + nn} if len(k) > 5 for x in nam.get(k, [])], "name"
        ds = sorted({d for d, c in hits if c in FAIL}); row = {"company": n, "made_up": made, "inc": inc, "reg_status": st, "sector": sec, "notices": ds, "by": by, "newer": bool(made_now and made_now > made)}
        if ds and ds[0] <= DAY: cnt[f"{sec}: insolvent before 1 January 2026"] += 1; continue
        if ds: S["insolvent|" + sec].append(row)
        elif st == "gone": S["quiet|" + sec].append(row)
        elif not st.startswith("Active") and not any(c == "2431" for _, c in hits): cnt[f"{sec}: insolvent status, no dated notice"] += 1
        else: S["going|" + sec].append(row)
    return S, cnt
def pick(S):
    todo = []
    for s, rs in S.items():
        rs = sorted(rs, key=lambda r: h(r["company"])); k = min(CAPS[s], len(rs)); todo += [{**r, "stratum": s, "key": (i + .5) / k} for i, r in enumerate(rs[:k])]
    return sorted(todo, key=lambda t: (t["key"], t["company"]))   # every stratum evenly spread, so a short run is still balanced
if __name__ == "__main__":
    M = json.load(open("model/model.json"))
    used = set(open("v5/seen_tech.txt").read().split()) | set(re.findall(r'"(\d{8})"', re.search(r"V1_NUMBERS = \{(.*?)\}", open("v4/runway_v4.py").read(), re.S).group(1))); n0 = len(used)
    for p in glob.glob(f"{W}/used/**/*", recursive=True):
        if not os.path.isfile(p) or not p.endswith((".jsonl", ".json", ".jsonl.gz")): continue
        t = (gzip.open(p, "rt", encoding="utf-8") if p.endswith(".gz") else open(p, encoding="utf-8")).read(); used |= set(re.findall(r'"(?:n|company|number|company_number)": ?"([A-Z0-9]{8})"', t))
    print("used before", len(used), "of them from the studies' data", len(used) - n0, flush=True); assert len(used) > n0 + 500
    parts = [f"{W}/old{k}.zip" for k in range(1, 8)]
    for k, (ts, p) in enumerate(zip(OLD, parts), 1): fetch(f"https://web.archive.org/web/{ts}id_/{CH}BasicCompanyData-2026-01-01-part{k}_7.zip", p); print("part", k, os.path.getsize(p), flush=True); time.sleep(10)
    page = urllib.request.urlopen(urllib.request.Request(CH + "en_output.html", headers=UA), timeout=120).read().decode()
    name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0); fetch(CH + name, f"{W}/now.zip")
    now = {norm_no(r["CompanyNumber"]): (r["CompanyStatus"].strip(), iso(r["Accounts.LastMadeUpDate"]), names_of(r) if not r["CompanyStatus"].startswith("Active") else []) for r in rows(f"{W}/now.zip")}
    print(name, len(now), flush=True); total = collections.Counter()
    def old():
        for p in parts:
            for r in rows(p): total["n"] += 1; yield r
    num, nam = notices(f"{W}/gazette"); last = max(d for v in num.values() for d, _ in v); S, cnt = strata(old(), now, num, nam, used, M); todo = pick(S); sizes = {s: len(r) for s, r in S.items()}
    print("register of 1 January 2026", total["n"], "| newest notice", last); print("stratum sizes", sizes); print("left out", dict(cnt)); print("to look up", len(todo)); assert total["n"] > 5_000_000 and last >= "2026-12-15"
    print("insolvent and already gone", sum(r["reg_status"] == "gone" for s in S if s.startswith("insolvent") for r in S[s]), "| matched by name", sum(r["by"] == "name" for s in S if s.startswith("insolvent") for r in S[s]))
    json.dump({"register": name, "day": DAY, "newest_notice": last, "companies": total["n"], "sizes": sizes, "left_out": dict(cnt), "todo": todo}, open(f"{W}/frame.json", "w"))
