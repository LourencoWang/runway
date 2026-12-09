from playwright.sync_api import sync_playwright
import json
paper = {"company":{"name":"PAPER CO LTD","number":"10933652","status":"active","sics":["62012"]},
         "filing":{"madeUp":"2025-12-31","filed":"2026-06-30","incorporated":"2017-08-21","kind":"full","prevDaysLate":0,"tm01":0,"mr01":0,"sh01":2,"confLate":0,"ad01":0,"gaz1":0,"aud":0,"dsWithdrawn":0},
         "balanceSheet":None,"notes":["The latest accounts were filed on paper, so the balance sheet can't be read automatically. Type the figures in from the accounts."],"history":[]}
tagged = dict(paper, company={"name":"TAGGED CO LTD","number":"11111111","status":"active","sics":["62012"]},
              balanceSheet={"fixed":1000,"current":50000,"stocks":None,"debtors":10000,"cash":40000,"credShort":20000,"credLong":0,"provisions":None,"equity":31000,"reserve":-5000,"cashPrior":60000})
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page()
    errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        u=r.request.url
        body = paper if "10933652" in u else tagged
        r.fulfill(status=200, content_type="application/json", body=json.dumps(body), headers={"Access-Control-Allow-Origin":"*"})
    pg.route("**/lookup?**", route)
    pg.goto("file://" + __import__("os").path.abspath("check.html") + ""); pg.wait_for_timeout(500)
    # 1. stale figures typed/saved in the form, then a paper-accounts lookup
    for k,v in {"fixed":"30,939","current":"46,263","credShort":"33,300","credLong":"17,048","equity":"26,854"}.items(): pg.fill("#"+k, v)
    pg.fill("#cn","10933652"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    vals={k:pg.input_value("#"+k) for k in ["fixed","current","credShort","credLong","equity"]}
    band=pg.inner_text("#band")
    print("paper after stale:", vals, "| band:", band)
    assert all(v=="" for v in vals.values()) and "Waiting" in band, "FAIL: stale figures survived"
    # 2. tagged company, then paper company: tagged figures must not leak
    pg.fill("#cn","11111111"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    b1=pg.inner_text("#band"); print("tagged band:", b1)
    pg.fill("#cn","10933652"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    vals={k:pg.input_value("#"+k) for k in ["fixed","current","cash","equity"]}; band=pg.inner_text("#band")
    print("paper after tagged:", vals, "| band:", band)
    assert all(v=="" for v in vals.values()) and "Waiting" in band, "FAIL: previous company's figures leaked"
    print("errors:", errs); print("PASS")
