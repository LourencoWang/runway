// Accounts that exist only as a scanned PDF: gets the PDF from the lookup service and reads its balance sheet in the visitor's own
// browser (assets/pdf-reader.js). Used by the check page, Portfolio check, My companies and the job page. Figures come back only
// when they add up. Results are kept in this browser, so a company's PDF is read once per set of accounts. One PDF at a time.
(function () {
"use strict";
const READER = "assets/pdf-reader.js?v=18", KEY = "runway-scans-v15", KEEP = 80, NOTE = /filed as a PDF or on paper/;
let last = Promise.resolve();
const store = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } };
function keep(id, v) { try { const s = store(); s[id] = { ...v, at: Date.now() }; const k = Object.keys(s).sort((a, b) => s[b].at - s[a].at); for (const x of k.slice(KEEP)) delete s[x]; localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {} }
const pre = b => { if (b.prepaid && b.current !== null) b.current += b.prepaid; delete b.prepaid; return b; };
// a kind of company the big-company model was tested on (its size is only known once the PDF is read)
const bigKind = d => !!(window.RunwayScore && RunwayScore.BIG && RunwayScore.BIG.suits(d.filing.kindLabel, d.company.sics));
// group accounts: only the whole group's balance sheet will do, never the parent company's own
const groupKind = d => !!(d.filing.kindLabel === "Group" || (d.balanceSheet && d.balanceSheet.group));
const idOf = d => `${d.company.number}|${d.filing.madeUp}|${d.filing.filed}`;
// the lookup found accounts but only as a PDF (never true for dormant accounts: there is nothing to rate)
const paper = d => !!(d && d.company && !d.balanceSheet && d.filing && !d.filing.dormant && (d.notes || []).some(t => NOTE.test(t)));
// a big group that filed electronically: its tagged figures are often the parent company's alone, so the group's come from the PDF
const group = d => !!(d && d.company && d.balanceSheet && !d.scan && window.RunwayScore && RunwayScore.groupTagged && RunwayScore.groupTagged(d.filing, d.balanceSheet) && bigKind(d));
const is = d => (paper(d) || group(d));
function use(d, x) { if (d.balanceSheet && !x.big) return null;   // a small group keeps its electronic figures
  d.balanceSheet = { ...x.bs }; d.notes = (d.notes || []).filter(t => !NOTE.test(t)); d.scan = { page: x.page, pages: x.pages, staff: !!x.v5, basis: x.basis || null }; if (x.v5 && d.filing.v5) d.filing.v5 = { ...d.filing.v5, ...x.v5 }; if (x.gc) d.filing.v5 = { ...(d.filing.v5 || {}), gc_heading: 1, gc_section: 1 };   // the auditor's warning is shown even when last year's figures weren't read
  if (x.big) d.filing.big = x.big; return { ok: true, page: x.page, pages: x.pages, how: x.how || null }; }
// the accounts of the largest and best-known companies, read ahead of time from the same filed PDFs, so nobody waits for them. Used only
// for exactly the accounts that were read: once a company files new ones, its PDF is read here like any other. The score is worked out as usual
let READY = null; const ready = async d => { if (!READY) READY = fetch("/assets/data/ready.json?v=1").then(r => r.ok ? r.json() : {}).catch(() => ({})); const x = (await READY)[d.company.number]; if (x && x.finance) return x; return x && x.madeUp === d.filing.madeUp && x.filed === d.filing.filed && x.v && x.v.bs ? x.v : null; };
const cached = d => { if (!is(d)) return null; const x = store()[idOf(d)]; return x && x.bs ? x : null; };
const reader = () => window.RunwayPdf ? Promise.resolve() : new Promise((ok, no) => { const t = document.createElement("script"); t.src = "/" + READER; if (location.protocol === "file:") t.src = READER; t.onload = ok; t.onerror = no; document.head.appendChild(t); });
// o: { api, say(step, percent), stop: a promise that ends the wait early (the visitor skipped) }
async function read(d, o) {
  if (!is(d)) return null; const c = cached(d) || await ready(d); if (c && c.finance) return { ok: false, finance: true };   // a bank or insurer filed as a "head office": nothing to read
  if (c) return use(d, c);
  const say = o.say || (() => {}), stop = o.stop || new Promise(() => {}); let ended = false;
  const work = async () => { if (ended) return { ok: false };
    say("Getting the accounts from Companies House", 6); await reader();
    const r = await fetch(`${o.api}/accounts-pdf?company=${encodeURIComponent(d.company.number)}`); if (!r.ok) return { ok: false, none: r.status === 404 };
    const madeUp = r.headers.get("X-Made-Up"); if (madeUp && madeUp !== d.filing.madeUp) return { ok: false };
    say("Opening the scan", 14);
    return RunwayPdf.readPdf(new Uint8Array(await r.arrayBuffer()), { madeUp: d.filing.madeUp, details: true, group: groupKind(d), full: ["Full", "Group", "Subsidiary, audit exempt"].includes(d.filing.kindLabel), bigFrom: bigKind(d) ? RunwayScore.BIG.M.min_assets : 0, onProgress: m => { if (/staff|sales/.test(m) && !ended) say(m, 86); const k = m.match(/page (\d+) of (\d+)/); if (k && !ended) say(`Looking for the balance sheet: page ${k[1]} of ${k[2]}`, 18 + 60 * k[1] / k[2]); } });
  };
  const turn = last.catch(() => {}).then(() => Promise.race([work().catch(() => ({ ok: false })), stop, new Promise(ok => setTimeout(() => ok({ ok: false, slow: true }), 300000))]));
  last = turn;
  const x = await Promise.race([turn, stop]); ended = true;
  if (!x || !x.ok) return x || { ok: false };
  const b = { ...x.balanceSheet }; pre(b);   // as the model's own reader counts prepayments shown on their own line
  // with last year's figures and staff numbers both read, the newer model scores it; otherwise version 4 does (tested 23 December 2026:
  // the newer model's score from a PDF was then within 0.02 of its score from the electronic accounts, on average)
  const D = x.details || {}, p = D.prior ? pre({ ...D.prior }) : null, v5 = p && D.staff && D.staff.cur !== null ? { prior: { fixed: p.fixed, current: p.current, cl: p.credShort, debtors: p.debtors, equity: p.equity }, employees: D.staff.cur, employees_prior: D.staff.prev, tax: null, tax_prior: null, dir_loans: null, turnover: null, profit: null, gc_heading: x.gc || D.gc ? 1 : 0, gc_mu: x.gc || D.gc ? 1 : 0, read: true } : null;
  const big = bigKind(d) && (b.fixed || 0) + (b.current || 0) >= RunwayScore.BIG.M.min_assets ? { group: x.basis === "group", prior: p ? { fixed: p.fixed, current: p.current, equity: p.equity } : null, turnover: D.pl ? D.pl.turnover : null, profit: D.pl ? D.pl.profit : null } : null;
  const v = { v5, big, bs: { ...b, currency: x.currency || "GBP", group: x.basis === "group" }, basis: x.basis || null, gc: x.gc || D.gc ? 1 : 0, page: x.page, pages: x.pages };
  keep(idOf(d), v); return use(d, v);
}
window.RunwayScan = { is, bigKind, cached, read, has: n => Object.keys(store()).some(k => k.startsWith(n + "|")) };
})();
