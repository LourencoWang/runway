# Prospective log, step 2: check today's companies on the live website, exactly as a visitor's portfolio check would, and
# record what the site said. See prospective/README.md. Usage: python prospective/score.py WORK
# Writes prospective/log/<date>[-k].jsonl (no company names, only numbers). Stops early if the lookup service stops answering.
import datetime as dt, hashlib, json, os, sys, time, urllib.request
from playwright.sync_api import sync_playwright

WORK = sys.argv[1]
SITE = os.environ.get("RUNWAY_SITE", "https://runwaycheck.co.uk")
HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(f"{WORK}/todo.json")); todo = T["todo"]
if not todo: print("nothing to check today"); sys.exit(0)
os.makedirs(f"{HERE}/log", exist_ok=True)
out = f"{HERE}/log/{T['date']}.jsonl"; k = 2
while os.path.exists(out): out = f"{HERE}/log/{T['date']}-{k}.jsonl"; k += 1
model_bytes = urllib.request.urlopen(urllib.request.Request(f"{SITE}/model/model.json", headers={"User-Agent": "runway-prospective-log"}), timeout=60).read()
MODEL_SHA = hashlib.sha256(model_bytes).hexdigest()
COMMIT = os.environ.get("GITHUB_SHA", "")

rows, failed_chunks = [], 0
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    # tag the lookups so they can be told apart from visitors' (the lookup service ignores unknown parameters)
    pg.route("**/lookup?**", lambda r: r.continue_(url=r.request.url + "&job=prospective"))
    pg.goto(f"{SITE}/check.html", wait_until="networkidle"); pg.wait_for_timeout(1000)
    version = pg.evaluate("MODEL.version")
    for c0 in range(0, len(todo), 20):
        chunk = todo[c0:c0 + 20]; by = {t["company_number"]: t for t in chunk}
        pg.fill("#batchIn", " ".join(by)); pg.click("#batchGo")
        pg.wait_for_function("!document.querySelector('#batchGo').disabled", timeout=300000)
        got = pg.evaluate("BATCH.map(b => ({...b}))")
        stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        dead = sum(g.get("worry") == "The lookup service didn't answer" for g in got)
        for g in got:
            t = by.get(g["number"], {"company_number": g["number"], "cohort": "?"})
            rows.append({"logged_at": stamp, "cohort": t["cohort"], "company_number": t["company_number"], "sector": t.get("sector"),
                         "archive_day": t.get("archive_day"), "archive_made_up": t.get("archive_made_up"),
                         "status": g.get("status"), "accounts_made_up": g.get("madeUp") or None, "accounts_filed": g.get("filed") or None,
                         "accounts_overdue": g.get("overdue") or None, "score": g.get("risk"), "band": g.get("band") or None,
                         "main_worry": g.get("worry") or None, "caution": g.get("caution") or None, "public_record": g.get("record") or None,
                         "model_version": version, "model_sha256": MODEL_SHA, "repo_commit": COMMIT})
        print(f"{c0 + len(chunk)} of {len(todo)} checked; {sum(r['score'] is not None for r in rows)} scored so far", flush=True)
        if dead > len(chunk) / 2:
            failed_chunks += 1
            if failed_chunks >= 2: print("the lookup service is not answering; stopping for today", flush=True); break
            time.sleep(120)
        else: time.sleep(5)
    b.close()
with open(out, "w") as f:
    for r in rows: f.write(json.dumps(r, sort_keys=True) + "\n")
print(json.dumps({"file": os.path.relpath(out, HERE), "rows": len(rows), "scored": sum(r["score"] is not None for r in rows), "page_errors": errs[:3]}))
