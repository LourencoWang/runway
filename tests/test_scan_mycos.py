"""My companies and the job page read accounts that exist only as a scanned PDF."""
import json, os, re, runpy, sys
from playwright.sync_api import sync_playwright
sys.argv = ["x"]; src = open("tests/test_scan_page.py").read(); ns = {}
exec(src.split("CASES =")[0], ns)
look, ok, H = ns["look"], ns["ok"], ns["H"]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 393, "height": 800}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script("window.RunwayPdf = { readPdf: () => Promise.resolve(%s) };" % json.dumps(ok()))
    pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(look("11111111", "43320"))))
    pg.route("**/accounts-pdf**", lambda r: r.fulfill(status=200, headers=H, body="x"))
    pg.goto("file://" + os.path.abspath("job.html")); pg.wait_for_timeout(300)
    box = pg.locator("form input[type=text], form input[type=search], form input:not([type])").first; box.fill("11111111"); box.press("Enter"); pg.wait_for_selector("#facts li", timeout=15000); pg.wait_for_timeout(300)
    t = pg.inner_text("body"); assert "scanned PDF, page 5" in t and "64,341" in t, t[:900]
    assert not errs, errs; print("job page reads scanned accounts"); pg.close()

    import threading, http.server, functools
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=os.getcwd())); threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = f"http://127.0.0.1:{srv.server_port}"
    ctx = b.new_context(viewport={"width": 393, "height": 800}); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pdfs = []
    ctx.add_init_script("window.RunwayPdf = { readPdf: () => Promise.resolve(%s) };" % json.dumps(ok()))
    ctx.route("**/assets/account.js*", lambda r: r.fulfill(status=200, content_type="application/javascript", body=open("tests/account_double.js").read()))
    ctx.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(look(r.request.url.split("company=")[1][:8], "43320"))))
    ctx.route("**/accounts-pdf**", lambda r: (pdfs.append(1), r.fulfill(status=200, headers=H, body="x")))
    ctx.route("https://*.supabase.co/**", lambda r: r.abort())
    old = {"checked_at": "2026-12-01T06:00:00Z", "name": "SCAN CO LTD", "rated": False, "band": None, "score": None, "why_not_rated": "No readable balance sheet (accounts filed as a PDF or on paper)", "made_up": "2026-03-31", "filed": "2026-11-20", "status": "active", "gazette": []}
    pg.goto(URL + "/faq.html"); pg.evaluate("o => { localStorage.setItem('test-ra-user', 'someone@example.test'); localStorage.setItem('test-ra-rows', JSON.stringify([{ company_number: '11111111', name: 'SCAN CO LTD', grp: 'Clients', note: null, amount_owed: null, last_state: o }])); }", old)
    pg.goto(URL + "/companies.html"); pg.wait_for_selector("#co-11111111"); pg.wait_for_timeout(1500)
    t = pg.inner_text("#co-11111111"); assert "Press Refresh to read the PDF" in t and not pdfs, (t, pdfs)      # nothing slow happens unasked
    pg.click("#co-11111111 [data-refresh]"); pg.wait_for_function("/risk/i.test(document.querySelector('#co-11111111 .band').innerText)", timeout=15000)
    t = pg.inner_text("#co-11111111"); assert "Figures read from a scanned PDF" in t and len(pdfs) == 1, (t, pdfs)
    pg.evaluate("sessionStorage.clear()"); pg.reload(); pg.wait_for_selector("#co-11111111"); pg.wait_for_function("/risk/i.test(document.querySelector('#co-11111111 .band').innerText)", timeout=15000)
    assert len(pdfs) == 1, "a company read before is shown again without fetching its PDF"
    assert not errs, errs; print("My companies reads scanned accounts when asked, and remembers them")
