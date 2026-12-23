// RunwayCheck's daily alert job. Once a day it looks up every company people have saved in My companies, rates it with the same
// logic as the check page (assets/score-core.js), compares the result with what it found last time (watch_items.last_state),
// records each change in alert_events and sends each person at most one email listing their changes. On Mondays the same
// email also carries the weekly summary for people who switched it on. Run by .github/workflows/alerts.yml.
//
// What triggers an alert (the list the FAQ and privacy page promise): new accounts filed, a change of risk band, accounts
// becoming overdue, a new notice in The Gazette (or a strike-off under way), a director leaving, a new charge registered, and
// a change of Companies House status. The first check of a saved company only records where it stands: no alert.
//
// Environment:
//   SUPABASE_URL         default https://jtorhkxtvifowpegpmya.supabase.co
//   SUPABASE_SECRET_KEY  the secret key (sb_secret_...). Sent only in the apikey header: the new keys aren't JWTs, so
//                        Supabase rejects them as "Authorization: Bearer". An older JWT service_role key (eyJ...) is sent in
//                        both headers, as the Worker does.
//   RESEND_API_KEY       Resend API key, for the emails
//   WORKER_URL           default https://api.runwaycheck.co.uk
//   DRY_RUN              1/true: read and compare, write nothing and send nothing
//   ALERTS_MAX_EMAILS    most emails in one run (default 60). Resend's free plan allows 100 emails a day, shared with the
//                        sign-in link emails Supabase sends, so 40 are left for those. The rest wait for the next run.
//   ALERTS_CONCURRENCY   lookups at once (default 1, at most 4)
//   ALERTS_GAP_MS        pause after a lookup that had to ask Companies House (default 8000); after one the lookup service
//                        answered from its cache the pause is ALERTS_HIT_GAP_MS (default 250)
//   ALERTS_MAX_MINUTES   stop starting new lookups after this long (default 90)
//   ALERTS_DATA_URL      optional: fetch the grants and Gazette files from here (e.g. https://runwaycheck.co.uk) instead of
//                        reading them from this checkout
//
// Companies House allows 600 requests every 5 minutes for the whole site (the check page, My companies and this job
// share one key). The job asks for lookups without history (the rating doesn't use it): one the lookup service hasn't
// cached (by anyone, with or without history, in the last day) costs about 6 of them (profile, filing history, officers,
// charges, the accounts' details and the accounts themselves; a few more for companies with over 100 filings or officers).
// With the defaults this job starts at most one such lookup every 8 seconds or so: about 7 a minute, so about 45
// Companies House requests a minute, roughly 225 in any 5 minutes (under 40% of the limit), leaving the rest for visitors.
// That is about 650 uncached companies in a 90-minute run; cached ones (looked up by someone in the last day) cost
// nothing and go much faster. Companies are checked oldest check first (never checked first), so if a run stops early
// (time limit, rate limit) the next run starts with the ones it missed. If the lookup service answers 429 the job stops.
// Logs carry counts only: never an email address, user id, note, amount or company.
// Run: node scripts/alerts/run.mjs (Node 20 or later, no packages needed).
import { createRequire } from "module";
import fs from "fs";
import path from "path";
import crypto from "crypto";
import { fileURLToPath } from "url";

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const RS = require(path.join(ROOT, "assets/score-core.js"));

export const DEFAULT_SUPABASE_URL = "https://jtorhkxtvifowpegpmya.supabase.co";
export const DEFAULT_WORKER_URL = "https://api.runwaycheck.co.uk";
export const SITE = "https://runwaycheck.co.uk";
export const FROM = "RunwayCheck <no-reply@runwaycheck.co.uk>";
export const LINKEDIN = "https://www.linkedin.com/in/lourencowang";
const DAY = 864e5;
const PENDING_DAYS = 3;          // changes not emailed yet (a failed send, the email cap) are retried for this long
const KEEP_MONTHS = 12;          // alert history older than this is deleted (privacy page promise)
export const DEFAULT_MAX_EMAILS = 60;   // Resend's free plan: 100 a day, shared with sign-in emails

const truthy = v => /^(1|true|yes)$/i.test(String(v || "").trim());
const sleepReal = ms => new Promise(r => setTimeout(r, ms));
const iso = d => d.toISOString().slice(0, 10);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pounds = v => "£" + Math.round(+v).toLocaleString("en-GB");
const bandWords = b => b === "High" ? "Higher risk" : b ? `${b} risk` : "Not rated";
const BAND_RANK = { High: 0, Medium: 1, Low: 2 };
const checkUrl = n => `${SITE}/check.html?company=${encodeURIComponent(n)}`;
const fmtDate = d => d ? RS.fmtDate(String(d).slice(0, 10)) : "";
const statusPhrase = s => { const w = String(s || "").replace(/-/g, " "); return RS.STATUS_PHRASE[w] || `is ${w}`; };
// A company Companies House no longer lists as trading normally (in liquidation, administration, dissolved and so on): its
// risk band from old accounts says little, so the weekly summary shows its status instead
const TRADING = new Set(["active", "open", "registered"]);
export const trading = s => !s || TRADING.has(String(s).toLowerCase());
const STATUS_LABEL = { liquidation: "In liquidation", administration: "In administration", receivership: "In receivership", dissolved: "Dissolved",
  "insolvency-proceedings": "Insolvency proceedings", "voluntary-arrangement": "Voluntary arrangement", "converted-closed": "Converted or closed",
  closed: "Closed", removed: "Removed from the register" };
