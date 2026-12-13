# Builds Runway's own archive of the accounts filed online at Companies House, one compact file per day, from the free daily
# bulk files (no API key, no API requests). Companies House keeps each daily file for a short time only, so this runs every
# day (.github/workflows/accounts-archive.yml) and stores each day as a release asset of this repo:
#   accounts-YYYY-MM-DD.jsonl.gz   one line per filing: {"file", "company", "made_up", "doc"}
# "doc" is read_doc's output (v4/runway_v4.py): undimensioned facts by date, creditors split by due date, equity components
# and shares issued, so v4/v5 code can rebuild balance sheets and phase 1 inputs from it later.
# Usage: python v5/archive_accounts.py OUTDIR [DAYS_BACK] [MAX_FILES] [SKIP_LIST_FILE]
import datetime as dt, gzip, io, json, os, re, sys, urllib.request, zipfile
from concurrent.futures import ProcessPoolExecutor
from lxml import etree

def _num(el):
    txt = "".join(el.itertext()).strip(); fmt = (el.get("format") or "").lower()
    if "zero" in fmt or "nil" in fmt or txt in ("-", "", "nil"): v = 0.0
    else:
        t = re.sub(r"[^\d.,]", "", txt)
        t = t.replace(".", "").replace(",", ".") if "numcommadecimal" in fmt else t.replace(",", "")
        try: v = float(t) if t else 0.0
        except ValueError: return None
    v *= 10 ** int(el.get("scale") or 0)
    return -v if el.get("sign") == "-" else v

def read_doc(content):   # copied unchanged from v4/runway_v4.py
    try: root = etree.fromstring(content, etree.XMLParser(recover=True, huge_tree=True))
    except Exception: return None
    if root is None: return None
    ctx = {}
    for c in root.iter("{*}context"):
        dims = " ".join(m.text or "" for m in c.iter("{*}explicitMember"))
        inst = c.find(".//{*}instant"); end = c.find(".//{*}endDate")
        ctx[c.get("id")] = (((inst.text if inst is not None else end.text if end is not None else "") or "").strip()[:10], dims, inst is not None)
    facts, eqbal, issued = {}, {}, {}
    for el in root.iter():
        if not isinstance(el.tag, str) or not el.tag.endswith("nonFraction"): continue
        name = (el.get("name") or "").split(":")[-1]; c = ctx.get(el.get("contextRef")); v = _num(el)
        if not c or v is None: continue
        d, dims, inst = c
        comp = "cap" if ("ShareCapital" in dims and "Premium" not in dims) else ("prem" if "SharePremium" in dims else
               ("res" if re.search(r"RetainedEarningsAccumulatedLosses|ProfitLossAccountReserve", dims) else None))
        if not dims: facts.setdefault(d, {}).setdefault(name, v)
        elif "Creditor" in name or "Creditor" in dims:
            if re.search(r"WithinOneYear", dims): facts.setdefault(d, {}).setdefault(name + "|WithinOneYear", v)
            elif re.search(r"AfterOneYear|AfterMoreThanOneYear", dims): facts.setdefault(d, {}).setdefault(name + "|AfterOneYear", v)
        if inst and name == "Equity" and comp: eqbal.setdefault(d, {}).setdefault(comp, v)
        if not inst and re.search(r"IssueOfEquityInstruments|IssueOfShares|IncreaseDecreaseThroughIssueOfShares", name) and not re.search(r"Number|Cost", name):
            if not dims: issued.setdefault(d, v)
            elif comp: issued.setdefault(d + "|" + comp, v)
    return {"facts": facts, "eqbal": eqbal, "issued": issued}

NAME = re.compile(r"_(?P<co>[A-Z0-9]{8})_(?P<d>\d{8})\.(?:html|xml)$", re.I)
def one(item):
    fname, content = item
    m = NAME.search(fname)
    doc = read_doc(content)
    return {"file": os.path.basename(fname), "company": m.group("co").upper() if m else None,
            "made_up": f"{m.group('d')[:4]}-{m.group('d')[4:6]}-{m.group('d')[6:]}" if m else None, "doc": doc}

def day(d, outdir):
    url = f"https://download.companieshouse.gov.uk/Accounts_Bulk_Data-{d}.zip"
    try: raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "runway-archive"}), timeout=600).read()
    except Exception as e: print(d, "not available:", e); return None
    z = zipfile.ZipFile(io.BytesIO(raw)); names = [n for n in z.namelist() if n.lower().endswith((".html", ".xml"))]
    out = f"{outdir}/accounts-{d}.jsonl.gz"; ok = 0
    with ProcessPoolExecutor() as ex, gzip.open(out, "wt", compresslevel=9) as f:
        for r in ex.map(one, ((n, z.read(n)) for n in names), chunksize=64):
            ok += r["doc"] is not None; f.write(json.dumps(r, separators=(",", ":")) + "\n")
    print(f"{d}: {len(names)} filings, {ok} read, {len(raw) / 1e6:.0f} MB zip -> {os.path.getsize(out) / 1e6:.1f} MB")
    return out

if __name__ == "__main__":
    outdir = sys.argv[1]; back = int(sys.argv[2]) if len(sys.argv) > 2 else 7; cap = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    have = set(open(sys.argv[4]).read().split()) if len(sys.argv) > 4 and os.path.exists(sys.argv[4]) else set()
    os.makedirs(outdir, exist_ok=True); done = 0
    for k in range(back + 1):
        d = (dt.date.today() - dt.timedelta(days=k)).isoformat()
        if f"accounts-{d}.jsonl.gz" in have or d.endswith(("-00",)): continue
        if done >= cap: break
        if day(d, outdir): done += 1
    print("archived", done, "day(s)")
