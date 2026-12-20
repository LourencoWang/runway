"""Check page fixes from the independent audit (20 Dec 2026), against a fake lookup service:
1. a failed lookup hides the earlier result (the made-up 0.88 example) instead of leaving it under the new number
2. an empty search says what to do
3. no "about 63 months" cash runway when debts due within a year dwarf the cash (Feed It Back)
4. a score never prints level with a band cut-off
5. the accounts type is Companies House's own ("Small, full (total exemption)"), not "Full"
6. the 0.83 tech accuracy figure is only given for companies the age it was tested on
Run from the repo root: python3 tests/test_audit_fixes.py"""
import json, os, re
from playwright.sync_api import sync_playwright

def co(number, name, inc, filed, made, bs, kind_label=None, sics=("62012",)):
    return {"company": {"name": name, "number": number, "status": "active", "sics": list(sics), "incorporated": inc, "sh01Dates": [], "accountsDue": "2099-01-01"},
            "filing": {"madeUp": made, "filed": filed, "incorporated": inc, "kind": "full", "kindLabel": kind_label, "prevDaysLate": 0,
                       "tm01": 0, "mr01": 0, "sh01": 0, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0,
                       "v5": {"delay_days": 270, "delay_prev": 260, "delay_trend": 10, "period_m": 12, "n_prev_accts": 4, "kind_down": 0, "aa01_24m": 0,
                              "prior": None, "employees": None, "employees_prior": None, "tax": None, "tax_prior": None, "dir_loans": None,
                              "turnover": None, "profit": None, "gc_heading": 0, "gc_mu": 0, "read": True}},
            "balanceSheet": bs, "notes": [], "history": [], "people": {"directors": [{"on": inc, "off": None}], "charges": []}}

# Feed It Back's real figures (accounts to 30 Nov 2023): £36,883 cash, down from £43,909, £1.97m due within a year
feed = co("06759752", "FEED IT BACK LIMITED", "2008-12-03", "2024-08-27", "2023-11-30",
          {"fixed": 0, "current": 441993, "stocks": None, "debtors": 400000, "cash": 36883, "credShort": 1972034, "credLong": 2275292,
           "provisions": None, "equity": -3805333, "reserve": -4000000, "cashPrior": 43909}, "Small, full (total exemption)")
young = co("13000001", "YOUNG TECH LTD", "2021-03-01", "2025-06-30", "2024-12-31",
           {"fixed": 1000, "current": 90000, "stocks": None, "debtors": 10000, "cash": 80000, "credShort": 20000, "credLong": 0,
            "provisions": None, "equity": 71000, "reserve": -30000, "cashPrior": 120000}, "Micro-entity")
BODIES = {"06759752": feed, "13000001": young}

bad = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        u = r.request.url
        m = re.search(r"company=(\w+)", u)
        if m and m.group(1) in BODIES:
            return r.fulfill(status=200, content_type="application/json", body=json.dumps(BODIES[m.group(1)]), headers={"Access-Control-Allow-Origin": "*"})
        r.fulfill(status=404, content_type="application/json", body=json.dumps({"error": "No company with that number on Companies House."}), headers={"Access-Control-Allow-Origin": "*"})
    pg.route("**/lookup?**", route)
    pg.goto("file://" + os.path.abspath("check.html")); pg.wait_for_timeout(800)

    # 1. failed lookup: the example's score must not stay visible
    before = pg.is_visible("#bigScore")
    pg.fill("#cn", "99999999"); pg.click("#cnGo"); pg.wait_for_timeout(800)
    msg = pg.inner_text("#cnMsg"); vis = pg.is_visible("#bigScore")
    print("1. example visible before:", before, "| after failed lookup visible:", vis, "|", msg)
    if vis or "No company" not in msg: bad.append("failed lookup left the old result on screen")

    # 2. empty search
    pg.fill("#cn", ""); pg.click("#cnGo"); pg.wait_for_timeout(300)
    msg = pg.inner_text("#cnMsg"); print("2. empty:", msg)
    if "Type a company name" not in msg: bad.append("empty search says nothing")

    # 3, 5, 6. Feed It Back
    pg.fill("#cn", "06759752"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); page = pg.inner_text("body")
    vis = pg.is_visible("#bigScore")
    print("3. result visible after a good lookup:", vis)
    if not vis: bad.append("result stays hidden after a good lookup")
    if re.search(r"last about 6\d months", page): bad.append("still says about 63 months")
    if "doesn't turn that into months" not in page: bad.append("no debts-dwarf-cash note")
    if "Small, full (total exemption)" not in page: bad.append("accounts type label missing")
    if "this old is unknown" not in page: bad.append("old tech company still shown the 0.83 figure as its own")
    if "If this is your own company" not in page and pg.is_visible("#duty"): bad.append("duty text not reworded")
    print("   score shown:", pg.inner_text("#bigScore"), "|", pg.inner_text("#stripMeta"))

    # 4. rounding: no score prints equal to a cut-off
    sm = pg.inner_text("#stripMeta"); sc = pg.inner_text("#bigScore")
    if sc in re.findall(r"\d\.\d+", sm): bad.append(f"score {sc} prints level with a cut-off ({sm})")

    # 6b. young company keeps the tested figure
    pg.fill("#cn", "13000001"); pg.click("#cnGo"); pg.wait_for_timeout(1500)
    pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); page = pg.inner_text("body")
    print("6. young company:", "it had never seen" in page)
    if "it had never seen" not in page: bad.append("young tech company lost its accuracy line")
    print("errors:", errs)
    if errs: bad.append("page errors: " + "; ".join(errs))
    b.close()
print("FAIL: " + "; ".join(bad) if bad else "PASS")
raise SystemExit(1 if bad else 0)
