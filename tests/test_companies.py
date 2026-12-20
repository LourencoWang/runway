# My companies (companies.html) and the check page's "Save to My companies" button, with every network call mocked: the account
# is tests/account_double.js (a stand-in for assets/account.js), lookups and name searches are fake. Covers: signed out, moving the
# old browser watchlist, adding by number and by name, groups (new, rename, move), notes and amounts owed, money at risk, the
# Not rated reason, better or worse since the daily check, importing a CSV with bad rows, removing, at most 4 lookups at a time,
# the session cache, a 390px phone, and Save on check.html signed out and signed in.
# Run from the repo root: python3 tests/test_companies.py
import json, os, sys, copy, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
DOUBLE = open(f"{ROOT}/tests/account_double.js").read()
AXE = os.environ.get("AXE", "node_modules/axe-core/axe.min.js")
H = {"Access-Control-Allow-Origin": "*"}
def body(num, name, sics=("62012",), bs=None, f=None, co=None, people=None):
    d = {"company": {"name": name, "number": num, "status": "active", "sics": list(sics), "sh01Dates": [], "accountsDue": "2027-10-31", "accountsOverdue": False},
         "filing": {"madeUp": "2025-12-31", "filed": "2026-06-30", "incorporated": "2016-03-01", "kind": "small", "prevDaysLate": 0,
                    "tm01": 0, "mr01": 0, "sh01": 1, "confLate": 0, "ad01": 0, "gaz1": 0, "aud": 0, "dsWithdrawn": 0, "daysLate": 0},
         "balanceSheet": {"fixed": 1000, "current": 50000, "stocks": None, "debtors": 10000, "cash": 40000, "credShort": 30000,
                          "credLong": 5000, "provisions": None, "equity": 16000, "reserve": -9000, "cashPrior": 60000},
         "notes": [], "history": [], "people": people or {"directors": [{"on": "2016-03-01", "off": None}], "charges": []}}
    d["company"].update(co or {}); d["filing"].update(f or {}); d["balanceSheet"].update(bs or {})
    return d
