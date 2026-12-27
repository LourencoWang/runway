# Accounts: the "Sign in" / "My companies" header link on every page, the sign-in box (keyboard, Escape, email link,
# Google), the account page (settings, download, delete, sign out) and RunwayAccount's data calls. Supabase is fully
# faked with page.route: no request reaches the real project. supabase-js itself is served from a local copy of the
# pinned version (npm install --no-save @supabase/supabase-js@2.49.4, or set SUPABASE_JS to its dist/umd/supabase.js).
# axe runs on the account page if axe-core is installed (AXE, default node_modules/axe-core/axe.min.js).
# Run from the repo root: python3 tests/test_accounts.py
import base64, json, os, socket, sys, threading, time, http.server, functools, urllib.parse
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
SB = "https://jtorhkxtvifowpegpmya.supabase.co"
CDN = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.49.4/**"
LIB = os.environ.get("SUPABASE_JS", os.path.join(ROOT, "node_modules/@supabase/supabase-js/dist/umd/supabase.js"))
if not os.path.exists(LIB): sys.exit(f"Needs supabase-js 2.49.4: npm install --no-save @supabase/supabase-js@2.49.4 (or set SUPABASE_JS). Not found: {LIB}")
LIB_JS = open(LIB, encoding="utf-8").read()
AXE_PATH = os.environ.get("AXE", os.path.join(ROOT, "node_modules/axe-core/axe.min.js"))
AXE = open(AXE_PATH).read() if os.path.exists(AXE_PATH) else None
PAGES = ["index.html", "check.html", "accuracy.html", "faq.html", "terms.html", "privacy.html", "warning-signs.html", "account.html"]
UID, EMAIL = "0b5f6a2e-7c1d-4c3e-9a41-5d2f0e8b7a11", "pat@example.com"
STORE = "sb-jtorhkxtvifowpegpmya-auth-token"

def b64(d): return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
EXP = int(time.time()) + 3600
JWT = b64({"alg": "HS256", "typ": "JWT"}) + "." + b64({"sub": UID, "email": EMAIL, "role": "authenticated", "aud": "authenticated", "exp": EXP}) + ".c2ln"
USER = {"id": UID, "aud": "authenticated", "role": "authenticated", "email": EMAIL, "app_metadata": {"provider": "email", "providers": ["email"]},
        "user_metadata": {}, "created_at": "2026-12-01T10:00:00Z", "last_sign_in_at": "2026-12-20T09:00:00Z"}
SESSION = {"access_token": JWT, "token_type": "bearer", "expires_in": 3600, "expires_at": EXP, "refresh_token": "fake-refresh", "user": USER}

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
PORT = free_port()
BASE = f"http://127.0.0.1:{PORT}"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()

bad = []
def check(ok, what): print("ok  " if ok else "FAIL", what); (None if ok else bad.append(what))

class FakeSupabase:
    """Answers like Supabase's auth and REST APIs, and records every request."""
    def __init__(self, items=None):
        self.calls = []; self.items = items if items is not None else []; self.prefs = {"email_alerts": True, "weekly_digest": False}
        self.events = [{"id": 1, "user_id": UID, "company_number": "12345678", "kind": "band_up", "detail": {"from": "Low", "to": "Medium"},
                        "created_at": "2026-12-19T06:00:00Z", "emailed_at": "2026-12-19T06:05:00Z"}]
    H = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "GET,POST,PATCH,DELETE,OPTIONS",
         "Access-Control-Expose-Headers": "Content-Range"}
    def ok(self, r, body, status=200):
        r.fulfill(status=status, headers=self.H, content_type="application/json", body=json.dumps(body))
    def __call__(self, r):
        q = r.request; u = urllib.parse.urlparse(q.url); path = u.path; qs = urllib.parse.parse_qs(u.query)
        if q.method == "OPTIONS": return r.fulfill(status=204, headers=self.H, body="")
        body = q.post_data
        try: body = json.loads(body) if body else None
        except ValueError: pass
        self.calls.append({"method": q.method, "path": path, "query": qs, "body": body, "auth": q.headers.get("authorization", "")})
        if path == "/auth/v1/otp": return self.ok(r, {})
        if path == "/auth/v1/user": return self.ok(r, USER)
        if path == "/auth/v1/logout": return r.fulfill(status=204, headers=self.H, body="")
        if path == "/auth/v1/token": return self.ok(r, SESSION)
        if path == "/rest/v1/alert_prefs":
            if q.method == "GET": return self.ok(r, [dict(self.prefs)])
            if q.method == "PATCH": self.prefs.update(body); return self.ok(r, [dict(self.prefs)])
        if path == "/rest/v1/watch_items":
            if q.method == "GET":
                sel = qs.get("select", ["*"])[0]
                rows = [{"company_number": i["company_number"]} for i in self.items] if sel == "company_number" else self.items
                return self.ok(r, rows)
            if q.method == "POST":
                rows = body if isinstance(body, list) else [body]
                have = {i["company_number"] for i in self.items}
                if any(x["company_number"] in have for x in rows):
                    return self.ok(r, {"code": "23505", "message": "duplicate key value violates unique constraint \"watch_items_pkey\""}, 409)
                if len(self.items) + len(rows) > 300:
                    return self.ok(r, {"code": "P0001", "message": "runway_cap: You can save up to 300 companies."}, 400)
                new = [dict(x, user_id=UID, grp=x.get("grp", "Clients"), created_at="2026-12-20T10:00:00Z") for x in rows]
                self.items += new
                return self.ok(r, new[0] if "vnd.pgrst.object" in q.headers.get("accept", "") else new, 201)
        if path == "/rest/v1/alert_events": return self.ok(r, self.events)
        if path == "/rest/v1/rpc/delete_my_account": return r.fulfill(status=204, headers=self.H, body="")
        return self.ok(r, {"message": "not faked: " + path}, 404)
    def find(self, method, path): return [c for c in self.calls if c["method"] == method and c["path"] == path]

# Cloudflare Turnstile stand-in: hands the page a token straight away
TURNSTILE_FAKE = "window.__TS = []; window.turnstile = { render(el, o) { window.__TS.push(o.sitekey); setTimeout(() => o.callback('test-captcha-token'), 20); return 'w' + window.__TS.length; }, remove() {} };"
def new_page(b, fake, signed_in=False, width=1280, height=860):
    ctx = b.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
    ctx.add_init_script("window.RUNWAY_ACCOUNTS_PREVIEW = true")   # accounts are switched off on the live site until launch
    errs = []; cdn = []
    def lib(r): cdn.append(r.request.url); r.fulfill(status=200, content_type="application/javascript", body=LIB_JS)
    ctx.route(CDN, lib)
    ctx.route(SB + "/**", fake)
    ctx.route("**/lookup?**", lambda r: r.fulfill(status=404, body="{}", headers={"Access-Control-Allow-Origin": "*"}))
    ctx.route("**/search?**", lambda r: r.fulfill(status=404, body="{}", headers={"Access-Control-Allow-Origin": "*"}))
    ctx.route("https://fonts.googleapis.com/**", lambda r: r.abort()); ctx.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    ctx.route("https://challenges.cloudflare.com/**", lambda r: r.fulfill(status=200, content_type="application/javascript", body=TURNSTILE_FAKE))
    if signed_in: ctx.add_init_script(f"try {{ if (!sessionStorage.getItem('seeded')) {{ localStorage.setItem({json.dumps(STORE)}, {json.dumps(json.dumps(SESSION))}); sessionStorage.setItem('seeded', '1'); }} }} catch (e) {{}}")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs, cdn

