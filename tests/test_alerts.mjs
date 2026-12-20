// The daily alert job (scripts/alerts/run.mjs) against a fake Supabase, a fake lookup service and a fake email service, with
// the real model files, the repo's grants and Gazette files and the fixture lookups of tests/fixtures/score_core_cases.json.
// No network. Checks: the first run only records a baseline; each alert trigger fires once and only once; running again the
// same day changes nothing; people with alerts off get nothing; the weekly summary goes only on Mondays, once; every email has
// the unsubscribe link and headers, no tracking, no dashes and "Higher risk"; the email cap holds back the rest for the next
// run; a dry run writes nothing; rate limiting stops the lookups cleanly; logs carry no email addresses, ids, notes or amounts.
// Also the Worker's one-click unsubscribe route. Run from the repo root: node tests/test_alerts.mjs
import { createRequire } from "module";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { run, buildEmail, changes, changeLines, lookupOrder, statusLabel, DEFAULT_MAX_EMAILS } from "../scripts/alerts/run.mjs";
import worker from "../worker/worker.js";

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const RS = require(path.join(ROOT, "assets/score-core.js"));
const models = RS.loadModels(path.join(ROOT, "model"));
const CASES = JSON.parse(fs.readFileSync(path.join(ROOT, "tests/fixtures/score_core_cases.json"), "utf8")).cases;
const lk = label => JSON.parse(JSON.stringify(CASES.find(c => c.label === label).lookup));
const bad = [];
const check = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad.push(what); };

