"""Accounts that exist only as a scanned PDF: read, scored, refused, skipped, too big, in dollars, in a sector that isn't rated."""
from playwright.sync_api import sync_playwright
import json, os
PAGE = "file://" + os.path.abspath("check.html"); H = {"Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "X-Made-Up", "X-Made-Up": "2026-03-31"}
NOTE = "The latest accounts were filed as a PDF or on paper, without the tagged figures RunwayCheck reads, so the balance sheet can't be read automatically. Type the figures in from the accounts."
BS = {"fixed": 125430, "current": 316995, "stocks": 42100, "debtors": 210554, "cash": 64341, "credShort": 256670, "credLong": 45000, "provisions": 12666, "equity": 128089, "reserve": 127989, "prepaid": None, "cashPrior": 128130}
def look(n, sic): return {"company": {"name": "SCAN CO LTD", "number": n, "status": "active", "sics": [sic]}, "balanceSheet": None, "notes": [NOTE], "history": [],
    "filing": {"madeUp": "2026-03-31", "filed": "2026-11-20", "incorporated": "2018-08-21", "kind": "full", "prevDaysLate": 0, "tm01": 0, "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0}}
def ok(**k): return {"ok": True, "balanceSheet": {**BS, **k.pop("bs", {})}, "currency": "GBP", "page": 5, "pages": 12, "text": "Balance sheet", **k}
CASES = {"11111111": ("43320", ok()), "22222222": ("43320", {"ok": False}), "33333333": ("43320", "never"), "44444444": ("43320", ok(bs={"fixed": 3e7, "equity": 30002659, "reserve": 30002559})),
         "55555555": ("43320", ok(currency="USD", bs={"fixed": 3e7})), "66666666": ("86210", "forbidden"), "77777777": ("47710", ok())}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 800}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    asked = []
    pg.route("**/lookup?**", lambda r: (lambda n: r.fulfill(status=200, content_type="application/json", headers=H, body=json.dumps(look(n, CASES[n][0]))))(r.request.url.split("company=")[1][:8]))
    pg.route("**/accounts-pdf**", lambda r: (asked.append(r.request.url.split("company=")[1]), r.fulfill(status=200, headers=H, body="x")))
    pg.route("**/gazette/**", lambda r: r.fulfill(status=404, body="", headers=H))
    pg.goto(PAGE); pg.wait_for_timeout(300)
    def go(n):
        pg.evaluate("a => { window.RunwayPdf = { readPdf: () => a === 'never' ? new Promise(() => {}) : Promise.resolve(a) }; }", CASES[n][1])
        pg.fill("#cn", n); pg.click("#cnGo")
        if n == "33333333":
            pg.wait_for_selector("#scanSkip"); pg.wait_for_timeout(300); assert pg.is_visible("#scanStep") and not pg.is_visible("#tool"); pg.click("#scanSkip")
        pg.wait_for_function("!document.body.classList.contains('busy')"); pg.wait_for_timeout(300)
        return pg.inner_text("#band"), pg.inner_text("#score"), pg.inner_text("#cnMsg"), pg.inner_text("#src")
    band, score, msg, src = go("11111111"); assert "risk" in band and "Read from a scanned PDF (page 5 of 12)" in msg and "scanned PDF" in src and pg.input_value("#cash") == "64,341", (band, msg, src)
    band, score, msg, src = go("22222222"); assert band == "Waiting" and "isn't guessing" in msg and pg.input_value("#cash") == "", (band, msg)
    band, score, msg, src = go("33333333"); assert band == "Waiting" and "you skipped" in msg, (band, msg)
    band, score, msg, src = go("44444444"); assert band == "Not rated" and "Too big" in score and pg.input_value("#fixed") == "30,000,000", (band, score)
    band, score, msg, src = go("55555555"); assert band == "Check the figures" and "USD" in score, (band, score)
    band, score, msg, src = go("66666666"); assert band == "Not rated" and "66666666" not in asked, (band, asked)
    band, score, msg, src = go("77777777"); assert band == "Not rated" and pg.input_value("#cash") == "64,341" and "scanned PDF" in msg, (band, msg)
    # Portfolio check reads PDFs too, and a company read before is not fetched again
    pg.evaluate("a => { window.RunwayPdf = { readPdf: () => Promise.resolve(a) }; }", CASES["11111111"][1]); before = asked.count("11111111")
    pg.fill("#batchIn", "11111111, 44444444"); pg.click("#batchGo"); pg.wait_for_function("document.querySelectorAll('#batchTbl tbody tr').length === 2 && !document.getElementById('batchGo').disabled", timeout=30000)
    t = pg.inner_text("#batchTbl"); assert "Medium" in t or "Low" in t or "High" in t, t; assert "too big" in t and asked.count("11111111") == before, (t, asked)
    assert not errs, errs
    print("scanned accounts: read, refused, skipped, too big, dollars, unrated sector and retail all behave")