export const statusLabel = s => { const k = String(s || "").toLowerCase().replace(/\s+/g, "-"); if (STATUS_LABEL[k]) return STATUS_LABEL[k]; const w = k.replace(/-/g, " "); return w.charAt(0).toUpperCase() + w.slice(1); };

// The order of the day's lookups: each company once, the one whose saved state is oldest first (never checked first)
export function lookupOrder(rows) {
  const when = new Map();
  for (const r of rows) {
    const t = r.last_state && r.last_state.checked_at ? Date.parse(r.last_state.checked_at) || 0 : 0;
    when.set(r.company_number, when.has(r.company_number) ? Math.min(when.get(r.company_number), t) : t);
  }
  return [...when.keys()].sort((a, b) => when.get(a) - when.get(b) || (a < b ? -1 : a > b ? 1 : 0));
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// ------------------------------------------------------------------------------------------------ the state of a company
// last_state as the shared contract describes it, plus three counts that make "a director left" and "a new charge" reliable:
// directors_left_total (directors with a leaving date), charges_total and charge_latest (charges registered, newest date).
export function stateFrom(o, d, checkedAt) {
  const P = (d && d.people) || {};
  const dirs = Array.isArray(P.directors) ? P.directors : null, ch = Array.isArray(P.charges) ? P.charges : null;
  const today = checkedAt.slice(0, 10);
  return {
    checked_at: checkedAt, name: o.name || null, band: o.rated ? o.band : null, score: o.rated ? o.score : null, model: o.rated ? o.model : null,
    rated: !!o.rated, why_not_rated: o.why_not_rated || null, sector: o.sector || null, status: o.status || null,
    made_up: o.made_up || null, filed: o.filed || null, accounts_due: o.accounts_due || null, accounts_overdue: !!o.accounts_overdue,
    gazette: Array.isArray(o.gazette) ? o.gazette : null,
    directors_active: o.directors_active ?? null, director_left: o.director_left ?? null, charges_outstanding: o.charges_outstanding ?? null,
    directors_left_total: dirs ? dirs.filter(x => x && x.off && x.off <= today).length : null,
    charges_total: ch ? ch.length : null,
    charge_latest: ch ? (ch.map(x => x && x.created).filter(Boolean).sort().pop() || null) : null,
  };
}

// Facts that Companies House sometimes fails to send (directors, charges, Gazette data) keep their last known value, so a
// gap one day never looks like a change the next.
export function carryForward(prev, now) {
  if (!prev) return now;
  const s = { ...now };
  if (s.gazette === null && Array.isArray(prev.gazette)) s.gazette = prev.gazette;
  if (s.directors_left_total === null && prev.directors_left_total != null) {
    s.directors_left_total = prev.directors_left_total; s.directors_active = prev.directors_active ?? null; s.director_left = prev.director_left ?? null;
  }
  if (s.charges_total === null && prev.charges_total != null) { s.charges_total = prev.charges_total; s.charge_latest = prev.charge_latest ?? null; }
  return s;
}

const gzKey = g => `${g.date}|${g.type}`;

// The changes between yesterday's state and today's, each with a key that says exactly what changed (so the same change is
// never recorded twice, even if the job runs again).
export function changes(prev, now, today) {
  if (!prev || !prev.checked_at) return [];
  const out = [];
  const newAccounts = !!now.filed && (!prev.filed || now.filed > prev.filed) || (!!now.made_up && !!prev.made_up && now.made_up > prev.made_up);
  if (newAccounts) {
    out.push({ kind: "new_accounts", detail: { key: `accounts:${now.made_up}:${now.filed}`, made_up: now.made_up, filed: now.filed,
      band_before: prev.rated ? prev.band : null, band_after: now.rated ? now.band : null, rated: now.rated, why_not_rated: now.why_not_rated } });
  } else if (prev.rated && now.rated && prev.band && now.band && prev.band !== now.band && prev.model === now.model) {   // a band that moved because a different model scores it now isn't news about the company
    out.push({ kind: "band_change", detail: { key: `band:${prev.band}>${now.band}:${today}`, band_before: prev.band, band_after: now.band } });
  }
  if (prev.accounts_overdue === false && now.accounts_overdue === true && !newAccounts)
    out.push({ kind: "accounts_overdue", detail: { key: `overdue:${now.accounts_due || ""}`, accounts_due: now.accounts_due } });
  if (Array.isArray(prev.gazette) && Array.isArray(now.gazette)) {
    const seen = new Set(prev.gazette.map(gzKey));
    for (const g of now.gazette) if (g && g.date && !seen.has(gzKey(g)))
      out.push({ kind: "gazette", detail: { key: `gazette:${gzKey(g)}`, date: g.date, type: g.type, severity: g.severity } });
  }
  if (prev.directors_left_total != null && now.directors_left_total != null && now.directors_left_total > prev.directors_left_total)
    out.push({ kind: "director_left", detail: { key: `directors_left:${now.directors_left_total}`, count: now.directors_left_total - prev.directors_left_total, date: now.director_left } });
  if (prev.charges_total != null && now.charges_total != null && now.charges_total > prev.charges_total)
    out.push({ kind: "new_charge", detail: { key: `charges:${now.charges_total}:${now.charge_latest || ""}`, count: now.charges_total - prev.charges_total, date: now.charge_latest } });
  if (prev.status && now.status && prev.status !== now.status)
    out.push({ kind: "status", detail: { key: `status:${prev.status}>${now.status}`, status_before: prev.status, status_after: now.status } });
  return out;
}

// ------------------------------------------------------------------------------------------------ the email
export function changeLines(ev) {
  const d = ev.detail || {};
  switch (ev.kind) {
    case "new_accounts": {
      const rated = d.rated && d.band_after;
      const was = d.band_before ? ` (was ${bandWords(d.band_before)})` : "";
      return `New accounts were filed${d.filed ? ` on ${fmtDate(d.filed)}` : ""}${d.made_up ? `, with a balance sheet date of ${fmtDate(d.made_up)}` : ""}. `
        + (rated ? `RunwayCheck now rates it ${bandWords(d.band_after)}${d.band_before && d.band_before !== d.band_after ? was : ""}.`
          : `RunwayCheck can't rate these accounts${d.why_not_rated ? `: ${String(d.why_not_rated).replace(/^(No score|Not rated): /, "").split(". ")[0].replace(/\.$/, "")}` : ""}.`);
    }
    case "band_change": {
      const worse = BAND_RANK[d.band_after] < BAND_RANK[d.band_before];
      return `Its risk band changed from ${bandWords(d.band_before)} to ${bandWords(d.band_after)}${worse ? "" : ", a lower band"}.`;
    }
    case "accounts_overdue": return `Its accounts are now overdue${d.accounts_due ? `. They were due on ${fmtDate(d.accounts_due)}` : ""}.`;
    case "gazette": return `New on the public record: ${String(d.type || "a notice").replace(/\.$/, "")}${d.date ? ` (${fmtDate(d.date)})` : ""}.`;
    case "director_left": return d.count > 1 ? `${d.count} directors left${d.date ? `, most recently on ${fmtDate(d.date)}` : ""}.` : `A director left${d.date ? ` on ${fmtDate(d.date)}` : ""}.`;
    case "new_charge": return `${d.count > 1 ? `${d.count} new charges were` : "A new charge was"} registered${d.date ? `${d.count > 1 ? ", the latest" : ""} on ${fmtDate(d.date)}` : ""}. A charge means a lender has taken security over the company's assets.`;
    case "status": return `Companies House now says it ${statusPhrase(d.status_after)} (it was listed as ${String(d.status_before).replace(/-/g, " ")}).`;
    default: return "Something changed in its public record.";
  }
}

const RANKING = "The risk band is a ranking of how much a company's filings look like those of companies that failed within a year. It is not a prediction that any company will fail. Alerts can be late, miss something or be wrong, so check Companies House and The Gazette before you act.";
const WRONG = `Think something here is wrong? Message us on LinkedIn: ${LINKEDIN}`;

// user: { token }, groups: [{ number, name, lines: [text] }],
// digest: null | { rows: [{ number, name, band, status, checked }], higher, medium, closing } (status set only when the company
// is in liquidation, administration, dissolved or similar; then it is shown instead of the band)
export function buildEmail({ token, groups, digest, workerUrl }) {
  const unsub = `${SITE}/unsubscribe.html?t=${encodeURIComponent(token)}`;
  const oneClick = `${(workerUrl || DEFAULT_WORKER_URL).replace(/\/+$/, "")}/unsubscribe?t=${encodeURIComponent(token)}`;
  const n = groups.length;
  const subject = n === 1 ? `RunwayCheck: a change at ${groups[0].name}` : n > 1 ? `RunwayCheck: changes at ${n} of your companies`
    : "RunwayCheck: your weekly summary";
  const T = [], H = [];
  const P = (t, style = "") => { T.push(t, ""); H.push(`<p style="margin:0 0 16px;${style}">${esc(t)}</p>`); };
  T.push("Hello,", ""); H.push(`<p style="margin:0 0 16px">Hello,</p>`);
  if (n) {
    P(n === 1 ? "RunwayCheck's daily check found a change at a company you've saved." : `RunwayCheck's daily check found changes at ${n} of the companies you've saved.`);
    for (const g of groups) {
      T.push(`${g.name} (${g.number})`, ...g.lines.map(l => `- ${l}`), `Full result: ${checkUrl(g.number)}`, "");
      H.push(`<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #262626;border-radius:14px;background:#0e0e0e;margin:0 0 14px"><tr><td style="padding:18px 20px">`
        + `<p style="margin:0 0 8px;font-size:17px;font-weight:600;color:#f5f5f2">${esc(g.name)} <span style="font-weight:400;color:#adada7">${esc(g.number)}</span></p>`
        + `<ul style="margin:0 0 10px;padding-left:20px">${g.lines.map(l => `<li style="margin:4px 0;color:#d6d6d1">${esc(l)}</li>`).join("")}</ul>`
        + `<a href="${esc(checkUrl(g.number))}" style="color:#f5f5f2;text-decoration:underline">See the full result</a></td></tr></table>`);
    }
  }
  if (digest) {
    T.push("Your weekly summary", ""); H.push(`<h2 style="margin:24px 0 10px;font-size:20px;font-weight:500;color:#f5f5f2">Your weekly summary</h2>`);
    const count = b => digest.rows.filter(r => !r.status && r.band === b).length, closing = digest.rows.filter(r => r.status).length;
    P(`You have ${digest.rows.length} saved ${digest.rows.length === 1 ? "company" : "companies"}: ${count("High")} Higher risk, ${count("Medium")} Medium risk, ${count("Low")} Low risk`
      + (closing ? `, ${closing} in liquidation, administration, dissolved or similar` : "") + ` and ${digest.rows.filter(r => !r.status && !r.band).length} not rated or not checked yet.`);
    if (digest.higher || digest.medium)
      P(`The amounts you've entered as owed by companies now at Higher risk add up to ${pounds(digest.higher)}, and at Medium risk ${pounds(digest.medium)}.`);
    if (digest.closing) P(`Companies in liquidation, administration, dissolved or similar owe you ${pounds(digest.closing)}, by the amounts you've entered.`);
    const rank = r => r.status ? -1 : BAND_RANK[r.band] ?? 3;
    const label = r => r.status ? statusLabel(r.status) : r.checked ? bandWords(r.band) : "Not checked yet";
    const rows = [...digest.rows].sort((a, b) => rank(a) - rank(b) || String(a.name).localeCompare(String(b.name)));
    for (const r of rows) T.push(`- ${r.name} (${r.number}): ${label(r)}. ${checkUrl(r.number)}`);
    T.push("");
    const colour = r => r.status ? "#ff5a45" : r.band === "High" ? "#ff5a45" : r.band === "Medium" ? "#ffd479" : r.band === "Low" ? "#4cc96a" : "#adada7";
    H.push(`<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #262626;margin:0 0 16px">`
      + rows.map(r => `<tr><td style="padding:10px 0;border-bottom:1px solid #262626"><a href="${esc(checkUrl(r.number))}" style="color:#f5f5f2;text-decoration:underline">${esc(r.name)}</a> <span style="color:#adada7">${esc(r.number)}</span></td>`
        + `<td align="right" style="padding:10px 0 10px 12px;border-bottom:1px solid #262626;white-space:nowrap;color:${colour(r)}">${esc(label(r))}</td></tr>`).join("")
      + `</table>`);
  }
  P(RANKING, "font-size:14px;color:#adada7");
  T.push(WRONG, ""); H.push(`<p style="margin:0 0 16px;font-size:14px;color:#adada7">Think something here is wrong? <a href="${LINKEDIN}" style="color:#f5f5f2">Message us on LinkedIn</a>.</p>`);
  const why = digest && !n ? "You get this weekly summary because you switched it on in your RunwayCheck account." : "You get this email because you saved these companies in your RunwayCheck account and alerts are on.";
  T.push("--", why, `Stop these emails: ${unsub}`, `Change your settings: ${SITE}/account.html`);
  H.push(`<p style="margin:24px 0 0;padding-top:16px;border-top:1px solid #262626;font-size:13px;color:#adada7">${esc(why)} <a href="${esc(unsub)}" style="color:#f5f5f2">Stop these emails</a> or <a href="${SITE}/account.html" style="color:#f5f5f2">change your settings</a>.</p>`);
  const html = `<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark"><title>${esc(subject)}</title></head>`
    + `<body style="margin:0;padding:0;background:#000000;color:#f5f5f2;font:16px/1.6 Manrope,Helvetica,Arial,sans-serif">`
    + `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#000000"><tr><td align="center" style="padding:24px 16px">`
    + `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px"><tr><td style="padding:0 0 20px;border-bottom:1px solid #262626;font-size:22px;font-weight:600;letter-spacing:-.04em;color:#f5f5f2">runwaycheck</td></tr>`
    + `<tr><td style="padding:24px 0 0;color:#d6d6d1">${H.join("")}</td></tr></table></td></tr></table></body></html>`;
  return { subject, text: T.join("\n"), html, headers: { "List-Unsubscribe": `<${oneClick}>`, "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" } };
}

// ------------------------------------------------------------------------------------------------ the run
export async function run(opts = {}) {
  const env = opts.env || process.env;
  const fetchFn = opts.fetch || globalThis.fetch;
  const sleep = opts.sleep || sleepReal;
  const log = opts.log || (s => console.log(s));
  const now = opts.now ? new Date(opts.now) : new Date();
  const nowIso = now.toISOString(), today = iso(now);
  const SB = String(env.SUPABASE_URL || DEFAULT_SUPABASE_URL).trim().replace(/\/+$/, "");
  const WORKER = String(env.WORKER_URL || DEFAULT_WORKER_URL).trim().replace(/\/+$/, "");
  const KEY = String(env.SUPABASE_SECRET_KEY || "").trim(), RESEND = String(env.RESEND_API_KEY || "").trim();
  const maxEmails = Math.max(0, parseInt(env.ALERTS_MAX_EMAILS ?? String(DEFAULT_MAX_EMAILS), 10) || 0);
  const conc = Math.min(4, Math.max(1, parseInt(env.ALERTS_CONCURRENCY || "1", 10) || 1));
  const gap = Math.max(0, parseInt(env.ALERTS_GAP_MS ?? "8000", 10) || 0);
  const hitGap = Math.max(0, parseInt(env.ALERTS_HIT_GAP_MS ?? "250", 10) || 0);
  const maxMs = Math.max(1, parseFloat(env.ALERTS_MAX_MINUTES || "90")) * 60e3;
  let dry = truthy(env.DRY_RUN);
  const summary = { companies: 0, looked_up: 0, failed: 0, not_found: 0, skipped: 0, baselines: 0, events: 0, emails: 0, held: 0, stopped: null, dry };

  if (!KEY) { log("No Supabase secret key: nothing can be read, so this is a dry run with nothing to check. Set SUPABASE_SECRET_KEY to run alerts."); summary.dry = true; return summary; }
  if (!RESEND && !dry) { log("No Resend API key: running as a dry run (nothing written, no emails)."); dry = true; summary.dry = true; }
  if (dry) log("Dry run: reading and comparing only. Nothing is written and no emails are sent.");

  const sbHeaders = extra => ({ apikey: KEY, ...(KEY.startsWith("sb_") ? {} : { Authorization: "Bearer " + KEY }), "Content-Type": "application/json", ...extra });
  async function sb(method, p, body, extra) {
    const r = await fetchFn(SB + p, { method, headers: sbHeaders(extra), body: body === undefined ? undefined : JSON.stringify(body) });
    if (!r.ok) { const e = new Error(`Supabase ${method} ${p.split("?")[0]} answered ${r.status}`); e.status = r.status; throw e; }
    return r;
  }
  async function all(p) {
    const out = [];
    for (let off = 0; ; off += 1000) {
      const page = await (await sb("GET", `${p}&limit=1000&offset=${off}`)).json();
      out.push(...page); if (page.length < 1000) return out;
    }
  }

  // 1. what's saved, everyone's settings, and the recent alert history
  const prefsRows = await all("/rest/v1/alert_prefs?select=user_id,email_alerts,weekly_digest,unsubscribe_token&order=user_id");
  const rows = await all("/rest/v1/watch_items?select=user_id,company_number,name,amount_owed,last_state&order=user_id,company_number");
  const since = new Date(+now - 400 * DAY).toISOString();
  const history = await all(`/rest/v1/alert_events?select=id,user_id,company_number,kind,detail,created_at,emailed_at&created_at=gte.${encodeURIComponent(since)}&order=id`);
  const prefs = new Map(prefsRows.map(p => [p.user_id, p]));
  const users = new Set(rows.map(r => r.user_id));
  log(`Loaded ${rows.length} saved companies for ${users.size} accounts, ${prefsRows.length} settings rows, ${history.length} recent alerts.`);

  // 2. alert history older than 12 months goes (pg_cron does this too; this keeps the promise if pg_cron is off)
  if (!dry) {
    const cut = new Date(now); cut.setUTCMonth(cut.getUTCMonth() - KEEP_MONTHS);
    try {
      const r = await sb("DELETE", `/rest/v1/alert_events?created_at=lt.${encodeURIComponent(cut.toISOString())}`, undefined, { Prefer: "return=minimal,count=exact" });
      const m = /\/(\d+)$/.exec(r.headers.get("content-range") || ""); log(`Deleted ${m ? m[1] : "any"} alerts older than 12 months.`);
    } catch (e) { log(`Couldn't delete old alerts this time (${e.status || "network error"}).`); }
  }

  // 3. look each company up once, politely: the one checked longest ago first (never checked first), so a run that stops
  // early (time limit, rate limit) leaves different companies each day and every company is checked over successive runs
  const numbers = lookupOrder(rows);
  summary.companies = numbers.length;
  const models = opts.models || RS.loadModels(path.join(ROOT, "model"));
  const dataGet = (u => { const f = path.join(ROOT, u.replace(/^\//, "")); return Promise.resolve(fs.existsSync(f) ? new Response(fs.readFileSync(f)) : new Response("", { status: 404 })); });
  // grants and Gazette data, as the check page loads them: read from this checkout (the workflow checks out main, where
  // the Gazette files are refreshed every morning before this job runs), or from ALERTS_DATA_URL (e.g. the live site) if set
  const dataBase = String(env.ALERTS_DATA_URL || "").trim().replace(/\/+$/, "");
  const DS = RS.dataStore(opts.dataGet || (dataBase ? (u => fetchFn(dataBase + u)) : dataGet));
  const results = new Map();   // number -> { o, d } | { notFound } ; missing: not looked up
  let stop = null, failRun = 0, next = 0;
  const started = Date.now();
  async function lookupOne(n) {
    for (let attempt = 0; attempt < 3; attempt++) {
      let r = null;
      try {
        r = await fetchFn(`${WORKER}/lookup?company=${encodeURIComponent(n)}&history=0&v=7`, { headers: { "X-Runway-Job": "alerts", Origin: SITE, Accept: "application/json" } });
      } catch (e) { r = null; }
      if (r && r.ok) { const d = await r.json(); const cached = /^hit$/i.test((r.headers && r.headers.get("x-runway-cache")) || ""); if (d && d.company && !d.error) return { d, cached }; return { notFound: true, cached }; }
      if (r && (r.status === 404 || r.status === 400)) return { notFound: true };
      if (r && r.status === 403) return { fatal: "the lookup service refused the job (403)" };
      const ra = r && r.status === 429 ? Math.min(300, parseInt(r.headers.get("retry-after") || "60", 10) || 60) : [15, 45, 0][attempt];
      if (attempt < 2) await sleep(ra * 1000);
      else return { failed: true, limited: !!r && r.status === 429 };
    }
  }
  async function worker() {
    while (!stop && next < numbers.length) {
      if (Date.now() - started > maxMs) { stop = stop || "time limit reached"; break; }
      const n = numbers[next++];
      const res = await lookupOne(n);
      if (res.fatal) { stop = res.fatal; break; }
      if (res.failed) {
        summary.failed++; failRun++;
        if (res.limited) { stop = "Companies House or the lookup service is limiting requests"; break; }
        if (failRun >= 5) { stop = "five lookups in a row failed"; break; }
      } else if (res.notFound) { summary.not_found++; results.set(n, { notFound: true }); failRun = 0; }
      else {
        failRun = 0; summary.looked_up++;
        try {
          await DS.load(res.d.company.number || n, res.d.company.name);
          const o = RS.fromLookup(res.d, { models, data: DS, today });
          results.set(n, { o, d: res.d });
        } catch (e) { summary.failed++; summary.looked_up--; }
      }
      const pause = res.cached ? hitGap : gap;
      if (pause && next < numbers.length && !stop) await sleep(pause);
    }
  }
  await Promise.all(Array.from({ length: Math.min(conc, numbers.length) }, worker));
  summary.skipped = numbers.length - summary.looked_up - summary.failed - summary.not_found;
  if (stop) { summary.stopped = stop; log(`Stopped looking up companies: ${stop}. ${summary.skipped} left for the next run.`); }
  log(`Looked up ${summary.looked_up} of ${numbers.length} companies (${summary.failed} failed, ${summary.not_found} not found).`);

  // 4. compare, record the changes, save today's state
  const seenKeys = new Set(history.filter(h => h.detail && h.detail.key).map(h => `${h.user_id}|${h.company_number}|${h.kind}|${h.detail.key}`));
  const newEvents = [], patches = new Map();   // patches: number -> Map(stateJSON -> [user ids])
  let suspect = 0;
  for (const row of rows) {
    const res = results.get(row.company_number);
    if (!res || res.notFound) continue;
    const prev = row.last_state && typeof row.last_state === "object" ? row.last_state : null;
    let state = carryForward(prev, stateFrom(res.o, res.d, nowIso));
    // accounts older than the ones seen last time mean Companies House sent part of the record: keep yesterday's state
    if (prev && prev.filed && state.filed && state.filed < prev.filed) { suspect++; continue; }
    if (!prev || !prev.checked_at) summary.baselines++;
    const p = prefs.get(row.user_id);
    // changes are recorded only for people whose alert emails are on (the history is of alerts sent to them)
    if (p && p.email_alerts) for (const c of changes(prev, state, today)) {
      const k = `${row.user_id}|${row.company_number}|${c.kind}|${c.detail.key}`;
      if (seenKeys.has(k)) continue;
      seenKeys.add(k);
      newEvents.push({ user_id: row.user_id, company_number: row.company_number, kind: c.kind, detail: { ...c.detail, name: state.name || row.name || null } });
    }
    const js = JSON.stringify(state);
    if (!patches.has(row.company_number)) patches.set(row.company_number, new Map());
    const m = patches.get(row.company_number); if (!m.has(js)) m.set(js, []); m.get(js).push(row.user_id);
    row._state = state;
  }
  if (suspect) log(`${suspect} saved companies came back with older accounts than last time, so they were left as they were.`);
  summary.events = newEvents.length;
  const failedUsers = new Set();
  let inserted = [];
  if (!dry && newEvents.length) {
    for (let i = 0; i < newEvents.length; i += 500) {
      const chunk = newEvents.slice(i, i + 500);
      try {
        const r = await sb("POST", "/rest/v1/alert_events?select=id,user_id,company_number,kind,detail,created_at,emailed_at", chunk, { Prefer: "return=representation" });
        inserted.push(...await r.json());
      } catch (e) { for (const ev of chunk) failedUsers.add(`${ev.user_id}|${ev.company_number}`); log(`Couldn't record ${chunk.length} changes (${e.status || "network error"}); they will be found again next run.`); }
    }
  }
  log(`Found ${newEvents.length} changes and ${summary.baselines} companies checked for the first time (no alert for those).`);
  let saved = 0, saveFailed = 0;
  if (!dry) for (const [n, m] of patches) for (const [js, uids] of m) {
    const ids = uids.filter(u => !failedUsers.has(`${u}|${n}`));
    for (let i = 0; i < ids.length; i += 100) {
      const part = ids.slice(i, i + 100);
      try { await sb("PATCH", `/rest/v1/watch_items?company_number=eq.${encodeURIComponent(n)}&user_id=in.(${part.join(",")})`, { last_state: JSON.parse(js) }, { Prefer: "return=minimal" }); saved += part.length; }
      catch (e) { saveFailed += part.length; }
    }
  }
  if (!dry) log(`Saved today's state for ${saved} saved companies${saveFailed ? ` (${saveFailed} couldn't be saved)` : ""}.`);

  // 5. the emails: at most one per person, with their unsent changes from the last few days, plus the weekly summary on Mondays
  const pendingFrom = +now - PENDING_DAYS * DAY;
  const all_events = [...history.filter(h => !h.emailed_at && h.kind !== "weekly_summary" && Date.parse(h.created_at) >= pendingFrom), ...(dry ? newEvents.map((e, i) => ({ ...e, id: -1 - i })) : inserted)];
  const byUser = new Map();
  for (const ev of all_events) { if (!byUser.has(ev.user_id)) byUser.set(ev.user_id, []); byUser.get(ev.user_id).push(ev); }
  const monday = now.getUTCDay() === 1;
  const digestDone = new Set(history.filter(h => h.kind === "weekly_summary" && String(h.created_at).slice(0, 10) === today).map(h => h.user_id));
  const recipients = [...new Set([...byUser.keys(), ...(monday ? [...users].filter(u => prefs.get(u) && prefs.get(u).weekly_digest && !digestDone.has(u)) : [])])].sort();
  let noAddress = 0, sendFailed = 0, noToken = 0, markFailed = 0, unmarkFailed = 0;
  const retry = async fn => { for (let k = 0; ; k++) { try { return await fn(); } catch (e) { if (k >= 2) throw e; await sleep(1000 * (k + 1)); } } };
  for (const uid of recipients) {
    const p = prefs.get(uid);
    if (!p || !p.unsubscribe_token) { noToken++; continue; }
    const evs = p.email_alerts ? (byUser.get(uid) || []) : [];
    const wantDigest = monday && p.weekly_digest && !digestDone.has(uid);
    if (!evs.length && !wantDigest) continue;
    if (summary.emails >= maxEmails) { summary.held++; continue; }
    const groupsMap = new Map();
    for (const ev of evs.sort((a, b) => (a.id || 0) - (b.id || 0))) {
      const row = rows.find(r => r.user_id === uid && r.company_number === ev.company_number);
      const name = (row && (row.name || (row._state && row._state.name))) || (ev.detail && ev.detail.name) || ev.company_number;
      if (!groupsMap.has(ev.company_number)) groupsMap.set(ev.company_number, { number: ev.company_number, name, lines: [] });
      groupsMap.get(ev.company_number).lines.push(changeLines(ev));
    }
    let digest = null;
    if (wantDigest) {
      const mine = rows.filter(r => r.user_id === uid);
      const st = r => r._state || (r.last_state && r.last_state.checked_at ? r.last_state : null);
      const closing = r => st(r) && !trading(st(r).status);
      const add = b => mine.filter(r => st(r) && !closing(r) && st(r).rated && st(r).band === b && r.amount_owed != null).reduce((s, r) => s + (+r.amount_owed || 0), 0);
      digest = { rows: mine.map(r => ({ number: r.company_number, name: r.name || (st(r) && st(r).name) || r.company_number, band: st(r) && st(r).rated && !closing(r) ? st(r).band : null,
                                         status: closing(r) ? st(r).status : null, checked: !!st(r) })),
                 higher: add("High"), medium: add("Medium"),
                 closing: mine.filter(r => closing(r) && r.amount_owed != null).reduce((s, r) => s + (+r.amount_owed || 0), 0) };
    }
    const mail = buildEmail({ token: p.unsubscribe_token, groups: [...groupsMap.values()], digest, workerUrl: WORKER });
    if (dry) { summary.emails++; continue; }
    let to = null;
    try { const u = await (await fetchFn(`${SB}/auth/v1/admin/users/${encodeURIComponent(uid)}`, { headers: sbHeaders() })).json(); to = u && u.email; } catch (e) { to = null; }
    if (!to) { noAddress++; continue; }
    // Marked as sent BEFORE sending, so a database error after the email has gone can never make the next run send it
    // again. If the send then fails, the marks are taken off again so the next run retries (if even that fails, those
    // changes are not emailed: better than emailing them twice). The Idempotency-Key also makes Resend drop a repeat of
    // the same email within 24 hours.
    const ids = evs.map(e => e.id).filter(id => id > 0).sort((a, b) => a - b);
    const idem = crypto.createHash("sha256").update(`${uid}|${ids.join(",")}|${wantDigest ? "weekly:" + today : ""}`).digest("hex");
    const stamp = new Date().toISOString();
    let digestId = null;
    const unmark = async () => {
      try {
        if (ids.length) await retry(() => sb("PATCH", `/rest/v1/alert_events?id=in.(${ids.join(",")})`, { emailed_at: null }, { Prefer: "return=minimal" }));
        if (digestId) await retry(() => sb("DELETE", `/rest/v1/alert_events?id=eq.${digestId}`, undefined, { Prefer: "return=minimal" }));
        return true;
      } catch (e) { return false; }
    };
    try {
      if (ids.length) await retry(() => sb("PATCH", `/rest/v1/alert_events?id=in.(${ids.join(",")})`, { emailed_at: stamp }, { Prefer: "return=minimal" }));
      if (wantDigest) {
        const r = await retry(() => sb("POST", "/rest/v1/alert_events?select=id", [{ user_id: uid, company_number: null, kind: "weekly_summary", detail: { key: `weekly:${today}`, companies: digest.rows.length }, emailed_at: stamp }], { Prefer: "return=representation" }));
        const got = await r.json(); digestId = got && got[0] && got[0].id || null;
      }
    } catch (e) { markFailed++; await unmark(); continue; }
    let ok = false;
    for (let attempt = 0; attempt < 3 && !ok; attempt++) {
      let r = null;
      try {
        r = await fetchFn("https://api.resend.com/emails", { method: "POST", headers: { Authorization: "Bearer " + RESEND, "Content-Type": "application/json", "Idempotency-Key": idem },
          body: JSON.stringify({ from: FROM, to: [to], subject: mail.subject, text: mail.text, html: mail.html, headers: mail.headers }) });
      } catch (e) { r = null; }
      if (r && r.ok) ok = true;
      else if (r && r.status !== 429 && r.status < 500) break;
      else await sleep(r && r.status === 429 ? Math.min(60, parseInt(r.headers.get("retry-after") || "2", 10) || 2) * 1000 : 2000);
    }
    if (!ok) { sendFailed++; if (!(await unmark())) unmarkFailed++; continue; }
    summary.emails++;
    await sleep(600);   // Resend allows a few requests a second
  }
  if (summary.held) log(`Email cap of ${maxEmails} reached: ${summary.held} emails held for the next run.`);
  if (noAddress || sendFailed || noToken || markFailed) log(`Not sent: ${noAddress} without an email address, ${sendFailed} refused by the email service, ${noToken} without settings, ${markFailed} not sent because they couldn't be marked as sent first (tried again next run).`);
  if (unmarkFailed) log(`${unmarkFailed} emails failed and couldn't be put back for the next run, so those changes won't be emailed.`);
  log(`${dry ? "Would have sent" : "Sent"} ${summary.emails} emails${monday ? " (Monday: weekly summaries included)" : ""}.`);
  return summary;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  run().then(s => { if (s.stopped && !s.looked_up && s.companies) process.exitCode = 1; },
    e => { console.log(`The alert job stopped with an error: ${(e && e.message) || "unknown"}`); process.exitCode = 1; });
}
