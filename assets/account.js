/* RunwayCheck accounts: sign-in (Google or an emailed link, never a password), the "Sign in" / "My companies" header link, and
   window.RunwayAccount, which every page uses to read and save a signed-in person's companies and settings.

   Supabase's own library (supabase-js, pinned below) is loaded only when it is needed: when someone is already signed in
   on this browser, has just come back from a sign-in link, opens the sign-in box, or a page asks for their data. Visitors
   who never sign in don't load it at all.

   API (all data calls return Promises and reject with an Error whose .message is a plain-English sentence for the page):
     ready                      Promise -> {id, email} | null, settles once the sign-in state is known (never rejects)
     user()                     {id, email} | null
     onChange(cb)               cb(user | null) once the state is known and on every sign-in or sign-out; returns an unsubscribe function
     signInWithGoogle()         goes to Google and back to this page
     signInWithEmail(email)     emails a one-click sign-in link that comes back to this page
     signOut()
     openSignIn(reason?)        the sign-in box; reason is an optional sentence shown at the top
     list()                     the person's saved companies (watch_items rows), oldest first
     add({company_number, name, grp, note, amount_owed})   -> the saved row (error .code "duplicate" if already saved)
     update(company_number, {name, grp, note, amount_owed}) -> the changed row, or null if it wasn't found
     remove(company_number)
     addMany(rows)              skips duplicates and anything over the 300 cap -> {added, skipped, invalid, capped}
     events(limit)              latest alert_events, newest first (default 50)
     prefs()                    {email_alerts, weekly_digest}
     setPrefs({email_alerts, weekly_digest})               -> the saved settings
     exportData()               Blob (application/json) with everything stored about the person
     downloadData()             saves exportData() as runway-my-data-YYYY-MM-DD.json
     deleteAccount()            deletes the account and everything in it, then signs out
     unavailable()              true when the sign-in library couldn't be loaded (offline, or the CDN blocked), so whether
                                someone is signed in can't be known: pages say "Sign-in isn't available right now"
     MAX                        300, the most companies one person can save */
