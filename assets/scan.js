// Accounts that exist only as a scanned PDF: gets the PDF from the lookup service and reads its balance sheet in the visitor's own
// browser (assets/pdf-reader.js). Used by the check page, Portfolio check, My companies and the job page. Figures come back only
// when they add up. Results are kept in this browser, so a company's PDF is read once per set of accounts. One PDF at a time.
(function () {
"use strict";
const READER = "assets/pdf-reader.js?v=11", KEY = "runway-scans-v11", KEEP = 80, NOTE = /filed as a PDF or on paper/;
let last = Promise.resolve();
const store = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } };
function keep(id, v) { try { const s = store(); s[id] = { ...v, at: Date.now() }; const k = Object.keys(s).sort((a, b) => s[b].at - s[a].at); for (const x of k.slice(KEEP)) delete s[x]; localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {} }
const idOf = d => `${d.company.number}|${d.filing.madeUp}|${d.filing.filed}`;
// the lookup found accounts but only as a PDF (never true for dormant accounts: there is nothing to rate)
const is = d => !!(d && d.company && !d.balanceSheet && d.filing && !d.filing.dormant && (d.notes || []).some(t => NOTE.test(t)));
function use(d, x) { d.balanceSheet = { ...x.bs }; d.notes = (d.notes || []).filter(t => !NOTE.test(t)); d.scan = { page: x.page, pages: x.pages }; return { ok: true, page: x.page, pages: x.pages }; }
const cached = d => { if (!is(d)) return null; const x = store()[idOf(d)]; return x && x.bs ? x : null; };
const reader = () => window.RunwayPdf ? Promise.resolve() : new Promise((ok, no) => { const t = document.createElement("script"); t.src = "/" + READER; if (location.protocol === "file:") t.src = READER; t.onload = ok; t.onerror = no; document.head.appendChild(t); });
// o: { api, say(step, percent), stop: a promise that ends the wait early (the visitor skipped) }
async function read(d, o) {
  if (!is(d)) return null; const c = cached(d); if (c) return use(d, c);
  const say = o.say || (() => {}), stop = o.stop || new Promise(() => {}); let ended = false;
  const work = async () => { if (ended) return { ok: false };
    say("Getting the accounts from Companies House", 6); await reader();
    const r = await fetch(`${o.api}/accounts-pdf?company=${encodeURIComponent(d.company.number)}`); if (!r.ok) return { ok: false };
    const madeUp = r.headers.get("X-Made-Up"); if (madeUp && madeUp !== d.filing.madeUp) return { ok: false };
    say("Opening the scan", 14);
    return RunwayPdf.readPdf(new Uint8Array(await r.arrayBuffer()), { madeUp: d.filing.madeUp, onProgress: m => { const k = m.match(/page (\d+) of (\d+)/); if (k && !ended) say(`Looking for the balance sheet: page ${k[1]} of ${k[2]}`, 18 + 60 * k[1] / k[2]); } });
  };
  const turn = last.catch(() => {}).then(() => Promise.race([work().catch(() => ({ ok: false })), stop, new Promise(ok => setTimeout(() => ok({ ok: false, slow: true }), 150000))]));
  last = turn;
  const x = await Promise.race([turn, stop]); ended = true;
  if (!x || !x.ok) return x || { ok: false };
  const b = { ...x.balanceSheet }; if (b.prepaid && b.current !== null) b.current += b.prepaid; delete b.prepaid;   // as the model's own reader counts prepayments shown on their own line
  const v = { bs: { ...b, currency: x.currency || "GBP", group: /consolidated|group (balance|statement)/i.test(String(x.text || "").slice(0, 600)) }, page: x.page, pages: x.pages };
  keep(idOf(d), v); return use(d, v);
}
window.RunwayScan = { is, cached, read, has: n => Object.keys(store()).some(k => k.startsWith(n + "|")) };
})();
