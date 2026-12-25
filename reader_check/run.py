# Reads group accounts with this branch's reader, in a browser, one PDF at a time. Usage: python reader_check/run.py LIST OUT MINUTES
import json, sys, time, re
from playwright.sync_api import sync_playwright
sys.argv, args = [sys.argv[0]], sys.argv[1:]
src = open("pdf_lab/run.py").read(); exec(src[src.index("def tidy"):src.index("bad = done = 0")])   # drops directors' names
todo = json.load(open(args[0])); out = open(args[1], "w"); end = time.time() + 60 * float(args[2]); SITE = "https://runwaycheck.co.uk"; reader = open("assets/pdf-reader.js").read()
JS = """async t => { let r; try { r = await fetch('https://api.runwaycheck.co.uk/accounts-pdf?company=' + t.company + (t.before ? '&before=' + t.before : '')); } catch (e) { return { err: 'network' }; }
  if (!r.ok) return { err: (await r.json()).error, status: r.status }; const madeUp = r.headers.get('X-Made-Up'), filed = r.headers.get('X-Filed'), b = new Uint8Array(await r.arrayBuffer());
  const x = await Promise.race([RunwayPdf.readPdf(b, { madeUp, keep: true, details: true, bigFrom: 7.5e6, group: t.kind === 'Group', full: true }), new Promise((_, n) => setTimeout(() => n(new Error('too slow')), 300000))]).catch(e => ({ err2: String(e && e.stack || e).slice(0, 400) }));
  return { madeUp, filed, ok: !!x.ok, why: x.why, page: x.page, pages: x.pages, scanned: x.scanned, ms: x.ms, unit: x.unit, currency: x.currency, basis: x.basis, gc: x.gc, bs: x.balanceSheet, checks: x.checks, details: x.details, tried: x.tried, words: x.words, pl: x.pl, tops: x.tops, err2: x.err2 }; }"""
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(); pg = None
    for i, t in enumerate(todo):
        if time.time() > end - 330: break
        t0 = time.time()
        if pg is None or i % 20 == 0:
            if pg: pg.close()
            pg = b.new_page(); pg.route("**/assets/pdf-reader.js?check", lambda r: r.fulfill(status=200, content_type="text/javascript", body=reader)); pg.goto(f"{SITE}/faq.html", wait_until="load"); pg.add_script_tag(url=f"{SITE}/assets/pdf-reader.js?check"); pg.set_default_timeout(330000)
        try: r = pg.evaluate(JS, t)
        except Exception as e: r = {"err": "page " + str(e)[:200]}; pg = None
        r["words"] = tidy(r.get("words")); r["pl"] = tidy(r.get("pl")); out.write(json.dumps({**t, "r": r}) + "\n"); out.flush()
        busy = r.get("status") in (429, 503) or r.get("err") == "network"; bad = bad + 1 if busy else 0
        if bad >= 5: print("the lookup service is struggling, stopping"); break
        print(i + 1, "of", len(todo), t["company"], t["kind"], r.get("ok"), r.get("basis"), "page", r.get("page"), "of", r.get("pages"), "unit", r.get("unit"), r.get("err") or r.get("err2") or r.get("why"), round(time.time() - t0), "s", flush=True)
        time.sleep(max(60 if busy else 0, 8 - (time.time() - t0)))