def axe(pg, where):
    if not AXE: return
    pg.add_script_tag(content=AXE)
    res = pg.evaluate("""() => axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']},
                                                  rules: {'region': {enabled: false}}})""")
    v = [f"{x['id']} -> {x['nodes'][0]['target']}" for x in res["violations"]]
    check(not v, f"axe clean: {where} {v[:3]}")

def link(pg): return pg.evaluate("(() => { const a = document.getElementById('acctLink'); return a && [a.textContent, a.getAttribute('href')]; })()")
def active_in_dialog(pg): return pg.evaluate("document.getElementById('raDlg').contains(document.activeElement)")

with sync_playwright() as p:
    b = p.chromium.launch()

    # 1. Signed out: every page's header says Sign in, and nobody signed out downloads the sign-in library
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake)
    for f in PAGES:
        pg.goto(f"{BASE}/{f}"); pg.wait_for_timeout(250)
        check(link(pg) == ["Sign in", "/account.html"], f"{f}: header shows Sign in -> /account.html ({link(pg)})")
    check(not cdn and not fake.calls, f"signed out: no sign-in library or Supabase request until needed ({len(cdn)}, {len(fake.calls)})")

    # 2. The sign-in box: opens from the header, labelled, focus kept inside, Escape closes and focus goes back
    pg.goto(f"{BASE}/accuracy.html"); pg.wait_for_timeout(200)
    pg.focus("#acctLink"); pg.keyboard.press("Enter"); pg.wait_for_timeout(300)
    dlg = pg.locator("#raDlg")
    check(dlg.is_visible() and pg.evaluate("document.getElementById('raDlg').matches(':modal')"), "Sign in opens a modal box")
    check(pg.get_by_role("dialog", name="Sign in to RunwayCheck").count() == 1, "the box is a dialog named 'Sign in to RunwayCheck'")
    check(pg.evaluate("document.activeElement.textContent.trim()") == "Continue with Google", "focus starts on Continue with Google")
    inside = True
    for _ in range(9): pg.keyboard.press("Tab"); inside = inside and active_in_dialog(pg)
    for _ in range(9): pg.keyboard.press("Shift+Tab"); inside = inside and active_in_dialog(pg)
    check(inside, "Tab and Shift+Tab stay inside the box")
    check(pg.get_by_label("Email address").count() == 1, "the email field has a label")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
    check(not dlg.is_visible() and pg.evaluate("document.activeElement.id") == "acctLink", "Escape closes it and focus returns to the header link")
    check(len(cdn) == 1, "opening the box loads the sign-in library (once)")

    # 3. Email link: a wrong address gets a plain message; a good one asks Supabase for a link back to this page
    pg.click("#acctLink"); pg.wait_for_timeout(200)
    pg.fill("#raEmail", "not-an-email"); pg.click(".ra-send"); pg.wait_for_timeout(150)
    check("doesn't look right" in pg.inner_text("#raMsg") and pg.get_attribute("#raEmail", "aria-invalid") == "true", "a wrong email address gets a plain message")
    pg.fill("#raEmail", EMAIL); pg.keyboard.press("Enter"); pg.wait_for_function("document.getElementById('raMsg').textContent.includes('inbox')", timeout=5000)
    otp = fake.find("POST", "/auth/v1/otp")
    check(len(otp) == 1 and otp[0]["body"]["email"] == EMAIL and otp[0]["body"].get("create_user") is True, "the email link is requested from Supabase")
    check(otp and otp[0]["query"].get("redirect_to") == [f"{BASE}/accuracy.html"], f"the link comes back to the same page ({otp and otp[0]['query']})")
    check(otp and (otp[0]["body"].get("gotrue_meta_security") or {}).get("captcha_token") == "test-captcha-token" and pg.evaluate("window.__TS")[0] == "0x4AAAAAAG5XYvUnF2FBH3ob",
          f"the request carries the Turnstile 'is a person' token from RunwayCheck's widget ({otp and otp[0]['body'].get('gotrue_meta_security')})")
    check("Check your inbox" in pg.inner_text("#raMsg") and EMAIL in pg.inner_text("#raMsg"), "'check your inbox' message shown")
    check("password" not in pg.inner_text("#raDlg").replace("no password", "").lower(), "no password anywhere in the box")
    pg.keyboard.press("Escape")
    # rate limited
    fake2 = FakeSupabase()
    def limited(r):
        if r.request.url.startswith(SB + "/auth/v1/otp"): return r.fulfill(status=429, headers=FakeSupabase.H, content_type="application/json",
                                                                          body=json.dumps({"code": 429, "error_code": "over_email_send_rate_limit", "msg": "email rate limit exceeded"}))
        return fake2(r)
    ctx.unroute(SB + "/**"); ctx.route(SB + "/**", limited)
    pg.click("#acctLink"); pg.fill("#raEmail", EMAIL); pg.click(".ra-send")
    pg.wait_for_function("document.getElementById('raMsg').className.includes('err')", timeout=5000)
    check("wait a minute" in pg.inner_text("#raMsg"), f"too many emails: plain message ({pg.inner_text('#raMsg')})")
    pg.keyboard.press("Escape")
    ctx.unroute(SB + "/**"); ctx.route(SB + "/**", fake)

    # Turnstile can't load (blocked): the link is still asked for, without a token, and the sign-in service decides
    ctx.unroute("https://challenges.cloudflare.com/**"); ctx.route("https://challenges.cloudflare.com/**", lambda r: r.abort())
    pgb = ctx.new_page(); pgb.goto(f"{BASE}/faq.html"); pgb.wait_for_timeout(400)
    n0 = len(fake.find("POST", "/auth/v1/otp"))
    pgb.click("#acctLink"); pgb.fill("#raEmail", EMAIL); pgb.click(".ra-send"); pgb.wait_for_function("document.getElementById('raMsg').textContent.includes('inbox')", timeout=8000)
    o2 = fake.find("POST", "/auth/v1/otp")
    check(len(o2) == n0 + 1 and not (o2[-1]["body"].get("gotrue_meta_security") or {}).get("captcha_token"), "Turnstile blocked: the link is still requested (no token)")
    pgb.close(); ctx.unroute("https://challenges.cloudflare.com/**"); ctx.route("https://challenges.cloudflare.com/**", lambda r: r.fulfill(status=200, content_type="application/javascript", body=TURNSTILE_FAKE))
    # 4. Google: goes to Supabase's Google sign-in and comes back to the same page
    went = []
    ctx.route(SB + "/auth/v1/authorize**", lambda r: (went.append(r.request.url), r.fulfill(status=200, content_type="text/html", body="<title>Google</title>")))
    pg.goto(f"{BASE}/check.html?company=12345678"); pg.wait_for_timeout(300)
    pg.click("#acctLink"); pg.click(".ra-google"); pg.wait_for_timeout(800)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(went[0]).query) if went else {}
    check(q.get("provider") == ["google"] and q.get("redirect_to") == [f"{BASE}/check.html?company=12345678"], f"Continue with Google goes to Google and back to this page, same company ({q})")
    check(not errs, f"no page errors while signed out {errs}")
    ctx.close()

    # 5. An expired email link comes back with an error: the box opens and says so, and the address is tidied
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake)
    pg.goto(f"{BASE}/index.html#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired"); pg.wait_for_timeout(500)
    check(pg.locator("#raDlg").is_visible() and "expired" in pg.inner_text("#raMsg"), "an expired link: the box explains and offers a new one")
    check("error" not in pg.url, f"the error is taken out of the address ({pg.url})")
    ctx.close()

    # 6. Coming back from an email link (tokens in the address): signed in, and the tokens leave the address
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake)
    pg.goto(f"{BASE}/accuracy.html#access_token={JWT}&expires_at={EXP}&expires_in=3600&refresh_token=fake-refresh&token_type=bearer&type=magiclink")
    pg.wait_for_function("document.getElementById('acctLink').textContent === 'My companies'", timeout=5000)
    check(link(pg) == ["My companies", "/companies.html"], "back from the email link: header shows My companies")
    try: pg.wait_for_function("!/#$|access_token/.test(location.href)", timeout=3000)   # tidied a moment after the header changes
    except Exception: pass
    check("access_token" not in pg.url and not pg.url.endswith("#"), f"the sign-in tokens are removed from the address ({pg.url[-40:]})")
    check(pg.evaluate(f"!!localStorage.getItem({json.dumps(STORE)})"), "the session is kept for next time")
    ctx.close()

    # 7. Signed in: header, account page, settings, download, delete, sign out
    items = [{"user_id": UID, "company_number": "12345678", "name": "ALPHA TEST LIMITED", "grp": "Clients", "note": "Pays late", "amount_owed": 1200.5,
              "created_at": "2026-12-01T10:00:00Z", "updated_at": "2026-12-01T10:00:00Z", "last_state": None}]
    fake = FakeSupabase(items); ctx, pg, errs, cdn = new_page(b, fake, signed_in=True)
    for f in ("index.html", "check.html", "faq.html"):
        pg.goto(f"{BASE}/{f}"); pg.wait_for_function("document.getElementById('acctLink').textContent === 'My companies'", timeout=5000)
        check(link(pg) == ["My companies", "/companies.html"], f"{f}: signed in, header shows My companies -> /companies.html")
    # My companies with the real account script: the header and the top of the page both lead to the Account page
    pg.goto(f"{BASE}/companies.html"); pg.wait_for_function("document.getElementById('acctLink').textContent === 'Account'", timeout=5000)
    check(link(pg) == ["Account", "/account.html"], "companies.html signed in: header link is Account -> /account.html")
    pg.wait_for_selector("#app:not([hidden])", timeout=5000)
    check(pg.inner_text("#who") == EMAIL and pg.get_attribute("#acctPage", "href") == "/account.html" and pg.is_visible("#signOut"), "companies.html: who is signed in, Account and Sign out at the top")
    for w in (360, 375, 390):
        pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(150)
        bx = pg.locator("#acctLink").bounding_box()
        check(not pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth") and bx and bx["x"] + bx["width"] <= w,
              f"companies.html signed in at {w}px: header fits, no sideways scrolling")
    pg.set_viewport_size({"width": 1280, "height": 860})
    pg.goto(f"{BASE}/account.html"); pg.wait_for_function("!document.getElementById('emailAlerts').disabled", timeout=5000)
    check(pg.is_visible("#in") and not pg.is_visible("#out") and pg.inner_text("#whoEmail") == EMAIL, "account page shows who is signed in")
    check(pg.is_checked("#emailAlerts") and not pg.is_checked("#weeklyDigest"), "settings loaded (alerts on, weekly off)")
    g = fake.find("GET", "/rest/v1/alert_prefs")
    check(g and g[-1]["query"].get("user_id") == [f"eq.{UID}"] and g[-1]["auth"] == f"Bearer {JWT}", "settings read with the person's own sign-in")
    check(pg.get_attribute("a[href='/companies.html'].pill", "href") == "/companies.html", "links to My companies")
    axe(pg, "account page, signed in")
    pg.check("#weeklyDigest"); pg.wait_for_function("document.getElementById('prefsMsg').textContent.startsWith('Saved')", timeout=5000)
    pt = fake.find("PATCH", "/rest/v1/alert_prefs")
    check(len(pt) == 1 and pt[0]["query"].get("user_id") == [f"eq.{UID}"] and pt[0]["body"] == {"email_alerts": True, "weekly_digest": True},
          f"saving settings PATCHes /rest/v1/alert_prefs?user_id=eq.<id> ({pt and pt[0]['body']})")
    check("weekly summary on" in pg.inner_text("#prefsMsg"), "and says it was saved")
    pg.uncheck("#emailAlerts"); pg.wait_for_function("document.getElementById('prefsMsg').textContent.includes('Alerts are off')", timeout=5000)
    check(fake.find("PATCH", "/rest/v1/alert_prefs")[-1]["body"] == {"email_alerts": False, "weekly_digest": True}, "turning alerts off saves too")
    # download
    with pg.expect_download() as d: pg.click("#download")
    dl = d.value; data = json.load(open(dl.path()))
    check(dl.suggested_filename.startswith("runway-my-data-") and dl.suggested_filename.endswith(".json"), f"download is a .json file ({dl.suggested_filename})")
    check(data["account"]["email"] == EMAIL and data["saved_companies"][0]["note"] == "Pays late" and data["alerts"][0]["kind"] == "band_up"
          and data["alert_settings"]["weekly_digest"] is True, "the download holds the account, saved companies, settings and alerts")
    # RunwayAccount data calls
    r = pg.evaluate("""async () => { const A = window.RunwayAccount; const out = {};
        out.list = (await A.list()).length;
        out.many = await A.addMany([{company_number: '12345678'}, {company_number: '1234'}, {company_number: 'sc 123456', name: 'BETA'}, {company_number: 'SC123456'}, {company_number: 'bad!'}]);
        try { await A.add({company_number: '12345678'}); out.dup = 'no error'; } catch (e) { out.dup = e.message; }
        try { await A.update('12345678', {note: 'x'.repeat(1001)}); out.long = 'no error'; } catch (e) { out.long = e.message; }
        try { await A.update('12345678', {amount_owed: -5}); out.neg = 'no error'; } catch (e) { out.neg = e.message; }
        out.ev = (await A.events(5)).length; out.prefs = await A.prefs(); return out; }""")
    posts = fake.find("POST", "/rest/v1/watch_items")
    check(r["list"] == 1 and r["many"]["added"] == 2 and r["many"]["skipped"] == 3 and r["many"]["invalid"] == 1,
          f"addMany pads numbers, skips duplicates and bad numbers ({r['many']})")
    check(posts and sorted(x["company_number"] for x in posts[0]["body"]) == ["00001234", "SC123456"] and all("user_id" not in x for x in posts[0]["body"]),
          "addMany sends only new companies and never a user_id")
    check(r["dup"] == "That company is already in your list.", f"adding a saved company again: plain message ({r['dup']})")
    check("1,000 characters" in r["long"] and "between 0 and 10 billion" in r["neg"], "notes and amounts are checked before sending")
    check(r["ev"] == 1 and r["prefs"] == {"email_alerts": False, "weekly_digest": True}, "events() and prefs() work")
    fake.items += [{"user_id": UID, "company_number": f"{k:08d}", "grp": "Clients"} for k in range(50000, 50000 + 297)]   # 300 saved now
    r = pg.evaluate("RunwayAccount.addMany([{company_number: '77777777'}, {company_number: '88888888'}])")
    check(r["added"] == 0 and r["capped"] == 2, f"addMany respects the 300 cap ({r})")
    del fake.items[3:]
    r = pg.evaluate("RunwayAccount.addMany([{company_number: '77777777'}]).then(x => x.added)")
    check(r == 1, "and adds again when there is room")
    # delete: asks first
    pg.click("#delete"); pg.wait_for_timeout(100)
    check(pg.is_visible("#confirm") and pg.evaluate("document.activeElement.id") == "confirmH" and "can't be undone" in pg.inner_text("#confirm"),
          "Delete my account asks to confirm first")
    check(not fake.find("POST", "/rest/v1/rpc/delete_my_account"), "nothing deleted before confirming")
    axe(pg, "account page, delete confirm open")
    pg.click("#confirmNo"); check(not pg.is_visible("#confirm") and pg.evaluate("document.activeElement.id") == "delete", "Cancel closes it")
    pg.click("#delete"); pg.click("#confirmYes")
    pg.wait_for_function("!document.getElementById('out').hidden", timeout=5000)
    rpc = fake.find("POST", "/rest/v1/rpc/delete_my_account")
    check(len(rpc) == 1 and rpc[0]["auth"] == f"Bearer {JWT}", "confirming calls the delete_my_account RPC once")
    check("deleted" in pg.inner_text("#outMsg") and link(pg) == ["Sign in", "/account.html"] and not pg.evaluate(f"localStorage.getItem({json.dumps(STORE)})"),
          "then the page is signed out and says it's done")
    check(not errs, f"no page errors while signed in {errs}")
    ctx.close()

    # 8. Sign out
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake, signed_in=True)
    pg.goto(f"{BASE}/account.html"); pg.wait_for_function("!document.getElementById('emailAlerts').disabled", timeout=5000)
    pg.click("#signout"); pg.wait_for_function("!document.getElementById('out').hidden", timeout=5000)
    check(fake.find("POST", "/auth/v1/logout") and link(pg) == ["Sign in", "/account.html"], "Sign out signs out and the header goes back to Sign in")
    ctx.close()

    # 8b. The sign-in library can't load (offline or blocked) for someone signed in: My companies says so plainly
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake, signed_in=True)
    ctx.unroute(CDN); ctx.route(CDN, lambda r: r.abort())
    pg.goto(f"{BASE}/companies.html"); pg.wait_for_function("document.getElementById('loading').hidden", timeout=8000); pg.wait_for_timeout(200)
    check("Sign-in isn't available right now" in pg.inner_text("#msg") and not pg.is_visible("#out") and not pg.is_visible("#app"),
          "sign-in library blocked: My companies says sign-in isn't available, not 'Sign in to see your companies'")
    ctx.close()

    # 8c. The sign-in box says alert emails are on by default and can be turned off
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake)
    pg.goto(f"{BASE}/index.html"); pg.click("#acctLink"); pg.wait_for_timeout(200)
    t = pg.inner_text("#raDlg .ra-small")
    check("turn them on" not in t and "email you when a company you save changes" in t and "turn those emails off on your Account page" in t, f"sign-in box: true wording about alert emails ({t[:90]})")
    ctx.close()

    # 9. Accessibility and phones: account page signed out and with the box open; no page scrolls sideways at 390px
    fake = FakeSupabase(); ctx, pg, errs, cdn = new_page(b, fake, width=390, height=844)
    for f in PAGES:
        pg.goto(f"{BASE}/{f}"); pg.wait_for_timeout(250)
        wide = pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        bx = pg.locator("#acctLink").bounding_box()
        check(not wide and bx and bx["x"] + bx["width"] <= 390 and pg.is_visible("#acctLink"), f"{f} at 390px: Sign in visible, nothing scrolls sideways")
    pg.goto(f"{BASE}/account.html"); pg.wait_for_timeout(300)
    axe(pg, "account page, signed out, phone")
    pg.click("#acctLink"); pg.wait_for_timeout(300)
    bx = pg.locator("#raDlg").bounding_box()
    check(bx["width"] <= 390 and bx["x"] >= 0, "the sign-in box fits a phone")
    axe(pg, "sign-in box open, phone")
    ctx.close()
    b.close()
srv.shutdown()
if not AXE: print("note: axe-core not found, accessibility checks skipped")
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