const SB = "https://jtorhkxtvifowpegpmya.supabase.co", WORKER = "https://api.runwaycheck.co.uk";
const KEY = "sb_secret_TESTONLY";
const U1 = "11111111-1111-4111-8111-111111111111", U2 = "22222222-2222-4222-8222-222222222222", U3 = "33333333-3333-4333-8333-333333333333";
const T1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", T2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", T3 = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";
const EMAIL = { [U1]: "first.person@example.test", [U2]: "second.person@example.test", [U3]: "third.person@example.test" };
const NOTE = "Secret note about late payments";
const fileGet = u => { const f = path.join(ROOT, u.replace(/^\//, "")); return Promise.resolve(fs.existsSync(f) ? new Response(fs.readFileSync(f)) : new Response("", { status: 404 })); };

// ------------------------------------------------------------------------------------------------ the fake world
function world() {
  const W = {
    prefs: [{ user_id: U1, email_alerts: true, weekly_digest: true, unsubscribe_token: T1 },
            { user_id: U2, email_alerts: false, weekly_digest: false, unsubscribe_token: T2 },
            { user_id: U3, email_alerts: true, weekly_digest: false, unsubscribe_token: T3 }],
    rows: [{ user_id: U1, company_number: "70000001", name: "CASE 70000001 LIMITED", note: NOTE, amount_owed: 1000, last_state: null },
           { user_id: U1, company_number: "70000012", name: "CASE 70000012 LIMITED", note: null, amount_owed: 5432.1, last_state: null },
           { user_id: U1, company_number: "70000013", name: "CASE 70000013 LIMITED", note: null, amount_owed: 2500, last_state: null },
           { user_id: U2, company_number: "70000001", name: "CASE 70000001 LIMITED", note: NOTE, amount_owed: 77, last_state: null },
           { user_id: U3, company_number: "70000012", name: "CASE 70000012 LIMITED", note: null, amount_owed: null, last_state: null }],
    events: [], nextId: 1, sent: [], calls: [], lookups: {
      "70000001": lk("tech, v5 facts"), "70000012": lk("risky tech"), "70000013": lk("risky construction") },
    gazette: {}, now: null, workerStatus: null, cacheHit: {}, failEventPatch: false, resendStatus: null, sleeps: [],
  };
  const pick = (o, sel) => Object.fromEntries(sel.split(",").map(k => [k, o[k] === undefined ? null : o[k]]));
  const json = (b, status = 200, h = {}) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json", ...h } });
  W.fetch = async (url, init = {}) => {
    url = String(url); const method = (init.method || "GET").toUpperCase(), headers = init.headers || {};
    W.calls.push({ url, method, headers, body: init.body });
    const u = new URL(url), q = u.searchParams;
    if (url.startsWith(SB)) {
      if (headers.apikey !== KEY) return json({ message: "no key" }, 401);
      if (headers.Authorization) return json({ message: "secret keys go in the apikey header only" }, 401);
    }
    const page = list => { const off = +(q.get("offset") || 0), lim = +(q.get("limit") || 1000); return list.slice(off, off + lim); };
    if (u.origin === SB && u.pathname === "/rest/v1/alert_prefs" && method === "GET") return json(page(W.prefs.map(p => pick(p, q.get("select")))));
    if (u.origin === SB && u.pathname === "/rest/v1/watch_items") {
      if (method === "GET") return json(page(W.rows.map(r => pick(r, q.get("select")))).map(r => JSON.parse(JSON.stringify(r))));
      if (method === "PATCH") {
        const n = q.get("company_number").replace(/^eq\./, ""), ids = q.get("user_id").replace(/^in\.\(|\)$/g, "").split(",");
        const body = JSON.parse(init.body);
        for (const r of W.rows) if (r.company_number === n && ids.includes(r.user_id)) Object.assign(r, body);
        return new Response(null, { status: 204 });
      }
    }
    if (u.origin === SB && u.pathname === "/rest/v1/alert_events") {
      if (method === "GET") { const from = q.get("created_at").replace(/^gte\./, ""); return json(page(W.events.filter(e => e.created_at >= from).map(e => JSON.parse(JSON.stringify(pick(e, q.get("select"))))))); }
      if (method === "POST") {
        const add = JSON.parse(init.body).map(e => ({ id: W.nextId++, created_at: W.now, emailed_at: null, company_number: null, ...e }));
        W.events.push(...add);
        return /representation/.test(headers.Prefer || "") ? json(add.map(e => ({ ...e })), 201) : new Response(null, { status: 201 });
      }
      if (method === "PATCH") { if (W.failEventPatch) return json({ message: "database unavailable" }, 503);
        const ids = q.get("id").replace(/^in\.\(|\)$/g, "").split(",").map(Number); const b = JSON.parse(init.body); for (const e of W.events) if (ids.includes(e.id)) Object.assign(e, b); return new Response(null, { status: 204 }); }
      if (method === "DELETE" && q.get("id")) { const id = Number(q.get("id").replace(/^eq\./, "")); W.events = W.events.filter(e => e.id !== id); return new Response(null, { status: 204 }); }
      if (method === "DELETE") { const cut = q.get("created_at").replace(/^lt\./, ""); const before = W.events.length; W.events = W.events.filter(e => e.created_at >= cut); return new Response(null, { status: 204, headers: { "Content-Range": `*/${before - W.events.length}` } }); }
    }
    if (u.origin === SB && u.pathname.startsWith("/auth/v1/admin/users/")) { const id = u.pathname.split("/").pop(); return EMAIL[id] ? json({ id, email: EMAIL[id] }) : json({}, 404); }
    if (u.origin === WORKER && u.pathname === "/lookup") {
      if (W.workerStatus) return json({ error: "slow down" }, W.workerStatus, { "Retry-After": "1" });
      const d = W.lookups[q.get("company")]; return d ? json(d, 200, { "X-Runway-Cache": W.cacheHit[q.get("company")] ? "hit" : "miss" }) : json({ error: "No company with that number on Companies House." }, 404);
    }
    if (url === "https://api.resend.com/emails") { if (W.resendStatus) return json({ message: "refused" }, W.resendStatus); W.sent.push({ ...JSON.parse(init.body), idem: headers["Idempotency-Key"] }); return json({ id: "em_" + W.sent.length }); }
    return json({ error: "unexpected " + method + " " + url }, 599);
  };
  // the grants and Gazette files from the repo, with test notices added on top
  W.dataGet = u => {
    const id = path.basename(u, ".json");
    if (u.includes("/gazette/") && W.gazette[id]) {
      const f = path.join(ROOT, u.replace(/^\//, ""));
      const base = fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, "utf8")) : {};
      for (const [k, v] of Object.entries(W.gazette[id])) base[k] = [...(base[k] || []), ...v];
      return Promise.resolve(new Response(JSON.stringify(base)));
    }
    return fileGet(u);
  };
  W.logs = [];
  W.go = (day, env = {}) => {
    W.now = new Date(day + "T06:47:00Z").toISOString(); W.sentBefore = W.sent.length; W.eventsBefore = W.events.length; W.callsBefore = W.calls.length; W.sleeps = [];
    return run({ env: { SUPABASE_SECRET_KEY: KEY, RESEND_API_KEY: "re_TESTONLY", ALERTS_GAP_MS: "0", ...env }, fetch: W.fetch, sleep: async ms => { W.sleeps.push(ms); },
                 log: s => W.logs.push(s), now: W.now, models, dataGet: W.dataGet });
  };
  W.newSent = () => W.sent.slice(W.sentBefore);
  W.newEvents = () => W.events.slice(W.eventsBefore);
  W.writes = () => W.calls.slice(W.callsBefore).filter(c => (c.url.startsWith(SB) && c.method !== "GET") || c.url.startsWith("https://api.resend.com"));
  return W;
}
const kinds = evs => evs.map(e => `${e.user_id === U1 ? "U1" : e.user_id === U2 ? "U2" : "U3"}:${e.company_number}:${e.kind}`).sort();
const emailTo = (W, uid) => W.newSent().filter(m => m.to[0] === EMAIL[uid]);
const scoreLikePage = async (d, today) => { const DS = RS.dataStore(fileGet); await DS.load(d.company.number, d.company.name); return RS.fromLookup(d, { models, data: DS, today }); };

// ------------------------------------------------------------------------------------------------ 1. baseline
const W = world();
let s = await W.go("2026-12-15");   // a Tuesday
check(s.looked_up === 3 && s.companies === 3, `each distinct company looked up once (${s.looked_up} of ${s.companies}, 5 saved rows)`);
check(W.calls.filter(c => c.url.includes("/lookup?")).length === 3, "three lookups for five saved rows");
check(W.calls.filter(c => c.url.includes("/lookup?")).every(c => c.headers["X-Runway-Job"] === "alerts" && c.headers.Origin === "https://runwaycheck.co.uk" && /[?&]v=7\b/.test(c.url)),
  "lookups carry X-Runway-Job: alerts, the site's Origin and v=7");
check(W.calls.filter(c => c.url.startsWith(SB)).every(c => c.headers.apikey === KEY && !c.headers.Authorization), "Supabase calls send the sb_secret key in apikey only");
check(!W.calls.some(c => /select=[^&]*note/.test(c.url)), "the job never reads notes");
check(W.events.length === 0 && W.sent.length === 0 && s.baselines === 5, "first run: baseline only, no alerts, no emails");
check(W.rows.every(r => r.last_state && r.last_state.checked_at && "band" in r.last_state), "first run: last_state saved on every row");
const b12 = W.rows.find(r => r.company_number === "70000012").last_state;
check(b12.rated && b12.band === "High" && b12.model && b12.filed === "2026-06-30" && Array.isArray(b12.gazette) && b12.directors_left_total === 1 && b12.charges_total === 0,
  "last_state has the contract fields (band High for the risky tech case, the model, dates, Gazette, counts)");
let same = true;
for (const n of ["70000001", "70000012", "70000013"]) {
  const want = await scoreLikePage(lk(n === "70000001" ? "tech, v5 facts" : n === "70000012" ? "risky tech" : "risky construction"), "2026-12-15");
  const got = W.rows.find(r => r.company_number === n).last_state;
  if (got.score !== want.score || got.band !== want.band || got.model !== want.model) same = false;
}
check(same, "the job's scores equal RunwayScore.fromLookup's with the grants and Gazette data (the check page's logic)");

s = await W.go("2026-12-15");
check(W.newEvents().length === 0 && W.newSent().length === 0, "rerun the same day: still nothing");

// ------------------------------------------------------------------------------------------------ 2. one of each trigger
W.lookups["70000001"].people.directors.push({ on: "2019-01-01", off: "2026-12-10" });                 // a director leaves
W.lookups["70000013"].people.charges.push({ created: "2026-12-14", entitled: ["A LENDER"] });         // a new charge
W.lookups["70000013"].company.status = "administration";                                             // status change
W.lookups["70000012"].company.accountsOverdue = true;                                                 // accounts overdue
W.gazette.c12 = { "70000012": [["2450", "2026-12-12", "9999001"]] };                                  // a Gazette notice (after the filing date)
s = await W.go("2026-12-16");
const ev2 = kinds(W.newEvents());
check(JSON.stringify(ev2) === JSON.stringify(["U1:70000001:director_left", "U1:70000012:accounts_overdue", "U1:70000012:gazette", "U1:70000013:new_charge", "U1:70000013:status",
  "U3:70000012:accounts_overdue", "U3:70000012:gazette"]), `day 2: director left, overdue, Gazette, charge, status, once each per person (${ev2.join(" ")})`);
check(!W.newEvents().some(e => e.user_id === U2), "alerts off: no changes recorded for that person");
check(W.newSent().length === 2 && emailTo(W, U1).length === 1 && emailTo(W, U3).length === 1 && emailTo(W, U2).length === 0, "one email per person with changes, none with alerts off");
check(W.newEvents().every(e => e.emailed_at), "every change marked as emailed");
const m1 = emailTo(W, U1)[0];
check(m1.from === "RunwayCheck <no-reply@runwaycheck.co.uk>" && m1.subject === "RunwayCheck: changes at 3 of your companies", `from and subject (${m1.subject})`);
check(/A director left on 10 Dec 2026/.test(m1.text) && /A new charge was registered on 14 Dec 2026/.test(m1.text) && /administration/.test(m1.text)
  && /accounts are now overdue/.test(m1.text) && /A petition to wind it up was advertised \(12 Dec 2026\)/.test(m1.text), "the email lists every change in plain words");
check(m1.text.includes("https://runwaycheck.co.uk/check.html?company=70000012") && m1.html.includes('href="https://runwaycheck.co.uk/check.html?company=70000013"'), "each company links to its check page");
check(m1.text.includes("https://www.linkedin.com/in/lourencowang") && /Think something here is wrong\?/.test(m1.text), "the LinkedIn 'think this is wrong' line");
check(/ranking/.test(m1.text) && /not a prediction that any company will fail/.test(m1.text), "says the band is a ranking, not a prediction");
check(!/weekly summary/i.test(m1.text.split("--")[0]), "no weekly summary on a Wednesday");
const unsub = `https://runwaycheck.co.uk/unsubscribe.html?t=${T1}`;
check(m1.text.includes(unsub) && m1.html.includes(unsub), "unsubscribe link in text and HTML");
check(m1.headers["List-Unsubscribe"] === `<https://api.runwaycheck.co.uk/unsubscribe?t=${T1}>` && m1.headers["List-Unsubscribe-Post"] === "List-Unsubscribe=One-Click", "List-Unsubscribe and one-click headers");
check(!/<img|pixel|track/i.test(m1.html), "no images or tracking in the HTML");
check(!m1.text.includes(NOTE) && !m1.html.includes(NOTE) && !/5,432|5432/.test(m1.text), "no notes or amounts in a daily alert");
check(m1.idem && m1.idem.length === 64, "each send has an idempotency key");

s = await W.go("2026-12-16");
check(W.newEvents().length === 0 && W.newSent().length === 0, "rerun the same day: no repeat alerts or emails");
s = await W.go("2026-12-17");
check(W.newEvents().length === 0 && W.newSent().length === 0, "next day with nothing new: no alerts or emails");

// ------------------------------------------------------------------------------------------------ 3. band change and new accounts
const risky = lk("risky tech");
W.lookups["70000001"].balanceSheet = risky.balanceSheet;   // the figures re-read, same accounts (same filing date)
for (const k of Object.keys(risky.filing)) if (!["madeUp", "filed"].includes(k)) W.lookups["70000001"].filing[k] = risky.filing[k];
const nb = (await scoreLikePage(W.lookups["70000001"], "2026-12-18")).band;
s = await W.go("2026-12-18");
check(nb && nb !== "Low" && JSON.stringify(kinds(W.newEvents())) === JSON.stringify(["U1:70000001:band_change"]), `band change Low to ${nb} without new accounts: one alert, only for the person with alerts on`);
const m3 = emailTo(W, U1)[0];
check(!!m3 && new RegExp(`risk band changed from Low risk to ${nb === "High" ? "Higher" : nb} risk`).test(m3.text) && m3.subject === "RunwayCheck: a change at CASE 70000001 LIMITED",
  "the email names the old and new band (\"Higher risk\")");
s = await W.go("2026-12-18");
check(W.newEvents().length === 0 && W.newSent().length === 0, "band change: rerun is idempotent");

W.lookups["70000012"].filing.filed = "2026-12-18"; W.lookups["70000012"].filing.madeUp = "2026-06-30"; W.lookups["70000012"].company.accountsOverdue = false;
s = await W.go("2026-12-19");
const ev4 = kinds(W.newEvents());
check(JSON.stringify(ev4) === JSON.stringify(["U1:70000012:new_accounts", "U3:70000012:new_accounts"]), `new accounts filed: one alert each, no separate band alert (${ev4.join(" ")})`);
check(/New accounts were filed on 18 Dec 2026, with a balance sheet date of 30 Jun 2026/.test((emailTo(W, U3)[0] || {}).text || ""), "new accounts email gives the dates");
s = await W.go("2026-12-19");
check(W.newEvents().length === 0 && W.newSent().length === 0, "new accounts: rerun is idempotent");

// ------------------------------------------------------------------------------------------------ 4. weekly summary on Mondays only
s = await W.go("2026-12-20");   // Sunday
check(W.newSent().length === 0, "no weekly summary on a Sunday");
s = await W.go("2026-12-21");   // Monday
const wk = W.newSent();
check(wk.length === 1 && wk[0].to[0] === EMAIL[U1] && wk[0].subject === "RunwayCheck: your weekly summary", "Monday: weekly summary only to the person who switched it on");
check(/You have 3 saved companies/.test(wk[0].text) && /CASE 70000012 LIMITED \(70000012\): (Higher|Medium|Low) risk/.test(wk[0].text), "the summary lists every saved company and its band");
check(/CASE 70000013 LIMITED \(70000013\): In administration\./.test(wk[0].text) && !/CASE 70000013 LIMITED \(70000013\): \w+ risk/.test(wk[0].text)
  && />In administration</.test(wk[0].html) && /1 in liquidation, administration, dissolved or similar/.test(wk[0].text),
  "a company now in administration shows its status, not its old risk band");
check(wk[0].text.includes("Companies in liquidation, administration, dissolved or similar owe you £2,500"), "and what such companies owe is said on its own line");
const st = n => W.rows.find(r => r.user_id === U1 && r.company_number === n).last_state;
const owed = b => [["70000001", 1000], ["70000012", 5432.1], ["70000013", 2500]].filter(([n]) => st(n).rated && st(n).band === b && st(n).status === "active").reduce((a, [, v]) => a + v, 0);
const fmt = v => "£" + Math.round(v).toLocaleString("en-GB");
check(wk[0].text.includes(`at Higher risk add up to ${fmt(owed("High"))}, and at Medium risk ${fmt(owed("Medium"))}`), `money owed at Higher and Medium risk (${fmt(owed("High"))}, ${fmt(owed("Medium"))})`);
check(wk[0].text.includes(unsub) && wk[0].headers["List-Unsubscribe-Post"] === "List-Unsubscribe=One-Click", "the summary has the unsubscribe link and headers");
check(W.newEvents().length === 1 && W.newEvents()[0].kind === "weekly_summary" && W.newEvents()[0].emailed_at && !JSON.stringify(W.newEvents()[0].detail).includes("5432"), "the summary is recorded as sent (no amounts stored)");
s = await W.go("2026-12-21");
check(W.newSent().length === 0, "Monday rerun: no second summary");

// ------------------------------------------------------------------------------------------------ 5. every email's wording
let wordingOk = true;
for (const m of W.sent) {
  const all = m.subject + m.text + m.html;
  if (/[\u2013\u2014]/.test(all)) { wordingOk = false; console.log("  en or em dash in: " + m.subject); }
  if (/\bHigh risk\b/.test(all)) { wordingOk = false; console.log("  'High risk' in: " + m.subject); }
  if (!all.includes("unsubscribe.html?t=") || !m.headers["List-Unsubscribe"]) { wordingOk = false; console.log("  no unsubscribe link in: " + m.subject); }
  if (/@/.test(m.text) || /@/.test(m.html)) { wordingOk = false; console.log("  an email address in: " + m.subject); }
}
check(wordingOk && W.sent.length >= 6, `${W.sent.length} emails: no en or em dashes, "Higher risk" never "High risk", unsubscribe link in each, no email addresses in the body`);

// ------------------------------------------------------------------------------------------------ 6. email cap, dry run, rate limits, no key, old alerts
const otherLogs = [];
{
  const X = world();
  await X.go("2026-12-15");
  X.lookups["70000012"].company.accountsOverdue = true;
  s = await X.go("2026-12-16", { ALERTS_MAX_EMAILS: "1" });
  check(X.newSent().length === 1 && s.held === 1 && X.logs.some(l => /Email cap of 1 reached: 1 emails held for the next run/.test(l)), "email cap: one sent, one held, with a clear log line");
  s = await X.go("2026-12-16", { ALERTS_MAX_EMAILS: "1" });
  check(X.newSent().length === 1 && X.newEvents().length === 0, "the held email goes on the next run, without recording the change twice");
  s = await X.go("2026-12-16");
  check(X.newSent().length === 0, "and is never sent twice");
  otherLogs.push(...X.logs);
}
{
  const X = world();
  await X.go("2026-12-15");
  X.lookups["70000012"].company.accountsOverdue = true;
  const before = JSON.stringify(X.rows);
  s = await X.go("2026-12-16", { DRY_RUN: "1" });
  check(X.writes().length === 0 && JSON.stringify(X.rows) === before && s.emails === 2 && s.events === 2, "dry run: finds the changes, writes nothing, sends nothing");
  s = await X.go("2026-12-16", { RESEND_API_KEY: "" });
  check(X.writes().length === 0 && X.logs.some(l => /No Resend API key: running as a dry run/.test(l)), "no Resend key: dry run, and it says so");
  const n = X.calls.length; s = await X.go("2026-12-16", { SUPABASE_SECRET_KEY: "" });
  check(X.calls.length === n && s.dry && X.logs.some(l => /No Supabase secret key/.test(l)), "no Supabase key: nothing called, says so, exits cleanly");
  otherLogs.push(...X.logs);
}
{
  const X = world();
  await X.go("2026-12-15");
  const before = JSON.stringify(X.rows);
  X.workerStatus = 429;
  s = await X.go("2026-12-16");
  const tries = X.calls.slice(X.callsBefore).filter(c => c.url.includes("/lookup?")).length;
  check(!!s.stopped && /limiting/.test(s.stopped) && tries <= 6 && JSON.stringify(X.rows) === before && X.newSent().length === 0,
    `rate limited: stops looking up after retries (${tries} tries), changes nothing (${s.stopped})`);
  X.workerStatus = null;
  X.events.push({ id: 999, user_id: U1, company_number: "70000001", kind: "gazette", detail: { key: "old" }, created_at: "2025-11-01T00:00:00.000Z", emailed_at: "2025-11-01T00:00:00.000Z" });
  X.events.push({ id: 998, user_id: U1, company_number: "70000001", kind: "gazette", detail: { key: "recent" }, created_at: "2026-02-01T00:00:00.000Z", emailed_at: "2026-02-01T00:00:00.000Z" });
  s = await X.go("2026-12-16");
  check(!X.events.some(e => e.id === 999) && X.events.some(e => e.id === 998), "alert history older than 12 months is deleted, newer kept");
  otherLogs.push(...X.logs);
}

// ------------------------------------------------------------------------------------------------ 6b. order, pauses, the email cap default
{
  const X = world();
  X.rows[0].last_state = { checked_at: "2026-12-14T06:50:00Z" }; X.rows[3].last_state = { checked_at: "2026-12-14T06:50:00Z" };   // 70000001
  X.rows[1].last_state = { checked_at: "2026-12-10T06:50:00Z" }; X.rows[4].last_state = { checked_at: "2026-12-12T06:50:00Z" };   // 70000012: oldest is 10 Dec
  X.rows[2].last_state = null;                                                                                                    // 70000013: never checked
  check(JSON.stringify(lookupOrder(X.rows)) === JSON.stringify(["70000013", "70000012", "70000001"]), "lookup order: never checked first, then the oldest check");
  X.cacheHit["70000012"] = true;
  await X.go("2026-12-15", { ALERTS_GAP_MS: undefined });
  const order = X.calls.filter(c => c.url.includes("/lookup?")).map(c => new URL(c.url).searchParams.get("company"));
  check(JSON.stringify(order) === JSON.stringify(["70000013", "70000012", "70000001"]), `the job looks companies up in that order (${order.join(", ")})`);
  check(JSON.stringify(X.sleeps.filter(ms => ms === 8000 || ms === 250)) === JSON.stringify([8000, 250]),
    `pauses: 8 seconds after a lookup that asked Companies House, a quarter of a second after a cached one (${X.sleeps.join(", ")})`);
  check(X.calls.filter(c => c.url.includes("/lookup?")).every(c => /[?&]history=0\b/.test(c.url)), "the job asks for lookups without history (fewer Companies House requests, shared cache)");
  // the next day: the same order rule, so a run that stopped early starts with the companies it missed
  X.rows.find(r => r.company_number === "70000001").last_state.checked_at = "2026-12-01T00:00:00Z";
  check(lookupOrder(X.rows)[0] === "70000001", "a company left unchecked goes to the front next time");
  check(DEFAULT_MAX_EMAILS === 60, "the email cap defaults to 60 a run, leaving room in Resend's 100 a day for sign-in emails");
  check(statusLabel("liquidation") === "In liquidation" && statusLabel("dissolved") === "Dissolved" && statusLabel("voluntary-arrangement") === "Voluntary arrangement", "status labels");
}
// ------------------------------------------------------------------------------------------------ 6c. never the same email twice
{
  // marking as sent fails: nothing is sent; once the database is back, each email goes exactly once
  const X = world();
  await X.go("2026-12-15");
  X.lookups["70000012"].company.accountsOverdue = true;
  X.failEventPatch = true;
  s = await X.go("2026-12-16");
  check(X.newSent().length === 0 && X.events.filter(e => e.kind === "accounts_overdue").length === 2 && X.events.every(e => !e.emailed_at)
    && X.logs.some(l => /2 not sent because they couldn't be marked as sent first/.test(l)), "marking as sent fails: nothing sent, the changes kept for the next run");
  X.failEventPatch = false;
  s = await X.go("2026-12-16");
  check(X.newSent().length === 2 && X.events.every(e => e.emailed_at), "the next run sends them, once each");
  const marks = X.calls.slice(X.callsBefore), firstMark = marks.findIndex(c => c.method === "PATCH" && c.url.includes("/alert_events")), firstSend = marks.findIndex(c => c.url.startsWith("https://api.resend.com"));
  check(firstMark >= 0 && firstMark < firstSend, "each email is marked as sent before it is sent");
  s = await X.go("2026-12-17");
  check(X.newSent().length === 0, "and never again");
  otherLogs.push(...X.logs);
}
{
  // the email service refuses: the marks are taken off, so the next run sends it (and the weekly summary row is removed)
  const X = world();
  await X.go("2026-12-20");
  X.lookups["70000012"].company.accountsOverdue = true;
  X.resendStatus = 422;
  s = await X.go("2026-12-21");   // Monday: U1 also wants the weekly summary
  check(X.newSent().length === 0 && X.events.filter(e => e.kind === "accounts_overdue").every(e => !e.emailed_at) && !X.events.some(e => e.kind === "weekly_summary"),
    "a refused email: its changes and the weekly summary are put back for the next run");
  X.resendStatus = null;
  s = await X.go("2026-12-21");
  check(X.newSent().length === 2 && X.events.filter(e => e.kind === "weekly_summary").length === 1 && /weekly summary/i.test(emailTo(X, U1)[0].text), "the next run sends them, with the summary");
  s = await X.go("2026-12-21");
  check(X.newSent().length === 0, "and never twice");
  otherLogs.push(...X.logs);
}

// ------------------------------------------------------------------------------------------------ 7. unit checks
check(changes(null, { checked_at: "x", band: "High", rated: true }, "2026-12-16").length === 0, "no previous state: no changes");
check(changes({ checked_at: "x", rated: true, band: "Low", gazette: null, directors_left_total: null, charges_total: null },
              { checked_at: "y", rated: true, band: "Low", gazette: [{ date: "2026-01-01", type: "x", severity: "severe" }], directors_left_total: 3, charges_total: 2 }, "2026-12-16").length === 0,
  "facts unknown last time (Gazette, directors, charges) never count as a change");
check(changes({ checked_at: "x", rated: true, band: "Medium" }, { checked_at: "y", rated: false, band: null }, "2026-12-16").length === 0, "a company that stops being rated without new accounts is not alerted as a band change");
const lines = ["band_change", "new_accounts", "status", "gazette", "director_left", "new_charge", "accounts_overdue"].map(k => changeLines({ kind: k, detail: { band_before: "Low", band_after: "High", rated: true, status_before: "active", status_after: "liquidation", type: "x", count: 2, date: "2026-12-01", filed: "2026-12-01" } }));
check(lines.every(l => !/[\u2013\u2014]/.test(l) && !/\bHigh risk\b/.test(l)) && /Higher risk/.test(lines[0]) && /is in liquidation/.test(lines[2]), "change wording: plain, no dashes, Higher risk");
const solo = buildEmail({ token: T2, groups: [], digest: { rows: [], higher: 0, medium: 0 } });
check(solo.headers["List-Unsubscribe"].includes(T2) && solo.text.includes(`unsubscribe.html?t=${T2}`), "buildEmail always adds the unsubscribe link");

// ------------------------------------------------------------------------------------------------ 8. logs
const allLogs = [...W.logs, ...otherLogs].join("\n");
check(!/@/.test(allLogs) && ![U1, U2, U3, T1, T2, T3].some(x => allLogs.includes(x)) && !allLogs.includes(NOTE) && !/5,?432|£|\b1000\b|\b2500\b/.test(allLogs) && !/700000\d\d/.test(allLogs),
  `logs carry counts only: no email addresses, ids, tokens, notes, amounts or company numbers (${W.logs.length + otherLogs.length} lines)`);

// ------------------------------------------------------------------------------------------------ 9. the Worker's one-click unsubscribe
{
  const real = globalThis.fetch, seen = [];
  globalThis.fetch = async (url, init) => { seen.push({ url: String(url), init }); return new Response(null, { status: 204 }); };
  try {
    const ctx = { waitUntil() {} };
    let r = await worker.fetch(new Request(`https://api.runwaycheck.co.uk/unsubscribe?t=${T1}`, { method: "POST", body: "List-Unsubscribe=One-Click", headers: { "Content-Type": "application/x-www-form-urlencoded" } }), {}, ctx);
    check(r.status === 200 && seen.length === 1 && seen[0].url === `${SB}/rest/v1/rpc/unsubscribe` && seen[0].init.headers.apikey === "sb_publishable_nEN1YHETm4sHe4heqrdkOA_aq-_rebT"
      && !seen[0].init.headers.Authorization && JSON.parse(seen[0].init.body).token === T1, "Worker: POST /unsubscribe (no Origin) calls unsubscribe(token) with the public key");
    r = await worker.fetch(new Request("https://api.runwaycheck.co.uk/unsubscribe?t=not-a-code", { method: "POST" }), {}, ctx);
    check(r.status === 400 && seen.length === 1, "Worker: a bad code is refused without calling the database");
    r = await worker.fetch(new Request(`https://api.runwaycheck.co.uk/unsubscribe?t=${T1}`), {}, ctx);
    check(r.status === 303 && r.headers.get("Location") === `https://runwaycheck.co.uk/unsubscribe.html?t=${T1}` && seen.length === 1, "Worker: opening the address goes to the unsubscribe page and changes nothing");
    globalThis.fetch = async () => new Response("{}", { status: 500 });
    r = await worker.fetch(new Request(`https://api.runwaycheck.co.uk/unsubscribe?t=${T1}`, { method: "POST" }), {}, ctx);
    check(r.status === 502, "Worker: a database error is reported, not hidden");
  } finally { globalThis.fetch = real; }
}

console.log(bad.length ? `FAIL (${bad.length})` : "PASS");
process.exit(bad.length ? 1 : 0);