RISKY = {"fixed": 0, "current": 21000, "debtors": 18000, "cash": 3000, "credShort": 160000, "credLong": 40000, "equity": -179000, "reserve": -420000, "cashPrior": 95000}
CO = {
    "11111111": body("11111111", "ALPHA TEST LIMITED"),
    "22222222": body("22222222", "BETA TEST LIMITED", bs=RISKY, f={"daysLate": 120, "prevDaysLate": 60, "confLate": 2, "tm01": 3, "gaz1": 1}),
    "33333333": body("33333333", "GAMMA BUILD LIMITED", sics=("41201",), bs=RISKY, f={"daysLate": 45, "tm01": 2, "mr01": 1}),
    "44444444": body("44444444", "DELTA PROPERTY LIMITED", sics=("68100",)),
    "55555555": body("55555555", "EPSILON TEST LIMITED", co={"accountsOverdue": True, "accountsDue": "2026-08-31", "strikeOff": {"proposed": "2026-11-20", "voluntary": False}},
                     people={"directors": [{"on": "2016-03-01", "off": None}, {"on": "2019-05-01", "off": "2026-10-15"}], "charges": []}),
    "06666666": body("06666666", "ZETA TEST LIMITED"),
}
SEARCH = {"items": [{"name": "BETA TEST LIMITED", "number": "22222222", "status": "active", "address": "2 Test Street"},
                    {"name": "BETA TWO LIMITED", "number": "77777777", "status": "dissolved", "address": "3 Test Street"}], "more": False}
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8133), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8133"
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond: bad.append(what)
# lookups are slowed down in the page, so how many run at once can be counted
SLOW = """(() => { const f = window.fetch; window.__LK = { now: 0, max: 0, n: 0 };
  window.fetch = async (u, o) => { if (!String(u).includes('/lookup?')) return f(u, o);
    const L = window.__LK; L.now++; L.n++; L.max = Math.max(L.max, L.now);
    try { const r = await f(u, o); await new Promise(z => setTimeout(z, 120)); return r; } finally { L.now--; } }; })();"""
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width": 1280, "height": 900}); pg = ctx.new_page(); errs = []; looked = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    def lookup(r):
        num = r.request.url.split("company=")[1].split("&")[0]; looked.append(num)
        if num not in CO: return r.fulfill(status=404, content_type="application/json", body=json.dumps({"error": "No company with that number."}), headers=H)
        r.fulfill(status=200, content_type="application/json", body=json.dumps(CO[num]), headers=H)
    ctx.route("**/lookup?**", lookup)
    ctx.route("**/search?**", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(SEARCH), headers=H))
    ctx.route("**/assets/account.js", lambda r: r.fulfill(status=200, content_type="application/javascript", body=DOUBLE))
    ctx.route("https://jtorhkxtvifowpegpmya.supabase.co/**", lambda r: r.abort())
    ctx.route("https://cdn.jsdelivr.net/**", lambda r: r.abort())
    ctx.add_init_script(SLOW)
    st = lambda: json.loads(pg.evaluate("localStorage.getItem('test-ra-rows') || '[]'"))
    row = lambda n: next((x for x in st() if x["company_number"] == n), None)
    def settle(n=0):   # every company on screen has its score (n: lookups expected since the page loaded)
        pg.wait_for_timeout(250)
        pg.wait_for_function("n => window.__LK && window.__LK.n >= n && window.__LK.now === 0 && !/Checking\\.\\.\\.|Not checked yet/.test(document.body.innerText)", arg=n, timeout=30000)

    # signed out
    pg.goto(f"{URL}/companies.html"); pg.wait_for_timeout(400)
    check(pg.is_visible("#out") and pg.is_hidden("#app"), "signed out: the page explains and hides the list")
    pg.click("#signIn")
    check(pg.evaluate("window.__RA_SIGNIN") == "Sign in to see My companies", "signed out: Sign in opens the account's sign-in box")

    # signed in, with an old watchlist in this browser
    pg.evaluate("""() => { localStorage.setItem('test-ra-user', 'someone@example.test');
      localStorage.setItem('runway-watchlist', JSON.stringify({items: [{number: '11111111', name: 'ALPHA TEST LIMITED', at: '2026-12-01'}, {number: '55555555', name: 'EPSILON TEST LIMITED', at: '2026-12-01'}]})); }""")
    pg.reload(); pg.wait_for_timeout(400)
    check(pg.is_visible("#app") and pg.is_visible("#move") and "2 companies" in pg.inner_text("#moveTxt"), "signed in: offers to move the 2 companies in the browser's watchlist")
    pg.click("#moveYes"); pg.wait_for_timeout(300); settle()
    check(sorted(x["company_number"] for x in st()) == ["11111111", "55555555"] and all(x["grp"] == "Clients" for x in st()), "moved into the account, under Clients")
    check(pg.evaluate("localStorage.getItem('runway-watchlist')") is not None, "the browser's own watchlist is left as it was")
    pg.reload(); pg.wait_for_timeout(400)
    check(pg.is_hidden("#move"), "the offer is made only once")

    # what each company shows
    settle()
    a = pg.inner_text("#co-11111111")
    check("Low risk" in a and "Next accounts due 31 Oct 2027" in a and "checked" in a, "Alpha: band, next accounts due, when it was checked")
    check(pg.get_attribute("#co-11111111 h3 a", "href") == "check.html?company=11111111", "Alpha: links to its full result on the check page")
    e = pg.inner_text("#co-55555555")
    check("Accounts overdue (due 31 Aug 2026)" in e and "A director left on 15 Oct 2026" in e and "striking it off, 20 Nov 2026" in e, "Epsilon: overdue flag, a director leaving, the strike-off notice")

    # add by number, and by name
    pg.fill("#addQ", "44444444"); pg.click("#addGo"); pg.wait_for_function("document.querySelector('#co-44444444')"); settle()
    d = pg.inner_text("#co-44444444")
    check("Not rated" in d and "real estate isn't covered" in d, "add by number: Delta is added, Not rated with the reason")
    pg.fill("#addQ", "44444444"); pg.click("#addGo"); pg.wait_for_timeout(300)
    check("already in My companies" in pg.inner_text("#msg") and len(st()) == 3, "adding the same company twice says so")
    pg.fill("#addQ", "beta"); pg.click("#addGo"); pg.wait_for_selector(".pick")
    check(pg.evaluate("document.activeElement.classList.contains('pick')"), "name search: matches listed, focus on the first")
    pg.click(".pick[data-n='22222222']"); pg.wait_for_function("document.querySelector('#co-22222222')"); settle()
    check(row("22222222")["name"] == "BETA TEST LIMITED" and "Higher risk" in pg.inner_text("#co-22222222"), "add by name: Beta is saved with its name, rated Higher risk")

    # amount owed and a note
    pg.click("#co-22222222 [data-edit]")
    check(pg.evaluate("document.activeElement.id") == "g-22222222", "Edit opens the form, focus on its first box")
    pg.fill("#a-22222222", "1,500.50"); pg.fill("#t-22222222", "Invoice 42, due in January"); pg.click("#ed-22222222 button[type=submit]"); pg.wait_for_timeout(300)
    check(row("22222222")["amount_owed"] == 1500.5 and row("22222222")["note"] == "Invoice 42, due in January", "amount owed and note saved to the account")
    check("Owes you £1,500.50" in pg.inner_text("#co-22222222") and "Invoice 42" in pg.inner_text("#co-22222222"), "the row shows the amount and the note")
    check(pg.inner_text("#riskHigh") == "£1,500.50" and "1 company rated Higher risk" in pg.inner_text("#risk") and "deposit, stage payments or shorten payment terms" in pg.inner_text("#risk"),
          "money at risk: £1,500.50 owed by Higher-risk companies, with the tips")
    check(not any(w in pg.inner_text("#risk").lower() for w in ("will fail", "going to fail", "will go bust")), "money at risk never says a company will fail")
    pg.click("#co-22222222 [data-edit]"); pg.fill("#a-22222222", "12k"); pg.click("#ed-22222222 button[type=submit]"); pg.wait_for_timeout(200)
    check("Type the amount in pounds" in pg.inner_text("#em-22222222") and row("22222222")["amount_owed"] == 1500.5, "an unreadable amount is refused, nothing saved")
    pg.click("#ed-22222222 [data-close]")

    # import a CSV with bad rows
    pg.click("#imp summary")
    pg.fill("#impText", "company_number,name,group,amount_owed\n33333333,Gamma Build,Clients,\"2,000\"\nNOTANUMBER,Bad row,,\n6666666,,Suppliers,abc\n22222222,Beta again,,\n33333333,Gamma twice,,\n")
    pg.click("#impPrev"); pg.wait_for_timeout(200)
    out = pg.inner_text("#impOut")
    check("2 companies ready to add" in out and "1 is already in My companies" in out, "import preview: 2 new, 1 already saved")
    check('Row 3: "NOTANUMBER" isn\'t a company number' in out and "Row 4: the amount owed \"abc\"" in out and "Row 6: 33333333 is in the list twice" in out, "import preview: clear messages for the rows it couldn't read")
    check("06666666" in out, "a number that lost its leading zero (Excel) is padded back to 8 characters")
    pg.click("#impGo"); pg.wait_for_timeout(400); settle()
    calls = pg.evaluate("window.__RA_CALLS.filter(c => c[0] === 'addMany').map(c => c[1])")
    check(len(calls) == 1 and [r["company_number"] for r in calls[-1]] == ["33333333", "06666666"], "import adds with RunwayAccount.addMany")
    check(row("33333333")["amount_owed"] == 2000 and row("33333333")["grp"] == "Clients" and row("06666666")["grp"] == "Suppliers" and row("06666666")["amount_owed"] is None, "imported groups and amounts kept, the bad amount left blank")
    check(row("06666666")["name"] == "ZETA TEST LIMITED", "a company imported without a name gets it from the lookup")
    check(pg.inner_text("#riskMed") == "£2,000" and pg.inner_text("#riskHigh") == "£1,500.50", "money at risk: Medium total from the imported amount")

    # groups: move, new group, rename
    pg.click("#co-33333333 [data-edit]"); pg.select_option("#g-33333333", "Suppliers"); pg.click("#ed-33333333 button[type=submit]"); pg.wait_for_timeout(300)
    check(row("33333333")["grp"] == "Suppliers" and not pg.query_selector("#co-33333333"), "moved Gamma to Suppliers: gone from Clients")
    pg.click("[data-grp='Suppliers']")
    check(pg.query_selector("#co-33333333") is not None and pg.query_selector("#co-06666666") is not None and pg.inner_text("#listH") == "Suppliers", "the Suppliers tab lists Gamma and Zeta")
    pg.click("#grpAdd"); pg.fill("#grpName", "Agencies"); pg.press("#grpName", "Enter"); pg.wait_for_timeout(200)
    check(pg.get_attribute("[data-grp='Agencies']", "aria-pressed") == "true" and "No companies in Agencies yet" in pg.inner_text("#cos"), "a new custom group, empty, selected")
    pg.fill("#addQ", "11111111"); pg.click("#addGo"); pg.wait_for_timeout(300)
    check("already in My companies" in pg.inner_text("#msg"), "a company is in one group at a time")
    pg.click("[data-grp='Suppliers']"); pg.click("#grpRen"); pg.fill("#grpNew", "Key suppliers"); pg.press("#grpNew", "Enter"); pg.wait_for_timeout(300)
    check(row("33333333")["grp"] == "Key suppliers" and row("06666666")["grp"] == "Key suppliers" and pg.inner_text("#listH") == "Key suppliers", "renaming a group moves its companies")
    check([b_.strip() for b_ in pg.eval_on_selector_all("[data-grp]", "e => e.map(x => x.dataset.grp)")][:3] == ["Clients", "Suppliers", "Job offers"], "the three default groups stay")

    # better or worse since the daily check (last_state, written by the alert job)
    pg.evaluate("""() => { const r = JSON.parse(localStorage.getItem('test-ra-rows')); for (const x of r) {
        if (x.company_number === '22222222') x.last_state = {checked_at: '2026-12-01T06:00:00Z', band: 'Low', rated: true, score: 0.1, model: 4};
        if (x.company_number === '11111111') x.last_state = {checked_at: '2026-12-01T06:00:00Z', band: 'Low', rated: true, score: 0.1, model: 4}; }
      localStorage.setItem('test-ra-rows', JSON.stringify(r)); }""")
    n0 = len(looked); pg.reload(); pg.wait_for_timeout(600)
    check(len(looked) == n0, "coming back in the same session: scores come from the session cache, no new lookups")
    check("Riskier than on 1 Dec 2026 (was Low risk)" in pg.inner_text("#co-22222222") and "No change since 1 Dec 2026" in pg.inner_text("#co-11111111"), "worse since the daily check, and no change, are said")

    # at most 4 lookups at once (fresh session: 6 companies)
    pg.evaluate("sessionStorage.clear()"); pg.reload(); settle(6)
    lk = pg.evaluate("window.__LK")
    check(lk["n"] == 6 and 1 < lk["max"] <= 4, f"6 companies looked up, at most 4 at a time (max {lk['max']})")

    # remove
    pg.click("#co-11111111 [data-edit]"); pg.click("#ed-11111111 [data-remove]")
    check(row("11111111") is not None and "Press again" in pg.inner_text("#em-11111111"), "Remove asks once more first")
    pg.click("#ed-11111111 [data-remove]"); pg.wait_for_timeout(300)
    check(row("11111111") is None and not pg.query_selector("#co-11111111") and "Removed ALPHA TEST LIMITED" in pg.inner_text("#msg"), "Remove takes it out of the account and the list")

    # keyboard only: reach Edit on a company and save a note without the mouse
    pg.focus("#co-55555555 [data-edit]"); pg.keyboard.press("Enter")
    for _ in range(2): pg.keyboard.press("Tab")   # group, amount owed, then the note
    pg.keyboard.type("Checked by keyboard"); pg.keyboard.press("Tab"); pg.keyboard.press("Enter"); pg.wait_for_timeout(300)
    check(row("55555555")["note"] == "Checked by keyboard", "by keyboard alone: open Edit, type a note, save")

    # phone
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(200)
    check(not pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"), "390px phone: no sideways scrolling")
    if os.path.exists(AXE):
        pg.add_script_tag(path=AXE)
        res = pg.evaluate("""() => axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}, rules: {region: {enabled: false}}})""")
        v = [f"{x['id']}: {x['nodes'][0]['target']}" for x in res["violations"]]
        check(not v, "axe on the signed-in page at 390px " + "; ".join(v[:4]))
    else: print("skip axe (set AXE to axe.min.js)")
    pg.set_viewport_size({"width": 1280, "height": 900})

    # check.html: Save to My companies (the double stands in for the account script Agent A adds to the header)
    pg2 = ctx.new_page(); pg2.on("pageerror", lambda e: errs.append(str(e))); pg2.add_init_script(DOUBLE)
    pg2.goto(f"{URL}/check.html"); pg2.wait_for_timeout(500)
    check(pg2.is_hidden("#saveBar"), "check page: no Save button on the made-up example")
    pg2.evaluate("localStorage.removeItem('test-ra-user')")
    pg2.fill("#cn", "06666666"); pg2.click("#cnGo"); pg2.wait_for_function("!document.querySelector('#cnGo').disabled"); pg2.wait_for_timeout(300)
    check(pg2.is_visible("#saveCo") and pg2.inner_text("#saveCo") == "Save to My companies", "check page: Save to My companies on a looked-up company")
    pg2.click("#saveCo"); pg2.wait_for_timeout(200)
    check(pg2.evaluate("window.__RA_SIGNIN") == "Sign in to save companies and get alerts" and row("06666666")["grp"] == "Key suppliers", "signed out: Save opens sign-in with the reason, saves nothing")
    pg2.evaluate("localStorage.setItem('test-ra-user', 'someone@example.test')")
    pg2.fill("#cn", "11111111"); pg2.click("#cnGo"); pg2.wait_for_function("!document.querySelector('#cnGo').disabled"); pg2.wait_for_timeout(300)
    pg2.click("#saveCo"); pg2.wait_for_timeout(300)
    check("Saved, see My companies" in pg2.inner_text("#saveMsg") and pg2.get_attribute("#saveMsg a", "href") == "/companies.html" and row("11111111")["name"] == "ALPHA TEST LIMITED",
          "signed in: Save stores it with its name and links to My companies")
    pg2.fill("#cn", "22222222"); pg2.click("#cnGo"); pg2.wait_for_function("!document.querySelector('#cnGo').disabled"); pg2.wait_for_timeout(300)
    pg2.click("#saveCo"); pg2.wait_for_timeout(300)
    check("Already saved" in pg2.inner_text("#saveMsg"), "saving a company that's already there says so")
    check(not errs, "no page errors " + "; ".join(errs[:2]))
    b.close()
srv.shutdown()
print("PASS" if not bad else "FAIL")
sys.exit(1 if bad else 0)
