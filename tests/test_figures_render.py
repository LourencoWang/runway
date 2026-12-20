"""The figures the check page shows match the filed accounts, read by hand, for a sample of real companies.

tests/fixtures/figures/<number>.json  the lookup service's answer for that company, saved on 15 Dec 2026
tests/fixtures/figures/hand_checked.json  the same lines read by eye from the filed accounts (PDF on Companies House)

Each company is opened on the page with its saved answer. Every hand-checked line in the balance sheet table must
equal the hand value (to the pound), except the few listed under known_differences, which must still differ exactly
as recorded: if the reader is fixed, this test fails until the list is updated, so the published error rate stays true.
How the sample was drawn and what was found: results/figures_check.md.
"""
from playwright.sync_api import sync_playwright
import json, os, re, glob

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "figures")
PAGE = "file://" + os.path.abspath(os.path.join(HERE, "..", "check.html"))
LINES = {"fixed": "Fixed assets", "current": "Current assets", "debtors": "of which debtors", "cash": "of which cash",
         "credShort": "Creditors due within a year", "credLong": "Creditors due after a year", "equity": "Net assets",
         "stocks": "of which stocks", "provisions": "Provisions", "reserve": "Profit and loss reserve", "cashPrior": "Cash at previous year-end"}
H = {"Access-Control-Allow-Origin": "*"}

hand = json.load(open(os.path.join(FIX, "hand_checked.json")))
known = hand.get("known_differences", {})
answers = {os.path.basename(f)[:-5]: json.load(open(f)) for f in glob.glob(os.path.join(FIX, "*.json")) if not f.endswith("hand_checked.json")}
assert set(hand["companies"]) <= set(answers), "every hand-checked company needs its saved lookup answer"

def money(t):
    t = t.strip().replace("£", "").replace(",", "")
    if t in ("n/a", ""): return None
    neg = t.startswith("(") and t.endswith(")")
    v = float(t.strip("()"))
    return -v if neg else v

fails, checked = [], 0
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        n = re.search(r"company=([A-Z0-9]+)", r.request.url).group(1)
        r.fulfill(status=200, content_type="application/json", body=json.dumps(answers[n]), headers=H)
    pg.route("**/lookup?**", route)
    pg.route("**/gazette/**", lambda r: r.fulfill(status=404, body="", headers=H))
    for n, want in hand["companies"].items():
        pg.goto(PAGE + "?company=" + n); pg.wait_for_function("!document.body.classList.contains('busy')", timeout=10000); pg.wait_for_timeout(300)
        rows = pg.eval_on_selector_all("#bsTbl tr", "trs => trs.map(t => [t.cells[0].innerText.trim(), t.cells[1].innerText.trim()])")
        got = {a: money(v) for a, v in rows}
        shown = {k: answers[n]["balanceSheet"].get(k) for k in LINES}
        for k, label in LINES.items():
            if k not in want: continue
            checked += 1
            page, filed = got.get(label), want[k]
            same = page is not None and abs(page - round(filed)) < 1
            if k in known.get(n, {}):
                expect = shown[k]
                if same or (expect is None and page is not None) or (expect is not None and (page is None or abs(page - round(expect)) >= 1)):
                    fails.append(f"{n} {label}: listed as a known difference, but the page now shows {page} (accounts {filed}); update known_differences")
            elif not same:
                fails.append(f"{n} {label}: page {page} vs accounts {filed}")
    # dormant accounts are shown but never scored
    pg.goto(PAGE + "?company=13730384"); pg.wait_for_function("!document.body.classList.contains('busy')", timeout=10000); pg.wait_for_timeout(300)
    band, score = pg.inner_text("#band"), pg.text_content("#score")
    print("dormant:", band, "|", score[:60])
    if band != "Not rated" or "Dormant accounts" not in score: fails.append(f"dormant company was rated: {band}")
    print("errors:", errs)
    assert not errs, errs

print(f"{len(hand['companies'])} companies, {checked} lines checked, {sum(len(v) for v in known.values())} known differences")
for f in fails: print("FAIL", f)
assert not fails, f"{len(fails)} lines differ from the filed accounts"
print("PASS")
