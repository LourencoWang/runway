# Reads each company's PDF with the live website's reader. Usage: python pdf_lab/run.py LIST OUT.jsonl MINUTES
# Gentle on Companies House: one PDF at a time per part, at least 12 seconds apart; stops if the lookup service struggles.
import json, os, re, sys, time
from playwright.sync_api import sync_playwright
todo = json.load(open(sys.argv[1])); out = open(sys.argv[2], "w"); end = time.time() + 60 * float(sys.argv[3]); SITE = os.environ.get("RUNWAY_SITE", "https://runwaycheck.co.uk")
JS = """async ({ n, before }) => { let r; try { r = await fetch('https://api.runwaycheck.co.uk/accounts-pdf?company=' + n + (before ? '&before=' + before : '')); } catch (e) { return { err: 'network' }; }
  if (!r.ok) return { err: (await r.json()).error, status: r.status }; const filed = r.headers.get('X-Filed'), madeUp = r.headers.get('X-Made-Up'), b = new Uint8Array(await r.arrayBuffer());
  const x = await Promise.race([RunwayPdf.readPdf(b, { madeUp, keep: true, maxPages: 120, extras: EXTRAS }), new Promise((_, n) => setTimeout(() => n(new Error('too slow')), 300000))]).catch(e => ({ err2: String(e && e.message) }));
  return { madeUp, filed, bytes: b.length, ok: !!x.ok, why: x.why, page: x.page, pages: x.pages, scanned: x.scanned, ms: x.ms, unit: x.unit, currency: x.currency, bs: x.balanceSheet, checks: x.checks, derived: x.derived, extra: x.extra, words: x.words, tops: x.ok ? undefined : x.tops, err2: x.err2 }; }"""
JS = JS.replace("EXTRAS", "true" if os.environ.get("EXTRAS") else "false")
def tidy(pages):   # keep the figures, drop everything from the approval sentence down (directors' names, signatures)
    for p in pages or []:
        ys = [w[2] for w in p["words"] if re.match(r"(approved|authorised|behalf|signed|director|directors)\W*$", w[0], re.I)]
        big = [w[2] for w in p["words"] if re.search(r"\d,\d{3}", w[0])]
        cut = min([y for y in ys if big and y > sorted(big)[len(big) // 2]], default=None)
        if cut: p["words"] = [w for w in p["words"] if w[2] < cut - 5]
    return pages
bad = done = 0
with sync_playwright() as p:
    b = p.chromium.launch(); pg = None
    for i, t in enumerate(todo):
        if time.time() > end - 330: break
        t0 = time.time()
        if pg is None or i % 25 == 0:   # a fresh page now and then keeps memory down
            if pg: pg.close()
            pg = b.new_page(); pg.goto(f"{SITE}/faq.html", wait_until="load"); pg.add_script_tag(url=f"{SITE}/assets/pdf-reader.js?v=12"); pg.set_default_timeout(330000)
        try: r = pg.evaluate(JS, {"n": t["company"], "before": t.get("before")})
        except Exception as e: r = {"err": "page " + str(e)[:120]}; pg = None
        if r.get("extra"): r["extra"]["pl"] = tidy(r["extra"].get("pl"))
        r["words"] = tidy(r.get("words")); out.write(json.dumps({**t, "r": r}) + "\n"); out.flush(); done += 1
        busy = r.get("status") in (429, 503) or r.get("err") == "network"; bad = bad + 1 if busy else 0
        if bad >= 5: print("the lookup service is struggling, stopping"); break
        if i % 10 == 0: print(i + 1, "of", len(todo), t["set"], r.get("ok"), r.get("err") or r.get("why"), round(time.time() - t0), "s", flush=True)
        time.sleep(max(60 if busy else 0, float(os.environ.get("GAP", "12")) - (time.time() - t0)))
print("done", done)
