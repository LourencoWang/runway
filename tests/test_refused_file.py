"""A single file Companies House refuses (HTTP 403) is skipped like a missing one when the key still works;
a refused key still stops the run. Runs runway_v4.api_get against a fake Companies House, no network."""
import os, sys, tempfile, types
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RUNWAY_ROOT"] = tempfile.mkdtemp(prefix="v4403_"); os.environ["CH_API_KEY"] = "test-not-a-real-key"
g = {"STAGE": "export", "__name__": "v4403"}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g)
g["API_KEY"] = "test-not-a-real-key"
calls = []
def fake(key_works):
    def get(url, **kw):
        calls.append(url)
        code = 200 if url.endswith("/company/00445790") and key_works else 403
        return types.SimpleNamespace(status_code=code, content=b"{}", json=lambda: {})
    return get
bad = []
g["requests"].get = fake(True)
out = g["api_get"]("https://document-api.company-information.service.gov.uk/document/abc/content", accept="application/xhtml+xml", raw=True)
if out is not None or g["stats"].get("forbidden") != 1: bad.append(f"refused file not skipped: {out!r} {g['stats']}")
g["requests"].get = fake(False)
try:
    g["api_get"]("/company/12345678/filing-history"); bad.append("refused key did not stop the run")
except RuntimeError as e:
    if "API key rejected" not in str(e): bad.append(f"wrong error: {e}")
print("calls made:", len(calls)); print("FAIL: " + "; ".join(bad) if bad else "PASS"); sys.exit(1 if bad else 0)
