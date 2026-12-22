# Chooses companies for the PDF lab. Usage: python pdf_lab/make_list.py WORK N_MARKED N_PDFONLY SHARDS [SKIP]
import csv, glob, gzip, hashlib, io, json, os, re, sys, urllib.request, zipfile, collections
WORK, NM, NP, SH = sys.argv[1], *map(int, sys.argv[2:5]); SKIP = int(sys.argv[5]) if len(sys.argv) > 5 else 0
h = lambda n: hashlib.sha256(("pdf-lab|" + n).encode()).hexdigest()
group = lambda n: "exam" if int(h(n)[-4:], 16) % 5 == 0 else "practice"
order = lambda n: hashlib.sha256(("pdf-order|" + n).encode()).hexdigest()
marked = {}
for p in sorted(glob.glob(f"{WORK}/archive/*.jsonl.gz")):
    for line in gzip.open(p, "rt", encoding="utf-8"):
        r = json.loads(line); f = ((r.get("doc") or {}).get("facts") or {}).get(r.get("made_up")) or {}
        if "CurrentAssets" in f and ("NetAssetsLiabilities" in f or "Equity" in f): marked[r["company"]] = {"company": r["company"], "set": "marked", "made_up": r["made_up"], "facts": f}
H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}
page = urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html", headers=H), timeout=120).read().decode()
name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0); z = f"{WORK}/{name}"
if not os.path.exists(z): urllib.request.urlretrieve(f"https://download.companieshouse.gov.uk/{name}", z)
WANT = {"FULL": .3, "GROUP": .15, "MEDIUM": .1, "SMALL": .15, "AUDIT EXEMPTION SUBSIDIARY": .1, "TOTAL EXEMPTION FULL": .1, "UNAUDITED ABRIDGED": .05, "AUDITED ABRIDGED": .05}
pools = collections.defaultdict(list)
with zipfile.ZipFile(z) as f:
    rd = csv.reader(io.TextIOWrapper(f.open(f.namelist()[0]), encoding="utf-8", errors="replace")); hd = [c.strip() for c in next(rd)]
    iN, iS, iA = (hd.index(k) for k in ("CompanyNumber", "CompanyStatus", "Accounts.AccountCategory"))
    for r in rd:
        if len(r) > iA and r[iA].strip() in WANT and r[iS].strip() != "" and r[iN] not in marked: pools[r[iA].strip()].append(r[iN].strip().zfill(8))
os.remove(z); print({k: len(v) for k, v in pools.items()}, "marked available", len(marked))
todo = [marked[n] for n in sorted(marked, key=order)[SKIP:SKIP + NM]]
for k, share in WANT.items(): q = round(NP * share); a = round(SKIP * share); todo += [{"company": n, "set": "pdfonly", "category": k} for n in sorted(pools[k], key=order)[a:a + q]]
for t in todo: t["group"] = group(t["company"])
todo.sort(key=lambda t: order(t["company"]))
os.makedirs(f"{WORK}/lists", exist_ok=True)
for s in range(SH): json.dump(todo[s::SH], open(f"{WORK}/lists/{s}.json", "w"))
print(len(todo), "companies in", SH, "parts;", collections.Counter((t["set"], t["group"]) for t in todo))
