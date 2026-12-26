# Prospective log, step 2: check today's companies on the live website, exactly as a visitor's portfolio check would, and
# record what the site said. See prospective/README.md. Usage: python prospective/score.py WORK
# Writes prospective/log/<date>[-k].jsonl (no company names, only numbers). Stops early if the lookup service stops answering.
import csv, datetime as dt, hashlib, io, json, os, sys, time, urllib.request
from playwright.sync_api import sync_playwright

WORK = sys.argv[1]
SITE = os.environ.get("RUNWAY_SITE", "https://runwaycheck.co.uk")
HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(f"{WORK}/todo.json")); todo = T["todo"]
if not todo: print("nothing to check today"); sys.exit(0)
os.makedirs(f"{HERE}/log", exist_ok=True)
out = f"{HERE}/log/{T['date']}.jsonl"; k = 2
while os.path.exists(out): out = f"{HERE}/log/{T['date']}-{k}.jsonl"; k += 1
# The fingerprint of each model file the website itself loads, by the version the page says scored the company. Until 22 Dec
# 2026 one label ("4+tech5") and one fingerprint were written on every line, whichever model had scored it (see README.md).
FILES = {"4": "site_model.js", "5-tech": "site_model_tech.js", "5": "site_model_v5.js", "5.1": "site_model_v51.js", "Big-1": "site_model_big.js", "Big-2": "site_model_big.js"}
def fingerprint(path):
    r = urllib.request.Request(f"{SITE}/{path}", headers={"User-Agent": "runway-prospective-log", "Cache-Control": "no-cache"})
    return hashlib.sha256(urllib.request.urlopen(r, timeout=60).read()).hexdigest()
MODEL_SHA = {v: fingerprint("model/" + f) for v, f in FILES.items()}
CODE_SHA = fingerprint("assets/score-core.js")
COMMIT = os.environ.get("GITHUB_SHA", "")

rows, failed_chunks = [], 0
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(accept_downloads=True); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    # tag the lookups so they can be told apart from visitors' (the lookup service ignores unknown parameters)
    pg.route("**/lookup?**", lambda r: r.continue_(url=r.request.url + "&job=prospective"))
    if os.environ.get("RUNWAY_FAKE_LOOKUP"):   # local testing only: answer every lookup with a made-up company
        fake = json.load(open(os.environ["RUNWAY_FAKE_LOOKUP"]))
        pg.route("**/lookup?**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                 body=json.dumps({**fake, "company": {**fake["company"], "number": r.request.url.split("company=")[1].split("&")[0]}})))
    pg.goto(f"{SITE}/check.html", wait_until="networkidle"); pg.wait_for_timeout(1000)
    for c0 in range(0, len(todo), 20):
        chunk = todo[c0:c0 + 20]; by = {t["company_number"]: t for t in chunk}
        pg.fill("#batchIn", " ".join(by)); pg.click("#batchGo")
        pg.wait_for_function("!document.querySelector('#batchGo').disabled", timeout=300000)
        with pg.expect_download() as dl: pg.click("#batchCsv")          # the same CSV a visitor downloads
        got = list(csv.DictReader(io.StringIO(open(dl.value.path(), encoding="utf-8").read())))
        stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        dead = sum(g.get("main_worry") == "The lookup service didn't answer" for g in got)
        for g in got:
            t = by.get(g["company_number"], {"company_number": g["company_number"], "cohort": "?"})
            v = lambda k: g.get(k) or None
            rows.append({"logged_at": stamp, "cohort": t["cohort"], "company_number": t["company_number"], "sector": t.get("sector"),
                         "archive_day": t.get("archive_day"), "archive_made_up": t.get("archive_made_up"),
                         "status": v("status"), "accounts_made_up": v("accounts_made_up_to"), "accounts_filed": v("accounts_filed"),
                         "scored_window_ends": v("scored_window_ends"), "accounts_overdue": v("accounts_overdue"),
                         "score": float(g["score"]) if g.get("score") else None, "band": v("band"), "band_meaning": v("what_the_band_means"),
                         "main_worry": v("main_worry"), "caution": v("caution"), "public_record": v("public_record"),
                         "model_version": v("model_version"), "model_sha256": MODEL_SHA.get(g.get("model_version")), "repo_commit": COMMIT})
        print(f"{c0 + len(chunk)} of {len(todo)} checked; {sum(r['score'] is not None for r in rows)} scored so far", flush=True)
        if dead > len(chunk) / 2:
            failed_chunks += 1
            if failed_chunks >= 2: print("the lookup service is not answering; stopping for today", flush=True); break
            time.sleep(120)
        else: time.sleep(5)
    b.close()
# a score whose model isn't known is no evidence of anything: fail loudly rather than seal it
unknown = [r["company_number"] for r in rows if r["score"] is not None and r["model_sha256"] is None]
if unknown: raise SystemExit(f"{len(unknown)} scored companies have no known model version, e.g. {unknown[:3]}")
for r in rows: r["code_sha256"] = CODE_SHA
with open(out, "w") as f:
    for r in rows: f.write(json.dumps(r, sort_keys=True) + "\n")
print(json.dumps({"file": os.path.relpath(out, HERE), "rows": len(rows), "scored": sum(r["score"] is not None for r in rows), "page_errors": errs[:3]}))
