// RunwayCheck company lookup: a Cloudflare Worker that fills the RunwayCheck form from Companies House.
// It keeps the API key secret (set it with `wrangler secret put CH_API_KEY`), only answers the RunwayCheck site,
// and caches each answer for a day so the 600-requests-per-5-minutes limit is never close.
//
// GET /search?q=company+name[&start=20]    ->  { items: [{ number, name, status, created, address }], more } (20 matches a page)
// GET /lookup?company=12345678            ->  { company, filing, balanceSheet, notes, history, people }
// GET /lookup?company=12345678&history=0  ->  the same without history (batch check, My companies and the alert job, to save
//                                          requests; also answered from a cached full lookup)
// GET /resolve?url=https://example.co.uk  ->  { number, name, status, found_on }: the company number printed on a company's
//                                          website, confirmed at Companies House; or { query, choices } for a LinkedIn
//                                          company page (LinkedIn itself is never fetched); or { error }
// GET /health                             ->  { ok: true }, for the status page (no Companies House request, not logged)
// POST /unsubscribe?t=<code>              ->  one-click unsubscribe from alert emails (GET goes to the unsubscribe page)
// Usage log: if SUPABASE_URL and SUPABASE_KEY are set, every lookup and search from the site is recorded in the
// Supabase table `lookups` (see worker/supabase.sql), after the answer is sent, so it never slows a lookup down.
// history: up to two earlier sets of accounts, each { filing, balanceSheet }, counted as of their own filing date.
// people: directors' appointment dates and registered charges, so the page can count the v4 model's director and lender
// inputs as of any filing date. Filing lateness uses the v4 deadline rules (v4/runway_v4.py: due_date).
// Phase 1 (filing record) comes from the profile and filing history and is reliable.
// Phase 2 (balance sheet) reads tagged (iXBRL) accounts with the same rules as the v2.1 notebook,
// and returns nothing for paper accounts, so the form's manual fields stay the fallback.

const API = "https://api.company-information.service.gov.uk";
const ALLOWED_ORIGINS = ["https://runwaycheck.co.uk", "https://www.runwaycheck.co.uk", "https://lourencowang.github.io"];
const CACHE_SECONDS = 86400;

const app = {
  async fetch(request, env, ctx) {
    // One-click unsubscribe from the alert emails (List-Unsubscribe-Post, RFC 8058): mail providers post here without an Origin
    if (new URL(request.url).pathname === "/unsubscribe") return unsubscribe(request);
    const origin = request.headers.get("Origin") || "";
    const cors = ALLOWED_ORIGINS.includes(origin)
      ? { "Access-Control-Allow-Origin": origin, "Vary": "Origin" } : {};
    if (request.method === "OPTIONS") return new Response(null, { status: cors["Access-Control-Allow-Origin"] ? 204 : 403, headers: { ...cors, "Access-Control-Allow-Methods": "GET" } });
    // Browsers always send Origin on cross-site requests, so other websites can't use this key.
    // Scripts can fake the header, so also add a Cloudflare rate-limiting rule on this route (see worker/README.md).
    if (!cors["Access-Control-Allow-Origin"]) return json({ error: "Not allowed" }, 403);

    const url = new URL(request.url);
    if (url.pathname === "/search") {
      const q = (url.searchParams.get("q") || "").trim().slice(0, 80);
      if (q.length < 2) return json({ error: "Type at least two letters of the name." }, 400, cors);
      const start = Math.min(Math.max(parseInt(url.searchParams.get("start") || "0", 10) || 0, 0), 200);
      const sk = new Request(`https://runway-lookup.cache/search2/${encodeURIComponent(q.toLowerCase())}/${start}`);
      const sh = await caches.default.match(sk);
      if (sh) return withHeaders(sh, cors);
      try {
        const res = json(await searchCompanies(q, start, env.CH_API_KEY));
        ctx.waitUntil(caches.default.put(sk, res.clone()));
        return withHeaders(res, cors);
      } catch (e) {
        const st = Number(((e && e.message) || "").split(" ")[1]) || 0;
        return json({ error: st >= 400 && st < 500 ? "The name search didn't work for that text. Try fewer symbols, or enter the company number."
          : "Companies House didn't answer. Try again in a minute." }, 502, cors);
      }
    }
    // A cheap "are you there?" for the status page: no Companies House request, not logged
    if (url.pathname === "/health") return json({ ok: true }, 200, { ...cors, "Cache-Control": "no-store" });
    // A page visit from assets/visit.js: nothing to answer, it is only counted (see logRequest)
    if (url.pathname === "/visit") return new Response(null, { status: 204, headers: { ...cors, "Cache-Control": "no-store" } });
    if (url.pathname === "/resolve") {
      const target = (url.searchParams.get("url") || "").trim().slice(0, 500);
      if (!target) return json({ error: "Paste the company's website or its LinkedIn page." }, 400, cors);
      const rk = new Request(`https://runway-lookup.cache/resolve2/${encodeURIComponent(resolveKey(target))}`);
      const rh = await caches.default.match(rk);
      if (rh) return withHeaders(rh, cors);
      const out = await resolve(target, env.CH_API_KEY);
      const res = json(out.body, out.status);
      if (out.status === 200) ctx.waitUntil(caches.default.put(rk, res.clone()));
      return withHeaders(res, cors);
    }
    if (url.pathname === "/accounts-pdf") {   // the latest accounts as Companies House's own PDF, for the reader in the browser (assets/pdf-reader.js)
      const n = normalise(url.searchParams.get("company"));
      if (!n) return json({ error: "Enter an 8-character company number, like 01234567 or SC123456." }, 400, cors);
      try { return withHeaders(await accountsPdf(n, env.CH_API_KEY, /^\d{4}-\d\d-\d\d$/.test(url.searchParams.get("before") || "") ? url.searchParams.get("before") : null), { ...cors, "Access-Control-Expose-Headers": "X-Made-Up, X-Filed" }); }
      catch (e) { return json({ error: "Companies House didn't answer. Try again in a minute." }, 503, cors); }
    }
    if (url.pathname !== "/lookup") return json({ error: "Not found" }, 404, cors);
    const number = normalise(url.searchParams.get("company"));
    if (!number) return json({ error: "Enter an 8-character company number, like 01234567 or SC123456." }, 400, cors);

    // Two cached copies per company: the full lookup (check page) and one without history (My companies, the portfolio
    // check and the daily alert job). A request without history is also answered from a cached full lookup, by dropping
    // its history, so the alert job's lookups and visitors' lookups share one Companies House read. (Not the other way
    // round: a copy without history can't answer a request that needs it.) X-Runway-Cache says whether Companies House
    // was asked (miss) or not (hit); the alert job uses it to pause only after lookups that cost Companies House requests.
    const withHistory = url.searchParams.get("history") !== "0";
    const fullKey = new Request(`https://runway-lookup.cache/v14/${number}`);
    const cacheKey = withHistory ? fullKey : new Request(`https://runway-lookup.cache/v14/${number}/nohistory`);
    const cache = caches.default;
    const hit = await cache.match(cacheKey);
    if (hit) return withHeaders(hit, { ...cors, "X-Runway-Cache": "hit" });
    if (!withHistory) {
      const full = await cache.match(fullKey);
      if (full) {
        try { const d = await full.json(); if (d && d.company && !d.error) return withHeaders(json({ ...d, history: [] }), { ...cors, "X-Runway-Cache": "hit" }); } catch (e) {}
      }
    }

    try {
      const result = await lookup(number, env.CH_API_KEY, withHistory);
      const res = json(result, result.error ? 404 : 200, result.partial ? { "Cache-Control": "no-store" } : {});
      if (!result.error && !result.partial) ctx.waitUntil(cache.put(cacheKey, res.clone()));
      return withHeaders(res, { ...cors, "X-Runway-Cache": "miss" });
    } catch (e) {
      // Say whose side the problem is on: Companies House not answering, or RunwayCheck failing to finish the lookup
      const chDown = /^(profile|companies-house) /.test((e && e.message) || "");
      return json({ error: chDown ? "Companies House didn't answer. Try again in a minute."
        : "RunwayCheck couldn't finish reading this company's filings. This happens with some very large companies. Try again later." }, 502, cors);
    }
  },
};

