// Reads the balance sheet out of accounts filed as a PDF or on paper (usually scans: pictures of pages), in the visitor's
// browser, with free tools: pdf.js draws the pages, Tesseract turns the pictures into words. Nothing is sent anywhere.
// Two parts: parseBalanceSheet(words, opts) is plain logic over words with positions (tested in tests/test_pdf_reader.mjs);
// readPdf(bytes, opts) finds the right page and feeds it. A result is only used when its figures check each other
// (result.ok): a misread figure must give no score, never a wrong one.
(function (root, factory) { const P = factory(); if (typeof module !== "undefined" && module.exports) module.exports = P; else root.RunwayPdf = P; })(typeof self !== "undefined" ? self : this, function () {
"use strict";
const CDN = "https://cdn.jsdelivr.net/npm/";
const LIB = { pdf: CDN + "pdfjs-dist@4.10.38/build/pdf.min.mjs", pdfWorker: CDN + "pdfjs-dist@4.10.38/build/pdf.worker.min.mjs", wasm: CDN + "pdfjs-dist@4.10.38/",
  tess: CDN + "tesseract.js@7.0.0/dist/tesseract.min.js", tessWorker: CDN + "tesseract.js@7.0.0/dist/worker.min.js", core: CDN + "tesseract.js-core@7.0.0", lang: CDN + "@tesseract.js-data/eng@1.0.0/4.0.0_best_int", quick: "https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_fast@4.1.0" };

// ---- numbers as printed in accounts: 1,234  (1,234)  -  £1,234  1.234 (a comma misread)  {1,234) (a bracket misread)
function number(t) {
  let s = String(t).replace(/[£€$]/g, "").replace(/[‘’'`"“”]/g, "").trim();
  if (/^[-–—_~]{1,3}$/.test(s)) return 0;
  const neg = /^[-–—]?[([{]|[)\]}]$/.test(s) || /^[-–—]\d/.test(s);
  s = s.replace(/[()[\]{}|]/g, "").replace(/^[-–—]/, "").replace(/[.,;:]+$/, "").replace(/\s/g, "");
  if (/^(nil|nif)$/i.test(s)) return 0;
  if (/^[\dOolISB.,]+$/.test(s) && /\d/.test(s)) s = s.replace(/[Oo]/g, "0").replace(/[lI]/g, "1");
  if (/^\d{1,3}([.,]\d{3})+$/.test(s)) s = s.replace(/[.,]/g, "");
  else if (/^\d{1,3}(,\d{3})*\.\d{1,2}$/.test(s)) return (neg ? -1 : 1) * Number(s.replace(/,/g, ""));   // 1,234.5 in accounts shown in millions
  if (!/^\d+$/.test(s)) return null;
  return (neg ? -1 : 1) * Number(s);
}
const median = a => { const b = [...a].sort((x, y) => x - y); return b.length ? b[b.length >> 1] : 0; };
// words { t, x0, y0, x1, y1 } into lines read left to right
function lines(words) {
  const W = words.filter(w => w.t && w.t.trim() && w.x1 > w.x0), h = median(W.filter(w => /\w/.test(w.t)).map(w => w.y1 - w.y0)) || 10;
  // a scan can be slightly tilted: straighten using neighbouring words that sit on one line
  const sl = []; for (const a of W) for (const b of W) if (b.x0 > a.x1 && b.x0 - a.x1 < 25 * h && Math.abs((a.y1 - b.y1)) < 0.5 * h && /\w{3}/.test(a.t) && /\w{3}/.test(b.t) && b.x0 - a.x0 > 6 * h) sl.push((b.y1 - a.y1) / (b.x1 - a.x1));
  const k = sl.length > 8 ? median(sl) : 0;
  const M = W.map(w => ({ ...w, c: (w.y0 + w.y1) / 2 - k * w.x1 })).sort((a, b) => a.c - b.c), out = [];
  for (const w of M) { const L = out[out.length - 1]; if (L && Math.abs(w.c - L.c) < 0.6 * h) { L.w.push(w); L.c += (w.c - L.c) / L.w.length; } else out.push({ c: w.c, w: [w] }); }
  for (const L of out) {
    L.w.sort((a, b) => a.x0 - b.x0);
    const m = [];   // glue a number split by the reader ("1," "234") or cut from its bracket
    for (const w of L.w) { const p = m[m.length - 1];
      if (p && w.x0 - p.x1 < 0.45 * h && ((/^[(£-]*\d{1,3}([.,]\d{3})*[.,]$/.test(p.t) && /^\d{3}/.test(w.t)) || (/^[(£]$/.test(p.t) && /^\d/.test(w.t)) || (/^\(?\d[\d.,]*$/.test(p.t) && /^\)$/.test(w.t)))) { p.t += w.t; p.x1 = w.x1; } else m.push({ ...w }); }
    L.w = m;
  }
  out.h = h; return out;
}
const KEYS = [/balance sheet|statement of financial position/, /fixed assets|non.?current assets|tangible assets|property,? plant/, /current assets/, /creditors|current liabilities|payables/, /net (assets|liabilities)|net current|total assets less/, /called.?up|share capital|shareholders|members funds|total equity|capital and reserves|retained earnings|profit and loss/];
// how much a page looks like a balance sheet: 0 to 6, needs figures too
function pageScore(text) { const s = String(text).toLowerCase().replace(/\s+/g, " "); const n = (s.match(/\d{1,3}[.,]\d{3}|\(\d+\)|\b\d{3}\b/g) || []).length; return n < 5 ? 0 : KEYS.filter(k => k.test(s)).length; }

// ---- whose figures a page shows: the whole group's or one company's. Read from the title above the figures, never guessed:
// "group", "company", "both" (side by side) or null (the title doesn't say).
const SHEET = "(?:b\\w{0,2}l\\w{0,4}[ao]nce sheets?|statements? of financial position|statements? of (?:consolidated )?financial position)", INCOME = "(?:(?:statements? of )?profit (?:and|or|&) loss(?: account| statement)?s?|income statements?|statements? of (?:total |other )?comprehensive (?:income|loss)|statements? of (?:income|operations)(?: and [a-z ]+)?)";
const ONE = "(?:parent company|parent|company|charity|partnership|entity)";
const BODY = /^\W*(\w\W+)?(assets|fixed|non.?current|current|tangible|intangible|goodwill|property,? plant|turnover|revenue|continuing) ?(assets|operations|fixed assets)?\W*(\d|$|£|note)/i;
function basisOf(textLines, title) {
  const T = title || SHEET, end = textLines.findIndex((l, i) => i > 0 && BODY.test(l)), top = textLines.slice(0, end > 0 ? end : 14).map(l => l.toLowerCase().replace(/[’'`]s\b/g, "").replace(/[^a-z0-9& ]/g, " ").replace(/\s+/g, " ").trim()), all = top.join(" ");
  const one = re => top.some(l => new RegExp(re).test(l));
  if (new RegExp(`(consolidated|group) (and|&) (the )?${ONE} (only )?${T}|${ONE} (and|&) (consolidated|group) ${T}|${T} (consolidated|group) (and|&) (the )?${ONE}`).test(all)) return "both";
  const g = new RegExp(`consolidated (group )?${T}|statements? of consolidated (financial position|income|comprehensive|profit)|${T} (of the group|consolidated)( |$)`).test(all) || one(`(^(\\w{1,3} )*|limited |ltd |plc |llp |inc |the |\\d )group ${T}`) || one(`${T} (for the )?group$`);
  const c = one(`(^| )${ONE} (only |stand ?alone )?${T}`) || one(`${T} (of the |for the )?${ONE}( only)?$`) || one(`(^| )(separate|unconsolidated) ${T}`);
  return g && c ? "both" : g ? "group" : c ? "company" : null;
}
const textOf = l => l.w.map(w => w.t).join(" ");
// the same from words with positions, which also shows columns headed Group and Company. "words" comes back holding the group's
// columns only when they stand on the left with their own two years; any other layout comes back without words
function sheetBasis(words, madeUp, title) {
  const L = lines(words), T = L.map(textOf), width = Math.max(...words.map(w => w.x1), 1), b = basisOf(T, title), end = T.findIndex((l, i) => i > 0 && BODY.test(l)), head = L.slice(0, end > 0 ? end : 14);
  let G = [], K = [], at = 0;
  for (const l of head) { if (/limited|\bltd|\bplc\b|registered|sheet|statement|account/i.test(textOf(l))) continue; const pick = re => l.w.filter(w => w.x0 > width * 0.3 && re.test(w.t.replace(/[^a-z]/gi, ""))); const g = pick(/^(group|consolidated)$/i), k = pick(/^(company|charity|parent|partnership|trust|llp|association|society|university|college)$/i); if (g.length + k.length > G.length + K.length) { G = g; K = k; at = l.c; } }
  if (!(G.length && K.length)) {
    if (b) return { basis: b, words: b === "both" ? null : words };
    if (G.length > 1) return { basis: "group", words }; if (K.length > 1) return { basis: "company", words };
    // only a group's balance sheet has outside owners in it
    return { basis: !title && /non.?controlling interest|minority interest/i.test(T.join(" ")) && new RegExp(SHEET, "i").test(head.map(textOf).join(" ")) ? "group" : null, words };
  }
  const x = w => (w.x0 + w.x1) / 2, rows = head.map(l => l.w.map((w, i) => ({ w, z: yearOf(l, i, madeUp) })).filter(q => q.z && q.w.x0 > width * 0.3)), Y = rows.find(r => r.length === 4);
  if (Y && Y[0].z.y === Y[2].z.y && Y[1].z.y === Y[3].z.y && Y[0].z.y !== Y[1].z.y && Math.max(...G.map(x)) < Math.min(...K.map(x)) && Math.max(...G.map(x)) < Y[2].w.x0 && Math.min(...K.map(x)) > Y[1].w.x1) { const cut = (Y[1].w.x1 + Y[2].w.x0) / 2; return { basis: "group", words: words.filter(w => x(w) < cut), sideBySide: true }; }
  return { basis: "both", words: null };
}

// opts: madeUp (year end), swap (last year's figures), group: these are group accounts, so only the whole group's sheet will do;
// assumeGroup: the caller has other evidence that a sheet whose title doesn't say is the group's; full: full or group accounts
function parseBalanceSheet(words, opts) {
  const o = opts || {}, b = sheetBasis(words, o.madeUp), use = o.group && b.words ? b.words : words; let r = parseEither(use, o);
  if (!r.ok && (o.group || o.full)) { for (const w of [use, beside(use, o.madeUp)]) if (w && !r.ok) { const q = parseEither(w.map(z => /\d[)\]}]?[!|¦]+$/.test(z.t) ? { ...z, t: z.t.replace(/[!|¦]+$/, "") } : z), { ...o, bare: true }); if (q.ok) r = q; } }   // a second try, for layouts only big companies use
  r.basis = b.basis === "both" ? null : b.basis || (o.group ? (o.assumeGroup ? "group" : null) : "company"); r.words = use;
  // a table in the notes about joint ventures or associates can look just like a balance sheet, and add up
  if (r.ok && (o.full || o.group) && /(summari[sz]ed|aggregated?) (aggregated? |summari[sz]ed )?financial (information|position|statement)/i.test(lines(use).slice(0, 14).map(textOf).join(" "))) { r.ok = false; r.why.push("this is a table in the notes, not the balance sheet"); }
  // full and group accounts are filed by companies too big for this to be pounds: the page is in thousands or millions but the reader missed it
  if (r.ok && (o.full || o.group) && r.unit === 1 && (r.balanceSheet.fixed || 0) + (r.balanceSheet.current || 0) < SMALLEST) { r.ok = false; r.why.push("the figures are too small to be in pounds"); }
  if (o.group && r.basis !== "group") { r.held = r.ok && b.basis === null; r.ok = false; r.why.push(b.basis === null ? "the page doesn't say it is the whole group's" : b.basis === "both" ? "the group's columns weren't found" : "this is the parent company's own balance sheet"); }
  return r;
}
// a balance sheet printed in two halves, assets on the left and debts on the right, each with its own two years: the right half is
// moved underneath the left one, so it reads like any other page. Null when the page isn't laid out like that
function beside(words, madeUp) {
  const L = lines(words), width = Math.max(...words.map(w => w.x1), 1), mid = w => (w.x0 + w.x1) / 2, yr = +(madeUp || "0").slice(0, 4), yearly = w => { const m = w.t.match(/20\d\d/); return m ? +m[0] : null; };
  // three of the four headings are enough: a scan can lose one
  let Y = null, top = -1; L.some((l, i) => { const y = l.w.filter(w => [yr, yr - 1].includes(yearly(w))).map(w => ({ y: yearly(w), x: mid(w), x1: w.x1, y0: w.y0 })); if (y.length < 3 || y[0].y !== yr || y[1].y !== yr - 1) return false;
    if (y.length === 3) { const gap = y[1].x - y[0].x; if (y[2].y === yr - 1) y.splice(2, 0, { ...y[2], y: yr, x: y[2].x - gap }); else y.push({ ...y[2], y: yr - 1, x: y[2].x + gap }); }
    if (y.length !== 4 || y[2].y !== yr || y[3].y !== yr - 1 || y[2].x < y[1].x1) return false; Y = y; top = i; return true; }); if (!Y) return null;
  const col = L.slice(top + 1).flatMap(l => l.w).filter(w => number(w.t) !== null && Math.abs(mid(w) - Y[1].x) < width * 0.05).map(w => w.x1).sort((a, b) => a - b); if (col.length < 6) return null;
  const cut = Math.max(col[Math.floor(col.length * 0.9)], Y[1].x1) + L.h * 0.3, right = L.slice(top + 1).flatMap(l => l.w).filter(w => w.x0 > cut); if (!/liabilit/i.test(right.map(w => w.t).join(" ")) || cut > Y[2].x) return null;
  const moved = new Set(right.map(w => w.x0 + "|" + w.y0)), down = Math.max(...words.map(w => w.y1)) + 2 * L.h - Math.min(...right.map(w => w.y0)), over = Y[2].x - Y[0].x;
  return [...words.filter(w => !moved.has(w.x0 + "|" + w.y0) && !(w.x0 > cut && mid(w) > cut && w.y0 >= Math.min(...Y.map(y => y.y0)) - L.h)), ...right.map(w => ({ ...w, x0: w.x0 - over, x1: w.x1 - over, y0: w.y0 + down, y1: w.y1 + down }))];
}
const SMALLEST = 20000;
// The columns can be split between the two years in more than one plausible way (each year may have an inner column of
// parts and an outer one of totals). Each way is tried; only one whose figures check each other is accepted.
function parseEither(words, opts) {
  const L = lines(words), first = parseWith(words, L, opts || {}, null); if (first.ok) return first;
  let best = first; const g = r => Object.values(r.checks).filter(Boolean).length - Object.values(r.checks).filter(v => !v).length;
  for (const m of first.splits.filter(x => !first.span || (x > first.span[0] && x < first.span[1]))) { const r = parseWith(words, L, opts || {}, m); if (r.ok) return r; if (g(r) > g(best)) best = r; }
  return best;
}
// words that matter on a balance sheet, so that a letter or two misread in one of them doesn't lose the line
const VOCAB = "creditors debtors liabilities assets current amounts amount falling within receivables payables capital reserves provisions inventories tangible intangible earnings shareholders investments account deferred taxation income shareholder equivalents retained called share total stocks accruals prepayments profit members interests funds equity after more less than year asset creditor debtor reserve provision liability receivable payable investment earning accrual directors director property goodwill".split(" ");
const fixWord = new Map();
function known(w) {
  if (w.length < 5 || VOCAB.includes(w)) return w; if (fixWord.has(w)) return fixWord.get(w);
  const max = w.length >= 8 ? 2 : 1; let best = w, bd = max + 1, tie = false;
  for (const v of VOCAB) { if (v.length < 5 || Math.abs(v.length - w.length) > max) continue; let p = [...Array(v.length + 1).keys()];
    for (let i = 1; i <= w.length; i++) { const q = [i]; for (let j = 1; j <= v.length; j++) q[j] = Math.min(p[j] + 1, q[j - 1] + 1, p[j - 1] + (w[i - 1] !== v[j - 1])); p = q; }
    if (p[v.length] < bd) { bd = p[v.length]; best = v; tie = false; } else if (p[v.length] === bd && bd <= max) tie = true; }
  const r = bd <= max && !tie ? best : w; if (fixWord.size > 5000) fixWord.clear(); fixWord.set(w, r); return r;
}
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
// the year (and month, when shown) a word in the headings stands for: 2025, 2025/26, 31.12.25, 31/12/2025, Dec 25, 311225
function yearOf(l, i, madeUp) {
  const t = l.w[i].t.replace(/^\W+/, ""); let m;
  if ((m = t.match(/20(\d\d)\/(\d\d)\D{0,2}$/))) return { y: 2000 + +m[2] };
  if ((m = t.match(/^\d{1,2}[.\/-](\d{1,2})[.\/-](20)?(\d\d)\D{0,2}$/)) && +m[1] >= 1 && +m[1] <= 12) return { y: 2000 + +m[3], m: +m[1] };
  if ((m = t.match(/(20\d\d)\D{0,2}$/))) return { y: +m[1] };
  const mon = w => w && w.t.length > 2 && w.t.length < 10 ? MONTHS.indexOf(w.t.toLowerCase().replace(/^\W+/, "").slice(0, 3)) + 1 : 0;
  if ((m = t.match(/^['’]?(\d\d)\D{0,1}$/)) && i > 0 && mon(l.w[i - 1]) && !(l.w[i + 1] && /^20\d\d/.test(l.w[i + 1].t)) && Math.abs(2000 + +m[1] - +(madeUp || "0").slice(0, 4)) < 2) return { y: 2000 + +m[1], m: mon(l.w[i - 1]) };
  if (madeUp && (m = t.replace(/^(\d{1,2})[.](\d{3,4})$|^(\d{3,4})[.](\d\d)$/, "$1$2$3$4").match(/^(0?[1-9]|[12]\d|3[01])(0?[1-9]|1[0-2])(2\d)$/)) && +m[2] === +madeUp.slice(5, 7) && Math.abs(2000 + +m[3] - +madeUp.slice(0, 4)) < 2) return { y: 2000 + +m[3], m: +m[2] };
  return null;
}
// pounds, thousands or millions, from the headings above the figures; null when they don't say
function unitOf(heads) {
  if (/(^|\s)[£€$EFf]?\s?[^\w\s,.]{0,2}(000|O00|0O0)[’'`]?s?(?=\s|$)|thousands/i.test(heads)) return 1000;
  if (/(^|\s)([£€$]|gbp|eur|usd)\s?[’'‘`]?\s?m(illion|n)?s?[’'`]?(?=\s|$)|in (£ ?)?millions|£[^\n]*\n\W*m( m)+\W*(\n|$)/i.test(heads) || (heads.match(/(^|\s)[EF][’'‘`]?m(?=\s|$)/g) || []).length === 2) return 1e6;
  if (/(^|\s)[£€$](?=\s|$)|(^|\s)GBP(?=\s|$)/.test(heads)) return 1;  // a bare pound sign over the figures
  return null;
}
function parseWith(words, L, o, split) {
  const H = L.h, all = L.map(l => l.w.map(w => w.t).join(" ")).join("\n"), low = all.toLowerCase();
  const width = Math.max(...words.map(w => w.x1), 1);
  // ---- which columns belong to which year
  const yr = o.madeUp ? +o.madeUp.slice(0, 4) : null; let head = null;
  // the two year headings can sit on different lines ("28 June 2025" beside "31 March / 2024"), or read "2025/26"
  const bodyRow = L.findIndex(l => /^\W*(fixed|non.?current|current|tangible|intangible) ?assets/i.test(l.w.map(w => w.t).join(" "))), Y = [];
  L.slice(0, bodyRow > 0 ? bodyRow : L.length).forEach(l => l.w.forEach((w, i) => { const y = yearOf(l, i, o.madeUp); if (y && w.x0 > width * 0.3) Y.push({ w, y: y.y, m: y.m, c: l.c }); }));
  if (o.bare && yr && new Set(Y.map(y => y.y)).size === 1) L.slice(0, bodyRow > 0 ? bodyRow : L.length).forEach(l => { const z = Y.find(q => Math.abs(q.c - l.c) < 0.7 * H); if (z) l.w.forEach(w => { const m = w.t.match(/^(20\d\d)\d$|^\W?0(\d\d)$/), y = m ? +(m[1] || 2000 + +m[2]) : 0; if (y === z.y - 1 && z.y === yr && w.x0 > z.w.x1) Y.push({ w, y, c: l.c }); }); });
  let bestGap = Infinity;
  for (const p of Y) for (const q of Y) { if (q.w.x0 <= p.w.x1 || Math.abs(p.y - q.y) < 1 || Math.abs(p.y - q.y) > 2 || (yr && ![p.y, q.y].includes(yr)) || (yr && Math.max(p.y, q.y) !== yr)) continue;
    const gap = Math.abs(p.c - q.c) - 0.01 * (p.c + q.c); if (Math.abs(p.c - q.c) < 7 * H && gap < bestGap) { bestGap = gap; head = { a: { w: p.w, y: p.y }, b: { w: q.w, y: q.y } }; } }
  // a changed year end can put the same year over both columns: the month above each one tells them apart
  const MON = MONTHS; let sameLeft = null;
  if (!head && yr) for (const p of Y) for (const q of Y) { if (head || p.y !== yr || q.y !== yr || q.w.x0 <= p.w.x1 || Math.abs(p.c - q.c) > 0.7 * H) continue;
    const month = z => { if (z.m) return z.m; let b = null, bd = 6 * H; for (const l of L) if (l.c <= z.c + 0.7 * H && l.c > z.c - 5 * H) for (const w of l.w) { const k = MON.indexOf(w.t.toLowerCase().slice(0, 3)), d = Math.abs((w.x0 + w.x1 - z.w.x0 - z.w.x1) / 2); if (k >= 0 && w.t.length > 2 && d < bd) { bd = d; b = k + 1; } } return b; };
    const a = month(p), b = month(q), m = +o.madeUp.slice(5, 7); if (a && b && a !== b && (a === m || b === m)) { head = { a: { w: p.w, y: yr }, b: { w: q.w, y: yr } }; sameLeft = a === m; } }
  // a company's first accounts have one year only: every total on the page must then stand alone on its line
  const TOT = /net current|total assets less|net \(?(assets|liabilit)|total equity|shareholders?.{0,3} ?funds|members.{0,3} funds/i;
  const near2 = (x, y) => Math.abs(x - y) < 4 * H, signs = [];
  if (!Y.length && bodyRow > 0) for (const l of L.slice(Math.max(0, bodyRow - 4), bodyRow)) { const g = l.w.filter(w => /^[£$€]$/.test(w.t) && w.x0 > width * 0.35); if (g.length) { signs.length = 0; signs.push(...g); } }
  const bare = (signs.length === 1 || signs.length === 2) && signs.every(g => L.filter(l => l.w.some(w => number(w.t) && /\d/.test(w.t) && w.x1 >= g.x0 - 4 * H && near2(w.x1, g.x1))).length > 1) && low.slice(0, low.indexOf("assets") + 1).replace(/\d{8}/g, "").match(/20\d\d/g)?.every(y => y === String(yr)) !== false;
  const solo = !head && !!yr && (bare || Y.some(z => z.y === yr)) && !Y.some(z => z.y !== yr && Math.abs(z.y - yr) < 3) && (() => { let n = 0; for (const l of L) { const v = l.w.filter(w => w.x0 > width * 0.4 && number(w.t) !== null && !/^20\d\d$/.test(w.t) && (Math.abs(number(w.t)) >= 40 || /[.,()]/.test(w.t) || !/\d/.test(w.t))).length; if (TOT.test(l.w.map(w => w.t).join(" "))) { if (v > 1) return false; n += v; } else if (v > 2 && l.w.length < 12) return false; } return n >= 1; })();
  let mid = Infinity, curLeft = true, left = width * 0.35;
  if (head) { const ca = (head.a.w.x0 + head.a.w.x1) / 2, cb = (head.b.w.x0 + head.b.w.x1) / 2; mid = (ca + cb) / 2; curLeft = sameLeft !== null ? sameLeft : head.a.y > head.b.y; }
  const noPrior = solo && !!o.swap;   // one year only: there are no last year's figures to give
  // where columns of figures end (figures are lined up on the right)
  const ends = []; for (const l of L) for (const w of l.w) if (w.x0 > left && /\d[.,]?\d/.test(w.t) && number(w.t) !== null && !/^20\d\d$/.test(w.t) && (Math.abs(number(w.t)) >= 100 || /[.()]/.test(w.t))) { const e = ends.find(c => Math.abs(c.x - w.x1) < 1.3 * H); if (e) { e.x += (w.x1 - e.x) / ++e.n; } else ends.push({ x: w.x1, n: 1 }); }
  const cols = ends.filter(e => e.n > 1).sort((a, b) => a.x - b.x), splits = []; for (let k = 1; k < cols.length; k++) splits.push((cols[k - 1].x + cols[k].x) / 2);
  splits.sort((a, b) => Math.abs(a - mid) - Math.abs(b - mid));
  const byEnd = split !== null; if (byEnd) mid = split;
  // ---- pounds, thousands or millions, from the headings above the figures
  const rows = []; let unit = null, currency = "GBP";
  const lineText = l => l.w.map(w => w.t).join(" "), bodyAt = L.findIndex(l => /^\W*(fixed|non.?current|current|tangible|intangible|called up share capital not) ?(assets|paid)?/i.test(lineText(l)) && !/liabilit/i.test(lineText(l)));
  const heads = L.slice(0, bodyAt > 0 ? bodyAt : Math.max(6, Math.round(L.length * 0.3))).map(lineText).join(" \n ");
  unit = unitOf(heads); if (unit === null && o.bare && /\([£€$] ?m(illions?)?\)/i.test(heads)) unit = 1e6;
  if (/(^|\s)((US)?\$|USD)/.test(heads) && !/£/.test(heads)) currency = "USD"; else if (/€|(^|\s)EUR/.test(heads) && !/£/.test(heads)) currency = "EUR";
  // ---- rows: a label, then this year's figures and last year's
  let noteX = null;
  for (const l of L) { const n = l.w.find(w => /^notes?$/i.test(w.t) && w.x0 > width * 0.25); if (n) { noteX = (n.x0 + n.x1) / 2; break; } }
  for (const l of L) {
    const nums = [], lab = [];
    for (const w of l.w) { const v = number(w.t), isDash = v === 0 && !/\d/.test(w.t), cx = (w.x0 + w.x1) / 2;
      if (v !== null && w.x0 > left * (isDash ? 1.25 : 1) && !(noteX !== null && Math.abs(cx - noteX) < 2.2 * H && Math.abs(v) < 100)) nums.push({ v, x: w.x1, cx, t: w.t }); else lab.push(w.t); }
    // a lone small number left of bigger ones is a note number
    const inCol = n => cols.some(c => Math.abs(c.x - n.x) < 1.3 * H), small = n => Math.abs(n.v) < 40 && n.v !== 0 && !/[,.(]/.test(n.t);
    if (cols.length) { while (nums.length && small(nums[0]) && !inCol(nums[0])) lab.push(nums.shift().t); }
    else while (nums.length > 1 && small(nums[0]) && nums.slice(1).some(n => Math.abs(n.v) >= 100)) lab.push(nums.shift().t);
    const at = n => byEnd ? n.x : n.cx, A = nums.filter(n => at(n) < mid), B = nums.filter(n => at(n) >= mid), now = o.swap ? !curLeft : curLeft, c = head ? (now ? A : B) : solo ? nums : nums.slice(0, 1), p = head ? (now ? B : A) : solo ? [] : nums.slice(1, 2);
    rows.push({ label: lab.join(" ").toLowerCase().replace(/[^a-z&/()'\- ]/g, " ").replace(/\s+/g, " ").replace(/^[^a-z]+/, "").replace(/^([a-z]{1,2} )+(?=[a-z-]{4})/, "").replace(/[a-z]{5,}/g, known).replace(/\bduc\b|\bduo\b/g, "due").replace(/\bonc\b|\bono\b/g, "one").replace(/\b(vear|ycar|yoar|vcar|yearr)\b/g, "year").replace(/\bcarnings\b/g, "earnings").replace(/\b(asscts|assots|asseis)\b/g, "assets").replace(/\b(ner|nct|nel)\b(?= (current|assets|liab))/g, "net").trim(), cur: c.map(n => n.v), prev: p.map(n => n.v), y: l.c });
  }
  rows.forEach((r, i) => { const n = rows[i + 1]; if (n && /less( current)?$/.test(r.label) && /^(current )?liabilit/.test(n.label) && n.cur.length && ![...r.cur, ...r.prev].some(v => v)) { r.cur = []; r.prev = []; } });
  rows.forEach((r, i) => { const a = rows[i - 1], b = rows[i + 1]; if (!a || !b || !(r.cur.length || r.prev.length) || a.cur.length || a.prev.length || b.cur.length || b.prev.length || b.y - a.y > 3.4 * H) return;
    const own = r.label.replace(/[^a-z ]/g, "").trim(), tail = b.label.replace(/^[^a-z]+|[^a-z)]+$/g, "");
    const rest = /^\W*(less than |within |after |more than |than )*(more than )?(one |1 )?(year|vear|ear)\b/.test(tail) || /^\(?(current )?liabilit(y|ies)\)?$/.test(tail) || /^\(?(the )?(parent )?company('s)?( shareholders?)?$|^assets$/.test(tail);
    const open = /(within|after|due|than|one|less|current|current assets|of the|the|parent|more|net|\/|falling)\)?$/.test(a.label);
    if (!r.moved && rest && open && (own.length < 4 || /^(creditors|payables|debtors|receivables)$/.test(own))) { r.label = ((own.length < 4 ? "" : own + " ") + a.label + " " + b.label).trim(); a.label = ""; b.label = ""; } });
  rows.forEach((r, i) => { const a = rows[i - 1], b = rows[i + 1]; if (!a || r.cur.length || r.prev.length || r.label.replace(/[^a-z]/g, "").length < 4 || a.label.replace(/[^a-z]/g, "").length > 2 || !(a.cur.length || a.prev.length)) return;
    const up = r.y - a.y, down = b ? b.y - r.y : 99 * H; if (up < 0.95 * H && up < 0.8 * down && !(rows[i - 2] && !rows[i - 2].cur.length && !rows[i - 2].prev.length && rows[i - 2].label.length > 3 && a.y - rows[i - 2].y < up)) { a.label = r.label; r.label = ""; } });
  // "Creditors: amounts falling due" with its figure, then "after more than one year" on the next line
  rows.forEach((r, i) => { if (!(r.cur.length || r.prev.length) || !/(falling|amounts?|due)$/.test(r.label)) return; const n = rows.slice(i + 1, i + 3).find(q => q.label || q.cur.length || q.prev.length); if (n && !n.cur.length && !n.prev.length && /^(due |falling due )*(within|after|in more)/.test(n.label) && n.y - r.y < 3 * H) { r.label += " " + n.label.replace(/[^a-z ]/g, "").trim(); n.label = ""; } });
  if (o.bare) rows.forEach(r => { r.label = r.label.replace(/\b[a-z]?netassets\b/, "net assets"); });
  // ---- walk down the page
  const f = {}, pr = {}, items = { fixed: [], current: [], credShort: [], credLong: [], equity: [], currentPrior: [], currentLast: [] }, blank = { fixed: [], current: [] }; let sec = null, before = "", beforeAt = -9;
  const last = a => a.length ? a[a.length - 1] : null;
  const put = (k, r, how) => { const v = last(r.cur), q = last(r.prev); if (!(k in f) && v !== null) f[k] = how ? how(v) : v; if (!(k in pr) && q !== null) pr[k] = how ? how(q) : q; };
  const abs = Math.abs;
  // several lines of the same kind (cash, and cash held with restrictions) are added together
  const more = (k, r) => { if (!r.cur.length && !r.prev.length) return; const v = r.cur.length ? r.cur[0] : null, q = r.prev.length ? r.prev[0] : null; if (v !== null) f[k] = (f[k] || 0) + v; if (q !== null) pr[k] = (pr[k] || 0) + q; };
  rows.forEach((r, idx) => {
    let own = r.label; const s = (idx - beforeAt <= 2 && !r.done ? before + " " : "") + own, has = r.cur.length > 0, t = re => re.test(own) || (has && re.test(s));
    const net = re => { const mt = (own.match(re) || s.match(re) || [""])[0]; return v => /liabilit|deficit/.test(mt) && !/asset|fund|equity/.test(mt) && v > 0 ? -v : v; };
    if (!has) { before = own.length > 2 ? own : before; beforeAt = own.length > 2 ? idx : beforeAt; }
    let hit = true;
    // money owed TO the company after a year sits under current assets and is worded like long-term debt
    const lost = /^amounts? falling due within one/.test(own) && !/debtor|receivable/.test(s) && !/debtor|receivable/.test(before);
    const owed = sec === "current" && !lost && !/creditor|payable|liabilit/.test(s) && /within one|after|more than one/.test(own);
    if (t(/total (non.?current|fixed) assets/)) { put("fixed", r); }
    else if (t(/total current assets/)) { put("current", r); }
    else if (t(/total assets less current/)) { put("talcl", r); sec = "after"; }
    else if (t(/net current (assets|liabilit|\(?liab)/) || t(/net current/)) { put("nca", r, net(/net current.*/)); sec = "after"; }
    else if (t(/total assets/)) { put("ta", r); sec = null; }
    else if (t(/total current liabilit/)) { put("credShort", r, abs); sec = "after"; }
    else if (t(/total non.?current liabilit/)) { put("credLong", r, abs); }
    else if (t(/total (liab|habil|hab)/) && !/equity/.test(s)) { put("tl", r, abs); }
    else if (owed) { if (has && !/after|more than one/.test(own)) more("debtors", r); }
    else if (t(/(creditors|payables).*(within|less than) (one|1|year|12|twelve)|due within (one )?year|within (one|1|12|twelve) (year|month)/) && !/debtor|receivable/.test(s) || (lost && (has || /amounts? falling due within one/.test(s)))) { if (has && last(r.cur) < 0) f.shortNeg = true; put("credShort", r, abs); sec = "credShort"; }
    else if (t(/(creditors|payables).*after|(after|more than) (more than )?(one|1) year|amounts? falling due after/) && !/debtor|receivable/.test(s)) { if (has && !("credLong" in f) && last(r.cur) > 0 && f.shortNeg) f.longPos = last(r.cur); put("credLong", r, abs); sec = "credLong"; }
    else if (has && sec === "credShort" && /^provisions?/.test(own)) { /* a line of short-term debts, counted below */ }
    else if (has && /net assets.*(excluding|before)/.test(own)) { /* a subtotal before pensions */ }
    else if (has && /(post.?employment|pension|retirement).*(benefit|asset|surplus)/.test(own) && !/liab|deficit/.test(own) && last(r.cur) > 0 && sec !== "fixed" && sec !== "current") f.pension = last(r.cur);
    else if (has && sec === "equity" && /^(non.?controlling|minority) interests?/.test(own)) { put("nci", r); }
    else if (has && sec === "after" && /^(post.?employment|retirement) benefits?/.test(own) && last(r.cur) < 0) { f.provisions = (f.provisions || 0) + abs(last(r.cur)); }
    else if (t(/provisions? for|^provisions?|^other provisions?|deferred tax(ation)?( liabilit)?|pension (liab|scheme|def)|defined benefit/) && sec !== "current" && sec !== "fixed") { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); sec = has ? "after" : "prov"; }
    else if (t(/accruals and deferred income/) && (sec === "after" || sec === "credLong")) { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); }
    else if (t(/net (assets|liabilit|\(?liab|\(?assets)/)) { put("net", r, net(/net .*/)); sec = "equity"; }
    else if (/^capital and reserves$/.test(own) && !has) sec = "equity";
    else if (/total equity.{0,20}liabilit/.test(own) || (has && /total equity.{0,20}liabilit/.test(s))) { /* the same as total assets, not the net assets */ }
    else if (t(/total (shareholders?|members?|equity)|shareholders?.{0,3} ?(funds|deficit|equity)|members.{0,3} (funds|interests)|equity shareholders|total equity|capital employed|^capital and reserves$/)) { if (o.bare && has && !/total|equity|funds|deficit|interests|employed/.test(own)) { sec = "equity"; if (/profit (and|&) loss|retained/.test(own)) put("reserve", r); } else if (!/attributable/.test(own)) put("equity", r, net(/deficit/)); else if (has) f.owners = last(r.cur); }
    else if (o.bare && has && /^equity attributable to (the )?(share|equity ?|ordinary share)holders/.test(own)) f.owners = last(r.cur);
    else if (t(/^capital and reserves|^equity$|^reserves$/) && !has) sec = "equity";
    else if (t(/profit (and|&) loss|p ?& ?l|retained (earnings|profit|loss)|accumulated (loss|deficit|profit)|income and expenditure|revenue reserve/)) { if (sec === "equity" || !sec) put("reserve", r); }
    else if (has && /^prepayments (and|&) accrued/.test(own) && (sec !== "current" || blank.current.length || rows.some((q, j) => j < idx && /^current assets/.test(q.label) && q.cur.length))) f.prepaid = last(r.cur);
    else if (/^(fixed|non.?current) assets/.test(own)) { sec = "fixed"; if (has) { put("fixed", r); } }
    else if (/^current assets/.test(own)) { sec = "current"; if (has) put("current", r); }
    else if (/^current liabilit/.test(own)) { sec = "credShort"; if (has) put("credShort", r, abs); }
    else if (/^non.?current liabilit/.test(own)) { sec = "credLong"; if (has) put("credLong", r, abs); }
    else if (sec === "current" && t(/^stocks?|^inventor|work in progress/)) put("stocks", r);
    else if (sec === "current" && t(/debtors|receivable/)) { if (!/after|more than one/.test(s)) more("debtors", r); }
    else if (sec === "current" && t(/cash/)) more("cash", r);
    else hit = false;
    const under = /[a-z]{4}/.test(s) && beforeAt === idx - 1 && !/(assets|creditors|payables|debtors|receivables|liabilities)$/.test(before);
    if (has) { r.done = true; beforeAt = -9; }
    if (has && (sec === "fixed" || sec === "current")) {
      const v = last(r.cur);
      if (own.replace(/[^a-z]/g, "").length < 3 && !under) blank[sec].push(v);
      else if (!/total|^(fixed|non.?current|current) assets/.test(own)) { items[sec].push(r.cur[0]); if (sec === "current") items.currentLast.push(v); }
    }
    if (has && sec === "equity" && own.replace(/[^a-z]/g, "").length > 3 && !/^net |total|shareholders?.{0,3} ?(funds|deficit)|members.{0,3} (funds|interest)|^equity$|capital employed|^capital and reserves/.test(own) && !("equityDone" in f)) items.equity.push(last(r.cur));
    if (has && sec === "equity" && /total|shareholders?.{0,3} ?(funds|deficit)|members.{0,3} (funds|interest)/.test(own)) f.equityDone = 1;
    if (sec === "current" && r.prev.length && !/total|^current assets/.test(own)) { if (own.replace(/[^a-z]/g, "").length < 3 && !under) f.currentPrior = last(r.prev); else items.currentPrior.push(r.prev[0]); }
    if (sec === "current" && r.prev.length && /^total current assets|^current assets/.test(own)) f.currentPrior = last(r.prev);
    if (has && (sec === "credShort" || sec === "credLong") && !/total assets|net current|accruals and def/.test(own) && !(sec === "credLong" && /provision/.test(own))) items[sec].push(abs(last(r.cur)));
  });
  // ---- several figures on the page can be the one wanted (a line, a subtotal, a total under a repeated heading). Every
  // candidate is tried, and the set that satisfies the balance sheet's own sums wins. "d" marks a figure worked out from others.
  if (f.net === 0) delete f.net; if (f.equity === 0) delete f.equity;   // a smudge read as a dash
  if (f.nca === 0 && !((blank.current.includes(f.credShort)) || f.current === f.credShort)) delete f.nca; if (f.talcl === 0) delete f.talcl;
  const tol = rows.some(r => [...r.cur, ...r.prev].some(v => v % 1)) ? 0.25 : 2, near = (a, b) => abs(a - b) <= tol, sum = a => a.reduce((x, y) => x + y, 0), derived = {};
  for (const k of ["fixed", "current"]) if (!(k in f) && blank[k].length === 1) f[k] = blank[k][0];
  const block = {}; if (o.group) rows.forEach((r, i) => { const m = !last(r.cur) && r.label.match(/^(current liabilit|non.?current liabilit|equity$|capital and reserves$)/); if (!m) return; const run = [];
    for (const q of rows.slice(i + 1, i + 20)) { const v = last(q.cur), bare = q.label.replace(/[^a-z]/g, "").length < 3; if (v === null) { if (/liabilit(y|ies)$|assets$|^equity/.test(q.label) && !q.prev.length) return; continue; }
      if (bare && run.length > 1 && near(sum(run), v)) { block[/^current/.test(m[0]) ? "short" : /^non/.test(m[0]) ? "long" : "equity"] = /^(eq|ca)/.test(m[0]) ? v : abs(v); return; } if (bare || /^total|^net /.test(q.label)) return; run.push(v); } });
  if (block.equity && !("net" in f) && !("equity" in f)) f.net = f.equity = block.equity;
  // the total under "Current liabilities" or "Non-current liabilities" that has no words beside it, as big groups print it. Its lines
  // may hold a misread figure, so it is believed only when the whole balance closes with every figure read off the page (closes, below)
  const under2 = {}; if (o.bare) rows.forEach((r, i) => { const m = !r.cur.length && !r.prev.length && r.label.match(/^(non.?)?current liabilit(y|ies)$/); if (!m) return; let n = 0, v = null;
    for (const q of rows.slice(i + 1, i + 20)) { const x = last(q.cur), bare = q.label.replace(/[^a-z]/g, "").length < 3; if (!bare && (/^(total|net) |^(non.?)?current (assets|liabilit)|^equity|^capital|^shareholders/.test(q.label))) break; if (x === null) continue; if (!bare) { if (v !== null) break; n++; } else if (n > 1 && x) v = abs(x); }
    if (v !== null) under2[m[1] ? "long" : "short"] = v; });
  if (o.bare) {
    // things held for sale stand on a line of their own beside the current assets and the debts: counted with them when the totals say so
    for (const q of rows) { const v = last(q.cur); if (!v || !/held for sale/.test(q.label)) continue; const debt = /liabilit/.test(q.label);
      if (!debt && ["fixed", "current", "ta"].every(k => k in f) && !near(f.fixed + f.current, f.ta) && near(f.fixed + f.current + abs(v), f.ta)) f.current += abs(v);
      if (debt && ["credShort", "credLong", "tl"].every(k => k in f) && !near(f.credShort + f.credLong, f.tl) && near(f.credShort + f.credLong + abs(v), f.tl)) f.credShort += abs(v); }
    if (!("net" in f) && !("equity" in f) && "owners" in f && !("nci" in f) && "ta" in f && "tl" in f && near(f.ta - f.tl, f.owners)) f.net = f.equity = f.owners;
    // debts and shareholders' money both printed in brackets, and the total of the second with no words beside it
    if (!("net" in f) && !("equity" in f) && "ta" in f && "tl" in f) { const i = rows.findIndex(r => /^equity$/.test(r.label) && !r.cur.length); if (i > 0) { let n = 0; for (const q of rows.slice(i + 1, i + 12)) { const v = last(q.cur); if (/liabilit/.test(q.label)) break; if (v === null) continue; if (q.label.replace(/[^a-z]/g, "").length > 2) n++; else if (n > 1 && near(f.ta - f.tl, abs(v))) { f.net = f.equity = f.ta - f.tl; break; } } } }
  }
  const C = { fixed: [], current: [], credShort: [], credLong: [], provisions: [] };
  const add = (k, v, d) => { if (v === null || v === undefined || !Number.isFinite(v)) return; const h = C[k].find(c => c.v === v); if (h) { if (!d) h.d = null; } else C[k].push({ v, d: d || null }); };
  add("fixed", f.fixed); blank.fixed.forEach(v => add("fixed", v)); if (items.fixed.length) { add("fixed", sum(items.fixed), "items"); if (items.fixed.length === 1) add("fixed", items.fixed[0]); }
  add("current", f.current); blank.current.forEach(v => add("current", v)); if (items.current.length) { add("current", sum(items.current), "items"); if (items.current.length === 1) add("current", items.current[0]); }
  add("credShort", f.credShort); items.credShort.forEach(v => add("credShort", v)); if (items.credShort.length > 1) add("credShort", sum(items.credShort), "items");
  add("credLong", f.credLong); items.credLong.forEach(v => add("credLong", v)); if (items.credLong.length > 1) add("credLong", sum(items.credLong), "items");
  if (f.longPos) add("credLong", -f.longPos);   // printed without brackets beside bracketed debts: money owed to the company
  if ("tl" in f && "credShort" in f) add("credLong", f.tl - f.credShort, "tl");
  else if ("tl" in f) items.credShort.forEach((v, k) => { if (k > 1 && near(sum(items.credShort.slice(0, k)), v) && v < f.tl) { add("credLong", f.tl - v, "tl"); C.credShort = C.credShort.filter(c => c.v !== f.tl); } });   // short-term debts with a total but no words beside it
  if ("talcl" in f && "nca" in f) add("fixed", f.talcl - f.nca, "talcl"); if ("ta" in f && "current" in f) add("fixed", f.ta - f.current, "ta");
  if ("ta" in f && "fixed" in f) add("current", f.ta - f.fixed, "ta"); if ("nca" in f && "credShort" in f) add("current", f.nca + f.credShort, "nca");
  if ("nca" in f && "current" in f) add("credShort", f.current - f.nca, "nca");
  if (!/fixed assets|non.?current assets|tangible/.test(low) || !C.fixed.length) add("fixed", 0);
  const noDebts = !/creditor|credltor|payable|falling due|current liab|loans?|borrowing|overdraft/.test(low.replace(/less current liab|debtors[^\n]*|net current (assets\W*)?liab|receivable[^\n]*/g, "")); const lowS = low.replace(/net current[^\n]*|less current[^\n]*|(debtors|receivable)[^\n]*/g, ""), noShort = !/within (one|1|12|twelve)|less than one|due within|current liab|overdraft/.test(lowS) && !("credShort" in f) && !/(creditors|payables)(?![^\n]*(after|more than))/.test(lowS); if ((noDebts || noShort) && !("credShort" in f)) add("credShort", 0);
  const noCurrent = !/debtor|receivable|cash|stocks?\b|inventor|prepay/.test(low) && !/(^|\n)\W*(total )?current assets/.test(low); if (noCurrent && !C.current.length) add("current", 0);
  // debts in the layout big groups use: a heading, its lines, and their total with no words beside it. Counted only when the lines add up to it
  if (block.short) add("credShort", block.short); if (block.long) add("credLong", block.long);
  if (under2.short) add("credShort", under2.short); if (under2.long) add("credLong", under2.long);
  add("credLong", 0); add("provisions", f.provisions); add("provisions", 0); if (f.pension) add("provisions", (f.provisions || 0) - f.pension);
  const oneDigit = (u, v) => { const p = String(Math.abs(u)), q = String(Math.abs(v)); return u !== v && p.length === q.length && p.length > 3 && [...p].filter((x, i) => x !== q[i]).length === 1; };
  for (const [k, w] of [["credShort", "current" in f && "nca" in f ? f.current - f.nca : NaN], ["current", "nca" in f && "credShort" in f ? f.nca + f.credShort : NaN]]) if (k in f && oneDigit(f[k], w)) { const h = C[k].find(c => c.v === w); if (h && h.d === "nca") h.d = "digit"; }
  if (!("net" in f) && !("equity" in f)) { const base = "talcl" in f ? f.talcl : f.nca, from = rows.findIndex(r => /total assets less|net current/.test(r.label)); let run = [];
    if (base !== undefined && from > 0) for (const r of rows.slice(from + 1)) { const v = last(r.cur); if (v === null) continue; if (r.label.replace(/[^a-z]/g, "").length < 3 || /^total (charity |the )?funds?/.test(r.label)) { if (run.length && run.some((_, i) => near(sum(run.slice(i)), v))) { f.net = v; f.equity = v; } } else run.push(v); if (run.length > 8) break; }
    if (!("net" in f) && base !== undefined && items.equity.length && near(sum(items.equity), base)) { f.net = base; f.equity = base; } }
  // a group's own shareholders and outside owners of its subsidiaries together own its net assets
  if ("net" in f && "equity" in f && "nci" in f && !near(f.net, f.equity) && near(f.equity + f.nci, f.net)) f.equity = f.net;
  if ("net" in f && "equity" in f && oneDigit(f.net, f.equity) && items.equity.length > 1) { if (near(sum(items.equity), f.net)) f.equity = f.net; }
  // the owners' share misread by one digit, on a page where total assets less total debts is exactly the net assets printed
  if (o.bare && ["net", "equity", "nci", "ta", "tl"].every(k => k in f) && near(f.ta - f.tl, f.net) && oneDigit(f.equity, f.net - f.nci)) f.equity = f.net;
  if (!("net" in f) && "equity" in f) { f.net = f.equity; derived.net = "equity"; }
  const test = (a, c, l, g, p) => { const q = {}; const e = f.prepaid || 0; q.adds = near(a.v + c.v + e - l.v - g.v - p.v, f.net);
    if ("equity" in f && derived.net !== "equity") q.equity = near(f.equity, f.net);
    if ("nca" in f && !["nca", "digit"].includes(c.d) && !["nca", "digit"].includes(l.d)) q.nca = near(c.v + e - l.v, f.nca);
    if ("talcl" in f && a.d !== "talcl") q.talcl = near(a.v + c.v + e - l.v, f.talcl);
    if ("ta" in f && a.d !== "ta" && c.d !== "ta") q.ta = near(a.v + c.v, f.ta);
    if ("tl" in f && g.d !== "tl") q.tl = near(l.v + g.v + p.v, f.tl) || near(l.v + g.v, f.tl);
    if (!a.d && items.fixed.length > 1 && near(sum(items.fixed), a.v)) q.fixedItems = true;
    if (!c.d && items.current.length > 1 && (near(sum(items.current), c.v) || (o.group && near(sum(items.currentLast), c.v)))) q.currentItems = true;
    if (!l.d && items.credShort.length > 2 && items.credShort.some((v, k) => k > 0 && v === l.v && near(sum(items.credShort.slice(0, k)), v))) q.credItems = true;
    if (!q.credItems && !l.d && block.short === l.v) q.credItems = true;
    return q; };
  f.credShort0 = f.credShort;
  const need = C.fixed.length && C.current.length && C.credShort.length && "net" in f, why = []; let checks = {}, top1 = -99, win = null;
  if (need) for (const a of C.fixed) for (const c of C.current) for (const l of C.credShort) for (const g of C.credLong) for (const p of C.provisions) {
    const q = test(a, c, l, g, p), t = Object.values(q), sc = (q.adds ? 10 : 0) + t.filter(Boolean).length - 3 * t.filter(v => !v).length - sum([a, c, l, g].map(z => !z.d ? 0 : z.d === "items" ? 0.3 : z.d === "digit" ? 0.6 : 1.5)) - (["nca", "digit"].includes(c.d) && items.current.length > 1 && !near(sum(items.current), c.v) ? 2.5 : 0);
    if (sc > top1) { top1 = sc; checks = q; win = { a, c, l, g, p }; } }
  if (win && (win.a.v < 0 || win.c.v < 0 || win.l.v < 0)) win = null, checks = {};
  if (win) { for (const [k, z] of [["fixed", win.a], ["current", win.c], ["credShort", win.l], ["credLong", win.g], ["provisions", win.p]]) { f[k] = z.v; if (z.d) derived[k] = z.d; } }
  if (win && f.pension && f.provisions < (win.p.v + f.pension) && near(win.p.v, win.p.v) && C.provisions[C.provisions.length - 1] === win.p) { f.provisions = win.p.v + f.pension; f.fixed += f.pension; }   // a pension surplus is an asset, not a negative debt
  const good = Object.values(checks).filter(Boolean).length, wrong = Object.entries(checks).filter(([, v]) => !v).map(([k]) => k), worked = Object.keys(derived).filter(k => derived[k] !== "items" && derived[k] !== "digit" && !(k === "net" && derived.net === "equity")).length;
  if (!need) why.push("not every main figure was found"); if (need && !checks.adds) why.push("the figures don't add up"); if (wrong.length) why.push("these don't agree: " + wrong.join(", "));
  if (noPrior) why.push("the page has one year only");
  if (unit === null) why.push("the page doesn't say whether figures are pounds or thousands");
  if (yr && !head && !solo) why.push("the year columns weren't found"); if (good < 2 + worked) why.push("too few cross-checks");
  // current assets and short-term debts must both be read off the page and agree with a third figure: a pair worked out from
  // each other can mix two years and still add up
  // no line for net current assets because nothing else is on the page: the balance itself is the check
  const plain = win && checks.adds && checks.equity && !win.c.d && !win.l.d && win.a.v === 0 && win.g.v === 0 && win.p.v === 0 && !/fixed assets|non.?current|tangible|after more|provision/.test(low);
  const fixedDigit = win && [win.c, win.l].filter(z => z.d === "digit").length === 1 && checks.adds && checks.talcl && checks.equity && !win.a.d && items.current.length > 0 && near(sum(items.current), win.c.v) && (items.current.length > 1 || blank.current.some(v => near(v, win.c.v)));
  if (win && [win.c, win.l].some(z => z.d && z.d !== "items" && !(z.d === "digit" && fixedDigit))) why.push("current assets or short-term debts weren't read directly");
  // five figures, each read off the page on its own, that close to the last digit printed: nothing here was worked out from another
  const closes = win && checks.adds && !wrong.length && ![win.a, win.c, win.l, win.g, win.p].some(z => z.d) && under2.short === win.l.v && under2.long === win.g.v && win.p.v === 0 && win.a.v > 0 && win.g.v > 0 && (checks.fixedItems || checks.currentItems || checks.ta || checks.talcl);
  if (win && !(checks.nca || fixedDigit || plain || closes || (checks.talcl && checks.currentItems && checks.adds && checks.credItems && !win.c.d && !win.l.d && checks.fixedItems) || (checks.talcl && checks.currentItems && checks.adds && !win.c.d && !win.l.d && (win.l.v === f.credShort0 || win.l.v === 0 && noShort) && (checks.fixedItems || (win.a.v === 0 && !/fixed assets|non.?current assets|tangible/.test(low)))) || (noDebts && checks.adds && checks.currentItems && win.a.v === 0) || (checks.ta && (checks.credItems || (checks.tl && win.l.v === f.credShort0 && win.l.v !== 0))))) why.push("nothing on the page confirms current assets and short-term debts");
  if (win && items.current.length > 1 && !checks.currentItems && !(win.c.d === "items" && (checks.nca || checks.ta))) why.push("the lines under current assets don't add up to their total");
  // one line under current assets: it must be the same as their total, which other sums have confirmed
  if (win && items.current.length === 1) for (const k of ["stocks", "debtors", "cash"]) if (k in f && !near(f[k], win.c.v)) { if (oneDigit(f[k], win.c.v)) f[k] = win.c.v; else delete f[k]; }
  if (win && items.current.length > 1 && !near(sum(items.current), win.c.v) && near(sum(items.currentLast), win.c.v)) for (const k of ["stocks", "debtors", "cash"]) if (items.current.some((v, i) => v !== items.currentLast[i] && v === f[k])) delete f[k];   // a stray figure sat beside this one
  const parts = ["stocks", "debtors", "cash"].filter(k => k in f);
  if (need && sum(parts.map(k => f[k])) > f.current * 1.02 + 1) { why.push("current assets don't cover their parts"); }
  // figures no other sum covers are only passed on when their own lines add up; otherwise they are left out
  if ("reserve" in f && "net" in f) { const rest = sum(items.equity) - f.reserve; if (!near(sum(items.equity), f.net)) { const v = f.net - rest; if (items.equity.length > 1 && oneDigit(f.reserve, v)) f.reserve = v; else if (near(abs(f.reserve) * -1 + rest, f.net)) f.reserve = -abs(f.reserve); else { f.reserveUnsure = f.reserve; delete f.reserve; } } }
  if ("cash" in pr && !(items.currentPrior.length === 1 || ("currentPrior" in f && near(sum(items.currentPrior), f.currentPrior)))) delete pr.cash;
  const ok = !why.length, bs = {};
  for (const [k, from] of [["fixed", "fixed"], ["current", "current"], ["stocks", "stocks"], ["debtors", "debtors"], ["cash", "cash"], ["credShort", "credShort"], ["credLong", "credLong"], ["provisions", "provisions"], ["equity", "net"], ["reserve", "reserve"], ["prepaid", "prepaid"]]) bs[k] = from in f ? Math.round(f[from] * (unit || 1)) : null;
  bs.cashPrior = "cash" in pr ? Math.round(pr.cash * (unit || 1)) : null;
  return { ok, why, splits, span: head ? [head.a.w.x0, head.b.w.x1] : null, balanceSheet: bs, unit, currency, checks, derived, rows, text: all };
}

// ---- the browser half
const load = src => new Promise((y, n) => { const s = document.createElement("script"); s.src = src; s.onload = y; s.onerror = () => n(new Error("couldn't load " + src)); document.head.appendChild(s); });
const wordsOf = d => { const o = []; for (const b of d.blocks || []) for (const p of b.paragraphs || []) for (const l of p.lines || []) for (const w of l.words || []) o.push({ t: w.text, x0: w.bbox.x0, y0: w.bbox.y0, x1: w.bbox.x1, y1: w.bbox.y1, conf: w.confidence }); return o; };
// two sets of readers: a quick one that only looks at the top of each page for its title, a careful one for the balance sheet
const POOLS = {};
function pool(lib, kind) {
  return POOLS[kind] || (POOLS[kind] = (async () => { if (typeof Tesseract === "undefined") await load(lib.tess);
    const n = kind === "quick" ? Math.max(2, Math.min(6, (navigator.hardwareConcurrency || 4) - 2)) : 2;
    return Promise.all(Array.from({ length: n }, async () => { const w = await Tesseract.createWorker("eng", 1, { workerPath: lib.tessWorker, corePath: lib.core, langPath: kind === "quick" ? lib.quick : lib.lang, gzip: kind !== "quick", cachePath: "runway-" + kind, cacheMethod: "write" }); await w.setParameters({ tessedit_pageseg_mode: "6", preserve_interword_spaces: "1" }); return w; })); })().catch(e => { delete POOLS[kind]; throw e; }));
}
const TITLE = /balance\s*sheet|statement of (consolidated |company )?financial position|(consolidated|group|company) financial position/i, NOT_TITLE = /notes to the|contents|independent auditor|directors.? report|strategic report|statement of changes|cash ?flow/i;
// ---- average staff numbers: "... was 12 (2024: 10)", "was NIL (2025 - NIL)", or a table whose total row follows. Checked against
// 424 companies' electronic figures: 418 the same (23 December 2026)
const SN='(nil|none|no|\\d[\\d,]*(?:\\.0+)?)', sval=t=>/^n/i.test(t)?0:+t.replace(/\.0+$/,'').replace(/[^\d]/g,'');
const STAFF_LINE = /average.{0,60}(number|employ|staff|persons)|number of (employees|persons|staff)|employees during/i;
function staffNumbers(staff, madeUp){const Y=madeUp.slice(0,4),PY=String(+Y-1);let table=null;
 for(const [,raw] of staff||[]){let s=raw.replace(/\s+/g,' ');const i=s.search(STAFF_LINE);if(i<0)continue;s=s.slice(i);const flat=s.replace(/\s*\|\s*/g,' ').slice(0,330);
  const re=new RegExp('(?:was|were|is|to|as|totall?ed|year|period)\\s*[:\\-;.]?\\s*'+SN+'\\s*(?:employees|persons|people|staff)?\\s*[\\(\\[{]\\s*(?:[^\\d\\)]{0,14})?(?:\\d\\d?[./]\\d\\d?[./])?(?:20)?\\d\\d\\s*[:;\\-–—=.,]*\\s*'+SN+'(?![\\d/])','i');
  let m=flat.match(re);if(m&&sval(m[1])<2e5&&sval(m[2])<2e5)return{cur:sval(m[1]),prev:sval(m[2])};
  m=flat.match(new RegExp('(?:year|period|company)[^.|\\d]{0,24}(?:was|were|to)\\s*[:\\-]?\\s*'+SN+'\\s*[.(]','i'));const single=m&&!/^20\d\d$/.test(m[1])?{cur:sval(m[1]),prev:null}:null;
  const L=s.split('|').map(x=>x.trim()).slice(0,14);let first=null,tot=null;
  for(const [k,l] of L.entries()){if(first&&/wages|salar|£|pension|remuneration|cost|\bnotes?\b|intangible|tangible|debtors|creditors|investment/i.test(l))break;if(!first&&k>8)break;
   if(/^\W*(\d{1,2}[.\/]\d{1,2}[.\/]\d{2,4}\W*)+$|^\W*(20\d\d\W*)+$|jan|feb|mar\b|april|june|july|aug|sept|oct|nov|dec/i.test(l)||(/20\d\d/.test(l)&&!/\d+\s+\d+\s*$/.test(l.replace(/20\d\d/g,''))))continue;
   const w=l.replace(/\bi\)$/,'0').replace(/^\W*\d{1,2}[.\s]\s*(?=[A-Za-z])/,'');const mm=w.match(/^(.*?)(?:^|\s)(\d[\d,]*|-|nil)\s+(\d[\d,]*|-|nil)\W*$/i);if(!mm||/20\d\d/.test(mm[2]+mm[3]))continue;const p={cur:/^\d/.test(mm[2])?sval(mm[2]):0,prev:/^\d/.test(mm[3])?sval(mm[3]):0};
   if(p.cur>2e5||p.prev>2e5)continue;if(!first)first=p;if(!mm[1].trim()||/total|average/i.test(mm[1]))tot=p;}
  const r=tot||first;if(r)return r;if(single&&!table)table=single;}
 return table}
const staffLines = (rows, page) => rows.map((x, i) => STAFF_LINE.test(x) ? [page, rows.slice(i, i + 14).join(" | ").slice(0, 700)] : null).filter(Boolean);
// sales and profit before tax for this year, from the words of a profit and loss page (the big-company model, big/PLAN.md).
// This year's column is found by the year above it; when that isn't clear, or a year has several columns and none is their total,
// the figure is left out
const PL_TITLE = /profit (and|&) loss account|income statement|statement of (total )?comprehensive income|statement of income|statements? of profit (or|and|&) loss/i;
function profitLoss(words, unit, madeUp) {
  const L = lines(words), H = L.h, width = Math.max(...words.map(w => w.x1), 1), yr = madeUp ? +madeUp.slice(0, 4) : null; if (!yr) return null;
  const label = l => l.w.filter(w => w.x0 < width * .55 && /[a-z]/i.test(w.t)).map(w => w.t).join(" ").toLowerCase(), mid = w => (w.x0 + w.x1) / 2;
  const body = L.findIndex(l => /^\W*((group|total) )?(turnover|revenue)|cost of sales|^\W*(gross|operating) (profit|loss)|before (income )?tax/.test(label(l)) && l.w.some(w => w.x0 > width * .45 && /\d/.test(w.t))); if (body < 1) return null;
  const Y = []; L.slice(0, body).forEach(l => l.w.forEach((w, i) => { const y = yearOf(l, i, madeUp); if (y && w.x0 > width * .3) Y.push({ x: mid(w), y: y.y, c: l.c }); }));
  let pair = null, gap = Infinity; for (const p of Y) for (const q of Y) { if (p.y !== yr || q.y >= yr || q.y < yr - 2) continue; const g = Math.abs(p.c - q.c) - .01 * (p.c + q.c); if (Math.abs(p.c - q.c) < 7 * H && Math.abs(p.x - q.x) > 3 * H && g < gap) { gap = g; pair = [p, q]; } }
  if (!pair) return null;
  const heads = Y.filter(z => pair.some(p => p.y === z.y && Math.abs(p.c - z.c) < 1.2 * H)), cur = heads.filter(z => z.y === yr).map(z => z.x), old = heads.filter(z => z.y !== yr).map(z => z.x);
  if (!(Math.max(...cur) < Math.min(...old) || Math.max(...old) < Math.min(...cur))) return null;   // the years take turns
  const first = Math.max(...cur) < Math.min(...old), cut = first ? (Math.max(...cur) + Math.min(...old)) / 2 : (Math.max(...old) + Math.min(...cur)) / 2;
  const own = unitOf(L.slice(0, body).map(textOf).join(" \n ")); if (own !== null && own !== unit) return null;
  let noteX = null; for (const l of L.slice(0, body + 1)) { const n = l.w.find(w => /^notes?\W*$/i.test(w.t) && w.x0 > width * .25); if (n) { noteX = mid(n); break; } }
  const total = v => { const z = v[v.length - 1]; if (v.length === 1) return z; return v.slice(0, -1).reduce((a, b) => a + b, 0) === z ? z : null; };   // before special items, special items, total
  const get = (re, not) => { for (const [k, l] of L.entries()) { if (k < body - 1) continue; let lab = label(l); if (k && /before$/.test(label(L[k - 1]).trim()) && !L[k - 1].w.some(w => w.x0 > width * .45 && /\d/.test(w.t))) lab = label(L[k - 1]).trim() + " " + lab; if (!re.test(lab) || not.test(lab)) continue;
    const v = l.w.filter(w => w.x0 > width * .4).map(w => ({ v: number(w.t), x: mid(w), t: w.t })).filter(q => q.v !== null), n0 = v[0];
    if (v.length > 1 && /^\d{1,2}([.,]\d{1,2})?$/.test(n0.t) && (v.length % 2 || (v.length > 2 && Math.max(...v.slice(1).map(q => Math.abs(q.v))) >= 1000) || (noteX !== null ? Math.abs(n0.x - noteX) < 2.2 * H : n0.x < Math.min(...cur, ...old) - 5 * H))) v.shift();   // a note number
    else if (v.length > 2 && v.length % 2 && n0.v === 0 && n0.x < Math.min(...cur, ...old) - 3 * H) v.shift();   // a smudge or dash where a note number goes
    if (v.length < 2) continue; let a = v.filter(q => q.x < cut), b = v.filter(q => q.x >= cut);
    if (a.length !== b.length && v.length % 2 === 0 && v.length > 2) return null;
    if (v.length === 2 && a.length !== 1) { const h = [...cur, ...old].sort((p, q) => p - q); if (Math.abs(v[0].x - v[1].x) < .6 * (h[h.length - 1] - h[0])) return null; a = [v[0]]; b = [v[1]]; }   // figures a little off their headings
    if (!a.length || !b.length) return null;
    const now = total((first ? a : b).map(q => q.v)), then = total((first ? b : a).map(q => q.v)); if (now === null) return null;
    if (/loss/.test(lab) && !/profit|income/.test(lab) && now > 0) { if (then !== null && then < 0) return null; return Math.round(-now * unit); }   // "Loss before tax 1,234": printed without brackets
    return Math.round(now * unit); } return null; };
  const r = { turnover: get(/^\W*(group |total )?(turnover|revenue)/, /share of|joint venture/), profit: get(/before (income )?tax/, /comprehensive|exceptional|adjusted|underlying|share of/) };
  return r.turnover !== null || r.profit !== null ? r : null;
}
// The same from several pages ({ page, words }, nearest the balance sheet first). For group accounts, only a page for the whole group:
// one that says so, or one whose title doesn't say and comes before the group's balance sheet (the parent's own pages come after it)
function incomeFrom(pages, o) {
  let held = null; const said = o.group && pages.some(p => sheetBasis(p.words, o.madeUp, INCOME).basis === "group");
  for (const p of pages) { const b = o.group ? sheetBasis(p.words, o.madeUp, INCOME) : null; if (b && (b.basis === "company" || !b.words)) continue;
    const r = profitLoss(b ? b.words : p.words, o.unit || 1, o.madeUp); if (!r) continue; r.page = p.page; r.basis = b ? b.basis : "company"; if (!b || b.basis === "group") return r; if (!held && !said && p.page < o.page) held = r; }
  return held;
}
// the auditor's own heading, on a line of its own: a sentence that only mentions the words is not a warning
const GC_LINE = /^\W*(\w{1,3}\W+)?material uncertaint(y|ies) (related|relating|in relation) to (the )?going concern\W*(\w{1,2}\W*)?$/i;
const gcHeading = textLines => textLines.some((l, i) => GC_LINE.test(l.trim()) && !/\b(not|no|nothing)\b[^.]{0,60}(material uncertaint|to report)/i.test(textLines.slice(i + 1, i + 5).join(" ")));
async function readPdf(bytes, opts) {
  const o = { ...opts }, lib = { ...LIB, ...(o.lib || {}) }, say = o.onProgress || (() => {}), t0 = performance.now(), maxPages = o.maxPages || 400;
  const pdfjs = await import(lib.pdf); pdfjs.GlobalWorkerOptions.workerSrc = lib.pdfWorker;
  if (/^https?:/.test(lib.pdfWorker) && new URL(lib.pdfWorker).origin !== location.origin) pdfjs.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([`import "${lib.pdfWorker}";`], { type: "text/javascript" }));
  const pdf = await pdfjs.getDocument({ data: bytes, isEvalSupported: false }).promise, N = Math.min(pdf.numPages, maxPages);
  const /* "print" drawing doesn't wait for the screen, so reading carries on when the visitor looks at another tab */
  draw = async (k, dpi, part) => { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: dpi / 72 }), c = document.createElement("canvas"); c.width = v.width; c.height = v.height * (part || 1); const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); await pg.render({ canvasContext: x, viewport: v, intent: "print" }).promise; pg.cleanup(); return c; };
  const out = { pages: pdf.numPages, scanned: true, page: null, ms: 0, tried: [], gc: 0 }, done = r => { out.ms = Math.round(performance.now() - t0); delete out.found; delete out.last; return r ? { ...r, ...out } : { ok: false, why: [out.why0 || "no balance sheet page was found"], ...out }; };
  // some PDFs carry real text: use it, no picture reading needed
  const texts = [];
  for (let k = 1; k <= N; k++) { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: 3 }), c = await pg.getTextContent();
    texts.push(c.items.filter(i => i.str && i.str.trim()).flatMap(i => { const [x, y] = v.convertToViewportPoint(i.transform[4], i.transform[5]), h = Math.hypot(i.transform[2], i.transform[3]) * 3, w = i.width * 3, parts = i.str.split(/(\s+)/), len = i.str.length || 1; let at = 0; const r = []; for (const p of parts) { if (p.trim()) r.push({ t: p, x0: x + w * at / len, x1: x + w * (at + p.length) / len, y0: y - h, y1: y }); at += p.length; } return r; })); }
  const hasText = texts.filter(t => t.length > 40).length > N / 2; let best = null;
  const held = [], companyPages = new Set(); let groupTitled = false;
  const attempt = (words, k) => { if (o.keep) (out.words || (out.words = [])).push({ page: k, words: words.map(w => [w.t, Math.round(w.x0), Math.round(w.y0), Math.round(w.x1), Math.round(w.y1)]) }); const r = parseBalanceSheet(words, o); out.tried.push([k, r.ok, r.why.join("; ")]); out.last = r; if (r.ok) { out.page = k; out.found = r.words; return r; }
    if (o.group) { if (r.basis === "group") groupTitled = true; if (r.basis === "company" && pageScore(textOf({ w: words })) >= 4) companyPages.add(k); if (r.held && TITLE.test(textOf({ w: words.slice(0, 120) }))) held.push({ k, words }); } if (!best || Object.values(r.checks).filter(Boolean).length > Object.values(best.r.checks).filter(Boolean).length) best = { r, k }; return null; };
  // group accounts whose only other balance sheet is headed as the parent company's: the one that doesn't say must be the group's
  const byElimination = () => { const ks = new Set(held.map(h => h.k)); if (!o.group || groupTitled || ks.size !== 1 || ![...companyPages].some(k => !ks.has(k))) return null; const h = held[0], r = parseBalanceSheet(h.words, { ...o, assumeGroup: true }); if (!r.ok) return null; out.page = h.k; out.found = r.words; o.assumeGroup = true; return r; };
  const assets = r => (r.balanceSheet.fixed || 0) + (r.balanceSheet.current || 0), big = r => !!(o.details && o.bigFrom && assets(r) >= o.bigFrom);
  // the profit and loss pages by their titles, nearest the balance sheet first
  const plPages = T => Object.keys(T).map(Number).filter(k => PL_TITLE.test(T[k].slice(0, 400)) && !NOT_TITLE.test(T[k].slice(0, 250)) && k !== out.page).sort((a, b) => (o.group ? sure(T[b]) - sure(T[a]) : 0) || Math.abs(a - out.page) - Math.abs(b - out.page)).slice(0, 3), sure = t => +(basisOf(t.split("\n"), INCOME) === "group");
  if (hasText) { out.scanned = false; const rowsOf = t => lines(t).map(textOf); let r = null;
    out.gc = +texts.some(t => /material uncertaint(y|ies) (related|relating|in relation) to (the )?going concern/i.test(textOf({ w: t })) && gcHeading(rowsOf(t)));
    for (let k = 1; k <= N && !r; k++) if (pageScore(textOf({ w: texts[k - 1] })) >= 5) r = attempt(texts[k - 1], k);
    if (!r) r = byElimination();
    if (r) {
      if (big(r)) { const D = out.details = { prior: null, staff: null, gc: out.gc, pl: null }, q = parseBalanceSheet(out.found, { ...o, swap: true }); if (q.ok) D.prior = q.balanceSheet;
        D.pl = incomeFrom(plPages(Object.fromEntries(texts.map((t, n) => [n + 1, t.length ? rowsOf(t.slice(0, 150)).join("\n") : ""]))).map(k => ({ page: k, words: texts[k - 1] })), { ...o, page: out.page, unit: r.unit }); }
      return done(r); } if (best) { out.page = best.k; return done(best.r); } return done(null); }
  // scans: read just the top of every page to find the balance sheet by its title, and read that page with care
  say("Reading the scanned accounts"); const Q = await pool(lib, "quick"); let W = pool(lib, "careful"), next = 1, stop = null; const full = new Set();
  const careful = async k => { if (full.has(k) || stop) return; full.add(k); const w = (await W)[full.size % 2]; for (const dpi of [220, 300]) { const { data } = await w.recognize(await draw(k, dpi), {}, { text: true, blocks: true }); if (stop) return; if (pageScore(data.text) < 4) return; const r = attempt(wordsOf(data), k); if (r) { stop = r; return; } if (o.group && (out.last.held || out.last.basis === "company")) return; } };
  // study-only extras: the profit and loss page's words, and the lines about staff numbers (never used by the website)
  const tops = {}, flat = ws => ws.map(w => [w.t, Math.round(w.x0), Math.round(w.y0), Math.round(w.x1), Math.round(w.y1)]);
  const extras = async () => { const X = out.extra = { pl: [], staff: [], mu: 0 }, at = out.page, PL = /profit (and|&) loss account|income statement|statement of (total )?comprehensive income|statement of income/i;
    const pls = Object.keys(tops).map(Number).filter(k => PL.test(tops[k].slice(0, 400)) && !NOT_TITLE.test(tops[k].slice(0, 250)) && k !== at).sort((a, b) => Math.abs(a - at) - Math.abs(b - at)).slice(0, 3);
    for (const k of pls) { const { data } = await (await W)[0].recognize(await draw(k, 220), {}, { text: true, blocks: true }); if (/turnover|revenue|operating|before tax/i.test(data.text)) X.pl.push({ page: k, words: flat(wordsOf(data)) }); }
    let nx = at + 1; const lastP = Math.min(N, at + 28);
    await Promise.all(Q.map(async w => { while (nx <= lastP) { const k = nx++, { data } = await w.recognize(await draw(k, 120), {}, { text: true }); if (/material uncertaint/i.test(data.text)) X.mu++; const L = data.text.split("\n"); L.forEach((t, i) => { if (/average.{0,40}(number|employ|staff)|number of (employees|persons|staff)|employees during/i.test(t) && X.staff.length < 8) X.staff.push([k, L.slice(i, i + 14).join(" | ").slice(0, 700)]); }); } })); };
  // what the newer models also need: last year's balance sheet (from the same page) and average staff numbers (from the notes)
  const details = async () => { const D = out.details = { prior: null, staff: null, gc: 0 }, ws = out.found; if (!ws) return; say("Reading last year's figures and staff numbers");
    const q = parseBalanceSheet(ws, { ...o, swap: true }); if (q.ok) D.prior = q.balanceSheet;
    D.gc = out.gc;
    D.staff = staffNumbers(staffLines(lines(ws).map(l => l.w.map(w => w.t).join(" ")), out.page), o.madeUp); let nx = out.page + 1; const lastP = Math.min(N, out.page + 24), got = [];
    await Promise.all(Q.map(async w => { while (!D.staff && nx <= lastP) { const k = nx++, { data } = await w.recognize(await draw(k, 120), {}, { text: true }); if (gcHeading(data.text.split("\n"))) D.gc = out.gc = 1; got[k] = staffLines(data.text.split("\n"), k); const r = staffNumbers(got[k], o.madeUp); if (r && r.cur !== null && !D.staff) D.staff = r; } })); };
  const jobs = [], from = N > 60 ? Math.floor(N * .3) : 0, order = Array.from({ length: N }, (_, i) => (i + from) % N + 1);   // a long annual report has its accounts in the later part: look there first
  // in a long report the search waits while a likely page is read with care: they share one computer, and it is usually the right page
  let hold = null; const long = N > 60;
  await Promise.all(Q.map(async w => { while (next <= N && !stop) { if (hold) { await hold; if (stop) break; } const at = next++, k = order[at - 1]; say(`Looking for the balance sheet: page ${at} of ${pdf.numPages}`); const { data } = await w.recognize(await draw(k, 100, 0.4), {}, { text: true }); tops[k] = data.text; if (o.keep) (out.tops || (out.tops = {}))[k] = data.text.replace(/\s+/g, " ").slice(0, 160);
    if (gcHeading(data.text.split("\n"))) out.gc = 1;
    const titled = TITLE.test(data.text) && !NOT_TITLE.test(data.text.slice(0, 250)), whose = o.group ? basisOf(data.text.split("\n")) : null;
    if (whose === "company" && titled && pageScore(data.text) >= 2) { companyPages.add(k); continue; }   // group accounts: the parent's own sheet is never the one wanted
    if (whose === "group" && pageScore(data.text) >= 2) groupTitled = true;
    if (titled || (whose === "group" && pageScore(data.text) >= 2)) { const job = careful(k); jobs.push(job); if (long && pageScore(data.text) >= 2) hold = job; } } }));
  out.searchMs = Math.round(performance.now() - t0); await Promise.all(jobs); if (!stop) stop = byElimination(); if (stop && long && big(stop)) { let near = []; for (let k = Math.max(1, out.page - 6); k <= Math.min(N, out.page + 6); k++) if (!(k in tops)) near.push(k);   // the sales and profit page is close by
    await Promise.all(Q.map(async w => { while (near.length) { const k = near.shift(), { data } = await w.recognize(await draw(k, 100, 0.4), {}, { text: true }); tops[k] = data.text; if (gcHeading(data.text.split("\n"))) out.gc = 1; } })); }
  if (stop && o.details) await details();
  if (stop && big(stop)) { say("Reading sales and profit"); const D = out.details, got = []; for (const k of plPages(tops)) { const { data } = await (await W)[0].recognize(await draw(k, 220), {}, { text: true, blocks: true }); if (!/turnover|revenue|operating|before tax/i.test(data.text)) continue;
    got.push({ page: k, words: wordsOf(data) }); if (o.keep) (out.pl || (out.pl = [])).push({ page: k, words: flat(got[got.length - 1].words) }); D.pl = incomeFrom(got, { ...o, page: out.page, unit: stop.unit }); if (D.pl && (!o.group || D.pl.basis === "group")) break; } }
  if (stop && o.extras) await extras(); if (stop) return done(stop);
  // no luck by title: short accounts get every page read in full
  if (N <= 16) { for (let k = 1; k <= N && !stop; k++) if (!(o.group && companyPages.has(k))) await careful(k); if (!stop) stop = byElimination(); if (stop && o.group && o.details) await details(); }
  if (stop) return done(stop);
  if (best) { out.page = best.k; return done(best.r); }
  return done(null);
}
return { number, lines, beside, parseEither, pageScore, basisOf, sheetBasis, parseBalanceSheet, staffNumbers, staffLines, profitLoss, incomeFrom, gcHeading, readPdf, LIB };
});
