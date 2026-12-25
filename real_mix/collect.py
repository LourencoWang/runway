# Looks the companies up on the website's own lookup service, one at a time. Usage: python real_mix/collect.py WORK MINUTES
# Saves the answers and prints progress only, never an outcome beside a score.
import gzip, json, os, sys, time
from playwright.sync_api import sync_playwright
W, end, GAP = sys.argv[1], time.time() + 60 * float(sys.argv[2]), float(os.environ.get("GAP", "12")); SITE = "https://runwaycheck.co.uk"
todo = json.load(open(f"{W}/frame.json"))["todo"]
JS = """async ({ n, q }) => { try { const r = await fetch('https://api.runwaycheck.co.uk/lookup?company=' + n + q + '&job=prospective'); return { status: r.status, d: await r.json().catch(() => null) }; } catch (e) { return { status: 0 }; } }"""
has = (lambda d, m: any(((x or {}).get("madeUp") == m) for x in [d.get("filing")] + [h["filing"] for h in d.get("history") or []]))
bad = 0
with sync_playwright() as p, gzip.open(f"{W}/lookups.jsonl.gz", "wt", encoding="utf-8") as out:
    b = p.chromium.launch(); pg = b.new_page(); pg.goto(f"{SITE}/faq.html", wait_until="load"); pg.set_default_timeout(120000)
    def look(n, q):
        global bad
        for k in range(3):
            t0 = time.time(); r = pg.evaluate(JS, {"n": n, "q": q}); ok = r["status"] in (200, 404); bad = 0 if ok else bad + 1
            time.sleep(max(0 if ok else 60, GAP - (time.time() - t0)))
            if ok or bad >= 6: return r
        return r
    for i, t in enumerate(todo):
        if time.time() > end: print("out of time"); break
        r = look(t["company"], "" if t.get("newer") else "&history=0"); d = r.get("d") or {}
        # filed again since: ask for the earlier accounts too
        if not t.get("newer") and r["status"] == 200 and d.get("filing") and not has(d, t["made_up"]) and d["filing"]["madeUp"] > t["made_up"]: r = look(t["company"], "")
        out.write(json.dumps({"company": t["company"], "status": r["status"], "d": r.get("d")}) + "\n")
        if bad >= 6: print("the lookup service is struggling, stopping"); break
        if i % 25 == 0: print(i + 1, "of", len(todo), flush=True)
