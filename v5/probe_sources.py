# Runway v5, step 0b: which free bulk sources can replace the slow Companies House API? Read-only probes, small downloads.
# Prints RUNWAY_PROBE lines.
import re, io, json, time, zipfile, requests
H = {"User-Agent": "Mozilla/5.0 (research; runwaycheck.co.uk)"}
def say(k, v): print("RUNWAY_PROBE:" + json.dumps({k: v}, default=str), flush=True)
def get(u, **kw):
    t = time.time(); r = requests.get(u, headers=H, timeout=120, **kw); return r, round(time.time() - t, 2)

# 1. Companies House accounts data: daily, monthly (last 12 months) and the historic monthly archive
for name, u in [("daily", "https://download.companieshouse.gov.uk/en_accountsdata.html"), ("monthly", "https://download.companieshouse.gov.uk/en_monthlyaccountsdata.html"),
                ("historic", "https://download.companieshouse.gov.uk/historicmonthlyaccountsdata.html")]:
    try:
        r, s = get(u); files = re.findall(r'href="([^"]+\.zip)"[^<]*</a>\s*\(?([\d.]+\s*[MG]b)?', r.text)
        links = re.findall(r'(Accounts_[A-Za-z_]+-[A-Za-z0-9-]+\.zip)', r.text); sizes = re.findall(r'\.zip\)?\s*\((\d+)\s*Mb\)', r.text)
        say(f"ch_{name}_page", {"status": r.status_code, "files": len(set(links)), "first": sorted(set(links))[:3], "last": sorted(set(links))[-3:], "sizes_mb_sample": sizes[:6]})
    except Exception as e: say(f"ch_{name}_page", {"error": repr(e)})

# 2. one daily file: what's inside (names carry company number and balance sheet date?), how fast it parses
try:
    page = get("https://download.companieshouse.gov.uk/en_accountsdata.html")[0].text
    daily = sorted(set(re.findall(r'Accounts_Bulk_Data-\d{4}-\d{2}-\d{2}\.zip', page)))[-1]
    r, s = get("https://download.companieshouse.gov.uk/" + daily)
    z = zipfile.ZipFile(io.BytesIO(r.content)); names = z.namelist()
    t = time.time(); n_tag = 0
    for nm in names[:300]: n_tag += len(re.findall(rb'<ix:nonFraction', z.read(nm)))
    say("ch_daily_file", {"file": daily, "mb": round(len(r.content) / 1e6, 1), "seconds": s, "documents": len(names), "name_examples": names[:5],
                          "ext": {e: sum(n.endswith(e) for n in names) for e in (".html", ".xml", ".xhtml")}, "parse_300_seconds": round(time.time() - t, 2),
                          "tags_per_doc": round(n_tag / 300, 1)})
except Exception as e: say("ch_daily_file", {"error": repr(e)})

# 3. one historic monthly file's size and response (header only; the full file is downloaded in the real pipeline)
for f in ["Accounts_Monthly_Data-January2016.zip", "Accounts_Monthly_Data-January2019.zip", "Accounts_Monthly_Data-January2023.zip"]:
    try:
        r = requests.head("https://download.companieshouse.gov.uk/archive/" + f, headers=H, timeout=60, allow_redirects=True)
        r2 = requests.head("https://download.companieshouse.gov.uk/" + f, headers=H, timeout=60, allow_redirects=True)
        say("ch_monthly_head", {"file": f, "archive": [r.status_code, r.headers.get("content-length")], "root": [r2.status_code, r2.headers.get("content-length")]})
    except Exception as e: say("ch_monthly_head", {"file": f, "error": repr(e)})

# 4. the live company snapshot (status and SIC codes for every company still on the register)
try:
    r, s = get("https://download.companieshouse.gov.uk/en_output.html")
    say("ch_company_snapshot", {"status": r.status_code, "files": sorted(set(re.findall(r'BasicCompanyData[A-Za-z0-9_-]*\.zip', r.text)))[:4]})
except Exception as e: say("ch_company_snapshot", {"error": repr(e)})

# 5. The Gazette: insolvency and strike-off notices (dates and company numbers) through its free feeds
for label, u in [("insolvency_json", "https://www.thegazette.co.uk/insolvency/notice/data.json?results-page-size=5"),
                 ("winding_up_2023_01", "https://www.thegazette.co.uk/all-notices/notice/data.json?noticetypes=2441&start-publish-date=2023-01-01&end-publish-date=2023-01-31&results-page-size=5"),
                 ("administration_2023_01", "https://www.thegazette.co.uk/all-notices/notice/data.json?noticetypes=2410&start-publish-date=2023-01-01&end-publish-date=2023-01-31&results-page-size=5"),
                 ("strike_off_first_2023_01", "https://www.thegazette.co.uk/all-notices/notice/data.json?noticetypes=2903&start-publish-date=2023-01-01&end-publish-date=2023-01-02&results-page-size=5")]:
    try:
        r, s = get(u); j = r.json() if "json" in r.headers.get("content-type", "") else None
        ent = (j or {}).get("entry", []) if isinstance(j, dict) else []
        first = ent[0] if ent else {}
        say(f"gazette_{label}", {"status": r.status_code, "seconds": s, "type": r.headers.get("content-type"), "total": (j or {}).get("f:total") if isinstance(j, dict) else None,
                                 "keys": list(j.keys())[:12] if isinstance(j, dict) else None, "entry_keys": list(first.keys())[:20] if isinstance(first, dict) else None,
                                 "entry_sample": json.dumps(first)[:900]})
    except Exception as e: say(f"gazette_{label}", {"error": repr(e)})
# one notice's linked data, to see whether the company number is a field
try:
    r, s = get("https://www.thegazette.co.uk/insolvency/notice/data.json?results-page-size=1")
    link = [l.get("@href") for l in (r.json()["entry"][0].get("link") or []) if isinstance(l, dict)]
    say("gazette_links", link[:8])
    for l in link:
        if l and "/notice/" in l and not l.endswith(".pdf"):
            r2, _ = get(l.rstrip("/") + "/data.jsonld"); say("gazette_notice_jsonld", {"url": l, "status": r2.status_code, "text": r2.text[:1500]}); break
except Exception as e: say("gazette_links", {"error": repr(e)})
print("RUNWAY_PROBE_DONE", flush=True)
