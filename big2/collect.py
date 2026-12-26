# Reads each company's accounts with the pinned corrected reader, big2/reader.js (not the live site's copy). Usage: python big2/collect.py LIST OUT.jsonl MINUTES
# One request at a time to the lookup service, at least GAP seconds (5) apart; three readings may overlap. Stops if the service struggles.
import asyncio, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); READER = os.path.join(sys.path[0], "big2", "reader.js")
from playwright.async_api import async_playwright
import importlib.util, re
src = open(os.path.join(sys.path[0], "pdf_lab", "run.py")).read(); ns = {"re": re}; exec(src[src.index("def tidy"):src.index("bad = done")], ns); tidy = ns["tidy"]   # keeps directors' names out
SITE = "https://runwaycheck.co.uk"; GAP = float(os.environ.get("GAP", "5")); TABS = int(os.environ.get("TABS", "3"))
FETCH = """async ({ n, before }) => { let r; try { r = await fetch('https://api.runwaycheck.co.uk/accounts-pdf?company=' + n + '&before=' + before); } catch (e) { return { err: 'network' }; }
  if (!r.ok) return { err: (await r.json().catch(() => ({}))).error || 'error', status: r.status }; try { window.PDF = new Uint8Array(await r.arrayBuffer()); } catch (e) { return { err: 'network' }; }
  return { filed: r.headers.get('X-Filed'), madeUp: r.headers.get('X-Made-Up'), size: window.PDF.length }; }"""
READ = """async ({ madeUp, group, full }) => { const x = await Promise.race([RunwayPdf.readPdf(window.PDF, { madeUp, group, full, keep: true, details: true, bigFrom: 1, extras: true }), new Promise((_, n) => setTimeout(() => n(new Error('too slow')), 400000))]).catch(e => ({ err2: String(e && e.message) })); window.PDF = null;
  return { ok: !!x.ok, why: x.why, page: x.page, pages: x.pages, scanned: x.scanned, ms: x.ms, unit: x.unit, currency: x.currency, basis: x.basis, gc: x.gc, bs: x.balanceSheet, checks: x.checks, details: x.details, extra: x.extra, words: (x.words || []).map(p => ({ page: p.page, words: p.words })), err2: x.err2 }; }"""
async def main():
    todo = asyncio.Queue(); [todo.put_nowait((t, 0)) for t in json.load(open(sys.argv[1]))]; total = todo.qsize(); out = open(sys.argv[2], "w"); end = time.time() + 60 * float(sys.argv[3]); lock = asyncio.Lock(); S = dict(last=0., bad=0, done=0, stop=False)
    async def tab(b):
        pg, used = None, 0
        while not todo.empty() and not S["stop"] and time.time() < end - 600:
            t, tries = todo.get_nowait(); r = {}
            try:
                if pg is None or used >= 20:   # a fresh page now and then keeps memory down
                    if pg: await pg.close()
                    pg = await b.new_page(); await pg.goto(f"{SITE}/faq.html", wait_until="load"); await pg.add_script_tag(path=READER); used = 0
                    if not await pg.evaluate("typeof RunwayPdf === 'object' && 'incomeFrom' in RunwayPdf"): raise SystemExit("the corrected reader didn't load")
                used += 1
                async with lock:   # one lookup at a time
                    await asyncio.sleep(max(0, S["last"] + GAP - time.time())); S["last"] = time.time(); r = await asyncio.wait_for(pg.evaluate(FETCH, {"n": t["company"], "before": t["before"]}), 120)
                    busy = r.get("status") in (429, 502, 503) or r.get("err") == "network"; S["bad"] = S["bad"] + 1 if busy else 0
                    if busy: await asyncio.sleep(60)
                    if S["bad"] >= 5: S["stop"] = True; print("the lookup service is struggling, stopping", flush=True)
                if busy and tries < 2 and not S["stop"]: todo.put_nowait((t, tries + 1)); continue
                if not r.get("err"): r = {**r, **await asyncio.wait_for(pg.evaluate(READ, {"madeUp": r["madeUp"], "group": t["category"] == "GROUP", "full": t["category"] != "MEDIUM"}), 420)}
            except SystemExit: raise
            except Exception as e:
                r = {**r, "err2": "page " + type(e).__name__}; pg = None
                if tries < 1: todo.put_nowait((t, tries + 1)); continue
            if r.get("extra"): r["extra"] = {"pl": tidy(r["extra"].get("pl")), "mu": r["extra"].get("mu")}
            r["words"] = tidy(r.get("words")); out.write(json.dumps({**t, "r": r}) + "\n"); out.flush(); S["done"] += 1
            if S["done"] % 20 == 0: print(S["done"], "of", total, "at", time.strftime("%H:%M:%S"), flush=True)   # no outcome is printed
    async with async_playwright() as p:
        b = await p.chromium.launch(); await asyncio.gather(*(tab(b) for _ in range(TABS))); await b.close()
    print("read", S["done"], "of", total)
asyncio.run(main())
