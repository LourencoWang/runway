# Looks for a free copy of the register or the accounts list as they stood in autumn 2025. Prints availability only.
import urllib.request, re
UA = {"User-Agent": "Mozilla/5.0 (research)"}
def g(u, n=1500):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r: return r.status, r.headers.get("content-length"), r.read(n).decode("utf-8", "replace")
    except Exception as e: return repr(e)[:200]
for q in ("BasicCompanyDataAsOneFile-2025*", "BasicCompanyData-2025*", "Accounts_Monthly_Data-*2025*", "archive/Accounts_Monthly_Data-*2025*", "Accounts_Bulk_Data-2025*", "en_output.html"):
    print("CDX", q, g("https://web.archive.org/cdx/search/cdx?url=download.companieshouse.gov.uk/" + q.rstrip("*") + ("&matchType=prefix" if "*" in q else "") + "&from=2025&filter=statuscode:200&fl=timestamp,original,length&limit=30"))
