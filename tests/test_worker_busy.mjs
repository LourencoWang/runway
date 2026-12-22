// When Companies House is busy, the lookup must say so. It must never tell a visitor that a company's accounts are "a PDF or
// on paper" because a request failed, and must never keep such an answer (audit, 22 Dec 2026: Utility Options 02938542 was
// rated in the portfolio check but its own page said its accounts were on paper, all day). No network.
import app, { lookup } from "../worker/worker.js";
const ctx = d => `<xbrli:context id="c1"><xbrli:entity><xbrli:identifier scheme="x">02938542</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>${d}</xbrli:instant></xbrli:period></xbrli:context><xbrli:unit id="GBP"><xbrli:measure>iso4217:GBP</xbrli:measure></xbrli:unit>`;
const f = (n, v) => `<ix:nonFraction name="core:${n}" contextRef="c1" unitRef="GBP" decimals="0">${v}</ix:nonFraction>`;
const doc = d => `<html><body>${ctx(d)}${f("FixedAssets", "1,000")}${f("CurrentAssets", "20,000")}${f("CashBankOnHand", "5,000")}${f("CreditorsDueWithinOneYear", "15,000")}${f("Equity", "6,000")}</body></html>`;
const acct = (madeUp, filed, id) => ({ category: "accounts", type: "AA", description: "accounts-with-accounts-type-total-exemption-full", date: filed, description_values: { made_up_date: madeUp }, links: { document_metadata: `https://doc.test/meta/${id}` }, transaction_id: id });
// fail: { part of the address: how many times to answer with this status before working }
function fake(fail = {}, status = 429, pdf = false) {
  const left = { ...fail }, calls = [];
  const fn = async u => {
    const url = String(u.url || u); calls.push(url);
    for (const k of Object.keys(left)) if (url.includes(k) && left[k]-- > 0) return new Response("{}", { status });
    const ok = b => new Response(JSON.stringify(b), { status: 200 });
    if (/\/company\/\w+$/.test(url)) return ok({ company_name: "TEST LTD", company_status: "active", date_of_creation: "2014-08-01", sic_codes: ["61900"] });
    if (url.includes("/filing-history")) return ok({ items: [acct("2026-03-31", "2026-04-28", "a26"), acct("2025-03-31", "2025-04-28", "a25")], total_count: 2 });
    if (/officers|charges/.test(url)) return ok({ items: [], total_results: 0 });
    const m = url.match(/meta\/(\w+)$/);
    if (m) return ok({ resources: pdf ? { "application/pdf": { content_length: 9 } } : { "application/xhtml+xml": { content_length: 5000 } }, links: { document: `https://doc.test/content/${m[1]}` } });
    const c = url.match(/content\/a(\d\d)$/);
    return c ? new Response(doc(`20${c[1]}-03-31`), { status: 200 }) : new Response("{}", { status: 404 });
  };
  fn.calls = calls; return fn;
}
const bad = [], ok = (c, m) => { console.log(c ? "ok  " : "FAIL", m); if (!c) bad.push(m); };
const run = async (...a) => { globalThis.fetch = fake(...a); try { return await lookup("02938542", "k"); } catch (e) { return { threw: e.message }; } };
let r;
r = await run(); ok(r.balanceSheet && r.balanceSheet.current === 20000 && !r.partial, "normal lookup still reads the accounts");
for (const st of [429, 500, 503]) { r = await run({ "meta/a26": 1 }, st); ok(r.balanceSheet && !r.partial, `one ${st} is asked again and works`); }
r = await run({ "meta/a26": 9 }); ok(/companies-house accounts 429/.test(r.threw), "accounts still refused: an error, not 'on paper'");
r = await run({ "content/a26": 9 }, 503); ok(/companies-house document 503/.test(r.threw), "document still refused: an error");
r = await run({ "filing-history": 9 }); ok(/companies-house filings/.test(r.threw), "filing history refused: an error, not 'no accounts'");
r = await run({ "officers": 9 }); ok(r.partial && r.balanceSheet, "directors refused: still answered, marked partial");
r = await run({ "meta/a25": 9 }); ok(r.partial && r.balanceSheet && !r.history.length, "older accounts refused: only the trend is lost, marked partial");
r = await run({}, 429, true); ok(/PDF or on paper/.test(r.notes.join()) && !r.balanceSheet && !r.partial, "accounts that really are a PDF still say so");
r = await run({ "meta/a26": 9 }, 404); ok(/couldn't be opened/.test(r.notes.join()) && !/PDF/.test(r.notes.join()), "a missing file is not called a PDF");
// through the whole service: what is kept, and what the visitor reads
const store = new Map();
globalThis.caches = { default: { match: async q => { const x = store.get(q.url || String(q)); return x && x.clone(); }, put: async (q, x) => { store.set(q.url || String(q), x); } } };
const ask = async (...a) => { globalThis.fetch = fake(...a); const w = []; const res = await app.fetch(new Request("https://api.runwaycheck.co.uk/lookup?company=02938542&v=7", { headers: { Origin: "https://runwaycheck.co.uk" } }), { CH_API_KEY: "k" }, { waitUntil: p => w.push(p) }); await Promise.all(w); return { status: res.status, cc: res.headers.get("Cache-Control"), b: await res.json() }; };
let a = await ask({ "meta/a26": 9 }); ok(a.status >= 500 && /Companies House didn't answer/.test(a.b.error) && !store.size && a.cc === "no-store", "visitor told Companies House didn't answer; nothing kept");
a = await ask({ "officers": 9 }); ok(a.status === 200 && !store.size && a.cc === "no-store", "partial answer isn't kept");
a = await ask(); ok(a.status === 200 && a.b.balanceSheet && store.size === 1, "next visit works, and the full answer is kept");
console.log(bad.length ? "FAILED" : "PASS"); process.exit(bad.length ? 1 : 0);
