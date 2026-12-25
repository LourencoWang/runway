// The model's raw figures from collected accounts, by the pinned copy of the corrected reader (big2/reader.js). Usage: node big2/features.js OUT.json IN.jsonl[.gz] [more...]
// A company that appears twice (first study, then read again) counts once, from the last file named. Prints counts only.
const pre = b => { if (b && b.prepaid && b.current !== null) b.current += b.prepaid; if (b) delete b.prepaid; return b; };   // as assets/scan.js does
const fs = require("fs"), path = require("path"), zlib = require("zlib"), P = require(path.join(__dirname, "reader.js"));
const day = s => Date.parse(s + "T00:00:00Z") / 864e5, W = p => p.words.map(w => ({ t: w[0], x0: w[1], y0: w[2], x1: w[3], y1: w[4] }));
// whose page it is, from the heading above the figures: "group" (consolidated), "company" (the parent's own) or "plain"
function heading(words) {
  let top = []; for (const l of P.lines(words)) { const s = l.w.map(w => w.t).join(" "); if (/fixed assets|current assets|non-current/i.test(s) || top.length > 11) break; top.push(s); }
  const s = " " + top.join(" ").toLowerCase().replace(/consolidated( annual)? (and |report)/g, " ").replace(/company (registration|registered|number|no\b)|registered company/g, " "), T = "(balance|statement|financial position)";
  // the heading's words can be read out of order, so the title only needs to be near the word
  const co = new RegExp(`(company|parent)( company)?( only)?('s)? ${T}|balance sheet \\W*(company|parent)|position \\W*(company|parent)\\b`).test(s), gr = /consolidated/.test(s) || new RegExp(`group('s)? ${T}|balance sheet \\W*group`).test(s);
  return gr && !co ? "group" : co ? (gr ? "both" : "company") : "plain";
}
module.exports = { heading };
if (require.main === module) main();
function main() {
const [OUT, ...IN] = process.argv.slice(2), rows = new Map(), C = {}, c = k => C[k] = (C[k] || 0) + 1;
for (const f of IN) for (const l of (f.endsWith(".gz") ? zlib.gunzipSync(fs.readFileSync(f)) : fs.readFileSync(f)).toString().trim().split("\n")) { const t = JSON.parse(l); if (t.set === "big") rows.set(t.company, t); }
const out = [];
for (const t of rows.values()) {
  const y = t.y ? "failed" : "going", r = t.r; if (r.err || r.err2) { c(y + ": no accounts or an error"); continue; }
  if (!(r.filed < t.before)) { c(y + ": filed after the scoring date"); continue; }
  const p = r.ok && ((r.words || []).find(p => p.page === r.page) || (r.words || []).at(-1)); if (!p) { c(y + ": refused by the reader"); continue; }
  const o = { madeUp: r.madeUp, group: t.category === "GROUP", full: t.category !== "MEDIUM", assumeGroup: r.basis === "group" }, q = P.parseBalanceSheet(W(p), o); if (!q.ok) { c(y + ": refused by the reader"); continue; }
  const z = P.parseBalanceSheet(W(p), { ...o, swap: true }); const pages = ((r.extra || {}).pl || []).map(x => ({ page: x.page, words: W(x) })); let pl = (r.details || {}).pl || null;
  if (!pl && P.incomeFrom) pl = P.incomeFrom(pages, { ...o, page: r.page, unit: q.unit || 1 }); if (!pl && !P.incomeFrom) for (const x of pages) if (!pl) pl = P.profitLoss(x.words, q.unit || 1);
  const h = "basis" in q ? (q.basis || "plain") : heading(W(p));   // the reader's own word on whose page it is, once it has one c(y + ": used");
  out.push({ co: t.company, y: t.y, m: t.match, src: t.src || "first", g: t.group, cat: t.category, sic: t.sics, inc: t.inc, filed: r.filed, made: r.madeUp, before: t.before, cur: q.currency, b: pre(q.balanceSheet), p: z.ok ? pre(z.balanceSheet) : null, turn: pl ? pl.turnover : null, pbt: pl ? pl.profit : null, head: h });
}
fs.writeFileSync(OUT, JSON.stringify(out)); console.log(C);
}
