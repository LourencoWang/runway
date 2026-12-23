# Chooses the companies for big/PLAN.md, plus electronic filers for checking PDF scores against electronic ones.
# Usage: python big/make_list.py WORK SHARDS N_MARKED
import collections, csv, glob, gzip, hashlib, io, json, os, re, sys, urllib.request, zipfile
WORK, SH, NM = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); os.makedirs(f"{WORK}/lists", exist_ok=True)
h = lambda n, t="big-order|": hashlib.sha256((t + n).encode()).hexdigest()
def norm_name(s):   # copied from v5/gazette_warnings.py
    s = str(s or "").lower().replace("&", " and "); s = re.sub(r"\(.*?\)", " ", s); s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s); return re.sub(r"[^a-z0-9]", "", s)
G, GN = {}, {}
for f in glob.glob("assets/data/gazette/*.json"):
    if f.endswith("meta.json"): continue
    for k, v in json.load(open(f)).items():
        if not isinstance(v, list) or not v or not isinstance(v[0], list): continue
        (G if re.fullmatch(r"[A-Z0-9]{2}\d{6}", k) else GN)[k] = [(x[0], x[1]) for x in v]
FAIL = {"2410", "2421", "2441", "2452"}
H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}
page = urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html", headers=H), timeout=120).read().decode()
name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0); z = f"{WORK}/{name}"
urllib.request.urlretrieve(f"https://download.companieshouse.gov.uk/{name}", z)
M = json.load(open("model/model.json")); SICS = {s: set(M["sector_sics"][s]) for s in M["sector_order"]}
fails, pools, info = [], collections.defaultdict(list), {}
with zipfile.ZipFile(z) as zf:
    rd = csv.reader(io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8", errors="replace")); hd = [c.strip() for c in next(rd)]
    ix = {k: hd.index(k) for k in ("CompanyNumber", "CompanyStatus", "Accounts.AccountCategory", "Accounts.LastMadeUpDate", "IncorporationDate", "CompanyCategory", "CompanyName")}; prevn = [k for k, c in enumerate(hd) if c.endswith("CompanyName") and c.startswith("PreviousName")]; sic = [k for k, c in enumerate(hd) if c.startswith("SICCode.SicText")]
    for r in rd:
        if len(r) < len(hd): continue
        num = r[ix["CompanyNumber"]].strip().upper(); num = num.zfill(8) if num.isdigit() else num
        sics = [r[k].split(" ")[0].strip() for k in sic if r[k].strip()]; s0 = sics[0] if sics else ""
        sec = next((s for s in M["sector_order"] if SICS[s] & set(sics)), None); inc = "-".join(reversed(r[ix["IncorporationDate"]].split("/")))
        info[num] = (sec, inc)
        cat = r[ix["Accounts.AccountCategory"]].strip(); d = r[ix["Accounts.LastMadeUpDate"]].split("/")
        if cat not in ("FULL", "GROUP", "MEDIUM", "AUDIT EXEMPTION SUBSIDIARY") or len(d) != 3: continue
        made = "-".join(reversed(d))
        if made < "2023-06-30" or not s0 or s0[:2] in ("64", "65", "66", "68", "84", "94") or s0 in ("74990", "98000", "99999"): continue
        key = (cat, s0[0]); row = {"company": num, "set": "big", "category": cat, "month": made[:7], "ind": s0[0], "sics": sics, "sector": sec, "inc": inc, "reg_status": r[ix["CompanyStatus"]].strip()}
        nn = {norm_name(r[k]) for k in [ix["CompanyName"], *prevn] if r[k].strip()}; byname = [x for n in nn if len(n) > 5 for x in GN.get(n, [])]
        if byname and row["reg_status"] == "Active" and max(x[1] for x in byname) < "2026-09-01": byname = [("?", "")]   # an old notice for an active company is probably a namesake: use it for neither side
        f = sorted(x[1] for x in G.get(num, []) + byname if x[0] in FAIL)
        if f and f[0] >= "2025-01-01" and inc < str(int(f[0][:4]) - 2) + f[0][4:]: fails.append({**row, "y": 1, "fail": f[0]})
        elif num not in G and not byname and row["reg_status"] == "Active" and made >= "2025-01-01": pools[key].append(row)
os.remove(z); todo, used = [], set()
CAP, NC = int(os.environ.get("CAP", "600")), int(os.environ.get("CONTROLS", "3"))
for f in sorted(fails, key=lambda x: h(x["company"]))[:CAP]:
    todo.append({**f, "match": f["company"], "before": f["fail"]}); c = []
    for p in sorted(pools[(f["category"], f["ind"])], key=lambda x: h(f["company"] + x["company"], "ctrl|")):
        if p["company"] in used or p["inc"] >= str(int(f["fail"][:4]) - 2) + f["fail"][4:]: continue
        c.append(p)
        if len(c) == NC: break
    for p in c: used.add(p["company"]); todo.append({**p, "y": 0, "fail": None, "match": f["company"], "before": f["fail"]})
print("failed", len(fails), "with matches", len(todo), collections.Counter((t["category"], t["y"]) for t in todo))
marked = {}
for p in sorted(glob.glob(f"{WORK}/archive/*.jsonl.gz")):
    for line in gzip.open(p, "rt", encoding="utf-8"):
        r = json.loads(line); n = r["company"]; f = ((r.get("doc") or {}).get("facts") or {}); a = f.get(r.get("made_up")) or {}
        if info.get(n, (None,))[0] in ("construction", "wholesale_retail", "info_comm", "professional", "tech") and a.get("CurrentAssets", 0) > 1000 and ("NetAssetsLiabilities" in a or "Equity" in a) and len(f) > 1: marked[n] = {"company": n, "set": "marked", "category": "electronic", "made_up": r["made_up"], "doc": r["doc"], "sector": info[n][0], "inc": info[n][1], "group": "practice"}
mk = [marked[n] for n in sorted(marked, key=lambda n: h(n, "pdf-v5|"))[:NM]]
print("electronic", len(marked), "used", len(mk), collections.Counter(t["sector"] for t in mk))
for t in todo: t["group"] = "exam" if int(h(t["match"], "big-test|"), 16) % 3 == 0 else "practice"
json.dump({"failed": len(fails), "picked": len(todo)}, open(f"{WORK}/lists/summary.json", "w"))
rest = todo + mk; rest.sort(key=lambda t: h(t["match"] if "match" in t else t["company"], "shuffle|"))   # matched sets stay together, so a run cut short is still balanced
for s in range(SH): json.dump([t for t in rest if int(h(t.get("match") or t["company"], "shard|"), 16) % SH == s], open(f"{WORK}/lists/{s}.json", "w"))
