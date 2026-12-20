# Unsubscribe page (unsubscribe.html): with the code from an alert email it asks first (email scanners open links by
# themselves), then calls unsubscribe(token) with the public key and says it's done; a missing or broken code gets a plain
# message and no button; a failed call can be tried again; noindex and no referrer; axe, keyboard and phone width.
# Supabase and the account script are mocked. Run from the repo root: python3 tests/test_unsubscribe_page.py
import json, os, sys, socket, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
AXE_PATH = os.environ.get("AXE", "node_modules/axe-core/axe.min.js")
AXE = open(AXE_PATH).read() if os.path.exists(AXE_PATH) else None
T = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
H = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "apikey, content-type"}
bad = []
def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok: bad.append(what)

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{port}/unsubscribe.html"

CALLS, FAIL = [], {"on": False}
def route(r):
    u = r.request.url
    if u.startswith(f"http://127.0.0.1:{port}/"):
        if u.split("?")[0].endswith("/assets/account.js"): return r.fulfill(status=200, content_type="application/javascript", body="window.RunwayAccount = null;")
        return r.continue_()
    if u.startswith("https://jtorhkxtvifowpegpmya.supabase.co/"):
        if r.request.method == "OPTIONS": return r.fulfill(status=204, headers=H)
        CALLS.append({"url": u, "headers": r.request.headers, "body": r.request.post_data})
        return r.fulfill(status=500 if FAIL["on"] else 204, headers=H, body="")
    return r.fulfill(status=404, body="")

def axe(pg, where):
    if not AXE: print(f"skip axe {where} (no axe-core)"); return
    pg.add_script_tag(content=AXE)
    res = pg.evaluate("""() => axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}, rules: {'region': {enabled: false}}})""")
    v = [x["id"] for x in res["violations"]]
    check(not v, f"axe {where} {v if v else ''}")

with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((1280, 900), (390, 844)):
        ctx = b.new_context(viewport={"width": w, "height": h}); ctx.route("**/*", route); pg = ctx.new_page()
        # no code
        pg.goto(BASE); pg.wait_for_timeout(200)
        check(pg.is_visible("#bad") and not pg.is_visible("#stop"), f"{w}px: no code: plain message, no button")
        axe(pg, f"no code {w}px")
        pg.goto(BASE + "?t=not-a-code"); pg.wait_for_timeout(200)
        check(pg.is_visible("#bad") and not pg.is_visible("#stop"), f"{w}px: broken code: plain message, no button")
        # with the code: asks first
        CALLS.clear(); pg.goto(BASE + "?t=" + T); pg.wait_for_timeout(300)
        check(pg.is_visible("#stop") and not CALLS, f"{w}px: with the code it asks first and changes nothing on opening")
        axe(pg, f"asking {w}px")
        check(not pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"), f"{w}px: no sideways scrolling")
        # a failure, then success, by keyboard
        FAIL["on"] = True
        pg.focus("#stop"); pg.keyboard.press("Enter"); pg.wait_for_selector("#msg.err")
        check(pg.is_enabled("#stop") and "didn't work" in pg.inner_text("#msg"), f"{w}px: a failed call says so and can be tried again")
        FAIL["on"] = False
        pg.focus("#stop"); pg.keyboard.press("Enter"); pg.wait_for_selector("#msg.ok")
        c = CALLS[-1]
        check(c["url"] == "https://jtorhkxtvifowpegpmya.supabase.co/rest/v1/rpc/unsubscribe" and c["headers"].get("apikey") == "sb_publishable_nEN1YHETm4sHe4heqrdkOA_aq-_rebT"
              and "authorization" not in c["headers"] and json.loads(c["body"]) == {"token": T}, f"{w}px: calls unsubscribe(token) with the public key only")
        check("won't send you alert emails or the weekly summary" in pg.inner_text("#msg") and pg.is_visible("#after") and not pg.is_visible("#stop")
              and pg.evaluate("document.activeElement.id") == "msg", f"{w}px: says it's done, offers the Account page, moves focus to the message")
        axe(pg, f"done {w}px")
        ctx.close()
    pg = b.new_page(); pg.route("**/*", route); pg.goto(BASE + "?t=" + T)
    check(pg.get_attribute('meta[name="robots"]', "content") == "noindex" and pg.get_attribute('meta[name="referrer"]', "content") == "no-referrer", "noindex and no referrer (the code never leaves in a Referer)")
    text = pg.inner_text("body")
    check("\u2013" not in text and "\u2014" not in text, "no en or em dashes on the page")
    b.close()
srv.shutdown()
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