// ---------------------------------------------------------------------------------------------- unsubscribe
// POST /unsubscribe?t=<code>: the code from the person's alert settings. Calls the database function unsubscribe(token)
// (supabase/alerts.sql) with the public key, which turns off alert emails and the weekly summary for that code and says
// nothing back. GET (someone opening the address) goes to the unsubscribe page, which asks before doing anything, because
// email scanners open links by themselves. Nothing here is logged.
const ACCOUNTS_URL = "https://jtorhkxtvifowpegpmya.supabase.co";
const ACCOUNTS_PUBLIC_KEY = "sb_publishable_nEN1YHETm4sHe4heqrdkOA_aq-_rebT";
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export async function unsubscribe(request) {
  const t = (new URL(request.url).searchParams.get("t") || "").trim();
  const text = (body, status) => new Response(body, { status, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" } });
  if (request.method === "GET" || request.method === "HEAD")
    return new Response(null, { status: 303, headers: { Location: "https://runwaycheck.co.uk/unsubscribe.html" + (UUID_RE.test(t) ? "?t=" + t.toLowerCase() : ""), "Cache-Control": "no-store" } });
  if (request.method !== "POST") return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, POST" } });
  if (!UUID_RE.test(t)) return text("This unsubscribe link is incomplete. Switch alerts off on your RunwayCheck account page instead.", 400);
  try {
    const r = await fetch(`${ACCOUNTS_URL}/rest/v1/rpc/unsubscribe`, { method: "POST",
      headers: { apikey: ACCOUNTS_PUBLIC_KEY, "Content-Type": "application/json" }, body: JSON.stringify({ token: t.toLowerCase() }) });
    if (!r.ok) throw new Error(String(r.status));
  } catch (e) { return text("Something went wrong. Try again in a minute, or switch alerts off on your RunwayCheck account page.", 502); }
  return text("Done. RunwayCheck won't send you alert emails or the weekly summary any more.", 200);
}

function normalise(s) {
  s = String(s || "").toUpperCase().replace(/\s/g, "");
  if (/^\d{1,8}$/.test(s)) return s.padStart(8, "0");
  return /^[A-Z]{2}\d{6}$/.test(s) ? s : null;
}
function json(body, status = 200, headers = {}) {
  // Only successful lookups may be cached; an error (for example a brief Companies House outage) must not stick in browsers
  const cache = status === 200 ? `public, max-age=${CACHE_SECONDS}` : "no-store";
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": cache, ...headers } });
}
function withHeaders(res, headers) {
  const r = new Response(res.body, res);
  for (const [k, v] of Object.entries(headers)) r.headers.set(k, v);
  return r;
}

// Companies House sometimes refuses or drops a request (busy, or too many at once). That must never be read as an answer about
// the company: until 22 Dec 2026 a failed request for the accounts was shown as "filed as a PDF or on paper" and kept for a day.
// So a busy answer is asked again once, and must() turns one that still fails into an error, which is never cached.
const BUSY = s => s === 429 || s >= 500;
const pause = ms => new Promise(r => setTimeout(r, ms));
async function ch(path, key, accept) {
  let r;
  try { r = await chOnce(path, key, accept); } catch (e) { r = null; }
  if (r && !BUSY(r.status)) return r;
  await pause(600);
  return chOnce(path, key, accept);
}
const must = (r, what) => { if (BUSY(r.status) || r.status === 401 || r.status === 403) throw new Error(`companies-house ${what} ${r.status}`); return r; };
async function chOnce(path, key, accept) {
  const r = await fetch(path.startsWith("http") ? path : API + path, {
    headers: { Authorization: "Basic " + btoa(key + ":"), ...(accept ? { Accept: accept } : {}) }, redirect: "manual",
  });
  if (r.status >= 300 && r.status < 400 && r.headers.get("Location")) {
    // The document API redirects to a signed storage URL that must be fetched without our key
    return fetch(r.headers.get("Location"), accept ? { headers: { Accept: accept } } : {});
  }
  return r;
}

const day = s => s ? new Date(String(s).slice(0, 10) + "T00:00:00Z") : null;
const iso = d => d ? d.toISOString().slice(0, 10) : null;
// Companies House deadlines, as in v4/runway_v4.py (due_date, conf_grace, covid; pre-registration amendments 3 and 4)
const addMonths = (d, n) => { const y = d.getUTCFullYear(), m = d.getUTCMonth() + n, last = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  return new Date(Date.UTC(y, m, Math.min(d.getUTCDate(), last))); };
const addDays = (d, n) => new Date(+d + n * 864e5);
const COVID_LO = day("2020-06-27"), COVID_HI = day("2021-04-05");
const covid = d => !!d && d >= COVID_LO && d <= COVID_HI;
const confGrace = madeUp => covid(addDays(madeUp, 14)) ? 42 : 14;
function dueDate(a, accts, created, aa01) {
  let due = addMonths(a.madeUp, 9);
  const first = created && !accts.some(b => b.madeUp < a.madeUp) && a.madeUp <= addMonths(created, 18);
  if (first && a.madeUp > addMonths(created, 12)) due = new Date(Math.max(addMonths(created, 21), addMonths(a.madeUp, 3)));
  for (const d of aa01) if (addDays(a.madeUp, -365) <= d && d <= addDays(a.madeUp, 274)) due = new Date(Math.max(due, addMonths(d, 3)));
  if (covid(due)) due = addMonths(due, 3);
  return due;
}
const lateBy = (a, accts, created, aa01) => Math.max(0, Math.round((a.filed - dueDate(a, accts, created, aa01)) / 864e5));
const accKind = desc => { desc = (desc || "").toLowerCase(); return desc.includes("micro") ? "micro" : (desc.includes("full") || desc.includes("group")) ? "full" : "small"; };

export async function lookup(number, key, withHistory = true) {
  const pr = await ch(`/company/${number}`, key);
  if (pr.status === 404) return { error: "No company with that number on Companies House." };
  if (!pr.ok) throw new Error("profile " + pr.status);
  const profile = await pr.json();

  // Filing history, newest first (up to 500 filings)
  let filings = [];
  for (let start = 0; start < 500; start += 100) {
    const r = await ch(`/company/${number}/filing-history?items_per_page=100&start_index=${start}`, key);
    must(r, "filings");   // half a filing history would change the score, so it is an error, not a shorter list
    if (!r.ok) break;
    const page = await r.json();
    filings = filings.concat(page.items || []);
    if (!(page.items || []).length || filings.length >= (page.total_count || 0)) break;
  }

  // as accounts_list() in the model: accounts with a balance sheet date, a filing date and a document. The model's inputs
  // (lateness, earlier accounts, filing habits) are counted from this list as in training, except that interim and initial
  // accounts are left out: they don't cover a normal year, so they are never the latest accounts or last year's (25 Dec 2026).
  const accts = filings
    .filter(f => f.category === "accounts" && !notYearly(f) && f.date && f.description_values && f.description_values.made_up_date && f.links && f.links.document_metadata)
    .map(f => ({ madeUp: day(f.description_values.made_up_date), filed: day(f.date), kind: accKind(f.description), kindLabel: kindLabelOf(f.description), dormant: /dormant/i.test(f.description || ""), meta: f.links.document_metadata, tid: f.transaction_id || null, type: f.type || "" }))
    .sort((a, b) => b.filed - a.filed);
  // Which accounts to read and score: real accounts only. A change of accounting date (AA01) sits in the same category and
  // carries a "made up date", but it is a one-page form, not accounts (audit, 20 Dec 2026). Latest = latest balance sheet
  // date; an amended set for the same date filed later replaces the original.
  // A balance sheet date after the filing date is a typing slip on the register (Tesco Stores 00519500 has one in 2073).
  const real = accts.filter(a => !NOT_ACCOUNTS.includes(a.type) && a.madeUp <= a.filed).sort((a, b) => (b.madeUp - a.madeUp) || (b.filed - a.filed));
  const aa01 = filings.filter(f => f.type === "AA01" && f.date).map(f => day(f.date));
  const notes = [];
  const company = { number, name: profile.company_name, status: profile.company_status, incorporated: profile.date_of_creation || null,
                    insolvencyHistory: !!profile.has_insolvency_history, sics: profile.sic_codes || [],
                    sh01Dates: filings.filter(f => f.type === "SH01" && f.date).map(f => String(f.date).slice(0, 10)).sort(),
                    office: officeOf(profile, filings), strikeOff: strikeOffOf(filings),
                    accountsDue: (profile.accounts && (profile.accounts.next_due || (profile.accounts.next_accounts || {}).due_on)) || null,
                    accountsOverdue: !!(profile.accounts && (profile.accounts.overdue || (profile.accounts.next_accounts || {}).overdue)),
                    // for the job offer page: whether the yearly confirmation statement is up to date (display only)
                    confirmationDue: (profile.confirmation_statement && profile.confirmation_statement.next_due) || null,
                    confirmationOverdue: !!(profile.confirmation_statement && profile.confirmation_statement.overdue) };
  const created = day(company.incorporated);
  if (company.status !== "active") notes.push(`Companies House lists this company as ${String(company.status).replace(/-/g, " ")}.`);
  // Directors and charges: if Companies House is slow on a very large company, carry on without them rather than fail
  let people, partial = false;   // partial: something is missing only because Companies House didn't answer, so don't keep it for a day
  try { people = await peopleOf(number, key); if (!people.directors || !people.charges) partial = true; } catch (e) { people = { directors: null, charges: null }; partial = true; }
  if (!real.length) return { company, filing: null, balanceSheet: null, notes: [...notes, "No accounts found in the filing history."], history: [], people, ...(partial ? { partial: true } : {}) };

  const a = real[0];
  company.accountsLink = a.tid ? `https://find-and-update.company-information.service.gov.uk/company/${number}/filing-history/${a.tid}/document?format=pdf&download=0` : null;
  company.since = sinceOf(filings, String(a.filed.toISOString()).slice(0, 10));
  const latest = await snapshot(a, accts, filings, company, key, created, aa01);
  if (latest.note) notes.push(latest.note);
  latest.filing.solventLiquidation = company.status === "liquidation" ? solventLiquidationOf(filings) : null;   // display only

  // Earlier accounts for the trend: the two before the latest, each with a distinct balance sheet date. A failure here
  // only loses the trend, never the lookup.
  const history = [];
  if (withHistory) {
    let last = a.madeUp;
    for (const b of real.slice(1)) {
      if (history.length >= 2) break;
      if (!(b.madeUp < last)) continue;
      last = b.madeUp;
      try {
        const snap = await snapshot(b, accts, filings, company, key, created, aa01);
        if (snap.balanceSheet) history.push({ filing: snap.filing, balanceSheet: snap.balanceSheet });
      } catch (e) { partial = true; break; }
    }
  }
  return { company, filing: latest.filing, balanceSheet: latest.balanceSheet, notes, history, people, ...(partial ? { partial: true } : {}) };
}
const MAX_PDF_BYTES = 30 * 1024 * 1024;
export async function accountsPdf(number, key, before = null) {   // before: only accounts filed before this date (for studies of what was known at the time)
  const r = must(await ch(`/company/${number}/filing-history?category=accounts&items_per_page=100`, key), "filings");
  if (!r.ok) return json({ error: "No company with that number on Companies House." }, 404);
  const real = ((await r.json()).items || []).filter(f => !NOT_ACCOUNTS.includes(f.type) && !notYearly(f) && f.date && f.description_values && f.description_values.made_up_date && f.links && f.links.document_metadata && f.description_values.made_up_date.slice(0, 10) <= f.date.slice(0, 10) && (!before || f.date.slice(0, 10) < before))
    .sort((a, b) => b.description_values.made_up_date.localeCompare(a.description_values.made_up_date) || b.date.localeCompare(a.date));   // the same accounts the lookup reads
  if (!real.length) return json({ error: "No accounts filed yet." }, 404);
  const m = must(await ch(real[0].links.document_metadata, key), "accounts"), meta = m.ok ? await m.json() : null, pdf = meta && meta.resources && meta.resources["application/pdf"];
  if (!pdf || !meta.links || !meta.links.document) return json({ error: "Companies House has no PDF of these accounts." }, 404);
  if (Number(pdf.content_length || 0) > MAX_PDF_BYTES) return json({ error: "These accounts are too large to read." }, 413);
  const d = must(await ch(meta.links.document, key, "application/pdf"), "document");
  if (!d.ok) return json({ error: "Companies House couldn't open these accounts." }, 404);
  return new Response(d.body, { status: 200, headers: { "Content-Type": "application/pdf", "Cache-Control": `public, max-age=${CACHE_SECONDS}`, "X-Made-Up": real[0].description_values.made_up_date.slice(0, 10), "X-Filed": real[0].date.slice(0, 10) } });
}
// Filings in the "accounts" category that are not accounts: AA01 changes the accounting date (it has a "made up date"
// but no balance sheet).
const NOT_ACCOUNTS = ["AA01"];
// Interim accounts (part of a year, filed by some PLCs to support a dividend) and initial accounts (a new PLC's first ones).
// Companies House files them as type AA, so only the description tells them apart.
const notYearly = f => /accounts-type-(interim|initial)\b|\b(interim|initial) accounts\b/i.test(f.description || "");
const MAX_DOC_BYTES = 8 * 1024 * 1024;
// The accounts type, from the descriptions in Companies House's api-enumerations (filing_history_descriptions.yml), which spell
// "subsidiary" as "subsiduary". Shown on the page and used to choose the big-company model (the other models use accKind).
function kindLabelOf(desc) {
  const d = (desc || "").toLowerCase();
  if (d.includes("dormant")) return "Dormant";
  if (d.includes("micro")) return "Micro-entity";
  if (d.includes("group")) return "Group";
  if (d.includes("total-exemption-full") || d.includes("total exemption full")) return "Small, full (total exemption)";
  if (d.includes("total-exemption") || d.includes("total exemption")) return "Small (total exemption)";
  if (d.includes("small") || d.includes("abridged") || d.includes("abbreviated") || d.includes("unaudited")) return "Small";
  if (/audit[- ]exemption[- ]subsid[iu]ary/.test(d)) return "Subsidiary, audit exempt";
  if (/filing[- ]exemption[- ]subsid[iu]ary/.test(d)) return "Subsidiary, filing exempt";
  if (/partial[- ]exemption/.test(d)) return "Small (partial exemption)";
  if (d.includes("full") || d.includes("medium")) return "Full";
  return null;
}

// For the page's warnings (not model inputs): where the registered office is now and when it last moved, and whether
// a strike-off is under way. Compulsory strike-off starts with GAZ1 and is stopped by DISS40 (discontinued) or DISS16(SOAS)
// (suspended); voluntary strike-off starts with GAZ1(A) and is stopped by DS02 (application withdrawn).
const latestDate = (filings, test) => filings.filter(f => f.date && test(f)).map(f => String(f.date).slice(0, 10)).sort().pop() || null;
export function officeOf(profile, filings) {
  const a = profile.registered_office_address || {};
  return { postcode: a.postal_code ? String(a.postal_code).toUpperCase().replace(/\s+/g, " ").trim() : null,
           careOf: !!(a.care_of || /^c\/o\b/i.test(a.address_line_1 || "")), moved: latestDate(filings, f => f.type === "AD01") };
}
// What has been filed since the scored accounts, as dated facts (not warnings): newer accounts, new charges, director
// departures, share issues, office moves and strike-off notices. Newest first, at most 20.
const SINCE = { AA: "accounts", MR01: "charge", TM01: "director-left", SH01: "shares", AD01: "office", GAZ1: "strike-off", "GAZ1(A)": "strike-off-voluntary" };
export function sinceOf(filings, filedIso) {
  return filings.filter(f => f.date && SINCE[f.type] && !notYearly(f) && String(f.date).slice(0, 10) > filedIso)
    .map(f => ({ kind: SINCE[f.type], date: String(f.date).slice(0, 10) })).sort((a, b) => b.date.localeCompare(a.date)).slice(0, 20);
}
// For a company in liquidation: is it a members' voluntary (solvent) one? true only when a declaration of solvency (LIQ01, once
// 4.70) or a members' final meeting is on file and nothing on file points to insolvency. false when the insolvent filing is the
// newer one (a solvent winding-up can turn into a creditors' one). Anything else, such as only a liquidator's appointment, is null.
const SOLVENT = /declaration-of-solvency|members-return-of-final-meeting|final-meeting-members-voluntary/;
const INSOLVENT = /^liquidation-(compulsory|in-administration|administration|receiver|cva|moratorium|voluntary-arrangement)|statement-of-affairs|extraordinary-resolution-to-wind-up|creditors-return-of-final-meeting|final-meeting-creditors-voluntary|creditors-voluntary-(winding-up|liquidation)|liquidation-committee|winding-up-order/;
export function solventLiquidationOf(filings) {
  // a resolution's own type and description can sit one level down, in "resolutions"
  const latest = (types, words) => latestDate(filings, f => [f, ...(Array.isArray(f.resolutions) ? f.resolutions : [])].some(x => types.includes(x.type) || words.test(x.description || "")));
  const yes = latest(["LIQ01", "4.70"], SOLVENT), no = latest(["LRESEX", "LIQ02", "4.20", "COCOMP"], INSOLVENT);
  if (!no) return yes ? true : null;
  return !yes || no > yes ? false : null;   // an insolvent filing before or on the same day as the declaration: not clear, so not said
}
export function strikeOffOf(filings) {
  const comp = latestDate(filings, f => f.type === "GAZ1"), vol = latestDate(filings, f => f.type === "GAZ1(A)");
  const proposed = [comp, vol].filter(Boolean).sort().pop() || null;
  if (!proposed) return null;
  const voluntary = proposed === vol;
  const stopped = latestDate(filings, f => (voluntary ? ["DS02"] : ["DISS40", "DISS16(SOAS)"]).includes(f.type) && String(f.date).slice(0, 10) >= proposed);
  return { proposed, voluntary, stopped };
}

// Directors (appointment and resignation dates) and charges (creation date and lenders), as people() in the model
const DIRECTOR_ROLES = ["director", "corporate-director", "nominee-director", "corporate-nominee-director"];
async function pages(path, key) {
  let items = [];
  for (let start = 0; start < 500; start += 100) {
    const r = await ch(`${path}?items_per_page=100&start_index=${start}`, key);
    if (r.status === 404) return items;
    if (!r.ok) return null;
    const p = await r.json(), batch = p.items || [];
    items = items.concat(batch);
    if (!batch.length || items.length >= (p.total_results ?? p.total_count ?? 0)) break;
  }
  return items;
}
async function peopleOf(number, key) {
  const [officers, charges] = await Promise.all([pages(`/company/${number}/officers`, key), pages(`/company/${number}/charges`, key)]);
  return {
    directors: officers === null ? null : officers.filter(o => DIRECTOR_ROLES.includes(o.officer_role)).map(o => ({ on: o.appointed_on || null, off: o.resigned_on || null })),
    charges: charges === null ? null : charges.map(c => ({ created: c.created_on || null, status: c.status || null, entitled: (c.persons_entitled || []).map(p => p.name || "") })),
  };
}

// The filing record and balance sheet for one set of accounts, counted as of the day those accounts were filed
async function snapshot(a, accts, filings, company, key, created, aa01) {
  const prev = accts.filter(b => b.madeUp < a.madeUp).sort((x, y) => y.madeUp - x.madeUp)[0];
  const lo = new Date(a.filed - 24 * 30.44 * 864e5);
  const win = filings.map(f => ({ f, d: day(f.date) })).filter(x => x.d && x.d >= lo && x.d <= a.filed);
  const count = test => win.filter(({ f }) => test(f)).length;
  const ds01 = win.filter(({ f }) => f.type === "DS01").map(x => x.d);
  const filing = {
    madeUp: iso(a.madeUp), filed: iso(a.filed), incorporated: company.incorporated, kind: a.kind, kindLabel: a.kindLabel || null,
    daysLate: lateBy(a, accts, created, aa01), prevDaysLate: prev ? lateBy(prev, accts, created, aa01) : null,
    tm01: count(f => f.type === "TM01" || f.type === "TM02"),
    mr01: count(f => f.type === "MR01"),
    sh01: count(f => f.type === "SH01"),
    confLate: win.filter(({ f, d }) => (f.type === "CS01" || f.type === "AR01") && f.description_values && f.description_values.made_up_date
      && Math.round((d - day(f.description_values.made_up_date)) / 864e5) > confGrace(day(f.description_values.made_up_date))).length,
    ad01: count(f => f.type === "AD01"),
    gaz1: count(f => (f.type || "").startsWith("GAZ1")),
    aud: count(f => f.category === "auditors"),
    dsWithdrawn: win.filter(({ f, d }) => f.type === "DS02" && ds01.some(x => x <= d)).length,
    ...(a.dormant ? { dormant: true } : {}),   // filed as accounts for a dormant company: shown, never scored
  };

  let balanceSheet = null, note = null, facts = null;
  if (a.meta) {
    const mr = must(await ch(a.meta, key), "accounts");
    const meta = mr.ok ? await mr.json() : null;
    const xhtml = meta && meta.resources && meta.resources["application/xhtml+xml"];
    if (xhtml && meta.links && meta.links.document) {
      // Very large documents (big groups) can take longer to read than a lookup is allowed, so they are skipped with a
      // plain note instead of failing the whole lookup
      const size = Number(xhtml.content_length || 0);
      if (size > MAX_DOC_BYTES) note = "The latest accounts are too large for RunwayCheck to read in one go (usual for big groups), so the balance sheet wasn't read. Type the figures in from the accounts.";
      else {
        const dr = must(await ch(meta.links.document, key, "application/xhtml+xml"), "document");
        try {
          if (dr.ok) { facts = parseIxbrl(await dr.text()); balanceSheet = balanceSheetFrom(facts, iso(a.madeUp)); }
        } catch (e) { facts = null; balanceSheet = null; }
        if (!balanceSheet) note = "The latest accounts are tagged but the balance sheet couldn't be read. Type the figures in from the accounts.";
      }
    } else if (!meta) note = "Companies House lists the latest accounts but the file couldn't be opened, so the balance sheet wasn't read. Type the figures in from the accounts.";
    else note = "The latest accounts were filed as a PDF or on paper, without the tagged figures RunwayCheck reads, so the balance sheet can't be read automatically. Type the figures in from the accounts.";
  }
  filing.v5 = v5Raw(a, accts, aa01, facts, balanceSheet);
  return { filing, balanceSheet, note };
}

// ---- iXBRL reader: same rules as parse_ixbrl() and balance_sheet() in the v2.1 notebook ----
const attr = (tag, name) => { const m = tag.match(new RegExp(`\\s${name}\\s*=\\s*("([^"]*)"|'([^']*)')`, "i")); return m ? (m[2] ?? m[3]) : null; };
const text = s => s.replace(/<[^>]*>/g, "").replace(/&nbsp;|&#160;/g, " ").replace(/&amp;/g, "&").trim();

export function parseIxbrl(doc) {
  if (!doc) return null;
  const ctx = {};
  for (const m of doc.matchAll(/<(?:[\w-]+:)?context\b([^>]*)>([\s\S]*?)<\/(?:[\w-]+:)?context>/gi)) {
    const id = attr(m[1], "id"); const body = m[2];
    const dims = [...body.matchAll(/<(?:[\w-]+:)?explicitMember\b[^>]*>([\s\S]*?)<\/(?:[\w-]+:)?explicitMember>/gi)].map(x => text(x[1]));
    const inst = body.match(/<(?:[\w-]+:)?instant\b[^>]*>([\s\S]*?)</i), end = body.match(/<(?:[\w-]+:)?endDate\b[^>]*>([\s\S]*?)</i);
    const start = body.match(/<(?:[\w-]+:)?startDate\b[^>]*>([\s\S]*?)</i);
    ctx[id] = [((inst ? inst[1] : end ? end[1] : "") || "").trim().slice(0, 10), dims.join(" "), !!inst, start ? start[1].trim().slice(0, 10) : null];
  }
  // checks for figures that can still balance yet be wrong: the currency of the money facts, the length of the
  // accounting period, and whether the document holds group (consolidated) figures
  const units = {};
  for (const m of doc.matchAll(/<(?:[\w-]+:)?unit\b([^>]*)>([\s\S]*?)<\/(?:[\w-]+:)?unit>/gi)) {
    const ms = m[2].match(/<(?:[\w-]+:)?measure\b[^>]*>([\s\S]*?)</i); units[attr(m[1], "id")] = ms ? text(ms[1]).toUpperCase() : "";
  }
  const cur = {}; let group = false;
  for (const c of Object.values(ctx)) if (/Consolidated|GroupCompanyData/i.test(c[1]) && !/Company[^ ]*Only/i.test(c[1])) group = true;
  // eqbal: equity components (share capital, premium, retained earnings) by date; issued: new shares in the period.
  // Both feed the v4 model's "raised" input, as read_doc() in v4/runway_v4.py.
  const facts = {}, eqbal = {}, issued = {}, xv = {};
  for (const m of doc.matchAll(/<(?:[\w-]+:)?nonFraction\b([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:[\w-]+:)?nonFraction>)/gi)) {
    const tag = m[1], name = (attr(tag, "name") || "").split(":").pop(), ref = attr(tag, "contextRef");
    if (!(ref in ctx)) continue;
    let v = num(tag, text(m[2] || ""));
    if (v === null) continue;
    // some filing software marks staff numbers "divide by 100": 2 people would read as 0.02. Take the number as printed (23 Dec 2026)
    if (XPAT.employees.test(name) && Number(attr(tag, "scale") || 0) < 0) v *= 10 ** -Number(attr(tag, "scale")), v = Math.round(v * 100) / 100;
    const [d, dims, isInst] = ctx[ref];
    const xk = Object.keys(XPAT).find(k => XPAT[k].test(name));   // v5: facts the balance sheet reader ignores (read_extra)
    if (xk) { const k = xk + "|" + d, old = xv[k]; if (!old || (old[1] && !dims)) xv[k] = [v, dims]; }
    const u = units[attr(tag, "unitRef")] || ""; if (/^ISO4217:/.test(u)) cur[u.slice(8)] = (cur[u.slice(8)] || 0) + 1;
    const comp = dims.includes("ShareCapital") && !dims.includes("Premium") ? "cap" : dims.includes("SharePremium") ? "prem"
      : /RetainedEarningsAccumulatedLosses|ProfitLossAccountReserve/.test(dims) ? "res" : null;
    if (isInst && name === "Equity" && comp) { eqbal[d] ||= {}; if (!(comp in eqbal[d])) eqbal[d][comp] = v; }
    if (!isInst && /IssueOfEquityInstruments|IssueOfShares|IncreaseDecreaseThroughIssueOfShares/.test(name) && !/Number|Cost/.test(name)) {
      const k = !dims ? d : comp ? d + "|" + comp : null;
      if (k && !(k in issued)) issued[k] = v;
    }
    let key = name;
    if (dims && name === "Equity" && /RetainedEarningsAccumulatedLosses|ProfitLossAccountReserve/.test(dims)) key = "Reserve|Equity"; else if (dims) {
      const one = dims.trim(), fiCur = /^(\w+:)?CurrentFinancialInstruments$/.test(one), fiNon = /^(\w+:)?Non-currentFinancialInstruments$/.test(one);   // v5: current / non-current marking
      if (name === "Debtors" && fiCur) key = "Debtors|Current";
      else if (!(name.includes("Creditors") || dims.includes("Creditor"))) continue;
      else if (/WithinOneYear|AmountsFallingDueWithinOneYear/.test(dims) || fiCur) key = name + "|WithinOneYear";
      else if (/AfterOneYear|AfterMoreThanOneYear/.test(dims) || fiNon) key = name + "|AfterOneYear";
      else continue;
    }
    facts[d] ||= {};
    if (!(key in facts[d])) facts[d][key] = v;
  }
  Object.defineProperty(facts, "_eq", { value: { eqbal, issued }, enumerable: false });
  const words = doc.replace(/<[^>]*>/g, " ").replace(/&nbsp;|&#160;|&#xa0;/gi, " ").replace(/&amp;/g, "&").toLowerCase().replace(/\s+/g, " ");
  // gc_heading and gc_mu are model inputs and stay exactly as trained, although gc_mu also fires on the standard clean sentence
  // ("we have not identified any material uncertainties..."). gc_section is the one to show people.
  Object.defineProperty(facts, "_x", { value: { vals: Object.fromEntries(Object.entries(xv).map(([k, x]) => [k, x[0]])),
    gc_heading: words.includes("material uncertainty related to going concern") ? 1 : 0,
    gc_section: GC_NAME.test(words) ? gcSection(doc) : 0,
    gc_mu: /material uncertaint/.test(words) && words.includes("going concern") && !/(not identified|no|not aware of any) material uncertaint/.test(words) ? 1 : 0 }, enumerable: false });
  const periods = Object.values(ctx).filter(c => !c[2] && c[3] && !c[1]).map(c => [c[0], c[3]]);
  Object.defineProperty(facts, "_meta", { value: { currency: Object.keys(cur).sort((a, b) => cur[b] - cur[a])[0] || null, group, periods }, enumerable: false });
  return facts;
}
// Do the accounts have a section headed "Material uncertainty related to going concern", as auditors must add when there is real
// doubt? 1 only when those words stand alone as a heading (or run straight into "We draw attention"), not when a sentence mentions them.
const GC_NAME = /material uncertaint(?:y|ies) (?:related|relating|in relation) to (?:the )?going concern/i;
const GC_LINE = new RegExp(`^(?:\\(?[\\da-z]{1,3}[.)]\\s*)*${GC_NAME.source}\\s*[:.]?$`, "i");
const GC_RUN_IN = /(?:Material uncertaint(?:y|ies) (?:related|relating|in relation) to (?:the )?going concern|MATERIAL UNCERTAINT(?:Y|IES) (?:RELATED|RELATING|IN RELATION) TO (?:THE )?GOING CONCERN)\s*[:.\u2013-]?\s*We draw (?:your )?attention/;
function gcSection(doc) {
  const lines = doc.replace(/<(?:style|script)\b[\s\S]*?<\/(?:style|script)>/gi, " ").replace(/<\/?(?:p|div|h[1-6]|br|hr|li|ul|ol|t[dhr]|table|tbody|section|article|body)\b[^>]*>/gi, "\u0001").replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;|&#160;|&#xa0;/gi, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ").split("\u0001").map(s => s.trim()).filter(Boolean);
  // a heading followed by a denial ("no material uncertainties have been identified") is not a warning
  const denied = s => /\b(?:not|no|nothing)\b[^.]{0,60}(?:material uncertaint|to report)/i.test(s) && !/draw (?:your )?attention|material uncertainty exists/i.test(s);
  for (let i = 0; i < lines.length; i++) {
    if (!/^\W*(?:[\da-z]{1,3}[.)]\W*)*material/i.test(lines[i])) continue;
    for (const n of [1, 2]) {   // a long heading can be split over two lines
      if (!GC_LINE.test(lines.slice(i, i + n).join(" "))) continue;
      const before = lines[i - 1] || "", after = lines.slice(i + n, i + n + 8).join(" ").slice(0, 600);
      // a line of a PDF-like layout can hold these words mid-sentence: "...described in the / Material uncertainty... / section of"
      if (/(?:\b(?:the|in|our|to|see|and|of|titled|headed|entitled|or|a|any|no)|[,(\u201c\u2018"'])$/i.test(before) || /^[a-z,;)\u201d]/.test(after) || denied(after)) continue;
      return 1;
    }
  }
  return GC_RUN_IN.test(lines.join(" ")) ? 1 : 0;
}
// v5: facts read for the new inputs, the same patterns as PAT in v5/phase1_inputs.py (first match wins, in this order)
const XPAT = { employees: /^(AverageNumberEmployeesDuringPeriod|AverageNumberOfEmployees|EmployeesTotal)$/,
  tax_ss: /^(TaxationSocialSecurityPayable|OtherTaxationSocialSecurityPayable|TaxationSocialSecurity|OtherTaxesSocialSecurityPayable)$/,
  dir_loans: /^(AmountsOwedToDirectors|DirectorsLoanAccounts?|LoansFromDirectors|DirectorsCurrentAccounts?|AmountsOwedToDirectorsCurrent)$/,
  turnover: /^(TurnoverRevenue|Turnover|Revenue)$/, profit: /^(ProfitLoss|ProfitLossOnOrdinaryActivitiesBeforeTax|ProfitLossBeforeTax)$/,
  op_profit: /^(OperatingProfitLoss)$/ };
const KIND = { micro: 0, small: 1, full: 2 };
const monthsBetween = (a, b) => (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + (b.getUTCMonth() - a.getUTCMonth()) + (b.getUTCDate() - a.getUTCDate()) / 30.4;
// v5: the raw material for the new inputs of one filing, as extra_for() in v5/phase1_inputs.py. Ratios that use this
// year's figures are worked out in the browser (model/engine.js), so they follow any figure the user edits.
export function v5Raw(a, accts, aa01, facts, bs) {
  const byMade = [...accts].sort((x, y) => x.madeUp - y.madeUp);
  const i = byMade.findIndex(x => +x.madeUp === +a.madeUp && +x.filed === +a.filed);
  const prev = byMade.slice(0, Math.max(i, 0)).filter(x => x.filed <= a.filed);
  const dd = x => Math.round((x.filed - x.madeUp) / 864e5);
  const delay = dd(a), pdl = prev.slice(-2).map(dd), last = prev[prev.length - 1];
  const out = { delay_days: delay, delay_prev: pdl.length ? pdl.reduce((s, x) => s + x, 0) / pdl.length : null,
    delay_trend: pdl.length ? delay - pdl[pdl.length - 1] : null, period_m: last ? monthsBetween(last.madeUp, a.madeUp) : null,
    n_prev_accts: prev.length, kind_down: last ? (KIND[a.kind] < KIND[last.kind] ? 1 : 0) : null,
    aa01_24m: aa01.filter(d => d && +a.filed - 731 * 864e5 <= +d && +d <= +a.filed).length };
  if (!facts || !bs) return out;
  const d = bs.date, x = facts._x || { vals: {} };
  const dates = Object.keys(facts).filter(Boolean).sort();
  const prior = dates.filter(t => t < d && (Date.parse(d) - Date.parse(t)) / 864e5 > 200);
  const p = prior.length ? prior[prior.length - 1] : null;
  const bp = p ? balanceSheetFrom(facts, p) : null;
  const g = (k, t) => t && (k + "|" + t) in x.vals ? x.vals[k + "|" + t] : null;
  Object.assign(out, { prior: bp ? { fixed: bp.fixed, current: bp.current, cl: bp.credShort, debtors: bp.debtors, equity: bp.equity } : null,
    employees: g("employees", d), employees_prior: g("employees", p), tax: g("tax_ss", d), tax_prior: g("tax_ss", p),
    dir_loans: g("dir_loans", d), turnover: g("turnover", d), profit: g("profit", d) !== null ? g("profit", d) : g("op_profit", d),
    gc_heading: x.gc_heading, gc_mu: x.gc_mu, gc_section: x.gc_section, read: true });
  return out;
}
function num(tag, txt) {
  const fmt = (attr(tag, "format") || "").toLowerCase();
  let v;
  if (fmt.includes("zero") || fmt.includes("nil") || ["-", "", "nil"].includes(txt)) v = 0;
  else {
    let t = txt.replace(/[^\d.,]/g, "");
    t = fmt.includes("numcommadecimal") ? t.replace(/\./g, "").replace(",", ".") : t.replace(/,/g, "");
    v = t ? Number(t) : 0;
    if (Number.isNaN(v)) return null;
  }
  v *= 10 ** Number(attr(tag, "scale") || 0);
  return attr(tag, "sign") === "-" ? -v : v;
}
const ALIASES = {
  fixed: ["FixedAssets", "NoncurrentAssets"],
  current: ["CurrentAssets"],
  stocks: ["Stocks", "TotalInventories", "Inventories", "StocksInventory"],
  debtors: ["Debtors", "TradeDebtorsTradeReceivables", "Debtors|Current"],
  cash: ["CashBankOnHand", "CashBankInHand", "CashAtBankAndInHand", "CashCashEquivalents"],
  cl: ["Creditors|WithinOneYear", "CreditorsDueWithinOneYear", "CreditorsAmountsFallingDueWithinOneYear"],
  cd: ["Creditors|AfterOneYear", "CreditorsDueAfterOneYear", "CreditorsAmountsFallingDueAfterMoreThanOneYear"],
  prov: ["ProvisionsForLiabilitiesBalanceSheetSubtotal", "ProvisionsForLiabilitiesCharges", "ProvisionsForLiabilities", "TaxationIncludingDeferredTaxationBalanceSheetSubtotal"],
  equity: ["Equity", "ShareholderFunds", "NetAssetsLiabilities", "NetAssetsLiabilitiesIncludingPensionAssetLiability"],
  reserve: ["RetainedEarningsAccumulatedLosses", "ProfitLossAccountReserve", "ProfitLossAccount", "Reserve|Equity"],
  nca: ["NetCurrentAssetsLiabilities"],
  talcl: ["TotalAssetsLessCurrentLiabilities"],
};
// The same reading steps as the model (v4/runway_v4.py: balance_sheet and tidy), except that the website never forces a
// balance: figures that still don't add up are shown as they are, and the page flags them.
const EXTRA_CL = ["AccrualsDeferredIncome", "AccrualsAndDeferredIncome", "AccruedLiabilitiesDeferredIncome"];
const EXTRA_LT = ["NetDefinedBenefitPensionLiability", "PensionLiabilitiesNet", "DefinedBenefitPensionLiability", "NoncontrollingInterests", "MinorityInterests"];
const FIXED_PARTS = ["PropertyPlantEquipment", "IntangibleAssets", "InvestmentsFixedAssets", "InvestmentProperty", "HeritageAssets"];
const SEP_ASSETS = ["PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal"];
const SEP_UNPAID = ["CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset"];
const SEP_LIABS = ["AccruedLiabilitiesNotExpressedWithinCreditorsSubtotal", "AccrualsDeferredIncomeNotExpressedWithinCreditorsSubtotal"];
const CAP_ALIASES = ["CalledUpShareCapital", "ShareCapital", "CalledUpShareCapitalPaid", "ShareCapitalIssuedFullyPaid"];
const PREM_ALIASES = ["SharePremium", "SharePremiumAccount", "SharePremiumReserve"];
const pick = (f, k) => { for (const a of (typeof k === "string" ? ALIASES[k] : k)) if (a in f) return f[a]; return null; };
const some = (f, names) => names.some(n => n in f) ? names.reduce((a, n) => a + (n in f ? f[n] : 0), 0) : null;
function tidy(bs, f) {
  if (bs.fixed === null && some(f, FIXED_PARTS) !== null) bs.fixed = some(f, FIXED_PARTS);
  const sa = some(f, SEP_ASSETS), sl = some(f, SEP_LIABS), su = some(f, SEP_UNPAID);
  if (bs.prov !== null && bs.prov < 0) bs.prov = -bs.prov;
  if (sa && bs.current !== null) bs.current += sa;
  if (sl) bs.prov = (bs.prov || 0) + Math.abs(sl);
  if (su && bs.fixed !== null) bs.fixed += su;
  // negative totals filed without their minus sign: flip only when the flipped value makes the arithmetic work
  const size = Math.abs(bs.fixed || 0) + Math.abs(bs.current || 0) + Math.abs(bs.cl || 0);
  const tol = Math.max(1000, size * 0.01), close = (a, b) => Math.abs(a - b) <= tol;
  const c = bs.current, l = bs.cl, x = bs.fixed, t = bs.talcl; let n = bs.nca;
  if (c !== null && l !== null && n !== null && !close(c - l, n) && close(c - l, -n)) bs.nca = n = -n;
  if (x !== null && n !== null && t !== null && !close(x + n, t) && close(x + n, -t)) bs.talcl = -t;
  else if (x === null && n !== null && t !== null && !close(t, n) && close(t, -n)) bs.talcl = -t;
}
function fixEquitySign(bs) {
  if (bs.equity === null || bs.cl === null || bs.current === null) return;
  const ta = (bs.fixed || 0) + bs.current, implied = ta - bs.cl - (bs.cd || 0) - (bs.prov || 0), tol = Math.max(1000, Math.abs(ta) * 0.01);
  if (Math.abs(implied - bs.equity) > tol && Math.abs(implied + bs.equity) <= tol) bs.equity = -bs.equity;
}
// v5: current assets from stocks + debtors + cash + current investments when only the parts are tagged (current_from_parts)
function currentFromParts(f, bs) {
  const parts = [bs.stocks, bs.debtors, pick(f, "cash"), f.CurrentAssetInvestments ?? null];
  return parts[1] !== null || parts[2] !== null ? parts.reduce((a, x) => a + (x ?? 0), 0) : null;
}
// v5 (figures check, Dec 2026): a loss reserve filed without its minus sign; same as fix_reserve_sign in the model's reader
function fixReserveSign(bs, f, eq) {
  const r = bs.reserve, e = bs.equity, cap = pick(f, CAP_ALIASES) ?? eq.cap ?? null;
  if (r === null || e === null || cap === null || r <= 0) return;
  const prem = pick(f, PREM_ALIASES) ?? eq.prem ?? 0, rest = e - cap - prem;
  const tol = Math.max(2, 0.005 * Math.max(Math.abs(e), Math.abs(r), Math.abs(cap)));
  if (Math.abs(rest + r) <= tol && Math.abs(rest - r) > tol) bs.reserve = -r;
}
// v5: micro-entity accruals shown as their own line join provisions when they are exactly what is missing (separate_accruals)
function separateAccruals(bs, f, gap, ok) {
  const a = pick(f, EXTRA_CL);
  if (a && !ok(gap()) && bs.cd !== null && bs.talcl !== null && bs.equity !== null) {
    const g = bs.talcl - bs.cd - (bs.prov || 0) - bs.equity;
    if (Math.abs(g - Math.abs(a)) <= Math.max(2, 0.005 * Math.abs(a))) bs.prov = (bs.prov || 0) + Math.abs(a);
  }
}
export function balanceSheetFrom(facts, madeUp) {
  if (!facts) return null;
  const dates = Object.keys(facts).filter(Boolean).sort();
  // only accept figures dated at this accounts' balance sheet date (within a week), never another period's
  const near = dates.filter(x => Math.abs(new Date(x) - new Date(madeUp)) <= 7 * 864e5); const d = madeUp in facts ? madeUp : near[near.length - 1];
  if (!d) return null;
  const f = facts[d], prior = dates.filter(x => new Date(d) - new Date(x) > 200 * 864e5), pf = prior.length ? facts[prior[prior.length - 1]] : {};
  const bs = Object.fromEntries(Object.keys(ALIASES).map(k => [k, pick(f, k)]));
  bs.cash_prior = pick(pf, "cash");
  tidy(bs, f);
  if (bs.current === null && bs.nca !== null && bs.cl !== null) bs.current = bs.nca + bs.cl;
  if (bs.current === null && bs.nca === null) bs.current = currentFromParts(f, bs);   // v5: no current-assets total tagged
  if (bs.cl === null && bs.current !== null && bs.nca !== null) bs.cl = bs.current - bs.nca;
  if (bs.fixed === null && bs.talcl !== null && bs.nca !== null) bs.fixed = bs.talcl - bs.nca;
  if (bs.fixed === null && bs.current !== null) bs.fixed = 0;
  if (bs.cd === null && bs.talcl !== null && bs.equity !== null) bs.cd = Math.max(bs.talcl - bs.equity - (bs.prov || 0), 0);
  if (bs.current === null) return null;
  fixEquitySign(bs); fixReserveSign(bs, f, ((facts._eq || {}).eqbal || {})[d] || {});
  const ta = (bs.fixed || 0) + bs.current, tol = Math.max(1000, Math.abs(ta) * 0.01);
  const gap = () => bs.equity === null || bs.cl === null ? null : ta - bs.cl - (bs.cd || 0) - (bs.prov || 0) - bs.equity;
  const ok = g => g !== null && Math.abs(g) <= tol;
  separateAccruals(bs, f, gap, ok);   // a micro-entity accruals line is read as written, so it counts as balancing as read
  const balancedAsRead = ok(gap());
  if (!ok(gap())) { if (bs.nca !== null) bs.cl = bs.current - bs.nca; else if (pick(f, EXTRA_CL) !== null) bs.cl = (bs.cl || 0) + pick(f, EXTRA_CL); }
  if (!ok(gap()) && bs.talcl !== null && bs.equity !== null) bs.cd = Math.max(bs.talcl - bs.equity - (bs.prov || 0), 0);
  if (!ok(gap()) && pick(f, EXTRA_LT) !== null) bs.prov = (bs.prov || 0) + pick(f, EXTRA_LT);
  // new equity raised in the year (as balance_sheet() in the model): shares issued as tagged, else the rise in share capital
  // plus premium, else the rise in equity not explained by the rise in retained earnings
  const { eqbal = {}, issued = {} } = facts._eq || {};
  let raised = d in issued ? issued[d] : null;
  if (raised === null && (d + "|cap") in issued) raised = (issued[d + "|cap"] || 0) + (issued[d + "|prem"] || 0);
  if (raised === null && prior.length) {
    const p = prior[prior.length - 1], eb = k => eqbal[k] || {};
    const capC = pick(f, CAP_ALIASES) ?? eb(d).cap ?? null, capP = pick(pf, CAP_ALIASES) ?? eb(p).cap ?? null;
    const prC = pick(f, PREM_ALIASES) ?? eb(d).prem ?? null, prP = pick(pf, PREM_ALIASES) ?? eb(p).prem ?? null;
    if (capC !== null && capP !== null) raised = (capC + (prC || 0)) - (capP + (prP || 0));
    else if (bs.equity !== null && pick(pf, "equity") !== null && bs.reserve !== null && pick(pf, "reserve") !== null)
      raised = (bs.equity - pick(pf, "equity")) - (bs.reserve - pick(pf, "reserve"));
  }
  return { date: d, fixed: bs.fixed, current: bs.current, stocks: bs.stocks, debtors: bs.debtors, cash: bs.cash,
           credShort: bs.cl, credLong: bs.cd, provisions: bs.prov, equity: bs.equity, reserve: bs.reserve, cashPrior: bs.cash_prior,
           raised, balanced: ok(gap()), balancedAsRead, ...metaFor(facts, d) };
}
// currency of most money facts, the accounting period ending at the balance sheet date (months), and group figures
function metaFor(facts, d) {
  const m = facts._meta || {}, ends = (m.periods || []).filter(([e]) => Math.abs(new Date(e) - new Date(d)) <= 7 * 864e5);
  const months = ends.length ? Math.max(...ends.map(([e, s]) => (new Date(e) - new Date(s)) / (30.44 * 864e5))) : null;
  return { currency: m.currency || null, periodMonths: months === null ? null : Math.round(months * 10) / 10, group: !!m.group };
}

// ---------------------------------------------------------------------------------------------- name search
export async function searchCompanies(q, start, key) {
  const r = await ch(`/search/companies?q=${encodeURIComponent(q)}&items_per_page=20&start_index=${start}`, key);
  if (!r.ok) throw new Error("search " + r.status);
  const d = await r.json();
  // registered societies and the like (IP03778R) have numbers a lookup can't open, so they are left out of the list
  const items = (d.items || []).filter(it => normalise(it.company_number)).map(it => ({ number: it.company_number, name: it.title, status: it.company_status, created: it.date_of_creation || null, address: it.address_snippet || "" }));
  return { items, more: start + (d.items || []).length < Math.min(d.total_results || 0, 220) };
}

// ---------------------------------------------------------------------------------------------- website or LinkedIn link
// UK companies must print their registered number on their website (Companies (Trading Disclosures) Regulations 2008), so
// /resolve reads the home page, and if the number isn't there, the contact, about, privacy and terms pages, and looks for
// a company number next to words like "Company number" or "Registered in England". A number is only returned once
// Companies House confirms it exists. LinkedIn is never fetched: its company page address is turned into words for the
// name search. Safety: http and https only, standard ports only, no IP addresses or local names, at most 3 redirects
// (each one checked again), 8 seconds and 1 MB per page. (Cloudflare Workers can't reach private networks anyway.)
const RESOLVE_MAX_BYTES = 1024 * 1024, RESOLVE_TIMEOUT = 8000, RESOLVE_MAX_REDIRECTS = 3;
const RESOLVE_PAGES = ["contact", "about", "privacy", "terms"];
const RESOLVE_UA = "RunwayCheck/1.0 (+https://runwaycheck.co.uk/status.html)";
export function resolveKey(target) {
  const u = safeUrl(target);
  return u ? (u.hostname.replace(/^www\./, "") + u.pathname.replace(/\/+$/, "")).toLowerCase() : String(target).toLowerCase().slice(0, 200);
}
function linkedInSlug(u) {
  if (!/(^|\.)linkedin\.com$/i.test(u.hostname)) return null;
  const m = u.pathname.match(/^\/company\/([^/?#]+)/i);
  return m ? m[1] : "";
}
export function slugWords(slug) {
  let t = slug; try { t = decodeURIComponent(slug); } catch (e) {}
  const words = t.toLowerCase().replace(/[^a-z0-9&]+/g, " ").trim().split(/\s+/).filter(Boolean);
  while (words.length > 1 && /^\d+$/.test(words[words.length - 1])) words.pop();   // LinkedIn sometimes adds a number to a slug
  return words.join(" ").slice(0, 80);
}
// A web address RunwayCheck may fetch, or null
export function safeUrl(text) {
  let s = String(text || "").trim();
  if (!s || /\s/.test(s)) return null;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(s)) s = "https://" + s;
  let u; try { u = new URL(s); } catch (e) { return null; }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  if (u.username || u.password || u.port) return null;   // URL() drops a port that is the default (80, 443)
  const h = u.hostname.toLowerCase();
  if (!h.includes(".") || h.startsWith("[") || /^[\d.]+$/.test(h)) return null;   // no bare names, IPv6 or IPv4 addresses
  if (/(^|\.)(localhost|local|internal|intranet|lan|home|corp|localdomain|home\.arpa|in-addr\.arpa|ip6\.arpa|test|invalid|example)$/.test(h)) return null;
  u.hash = "";
  return u;
}
async function readCapped(res, max) {
  const len = Number(res.headers.get("Content-Length") || 0);
  if (len > max) { try { if (res.body) await res.body.cancel(); } catch (e) {} return { text: "", tooBig: true }; }
  if (!res.body) return { text: "", tooBig: false };
  const reader = res.body.getReader(), parts = []; let total = 0, tooBig = false;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const room = max - total;
    if (value.byteLength > room) { parts.push(value.slice(0, room)); total = max; tooBig = true; try { await reader.cancel(); } catch (e) {} break; }
    parts.push(value); total += value.byteLength;
  }
  const all = new Uint8Array(total); let o = 0; for (const p of parts) { all.set(p, o); o += p.byteLength; }
  return { text: new TextDecoder("utf-8").decode(all), tooBig };
}
// One page: follows up to 3 redirects, each to an address that passes safeUrl. Returns { url, html } or { error }.
async function fetchPage(start, timeoutMs) {
  let u = start;
  const ac = new AbortController(), timer = setTimeout(() => ac.abort(), timeoutMs), signal = ac.signal;
  try {
    for (let hop = 0; hop <= RESOLVE_MAX_REDIRECTS; hop++) {
      const r = await fetch(u.toString(), { redirect: "manual", signal, headers: { "User-Agent": RESOLVE_UA, Accept: "text/html,application/xhtml+xml" } });
      if (r.status >= 300 && r.status < 400) {
        const loc = r.headers.get("Location");
        try { if (r.body) await r.body.cancel(); } catch (e) {}
        if (!loc || hop === RESOLVE_MAX_REDIRECTS) return { error: "redirects" };
        const next = safeUrl(new URL(loc, u).toString());
        if (!next) return { error: "refused" };
        u = next; continue;
      }
      if (!r.ok) { try { if (r.body) await r.body.cancel(); } catch (e) {} return { error: "status " + r.status, status: r.status }; }
      const type = (r.headers.get("Content-Type") || "text/html").toLowerCase();
      if (!/text\/html|application\/xhtml|text\/plain/.test(type)) { try { if (r.body) await r.body.cancel(); } catch (e) {} return { error: "not a page" }; }
      const { text, tooBig } = await readCapped(r, RESOLVE_MAX_BYTES);
      return { url: u, html: text, tooBig };
    }
  } catch (e) { return { error: signal.aborted ? "timeout" : "network" }; }
  finally { clearTimeout(timer); }
  return { error: "redirects" };
}
export function pageText(html) {
  return String(html || "").replace(/<(script|style|template|svg)\b[\s\S]*?<\/\1\s*>/gi, " ").replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<br\s*\/?>|<\/(p|div|li|td|tr|h\d|footer|section|span)>/gi, " | ").replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;|&#160;|&#xa0;/gi, " ").replace(/&amp;/gi, "&").replace(/&#8203;|&#x200b;|\u200b/gi, "")
    .replace(/&#(\d+);/g, (m, n) => String.fromCharCode(+n)).replace(/&#x([0-9a-f]+);/gi, (m, n) => String.fromCharCode(parseInt(n, 16)))
    .replace(/\s+/g, " ");
}
// Company numbers printed next to the words companies use for them, in the order they appear on the page
const NUMBER_WORDS = /\b(?:company\s*(?:registration\s*)?(?:number|no\b\.?|num\b\.?|reg(?:istration)?\b\.?\s*(?:no\b\.?|number)?)|registered\s+(?:in|at)\s+(?:england|scotland|wales|northern\s+ireland|the\s+uk|the\s+united\s+kingdom)|registered\s+(?:company\s+)?(?:number|no\b\.?)|registration\s+(?:number|no\b\.?)|reg\.?\s*(?:no\b\.?|number)|crn\b)/gi;
export function findNumbers(text) {
  const out = [];
  for (const m of text.matchAll(NUMBER_WORDS)) {
    const after = text.slice(m.index + m[0].length, m.index + m[0].length + 90);
    const hit = after.match(/(?<![A-Za-z0-9])((?:SC|NI|OC|SO|NC|R0)\s?\d{6}|\d{8})(?![A-Za-z0-9])/i)
      || (() => { const k = after.match(/^[\s:.#,\-\u2013|()a-z]{0,25}?(?<!\d)(\d{6,7})(?!\d)/i); return k ? [k[0], k[1]] : null; })();   // large companies often drop the leading zeros (M&S: 214436)
    if (!hit) continue;
    const n = normalise(hit[1].replace(/\s/g, ""));
    if (n && !out.includes(n)) out.push(n);
  }
  return out;
}
function sameSiteLinks(html, base) {
  const links = [];
  for (const m of String(html || "").matchAll(/<a\b[^>]*\bhref\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))/gi)) {
    const href = m[2] ?? m[3] ?? m[4];
    try { const u = new URL(href, base); if (u.hostname === base.hostname && /^https?:$/.test(u.protocol)) links.push(u); } catch (e) {}
  }
  return links;
}
// The words in a website's address that name the business: acme.example.co.uk -> ["acme", "example"]
export function siteWords(u) {
  const parts = u.hostname.toLowerCase().split(".").filter(x => x && x !== "www");
  const tld = new Set(["uk", "co", "org", "com", "net", "ltd", "plc", "me", "io", "ai", "app", "dev", "biz", "info", "eu", "gb", "scot", "wales", "london", "shop", "store", "online", "tech", "digital", "agency", "studio"]);
  while (parts.length > 1 && tld.has(parts[parts.length - 1])) parts.pop();
  return parts.filter(x => !tld.has(x) && !["shop", "store", "uk", "en", "m", "app"].includes(x)).map(x => x.replace(/[^a-z0-9]/g, "")).filter(x => x.length >= 3);
}
// Does a company's name match the website? "MARKS AND SPENCER P.L.C." matches marksandspencer.com; "ACME WIDGETS LTD" matches acme.example.co.uk
export function nameMatchesSite(name, labels) {
  if (!name || !labels.length) return false;
  const words = name.toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9 ]/g, " ").split(/\s+/)
    .filter(w => w && !["limited", "ltd", "plc", "llp", "the", "uk", "group", "holdings", "company", "co", "services", "trading"].includes(w));
  if (!words.length) return false;
  const compact = words.join(""), first = words[0];
  return labels.some(l => compact.includes(l) || l.includes(compact) || (first.length >= 3 && l.startsWith(first)) || (l.length >= 4 && words.some(w => w.length >= 4 && (l.includes(w) || w.includes(l)))));
}
export async function resolve(target, key, opts = {}) {
  const timeoutMs = opts.timeoutMs || RESOLVE_TIMEOUT;
  const u = safeUrl(target);
  if (!u) return { status: 400, body: { error: "RunwayCheck can only read a company's public website (like example.co.uk) or its LinkedIn page." } };
  const slug = linkedInSlug(u);
  if (slug !== null) {
    const q = slug ? slugWords(slug) : "";
    if (q.length < 2) return { status: 400, body: { error: "Paste the company's LinkedIn page (linkedin.com/company/...), or search by its name." } };
    try {
      const d = await searchCompanies(q, 0, key);
      return { status: 200, body: { from: "linkedin", query: q, choices: d.items, more: d.more } };
    } catch (e) { return { status: 502, body: { error: "Companies House didn't answer. Try again in a minute." } }; }
  }
  const tried = [];
  // A site often shows other companies' numbers too (a charity partner, a payment provider). Each number found is checked at
  // Companies House; one whose name matches the website's address is the answer. If none matches, the first real company is
  // returned with mismatch: true, so the page can warn that it may be a different company.
  const labels = siteWords(u);
  const seen = new Set(), candidates = [];
  const confirm = async nums => {
    for (const n of nums.filter(x => !seen.has(x)).slice(0, 3)) {
      seen.add(n);
      const r = await ch(`/company/${n}`, key);
      if (r.status === 404) continue;
      if (!r.ok) throw new Error("profile " + r.status);
      const p = await r.json();
      const c = { number: n, name: p.company_name || null, status: p.company_status || null };
      if (nameMatchesSite(c.name, labels)) return c;
      if (candidates.length < 3) candidates.push(c);
    }
    return null;
  };
  try {
    const home = await fetchPage(u, timeoutMs);
    if (home.error) {
      const why = home.error === "refused" ? "The website sent RunwayCheck to an address it won't open." : home.error === "timeout" ? "The website took too long to answer."
        : "RunwayCheck couldn't open that website.";
      return { status: 502, body: { error: `${why} Search by the company's name instead.` } };
    }
    tried.push(home.url.toString());
    let found = await confirm(findNumbers(pageText(home.html)));
    if (found) return { status: 200, body: { ...found, found_on: home.url.toString() } };
    let firstOn = candidates.length ? home.url.toString() : null;
    // the contact, about, privacy and terms pages: the site's own links to them if it has any, else the usual addresses
    const links = sameSiteLinks(home.html, home.url);
    const pages = RESOLVE_PAGES.map(w => links.find(l => new RegExp(`^/${w}`, "i").test(l.pathname)) || new URL(`/${w}`, home.url))
      .map(l => safeUrl(l.toString())).filter((l, k, all) => l && l.toString() !== home.url.toString() && all.findIndex(x => x && x.toString() === l.toString()) === k);
    const got = await Promise.all(pages.map(p => fetchPage(p, timeoutMs)));
    for (const g of got) {
      if (g.error) continue;
      tried.push(g.url.toString());
      found = await confirm(findNumbers(pageText(g.html)));
      if (found) return { status: 200, body: { ...found, found_on: g.url.toString() } };
      if (!firstOn && candidates.length) firstOn = g.url.toString();
    }
    if (candidates.length) return { status: 200, body: { ...candidates[0], found_on: firstOn, mismatch: true } };
  } catch (e) { return { status: 502, body: { error: "Companies House didn't answer. Try again in a minute." } }; }
  return { status: 404, body: { error: "RunwayCheck couldn't find a company number on that website. Search by the company's name instead.", site: u.hostname } };
}

// ---------------------------------------------------------------------------------------------- usage log
// Wraps the app: the answer goes back first, then one row is written to Supabase in the background.
// No IP addresses or cookies are stored. `visitor` is a keyed hash of IP + browser + today's date, so it counts
// unique visitors per day but can't be traced back to anyone or linked across days.
export default {
  async fetch(request, env, ctx) {
    const res = await app.fetch(request, env, ctx);
    if (env.SUPABASE_URL && env.SUPABASE_KEY && request.method === "GET") ctx.waitUntil(logRequest(request, res.clone(), env).catch(() => {}));
    return res;
  },
};
async function logRequest(request, res, env) {
  const url = new URL(request.url), path = url.pathname;
  if (path !== "/lookup" && path !== "/search" && path !== "/resolve" && path !== "/visit") return;
  if (!ALLOWED_ORIGINS.includes(request.headers.get("Origin") || "")) return;   // only real visits from the site
  if (path === "/visit") return logVisit(request, url, env);
  if (url.searchParams.get("job") === "prospective") return;   // the daily prospective log's checks (prospective/), not visitors
  // the daily alert job (signed-in users' saved companies) sends this header; browsers can't, as the CORS answer doesn't allow it
  if (request.headers.get("X-Runway-Job") === "alerts") return;
  let body = {};
  try { body = await res.json(); } catch (e) {}
  const isLookup = path === "/lookup", isResolve = path === "/resolve";
  // for a pasted link, only the site's address is kept (no page path or query string), or the LinkedIn company name
  let linkQuery = null;
  if (isResolve) { const t = safeUrl(url.searchParams.get("url") || ""); linkQuery = t ? (linkedInSlug(t) !== null ? "linkedin: " + slugWords(linkedInSlug(t) || "") : t.hostname) : "(not a web address)"; }
  const day = new Date().toISOString().slice(0, 10);
  const visitor = await hmac(env.SUPABASE_KEY, day + "|" + (request.headers.get("CF-Connecting-IP") || "") + "|" + (request.headers.get("User-Agent") || ""));
  const row = {
    kind: isLookup ? (url.searchParams.get("history") === "0" ? "batch" : "lookup") : isResolve ? "resolve" : "search",
    company_number: isLookup ? normalise(url.searchParams.get("company")) : isResolve ? (body.number || null) : null,
    query: isLookup ? null : isResolve ? linkQuery.slice(0, 80) : (url.searchParams.get("q") || "").trim().slice(0, 80),
    status: res.status,
    company_name: (body.company && body.company.name) || null,
    company_status: (body.company && body.company.status) || null,
    accounts_made_up: (body.filing && body.filing.madeUp) || null,
    read_accounts: isLookup && res.status === 200 ? !!body.balanceSheet : null,
    results: Array.isArray(body.items) ? body.items.length : Array.isArray(body.choices) ? body.choices.length : null,
    error: body.error || null,
    visitor,
    country: (request.cf && request.cf.country) || null,
  };
  const key = env.SUPABASE_KEY;
  const headers = { apikey: key, "Content-Type": "application/json", Prefer: "return=minimal" };
  if (!key.startsWith("sb_")) headers.Authorization = "Bearer " + key;   // older JWT-style keys also need this header
  let base = env.SUPABASE_URL.trim();
  while (base.endsWith("/")) base = base.slice(0, -1);
  const r = await fetch(base + "/rest/v1/lookups", { method: "POST", headers, body: JSON.stringify(row) });
  // until the table accepts kind 'resolve' (worker/supabase.sql, last statement), log a pasted link as a search
  if (!r.ok && row.kind === "resolve") await fetch(base + "/rest/v1/lookups", { method: "POST", headers, body: JSON.stringify({ ...row, kind: "search", query: ("link: " + row.query).slice(0, 80) }) });
}
// One row per page opened: the path only, the referring site's address only, a campaign tag, the anonymous daily code, the country
async function logVisit(request, url, env) {
  const clean = (v, n, re) => { v = String(v || "").trim().slice(0, n); return v && re.test(v) ? v : null; };
  const page = clean(url.searchParams.get("p"), 80, /^\/[A-Za-z0-9._\/-]*$/);
  if (!page) return;
  const day = new Date().toISOString().slice(0, 10);
  const row = {
    page,
    referrer: clean(url.searchParams.get("r"), 80, /^[a-z0-9.-]+$/i),
    ref: clean(url.searchParams.get("ref"), 40, /^[A-Za-z0-9 ._-]+$/),
    visitor: await hmac(env.SUPABASE_KEY, day + "|" + (request.headers.get("CF-Connecting-IP") || "") + "|" + (request.headers.get("User-Agent") || "")),
    country: (request.cf && request.cf.country) || null,
  };
  const key = env.SUPABASE_KEY, headers = { apikey: key, "Content-Type": "application/json", Prefer: "return=minimal" };
  if (!key.startsWith("sb_")) headers.Authorization = "Bearer " + key;
  let base = env.SUPABASE_URL.trim();
  while (base.endsWith("/")) base = base.slice(0, -1);
  await fetch(base + "/rest/v1/page_views", { method: "POST", headers, body: JSON.stringify(row) });
}
async function hmac(secret, text) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(text)));
  return [...sig.slice(0, 8)].map(b => b.toString(16).padStart(2, "0")).join("");
}
