# Picks the companies for real_mix/PLAN.md from free bulk files. No Companies House API requests. Prints counts only.
# Usage: python real_mix/frame.py WORK   (WORK/gazette: monthly notices; WORK/used: earlier studies' data)
import bisect, collections, csv, glob, gzip, hashlib, io, json, os, re, sys, urllib.request, zipfile
W = sys.argv[1]; UA = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}; CH = "https://download.companieshouse.gov.uk/"
MONTHS = ["October2025", "November2025"]; FAIL = {"2410", "2421", "2441", "2452"}; LO, HI = "2025-10-01", "2026-12-03"
CAPS = {"fail_live|wholesale_retail": 140, "fail_live|construction": 90, "fail_gone": 100, "going|wholesale_retail": 180, "going|construction": 110, "gone": 420}
h = lambda n: hashlib.sha256(("real-mix-1|" + n).encode()).hexdigest()
norm_no = lambda s: s.strip().upper().zfill(8) if s.strip().isdigit() else s.strip().upper()
def norm_name(s):   # as v5/gazette_warnings.py
    s = str(s or "").lower().replace("&", " and "); s = re.sub(r"\(.*?\)", " ", s); s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s); return re.sub(r"[^a-z0-9]", "", s)
def page(u): return urllib.request.urlopen(urllib.request.Request(CH + u, headers=UA), timeout=120).read().decode("utf-8", "replace")
def fetch(u, p):
    with urllib.request.urlopen(urllib.request.Request(CH + u, headers=UA), timeout=300) as r, open(p, "wb") as f:
        while b := r.read(1 << 22): f.write(b)
def sector_of(sics, M):   # the website's rule: the first sector holding any of the codes
    return next((s for s in M["sector_order"] if set(M["sector_sics"][s]) & sics), None)
def doc_name(html):
    m = re.search(r'name="[^"]*EntityCurrentLegalOrRegisteredName"[^>]*>(.*?)</ix:nonNumeric', html, re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1)).replace("&amp;", "&")).strip() if m else ""

def notices(folder):
    num, nam = collections.defaultdict(list), collections.defaultdict(list)
    for p in glob.glob(f"{folder}/*.jsonl.gz"):
        for line in gzip.open(p, "rt", encoding="utf-8"):
            r = json.loads(line)
            for n in r["numbers"]: num[norm_no(n)].append((r["published"], r["code"]))
            if not r["numbers"] and len(norm_name(r["title"])) > 5: nam[norm_name(r["title"])].append((r["published"], r["code"]))
    return num, nam
def dated(hits): return sorted({d for d, c in hits if c in FAIL})

def strata(frame, reg, names, num, nam, used, M, cut):
    """frame: {number: made_up}; reg: {number: (status, category, incorporated, sics, names)}; names: {gone number: name}"""
    S, cnt = collections.defaultdict(list), collections.Counter()
    for n, made in frame.items():
        if n in used: cnt["left out: used before"] += 1; continue
        if n in reg:
            st, cat, inc, sics, nn = reg[n]; sec = sector_of(sics, M)
            if cat != "Private Limited Company" or sec not in ("wholesale_retail", "construction"): continue
            if "2008-01-01" <= inc < "2020-01-01": cnt["left out: 2008 to 2019, " + sec] += 1; continue
            hits, by = list(num.get(n, [])), "number"
            if not hits and not st.startswith("Active"): hits, by = [x for k in nn if len(norm_name(k)) > 5 for x in nam.get(norm_name(k), [])], "name"
            row = {"company": n, "made_up": made, "reg_status": st, "sector": sec, "notices": dated(hits), "by": by}
            if any(d >= LO for d in row["notices"]): S["fail_live|" + sec].append(row)
            elif not st.startswith("Active") and not any(c == "2431" for _, c in hits): cnt["left out: insolvent status, no dated notice, " + sec] += 1
            else: S["going|" + sec].append(row)
        else:
            if not re.fullmatch(r"\d{8}|SC\d{6}|NI\d{6}", n) or not cut(n): continue
            hits, by = list(num.get(n, [])), "number"
            if not hits and len(norm_name(names.get(n))) > 5: hits, by = nam.get(norm_name(names[n]), []), "name"
            row = {"company": n, "made_up": made, "reg_status": "gone", "sector": None, "notices": dated(hits), "by": by, "named": bool(names.get(n))}
            S["fail_gone" if any(d >= LO for d in row["notices"]) else "gone"].append(row)
    return S, cnt

def pick(S):
    todo = []
    for s, rows in S.items():
        rows = sorted(rows, key=lambda r: h(r["company"])); k = min(CAPS[s], len(rows))
        todo += [{**r, "stratum": s, "key": (i + .5) / k} for i, r in enumerate(rows[:k])]
    return sorted(todo, key=lambda t: (t["key"], t["company"]))   # every stratum evenly spread, so a short run is still balanced

