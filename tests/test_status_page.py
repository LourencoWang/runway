# Status page (status.html): each data source's date, read live in the browser; the lookup service checked without a lookup
# (nothing is logged, no Companies House request); sources that are behind or can't be checked are said plainly.
# Network mocked. Run from the repo root: python3 tests/test_status_page.py
import json, os, re, sys, socket, threading, http.server, functools, datetime as dt
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
TODAY = dt.date.today()
iso = lambda d: d.isoformat()
fmt = lambda d: f"{d.day} {d.strftime('%b')} {d.year}"
H = {"Access-Control-Allow-Origin": "*"}
SEEN = []

def setup(pg, service="up", github="ok", gz_age=0, bench_age=4, archive_age=1):
    def api(r):
        SEEN.append(r.request.url)
        if service == "down": return r.abort()
        if r.request.url.endswith("/health"): return r.fulfill(status=200, content_type="application/json", headers=H, body='{"ok":true}')
        return r.fulfill(status=404, content_type="application/json", headers=H, body='{"error":"Not found"}')
    def gh(r):
        u = r.request.url
        if github != "ok": return r.fulfill(status=403, headers=H, body='{"message":"rate limited"}')
        if "/releases/tags/accounts-archive" in u:
            days = [TODAY - dt.timedelta(days=archive_age + k) for k in range(5)]
            return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps({"assets": [{"name": f"accounts-{iso(d)}.jsonl.gz"} for d in days]}))
        if "/commits?" in u:
            return r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps([{"commit": {"committer": {"date": "2026-12-20T13:01:41Z"}}}]))
        r.fulfill(status=404, headers=H, body="{}")
    pg.route("https://api.runwaycheck.co.uk/**", api)
    pg.route("https://api.github.com/**", gh)
    pg.route("**/assets/data/gazette/meta.json", lambda r: r.fulfill(status=200, content_type="application/json",
             body=json.dumps({"built": iso(TODAY - dt.timedelta(days=gz_age)), "from": "2025-01-01", "notices": 78040})))
    b = TODAY - dt.timedelta(days=bench_age)
    pg.route("**/assets/data/benchmarks.js", lambda r: r.fulfill(status=200, content_type="text/javascript",
             body=f'const BENCH = {{"built":"{iso(b)}","archive_days":["2026-12-04","2026-12-15"],"sectors":{{}}}};'))
    pg.route("**/assets/account.js*", lambda r: r.fulfill(status=200, content_type="text/javascript", body=""))
    pg.route(re.compile(r"https://(fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.jsdelivr\.net)/.*"), lambda r: r.abort())

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
PORT = free_port()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}"
bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))
row = lambda pg, id: pg.inner_text(f"#row-{id}")
done = lambda pg: pg.wait_for_function("!document.querySelector('#overall').textContent.includes('Checking')", timeout=20000)

with sync_playwright() as p:
    b = p.chromium.launch()
    # 1. Everything fine
    pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    setup(pg); pg.goto(f"{BASE}/status.html"); done(pg)
    check("Everything is working and up to date" in pg.inner_text("#overall"), "overall: all fine")
    check("Answering now" in row(pg, "service") and "Working" in row(pg, "service"), "lookup service answering")
    check(SEEN and all(u.endswith("/health") for u in SEEN) and not any("/lookup" in u or "/search" in u for u in SEEN), "service checked without a lookup or search (nothing logged)")
    check("Live on each lookup" in row(pg, "ch"), "Companies House is live")
    check(f"{fmt(TODAY)} (today)" in row(pg, "gazette") and "78,040 notices since 1 Jan 2025" in row(pg, "gazette"), "Gazette date from meta.json")
    a = TODAY - dt.timedelta(days=1)
    check(f"{fmt(a)} (yesterday)" in row(pg, "archive") and "5 days kept" in row(pg, "archive"), "accounts archive: newest day saved")
    check("4 days ago" in row(pg, "bench") and "From accounts filed 4 Dec 2026 to 15 Dec 2026" in row(pg, "bench"), "typical figures date")
    for id, v in (("v4", "4"), ("v5t", "5"), ("v5", "5")):
        t = row(pg, id); check(f"Version {v} is live" in t and "Last changed 20 Dec 2026" in t and "In use" in t, f"model {id}: version from the file, date from its history")
    check("Message us on LinkedIn".lower() in pg.inner_text("main").lower() and pg.locator("a[href='https://www.linkedin.com/in/lourencowang']").count() >= 1, "'if something looks wrong' links to LinkedIn")
    check(not re.search("[\u2013\u2014]", pg.inner_text("body")), "no en or em dashes")
    check(not errs, f"no page errors {errs}")
    pg.close()
    # 2. Service down, GitHub not answering, Gazette two weeks old
    SEEN.clear()
    pg = b.new_page(viewport={"width": 390, "height": 844}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    setup(pg, service="down", github="limited", gz_age=14); pg.goto(f"{BASE}/status.html"); done(pg)
    check("isn't answering" in pg.inner_text("#overall"), "overall: service down said first")
    check("Not answering" in row(pg, "service"), "service row says not answering")
    check("Behind" in row(pg, "gazette") and "14 days ago" in row(pg, "gazette"), "an old Gazette file is shown as behind")
    check("Couldn't check" in row(pg, "archive"), "GitHub not answering: archive says couldn't check")
    check("Version 5 is live" in row(pg, "v5") and "Couldn't check the date" in row(pg, "v5"), "model version still read from the file when GitHub is busy")
    check(pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "phone: no sideways scrolling")
    check(not errs, f"no page errors {errs}")
    pg.close()
    # 3. Data behind but service up
    pg = b.new_page(); setup(pg, archive_age=12, bench_age=50); pg.goto(f"{BASE}/status.html"); done(pg)
    o = pg.inner_text("#overall")
    check("some data is behind" in o and "accounts archive" in o and "typical figures by sector" in o, f"overall lists what is behind ({o})")
    pg.close()
    b.close()
srv.shutdown()
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
