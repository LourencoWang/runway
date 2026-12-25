import urllib.request, time
UA = {"User-Agent": "Mozilla/5.0 (research)"}
for q in ("BasicCompanyDataAsOneFile-2025-0", "BasicCompanyDataAsOneFile-2025-1", "BasicCompanyData-2025-0", "BasicCompanyData-2025-1", "BasicCompanyData-2026-0", "BasicCompanyDataAsOneFile-2026-0"):
    for k in range(4):
        try:
            u = f"https://web.archive.org/cdx/search/cdx?url=download.companieshouse.gov.uk/{q}&matchType=prefix&filter=statuscode:200&fl=timestamp,original,length&limit=100"
            t = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read().decode()
            for l in t.splitlines(): print("CDX", l.replace("https://download.companieshouse.gov.uk/", ""))
            print("CDX", q, "done"); break
        except Exception as e: print("CDX", q, repr(e)[:100]); time.sleep(20)
    time.sleep(5)