if __name__ == "__main__":
    M = json.load(open("model/model.json"))
    used = set(open("v5/seen_tech.txt").read().split()) | set(re.findall(r'"(\d{8})"', re.search(r"V1_NUMBERS = \{(.*?)\}", open("v4/runway_v4.py").read(), re.S).group(1)))
    n0 = len(used)
    for p in glob.glob(f"{W}/used/**/*", recursive=True):
        if not os.path.isfile(p) or not p.endswith((".jsonl", ".json", ".jsonl.gz")): continue
        t = (gzip.open(p, "rt", encoding="utf-8") if p.endswith(".gz") else open(p, encoding="utf-8")).read()
        used |= set(re.findall(r'"(?:n|company|number|company_number)": ?"([A-Z0-9]{8})"', t))
    print("used before", len(used), "of them from the studies' data", len(used) - n0); assert len(used) > n0 + 500
    links = {}
    t = page("en_monthlyaccountsdata.html"); print("monthly page", re.findall(r"[^\s\"'<>]*Monthly[^\s\"'<>]*", t)[:30], re.findall(r"[^\s\"'<>]*\.zip", t)[:20])
    for u in ("en_monthlyaccountsdata.html", "historicmonthlyaccountsdata.html", "en_accountsdata.html"):
        t = page(u); print("PAGE", u, sorted(set(re.findall(r'href="([^"]*)"', t)))[:60], re.sub(r"\s+", " ", re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", t, flags=re.S))[:2500])
    for m in MONTHS:
        for u in (f"Accounts_Monthly_Data-{m}.zip", f"archive/Accounts_Monthly_Data-{m}.zip"):
            try:
                with urllib.request.urlopen(urllib.request.Request(CH + u, headers=UA, method="HEAD"), timeout=60) as r: ok, size = r.status == 200 and "zip" in r.headers.get("content-type", ""), r.headers.get("content-length")
            except Exception as e: print(u, repr(e)[:100]); continue
            print(u, ok, size)
            if ok: links[m] = u; break
    if len(links) < len(MONTHS): sys.exit("monthly files not found")
    # the register today
    name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page("en_output.html")).group(0); z = f"{W}/reg.zip"; fetch(name, z)
    reg, edge = {}, []
    with zipfile.ZipFile(z) as zf:
        rd = csv.reader(io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8", errors="replace")); hd = [c.strip() for c in next(rd)]
        ix = [hd.index(k) for k in ("CompanyNumber", "CompanyStatus", "CompanyCategory", "IncorporationDate", "CompanyName")]
        sic = [k for k, c in enumerate(hd) if c.startswith("SICCode.SicText")]; prev = [k for k, c in enumerate(hd) if c.startswith("PreviousName") and c.endswith("CompanyName")]
        for r in rd:
            if len(r) < len(hd): continue
            n = norm_no(r[ix[0]]); inc = "-".join(reversed(r[ix[3]].split("/"))); sics = {r[k].split(" ")[0].strip() for k in sic if r[k].strip()}
            reg[n] = (r[ix[1]].strip(), r[ix[2]].strip(), inc, sics, [r[ix[4]]] + [r[k] for k in prev if r[k].strip()] if not r[ix[1]].startswith("Active") else [])
            if inc and r[ix[2]].strip() == "Private Limited Company": edge.append((n[:2] if n[0].isalpha() else "", n, inc))
    os.remove(z); print(name, "companies", len(reg))
    # numbers run in date order, so a number shows roughly when a company that has gone was formed (checked exactly after lookup)
    lim = {}
    for pre in ("", "SC", "NI"):
        e = sorted((inc, n) for p, n, inc in edge if p == pre); k = [x[0] for x in e]; a, b = bisect.bisect_left(k, "2008-01-01"), bisect.bisect_left(k, "2020-01-01")
        lim[pre] = (e[a][1], e[b][1])
    print("number limits", lim); cut = lambda n: (lambda x: n < x[0] or n >= x[1])(lim[n[:2] if n[0].isalpha() else ""])
    # the accounts filed in the two months
    frame, names = {}, {}
    for m in MONTHS:
        z = f"{W}/m.zip"; fetch(links[m], z); docs = 0
        with zipfile.ZipFile(z) as zf:
            for f in zf.namelist():
                k = re.search(r"_([A-Z0-9]{8})_(\d{4})(\d\d)(\d\d)\.(?:html|xhtml|xml)$", f)
                if not k: continue
                docs += 1; n, made = k.group(1), "-".join(k.groups()[1:])
                if n not in frame or made > frame[n]: frame[n] = made
                if n not in reg and n not in names: names[n] = doc_name(zf.read(f).decode("utf-8", "replace"))
        os.remove(z); print(m, "accounts", docs)
    print("companies that filed", len(frame), "gone since", len(names), "with a name read", sum(map(bool, names.values())))
    assert len(frame) > 100000 and sum(map(bool, names.values())) > .8 * len(names)
    num, nam = notices(f"{W}/gazette"); S, cnt = strata(frame, reg, names, num, nam, used, M, cut); todo = pick(S)
    sizes = {s: len(r) for s, r in S.items()}; print("stratum sizes", sizes); print(dict(cnt)); print("to look up", len(todo))
    json.dump({"register": name, "months": MONTHS, "filed": len(frame), "gone": len(names), "sizes": sizes, "left_out": dict(cnt), "limits": lim, "todo": todo}, open(f"{W}/frame.json", "w"))
