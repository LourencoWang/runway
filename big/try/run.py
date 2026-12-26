# Opens check.html from this branch at the site's own address (its files come from the checkout, only the lookup service is real)
import json, sys, time, mimetypes, os
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
LIVE = len(sys.argv) > 1; SHOT = {"02792285", "01016230", "06540423", "01959090"}; L = json.load(open("big/try/list.json")); out = open("before.jsonl" if LIVE else "after.jsonl", "w"); os.makedirs("shots", exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    def serve(r):
        if LIVE: return r.continue_()
        f = "." + urlparse(r.request.url).path; f = f + "index.html" if f.endswith("/") else f
        if os.path.isfile(f): r.fulfill(status=200, content_type=mimetypes.guess_type(f)[0] or "application/octet-stream", body=open(f, "rb").read())
        else: r.fulfill(status=404, body="")
    pg.route("https://runwaycheck.co.uk/**", serve)
    for k, n in enumerate(L):
        t = time.time(); errs.clear()
        try:
            pg.goto("https://runwaycheck.co.uk/check.html"); pg.fill("#cn", n); pg.click("#cnGo"); pg.wait_for_timeout(1500)
            pg.wait_for_function("!document.body.classList.contains('busy')", timeout=200000); pg.wait_for_timeout(800)
            r = pg.evaluate("""() => ({ band: document.getElementById('band').innerText, score: document.getElementById('bigScore').innerText, text: document.getElementById('score').innerText.slice(0, 700), msg: document.getElementById('cnMsg').innerText.slice(0, 300), ta: document.getElementById("fixed").value + " + " + document.getElementById("current").value, src: document.getElementById("src").innerText.slice(0,120), madeUp: document.getElementById('madeUp').value, cards: [...document.querySelectorAll('#cards h3')].map(x => x.innerText), facts: Object.entries(JSON.parse(localStorage.getItem('runway-scans-v15') || '{}')).map(([k, v]) => [k, v.big, v.bs]) })""")
            if n in SHOT: pg.evaluate("window.scrollTo(0,0)"); pg.screenshot(path=f"shots/{n}-{'before' if LIVE else 'after'}.png", full_page=True)
        except Exception as e: r = {"err": str(e)[:300]}
        out.write(json.dumps({"n": n, "s": round(time.time() - t), "errs": list(errs), **r}) + "\n"); out.flush(); time.sleep(4)