(function () {
  "use strict";
  if (window.RunwayAccount) return;
  // Accounts, My companies and email alerts: on. Set ACCOUNTS_ON to false to switch them
  // off everywhere (tests set window.RUNWAY_ACCOUNTS_OFF to check the switched-off site). While off, nothing loads, nothing is stored, the
  // header's Sign in link and the check page's Save button are hidden, and the account pages say they are coming soon.
  var ACCOUNTS_ON = true;
  if ((!ACCOUNTS_ON && window.RUNWAY_ACCOUNTS_PREVIEW !== true) || window.RUNWAY_ACCOUNTS_OFF === true) {
    var off = document.createElement("style");
    off.textContent = "#acctLink,a.acct,#saveBar{display:none!important}";
    (document.head || document.documentElement).appendChild(off);
    if (/\/(account|companies)\.html$/.test(location.pathname)) {
      var soon = function () {
        var m = document.querySelector("main"); if (!m) return;
        m.innerHTML = '<div class="wrap" style="padding:64px 0"><h1>Accounts are coming soon</h1><p>Saving companies and email alerts aren\u2019t switched on yet. You can still <a href="/check.html">check any company</a> without an account.</p></div>';
      };
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", soon); else soon();
    }
    return;
  }

  var SB_URL = "https://jtorhkxtvifowpegpmya.supabase.co";
  var SB_KEY = "sb_publishable_nEN1YHETm4sHe4heqrdkOA_aq-_rebT";   // public by design: row-level security protects the data
  var SB_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.49.4/dist/umd/supabase.min.js";
  var STORE_KEY = "sb-jtorhkxtvifowpegpmya-auth-token";             // where supabase-js keeps the session
  var MAX = 300;

  var MSG = {
    captcha: "RunwayCheck couldn't check that you're a person, so the link wasn't sent. Reload the page and try again, or use Continue with Google.",
    offline: "RunwayCheck couldn't reach its sign-in service. Check your internet connection and try again.",
    rate: "Too many sign-in emails have been asked for. Please wait a minute, then try again.",
    email: "That email address doesn't look right. Check it and try again.",
    noSignups: "New accounts can't be made right now. Please try again later.",
    google: "Signing in with Google isn't working right now. Use the email link instead.",
    duplicate: "That company is already in your list.",
    cap: "You can save up to " + MAX + " companies. Remove some to add more.",
    tooLong: "Something in that entry is too long or not allowed. Notes can be up to 1,000 characters and group names up to 40.",
    number: "That doesn't look like a company number. It should be 8 letters or numbers, like 01234567 or SC123456.",
    amount: "The amount owed should be a number of pounds between 0 and 10 billion.",
    expired: "Your sign-in has run out. Please sign in again.",
    signedOut: "Please sign in first.",
    linkExpired: "That sign-in link has expired or has already been used. Ask for a new one below.",
    linkFailed: "Signing in didn't finish. Please try again.",
    other: "Something went wrong. Please try again in a moment."
  };

  function fail(key, cause, code) {
    var e = new Error(MSG[key] || key);
    e.code = code || key; e.runway = true; if (cause) e.cause = cause;
    return e;
  }
  // Turns any error from Supabase or the network into a plain-English one
  function friendly(err) {
    if (!err) return fail("other");
    var m = String(err.message || err.msg || err.error_description || err || ""), s = err.status || 0, c = String(err.code || "");
    var out;
    if (err.runway) return err;
    if (/failed to fetch|networkerror|load failed|network request failed|fetch failed/i.test(m) || err.name === "AuthRetryableFetchError" && !s) out = fail("offline", err);
    else if (s === 429 || /rate limit|security purposes|only request this after|too many/i.test(m)) out = fail("rate", err);
    else if (/runway_cap/.test(m)) out = fail("cap", err);
    else if (/captcha/i.test(m)) out = fail("captcha", err);
    else if (c === "23505" || /duplicate key/i.test(m)) out = fail("duplicate", err);
    else if (c === "23514" || /check constraint/i.test(m)) out = fail("tooLong", err);
    else if (/signups? not allowed|signup.*disabled/i.test(m)) out = fail("noSignups", err);
    else if (/provider is not enabled|unsupported provider/i.test(m)) out = fail("google", err);
    else if (/invalid.*email|email.*invalid|unable to validate email|email address .* is invalid/i.test(m)) out = fail("email", err);
    else if (s === 401 || c === "PGRST301" || c === "PGRST303" || /jwt expired|invalid jwt|not signed in|session missing/i.test(m)) out = fail("expired", err);
    else out = fail("other", err);
    return out;
  }

  // ---- sign-in state ------------------------------------------------------------------------------------------
  var client = null, clientP = null, current = null, known = false, listeners = [], loadError = null;

  function setUser(u) {
    var next = u && u.id ? { id: u.id, email: u.email || "" } : null;
    var changed = !known || (current ? current.id : null) !== (next ? next.id : null) || (current && next && current.email !== next.email);
    current = next; known = true;
    if (!changed) return;
    paintHeader();
    listeners.slice().forEach(function (cb) { try { cb(current); } catch (e) { setTimeout(function () { throw e; }); } });
  }

  function loadLib() {
    if (window.supabase && window.supabase.createClient) return Promise.resolve(window.supabase);
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = SB_JS; s.async = true;
      s.onload = function () { window.supabase && window.supabase.createClient ? resolve(window.supabase) : reject(fail("offline")); };
      s.onerror = function () { s.remove(); reject(fail("offline")); };
      document.head.appendChild(s);
    });
  }

  function getClient() {
    if (!clientP) {
      clientP = loadLib().then(function (lib) {
        client = lib.createClient(SB_URL, SB_KEY, {
          auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit", storageKey: STORE_KEY }
        });
        client.auth.onAuthStateChange(function (event, session) {
          // only record the state here: supabase-js asks that no other Supabase call is made inside this callback
          setTimeout(function () { setUser(session && session.user); }, 0);
        });
        return client.auth.getSession().then(function (r) {
          setUser(r && r.data && r.data.session && r.data.session.user);
          if (/#$/.test(location.href) && history.replaceState) history.replaceState(history.state, "", location.href.replace(/#$/, ""));
          return client;
        }, function (e) { setUser(null); return client; });
      }).catch(function (e) { clientP = null; loadError = e; throw friendly(e); });
    }
    return clientP;
  }

  // Coming back from an email link or Google with an error in the address (for example an expired link)
  var urlError = null;
  (function () {
    var hash = new URLSearchParams(location.hash.replace(/^#/, "")), query = new URLSearchParams(location.search);
    var desc = hash.get("error_description") || query.get("error_description"), code = hash.get("error_code") || query.get("error_code") || "";
    if (!desc && !code) return;
    urlError = /expired|otp_expired|invalid/i.test(code + " " + desc) ? MSG.linkExpired : MSG.linkFailed;
    ["error", "error_code", "error_description", "sb"].forEach(function (k) { hash.delete(k); query.delete(k); });
    var q = query.toString(), h = hash.toString();
    if (history.replaceState) history.replaceState(history.state, "", location.pathname + (q ? "?" + q : "") + (h ? "#" + h : ""));
  })();

  function hasStoredSession() { try { return !!localStorage.getItem(STORE_KEY); } catch (e) { return false; } }
  var comingBack = /(^|[#&])access_token=/.test(location.hash);

  var ready = (hasStoredSession() || comingBack)
    ? getClient().then(function () { return current; }, function () { setUser(null); return null; })
    : Promise.resolve(null).then(function () { setUser(null); return null; });

  window.addEventListener("storage", function (e) {
    if (e.key !== STORE_KEY) return;
    if (!e.newValue) { setUser(null); return; }
    getClient().then(function (c) { return c.auth.getSession(); }).then(function (r) { setUser(r.data.session && r.data.session.user); }, function () {});
  });

  function onChange(cb) {
    listeners.push(cb);
    if (known) Promise.resolve().then(function () { if (listeners.indexOf(cb) >= 0) cb(current); });
    return function () { var i = listeners.indexOf(cb); if (i >= 0) listeners.splice(i, 1); };
  }

  // where a sign-in comes back to: this page, with its own address details (such as ?company=) but none of the sign-in's
  function back() {
    var q = new URLSearchParams(location.search);
    ["error", "error_code", "error_description", "sb", "code"].forEach(function (k) { q.delete(k); });
    var s = q.toString();
    return location.origin + location.pathname + (s ? "?" + s : "");
  }
  var EMAIL_RE = /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)+$/;

  function signInWithGoogle() {
    return getClient().then(function (c) {
      return c.auth.signInWithOAuth({ provider: "google", options: { redirectTo: back() } });
    }).then(function (r) { if (r && r.error) throw r.error; return r && r.data; }).catch(function (e) { throw friendly(e); });
  }
  // Cloudflare Turnstile: a check that the sign-in email is asked for by a person, not a bot sending emails to strangers.
  // Loaded only when someone asks for a sign-in link; usually invisible, and it shows a box only if Cloudflare needs a click.
  var TURNSTILE_KEY = "0x4AAAAAAG5XYvUnF2FBH3ob", turnstileP = null;
  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    if (!turnstileP) turnstileP = new Promise(function (ok) {
      var s = document.createElement("script");
      s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit"; s.async = true;
      s.onload = function () { ok(window.turnstile || null); }; s.onerror = function () { turnstileP = null; ok(null); };
      document.head.appendChild(s);
    });
    return turnstileP;
  }
  // a fresh token for one sign-in request, or null if Turnstile can't load (the sign-in service then decides)
  function captchaToken() {
    return loadTurnstile().then(function (ts) {
      if (!ts) return null;
      var box = document.getElementById("raCaptcha");
      if (!box) { box = document.createElement("div"); box.id = "raCaptcha"; (document.querySelector(".ra-form") || document.body).appendChild(box); }
      return new Promise(function (ok) {
        var done = false, finish = function (t) { if (!done) { done = true; ok(t || null); } };
        try {
          if (box._tsId !== undefined) { try { ts.remove(box._tsId); } catch (e) {} }
          box._tsId = ts.render(box, { sitekey: TURNSTILE_KEY, appearance: "interaction-only", action: "sign-in",
            callback: finish, "error-callback": function () { finish(null); }, "expired-callback": function () { finish(null); } });
        } catch (e) { finish(null); }
        setTimeout(function () { finish(null); }, 30000);
      });
    });
  }
  function signInWithEmail(email) {
    email = String(email || "").trim();
    if (!EMAIL_RE.test(email)) return Promise.reject(fail("email"));
    return Promise.all([getClient(), captchaToken()]).then(function (x) {
      var c = x[0], token = x[1], options = { emailRedirectTo: back(), shouldCreateUser: true };
      if (token) options.captchaToken = token;
      return c.auth.signInWithOtp({ email: email, options: options });
    }).then(function (r) { if (r && r.error) throw r.error; return true; }).catch(function (e) { throw friendly(e); });
  }
  function clearLocal() { try { localStorage.removeItem(STORE_KEY); } catch (e) {} }
  function signOut() {
    if (!client) { clearLocal(); setUser(null); return Promise.resolve(); }
    return client.auth.signOut().then(function (r) {
      if (r && r.error) return client.auth.signOut({ scope: "local" });
    }, function () { return client.auth.signOut({ scope: "local" }); }).then(function () { clearLocal(); setUser(null); }, function () { clearLocal(); setUser(null); });
  }

  // ---- data ---------------------------------------------------------------------------------------------------
  function need() {
    return getClient().then(function (c) { if (!current) throw fail("signedOut"); return c; });
  }
  function unwrap(r) { if (r.error) throw friendly(r.error); return r.data; }
  function normNumber(x) {
    var n = String(x == null ? "" : x).replace(/\s+/g, "").toUpperCase();
    if (/^\d{1,7}$/.test(n)) n = ("00000000" + n).slice(-8);
    return /^[A-Z0-9]{8}$/.test(n) ? n : null;
  }
  // Keeps only the fields people may write, tidied and checked; throws a plain-English error if something is wrong
  function clean(row, isNew) {
    var out = {};
    if (isNew || "company_number" in row) {
      var n = normNumber(row.company_number);
      if (!n) throw fail("number");
      out.company_number = n;
    }
    if ("name" in row) out.name = row.name == null ? null : String(row.name).trim().slice(0, 300) || null;
    if ("grp" in row && row.grp != null) {
      var g = String(row.grp).trim();
      if (g.length > 40) throw fail("tooLong");
      if (g) out.grp = g; else if (!isNew) out.grp = "Clients";
    }
    if ("note" in row) {
      var t = row.note == null ? "" : String(row.note);
      if (t.length > 1000) throw fail("tooLong");
      out.note = t.trim() ? t : null;
    }
    if ("amount_owed" in row) {
      var a = row.amount_owed;
      if (a === null || a === undefined || String(a).trim() === "") out.amount_owed = null;
      else {
        a = typeof a === "number" ? a : Number(String(a).replace(/[£,\s]/g, ""));
        if (!isFinite(a) || a < 0 || a > 1e10) throw fail("amount");
        out.amount_owed = Math.round(a * 100) / 100;
      }
    }
    return out;
  }
  function guard(fn) { try { return fn(); } catch (e) { return Promise.reject(friendly(e)); } }

  function list() {
    return need().then(function (c) { return c.from("watch_items").select("*").order("created_at", { ascending: true }).range(0, MAX + 50); }).then(unwrap);
  }
  function add(row) {
    return guard(function () {
      var r = clean(row || {}, true);
      return need().then(function (c) { return c.from("watch_items").insert(r).select().single(); }).then(unwrap);
    });
  }
  function update(company_number, fields) {
    return guard(function () {
      var n = normNumber(company_number);
      if (!n) throw fail("number");
      var f = clean(fields || {}, false);
      if (!Object.keys(f).length) return Promise.resolve(null);
      return need().then(function (c) { return c.from("watch_items").update(f).eq("company_number", n).select(); })
        .then(unwrap).then(function (rows) { return rows && rows[0] || null; });
    });
  }
  function remove(company_number) {
    return guard(function () {
      var n = normNumber(company_number);
      if (!n) throw fail("number");
      return need().then(function (c) { return c.from("watch_items").delete().eq("company_number", n); }).then(unwrap).then(function () { return true; });
    });
  }
  function addMany(rows) {
    rows = Array.isArray(rows) ? rows : [];
    var fresh = [], seen = {}, invalid = 0, dup = 0;
    rows.forEach(function (row) {
      var r;
      try { r = clean(row || {}, true); } catch (e) { invalid++; return; }
      if (seen[r.company_number]) { dup++; return; }
      seen[r.company_number] = 1; fresh.push(r);
    });
    var c, added = 0, capped = 0;
    return need().then(function (cl) {
      c = cl;
      return c.from("watch_items").select("company_number").range(0, MAX + 50);
    }).then(unwrap).then(function (have) {
      var got = {}; (have || []).forEach(function (h) { got[h.company_number] = 1; });
      var todo = fresh.filter(function (r) { if (got[r.company_number]) { dup++; return false; } return true; });
      var room = Math.max(0, MAX - (have || []).length);
      capped = Math.max(0, todo.length - room);
      todo = todo.slice(0, room);
      var chunks = []; for (var i = 0; i < todo.length; i += 100) chunks.push(todo.slice(i, i + 100));
      return chunks.reduce(function (p, chunk) {
        return p.then(function () {
          return c.from("watch_items").insert(chunk).then(function (r) {
            if (!r.error) { added += chunk.length; return; }
            // something changed in another tab: save one at a time and skip what can't be saved
            return chunk.reduce(function (q, one) {
              return q.then(function () {
                return c.from("watch_items").insert(one).then(function (r1) {
                  if (!r1.error) added++;
                  else if (/runway_cap/.test(r1.error.message || "")) capped++;
                  else if (String(r1.error.code) === "23505") dup++;
                  else throw friendly(r1.error);
                });
              });
            }, Promise.resolve());
          });
        });
      }, Promise.resolve());
    }).then(function () {
      return { added: added, skipped: rows.length - added, invalid: invalid, duplicates: dup, capped: capped };
    });
  }
  function events(limit) {
    var n = Math.max(1, Math.min(500, parseInt(limit, 10) || 50));
    return need().then(function (c) { return c.from("alert_events").select("*").order("created_at", { ascending: false }).limit(n); }).then(unwrap);
  }
  var PREF_DEFAULT = { email_alerts: true, weekly_digest: false };
  function prefs() {
    return need().then(function (c) { return c.from("alert_prefs").select("email_alerts,weekly_digest").eq("user_id", current.id).maybeSingle(); })
      .then(unwrap).then(function (r) { return r ? { email_alerts: !!r.email_alerts, weekly_digest: !!r.weekly_digest } : Object.assign({}, PREF_DEFAULT); });
  }
  function setPrefs(p) {
    var f = {};
    ["email_alerts", "weekly_digest"].forEach(function (k) { if (p && typeof p[k] === "boolean") f[k] = p[k]; });
    if (!Object.keys(f).length) return prefs();
    var c;
    return need().then(function (cl) { c = cl; return c.from("alert_prefs").update(f).eq("user_id", current.id).select("email_alerts,weekly_digest"); })
      .then(unwrap).then(function (rows) {
        if (rows && rows.length) return rows[0];
        // no settings row yet (an account made before alerts existed): make one
        return c.from("alert_prefs").insert(Object.assign({}, PREF_DEFAULT, f)).select("email_alerts,weekly_digest").single().then(unwrap);
      });
  }
  function exportData() {
    var c, sessUser;
    return need().then(function (cl) { c = cl; return c.auth.getSession(); }).then(function (r) {
      sessUser = r && r.data && r.data.session && r.data.session.user || {};
      return Promise.all([
        c.from("watch_items").select("*").order("created_at", { ascending: true }).range(0, MAX + 50).then(unwrap),
        c.from("alert_prefs").select("*").eq("user_id", current.id).maybeSingle().then(unwrap),
        c.from("alert_events").select("*").order("created_at", { ascending: false }).range(0, 9999).then(unwrap)
      ]);
    }).then(function (all) {
      var data = {
        exported_at: new Date().toISOString(),
        about: "Everything RunwayCheck (runwaycheck.co.uk) stores about your account.",
        account: { id: current.id, email: current.email, created_at: sessUser.created_at || null, last_sign_in_at: sessUser.last_sign_in_at || null,
                   sign_in_methods: (sessUser.app_metadata && sessUser.app_metadata.providers) || null },
        saved_companies: all[0] || [],
        alert_settings: all[1] || null,
        alerts: all[2] || []
      };
      return new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    });
  }
  function downloadData() {
    return exportData().then(function (blob) {
      var a = document.createElement("a"), url = URL.createObjectURL(blob);
      a.href = url; a.download = "runway-my-data-" + new Date().toISOString().slice(0, 10) + ".json";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      return blob;
    });
  }
  function deleteAccount() {
    return need().then(function (c) { return c.rpc("delete_my_account"); }).then(unwrap).then(function () {
      return client.auth.signOut({ scope: "local" }).catch(function () {});
    }).then(function () { clearLocal(); setUser(null); return true; });
  }

  // ---- look: the header link and the sign-in box (uses the page's own colours where it has them) --------------
  var CSS = [
    "a.acct.acct{display:inline-flex;align-items:center;min-height:44px;color:var(--soft,#adada7);text-decoration:none;white-space:nowrap;font-weight:500}",
    "a.acct.acct:hover{color:var(--ink,#f5f5f2)}",
    "nav .wrap>a.acct{margin-left:auto;padding:0 18px;font-size:15px}",
    ".navr a.acct.acct{display:inline-flex}",
    ".tnav a.acct.acct{min-height:0}",
    "@media (max-width:600px){.tbar .tnav{gap:10px}}",
    "@media (max-width:420px){nav .wrap>a.acct{padding:0 10px;font-size:14px}nav .wrap>a.acct+.pill{padding:10px 14px;font-size:14px;white-space:nowrap}}",
    "@media (max-width:420px){nav .logo{font-size:19px;gap:7px}nav .logo svg{width:28px;height:28px}nav .pill .pl{display:none}}",
    "@media (max-width:374px){nav .wrap>a.acct{padding:0 8px;font-size:13.5px}nav .wrap>a.acct+.pill{padding:10px 12px;font-size:13.5px}}",
    ".ra-dlg{box-sizing:border-box;width:min(440px,calc(100% - 32px));max-height:calc(100% - 32px);overflow:auto;margin:auto;padding:28px 28px 22px;border:1px solid var(--line,#262626);border-radius:18px;background:#0e0e0e;color:var(--ink,#f5f5f2);font:16px/1.55 Manrope,system-ui,sans-serif;box-shadow:0 30px 80px rgba(0,0,0,.6)}",
    ".ra-dlg *{box-sizing:border-box}",
    ".ra-dlg::backdrop{background:rgba(0,0,0,.72);backdrop-filter:blur(4px)}",
    ".ra-dlg[open]:not(:modal){position:fixed;inset:0;z-index:50}",
    ".ra-dlg h2{margin:0 36px 8px 0;font:500 24px/1.2 Manrope,sans-serif;letter-spacing:-.02em;color:var(--ink,#f5f5f2)}",
    ".ra-dlg p{margin:0 0 18px;color:var(--soft,#adada7);font-size:15px}",
    ".ra-x{position:absolute;top:14px;right:14px;width:44px;height:44px;display:grid;place-items:center;border:0;border-radius:999px;background:transparent;color:var(--soft,#adada7);cursor:pointer}",
    ".ra-x:hover{color:var(--ink,#f5f5f2);background:#1a1a1a}",
    ".ra-btn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;min-height:48px;padding:10px 18px;border-radius:999px;font:500 15px Manrope,sans-serif;cursor:pointer;text-decoration:none}",
    ".ra-btn[disabled]{opacity:.6;cursor:progress}",
    ".ra-google{background:var(--ink,#f5f5f2);color:#000;border:0}",
    ".ra-send{background:transparent;color:var(--ink,#f5f5f2);border:1px solid #5a5a55;margin-top:10px}",
    ".ra-send:hover{border-color:var(--soft,#adada7)}",
    "#raCaptcha{margin-top:10px}#raCaptcha:empty{display:none}",
    ".ra-or{display:flex;align-items:center;gap:12px;margin:18px 0!important;font-size:13px!important}",
    ".ra-or::before,.ra-or::after{content:'';flex:1;height:1px;background:var(--line,#262626)}",
    ".ra-dlg label{display:block;margin:0 0 6px;font-size:14px;color:var(--ink,#f5f5f2)}",
    ".ra-dlg input[type=email]{width:100%;height:48px;padding:0 14px;border:1px solid #5a5a55;border-radius:10px;background:#000;color:var(--ink,#f5f5f2);font:16px Manrope,sans-serif}",
    ".ra-dlg input[type=email][aria-invalid=true]{border-color:#ff7a68}",
    ".ra-dlg :focus-visible{outline:2px solid var(--light,#ffd479);outline-offset:3px}",
    ".ra-dlg input[type=email]:focus{outline:2px solid var(--light,#ffd479);outline-offset:1px}",
    ".ra-msg{min-height:0;margin:14px 0 0!important;font-size:14.5px!important;color:var(--ink,#f5f5f2)!important}",
    ".ra-msg:empty{display:none}",
    ".ra-msg.err{color:#ff9d8f!important}",
    ".ra-msg.ok{padding:12px 14px;border:1px solid #2f5f3a;border-radius:10px;background:#0d1a10}",
    ".ra-small{margin:18px 0 0!important;font-size:13px!important}",
    ".ra-small a{color:var(--soft,#adada7)}"
  ].join("\n");
  function injectCss() {
    if (document.getElementById("raCss")) return;
    var st = document.createElement("style"); st.id = "raCss"; st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }
  injectCss();

  function paintHeader() {
    var a = document.getElementById("acctLink");
    if (!a) return;
    // on My companies itself the header link goes to the Account page (settings, download, delete, sign out) instead
    if (current && /\/companies(\.html)?$/.test(location.pathname)) { a.textContent = "Account"; a.setAttribute("href", "/account.html"); }
    else if (current) { a.textContent = "My companies"; a.setAttribute("href", "/companies.html"); }
    else { a.textContent = "Sign in"; a.setAttribute("href", "/account.html"); }
  }
  function hookHeader() {
    var a = document.getElementById("acctLink");
    if (!a || a.getAttribute("data-ra")) return;
    a.setAttribute("data-ra", "1");
    a.addEventListener("click", function (e) {
      if (current || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
      e.preventDefault(); openSignIn();
    });
    paintHeader();
  }

  var dlg = null, opener = null;
  var GOOGLE_G = '<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true" focusable="false"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>';
  var CLOSE_X = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  var DEFAULT_REASON = "Save companies, keep notes on them and get an email when something changes. It's free, and there's no password: sign in with Google or a link we email you.";

  function build() {
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.className = "ra-dlg"; dlg.id = "raDlg";
    dlg.setAttribute("aria-labelledby", "raTitle"); dlg.setAttribute("aria-describedby", "raWhy");
    var onAccountPage = /\/account(\.html)?$/.test(location.pathname);
    dlg.innerHTML =
      '<button type="button" class="ra-x" aria-label="Close">' + CLOSE_X + '</button>' +
      '<h2 id="raTitle">Sign in to RunwayCheck</h2>' +
      '<p id="raWhy"></p>' +
      '<button type="button" class="ra-btn ra-google">' + GOOGLE_G + '<span>Continue with Google</span></button>' +
      '<p class="ra-or">or</p>' +
      '<form class="ra-form" novalidate>' +
        '<label for="raEmail">Email address</label>' +
        '<input id="raEmail" name="email" type="email" autocomplete="email" inputmode="email" autocapitalize="off" spellcheck="false" required aria-describedby="raMsg">' +
        '<button type="submit" class="ra-btn ra-send">Email me a sign-in link</button>' +
      '</form>' +
      '<p class="ra-msg" id="raMsg" role="status" aria-live="polite"></p>' +
      '<p class="ra-small">Your email is used only to sign you in and to email you when a company you save changes. You can turn those emails off on your Account page. ' +
        (onAccountPage ? '' : '<a href="/account.html">What an account gives you</a> · ') + '<a href="/privacy.html">Privacy</a></p>';
    document.body.appendChild(dlg);
    var msg = dlg.querySelector("#raMsg"), input = dlg.querySelector("#raEmail"), gbtn = dlg.querySelector(".ra-google"), send = dlg.querySelector(".ra-send");
    function say(text, kind) { msg.className = "ra-msg" + (kind ? " " + kind : ""); msg.textContent = text || ""; }
    dlg._say = say;
    dlg.querySelector(".ra-x").addEventListener("click", closeSignIn);
    dlg.addEventListener("cancel", function (e) { e.preventDefault(); closeSignIn(); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg) { var r = dlg.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeSignIn(); } });
    dlg.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { e.preventDefault(); closeSignIn(); return; }
      if (e.key !== "Tab") return;
      var f = Array.prototype.filter.call(dlg.querySelectorAll("button,a[href],input,select,textarea,[tabindex]:not([tabindex='-1'])"),
        function (el) { return !el.disabled && el.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && (document.activeElement === first || !dlg.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (document.activeElement === last || !dlg.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
    });
    gbtn.addEventListener("click", function () {
      gbtn.disabled = true; say("Taking you to Google…");
      signInWithGoogle().catch(function (e) { gbtn.disabled = false; say(e.message, "err"); });
    });
    input.addEventListener("input", function () { input.removeAttribute("aria-invalid"); if (msg.classList.contains("err")) say(""); });
    dlg.querySelector(".ra-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var v = input.value.trim();
      if (!EMAIL_RE.test(v)) { input.setAttribute("aria-invalid", "true"); say(v ? MSG.email : "Type your email address first.", "err"); input.focus(); return; }
      send.disabled = true; say("Sending…");
      signInWithEmail(v).then(function () {
        send.disabled = false;
        say("Check your inbox. We've sent a sign-in link to " + v + ". Open it to sign in. It can take a minute or two to arrive; if it doesn't, look in your spam folder.", "ok");
      }, function (err) { send.disabled = false; if (err.code === "email") input.setAttribute("aria-invalid", "true"); say(err.message, "err"); });
    });
    return dlg;
  }

  function openSignIn(reason, notice) {
    hookHeader();
    var d = build();
    d.querySelector("#raWhy").textContent = reason || DEFAULT_REASON;
    d._say(notice || "", notice ? "err" : "");
    d.querySelector(".ra-google").disabled = false; d.querySelector(".ra-send").disabled = false;
    opener = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
    if (!d.open) {
      if (typeof d.showModal === "function") d.showModal();
      else { d.setAttribute("open", ""); d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); }
    }
    var first = d.querySelector(".ra-google");
    setTimeout(function () { first.focus(); }, 0);
    getClient().catch(function () {});   // start loading the sign-in library while they choose
    return d;
  }
  function closeSignIn() {
    if (!dlg || !dlg.open) return;
    if (typeof dlg.close === "function") dlg.close(); else dlg.removeAttribute("open");
    if (opener && document.contains(opener)) { try { opener.focus(); } catch (e) {} }
    opener = null;
  }

  function onDom() {
    hookHeader();
    if (urlError) openSignIn(null, urlError);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", onDom); else onDom();
  onChange(function (u) { if (u && dlg && dlg.open) closeSignIn(); });

  window.RunwayAccount = {
    ready: ready, user: function () { return current; }, onChange: onChange,
    unavailable: function () { return !client && !!loadError; },
    signInWithGoogle: signInWithGoogle, signInWithEmail: signInWithEmail, signOut: signOut,
    openSignIn: function (reason) { openSignIn(reason); }, closeSignIn: closeSignIn,
    list: list, add: add, update: update, remove: remove, addMany: addMany,
    events: events, prefs: prefs, setPrefs: setPrefs,
    exportData: exportData, downloadData: downloadData, deleteAccount: deleteAccount,
    normaliseNumber: normNumber, MAX: MAX
  };
})();
