# Which sector each company on the register is in, from Companies House's free monthly company data (no API key, no API
# requests). Used by the prospective log (prospective/pick.py) and the population benchmarks (v5/population_benchmarks.py).
# Writes OUTDIR/sector_map.tsv.gz: company number, sector, status, company type, incorporation date (YYYY-MM-DD), for
# companies in one of the model's sectors only. Sector rule: the first sector in MODEL.sector_order whose SIC list
# contains one of the company's SIC codes, the same rule as the website (model/engine.js, sectorOf).
# Usage: python v5/sector_map.py OUTDIR
import csv, gzip, io, json, os, re, sys, urllib.request, zipfile

OUTDIR = sys.argv[1]; os.makedirs(OUTDIR, exist_ok=True)
M = json.load(open("model/model.json")); SICS = {s: set(M["sector_sics"][s]) for s in M["sector_order"]}
H = {"User-Agent": "Mozilla/5.0 (Runway research; runwaycheck.co.uk)"}
page = urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html", headers=H), timeout=120).read().decode()
name = re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip", page).group(0)
zpath = f"{OUTDIR}/{name}"
if not os.path.exists(zpath): urllib.request.urlretrieve(f"https://download.companieshouse.gov.uk/{name}", zpath)

def sector(sics):
    for s in M["sector_order"]:
        if SICS[s] & sics: return s
    return None
def iso(d):   # the file writes dates as DD/MM/YYYY
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""

n = kept = 0
with zipfile.ZipFile(zpath) as z, gzip.open(f"{OUTDIR}/sector_map.tsv.gz", "wt", encoding="utf-8") as out:
    f = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8", errors="replace")
    rd = csv.reader(f); hdr = [h.strip() for h in next(rd)]
    iN, iS, iC, iI = (hdr.index(k) for k in ("CompanyNumber", "CompanyStatus", "CompanyCategory", "IncorporationDate"))
    iSic = [k for k, h in enumerate(hdr) if h.startswith("SICCode.SicText")]
    out.write(f"# {name}\nnumber\tsector\tstatus\tcategory\tincorporated\n")
    for row in rd:
        n += 1
        if len(row) <= max(iN, iS, iC, iI): continue
        s = sector({row[k].split(" ")[0].strip() for k in iSic if k < len(row) and row[k]})
        if not s: continue
        num = row[iN].strip().upper(); num = num.zfill(8) if num.isdigit() else num
        out.write(f"{num}\t{s}\t{row[iS].strip()}\t{row[iC].strip()}\t{iso(row[iI].strip())}\n"); kept += 1
os.remove(zpath)
print(json.dumps({"snapshot": name, "register_rows": n, "in_model_sectors": kept}))
