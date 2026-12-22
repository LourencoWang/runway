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

// The columns can be split between the two years in more than one plausible way (each year may have an inner column of
// parts and an outer one of totals). Each way is tried; only one whose figures check each other is accepted.
function parseBalanceSheet(words, opts) {
  const L = lines(words), first = parseWith(words, L, opts || {}, null); if (first.ok) return first;
  let best = first; const g = r => Object.values(r.checks).filter(Boolean).length - Object.values(r.checks).filter(v => !v).length;
  for (const m of first.splits.filter(x => !first.span || (x > first.span[0] && x < first.span[1]))) { const r = parseWith(words, L, opts || {}, m); if (r.ok) return r; if (g(r) > g(best)) best = r; }
  return best;
}
function parseWith(words, L, o, split) {
  const H = L.h, all = L.map(l => l.w.map(w => w.t).join(" ")).join("\n"), low = all.toLowerCase();
  const width = Math.max(...words.map(w => w.x1), 1);
  // ---- which columns belong to which year
  const yr = o.madeUp ? +o.madeUp.slice(0, 4) : null; let head = null;
  // the two year headings can sit on different lines ("28 June 2025" beside "31 March / 2024"), or read "2025/26"
  const bodyRow = L.findIndex(l => /^\W*(fixed|non.?current|current|tangible|intangible) ?assets/i.test(l.w.map(w => w.t).join(" "))), Y = [];
  L.slice(0, bodyRow > 0 ? bodyRow : L.length).forEach((l, i) => l.w.forEach(w => { const m2 = w.t.match(/20(\d\d)\/(\d\d)\D{0,2}$/), m1 = w.t.match(/(20\d\d)\D{0,2}$/) || (w.t.match(/^\d{1,2}[.\/-]\d{1,2}[.\/-](\d\d)\D{0,2}$/) || []).map((v, k) => k ? "20" + v : v).slice(0, 2), y = m2 ? 2000 + +m2[2] : m1 && m1[1] ? +m1[1] : 0; if (y && w.x0 > width * 0.3) Y.push({ w, y, c: l.c }); }));
  let bestGap = Infinity;
  for (const p of Y) for (const q of Y) { if (q.w.x0 <= p.w.x1 || Math.abs(p.y - q.y) < 1 || Math.abs(p.y - q.y) > 2 || (yr && ![p.y, q.y].includes(yr)) || (yr && Math.max(p.y, q.y) !== yr)) continue;
    const gap = Math.abs(p.c - q.c) - 0.01 * (p.c + q.c); if (Math.abs(p.c - q.c) < 7 * H && gap < bestGap) { bestGap = gap; head = { a: { w: p.w, y: p.y }, b: { w: q.w, y: q.y } }; } }
  // a changed year end can put the same year over both columns: the month above each one tells them apart
  const MON = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]; let sameLeft = null;
  if (!head && yr) for (const p of Y) for (const q of Y) { if (head || p.y !== yr || q.y !== yr || q.w.x0 <= p.w.x1 || Math.abs(p.c - q.c) > 0.7 * H) continue;
    const month = z => { let b = null, bd = 6 * H; for (const l of L) if (l.c <= z.c + 0.7 * H && l.c > z.c - 5 * H) for (const w of l.w) { const k = MON.indexOf(w.t.toLowerCase().slice(0, 3)), d = Math.abs((w.x0 + w.x1 - z.w.x0 - z.w.x1) / 2); if (k >= 0 && w.t.length > 2 && d < bd) { bd = d; b = k + 1; } } return b; };
    const a = month(p), b = month(q), m = +o.madeUp.slice(5, 7); if (a && b && a !== b && (a === m || b === m)) { head = { a: { w: p.w, y: yr }, b: { w: q.w, y: yr } }; sameLeft = a === m; } }
  // a company's first accounts have one year only: every total on the page must then stand alone on its line
  const TOT = /net current|total assets less|net (assets|liabilit)|total equity|shareholders?.{0,3} ?funds|members.{0,3} funds/i;
  const solo = !head && !!yr && Y.some(z => z.y === yr) && !Y.some(z => z.y !== yr && Math.abs(z.y - yr) < 3) && (() => { let n = 0; for (const l of L) { const v = l.w.filter(w => w.x0 > width * 0.4 && number(w.t) !== null && !/^20\d\d$/.test(w.t) && (Math.abs(number(w.t)) >= 40 || /[.,()]/.test(w.t) || !/\d/.test(w.t))).length; if (TOT.test(l.w.map(w => w.t).join(" "))) { if (v > 1) return false; n += v; } else if (v > 2 && l.w.length < 12) return false; } return n >= 2; })();
  let mid = Infinity, curLeft = true, left = width * 0.35;
  if (head) { const ca = (head.a.w.x0 + head.a.w.x1) / 2, cb = (head.b.w.x0 + head.b.w.x1) / 2; mid = (ca + cb) / 2; curLeft = sameLeft !== null ? sameLeft : head.a.y > head.b.y; }
  // where columns of figures end (figures are lined up on the right)
  const ends = []; for (const l of L) for (const w of l.w) if (w.x0 > left && /\d[.,]?\d/.test(w.t) && number(w.t) !== null && !/^20\d\d$/.test(w.t) && (Math.abs(number(w.t)) >= 100 || /[.()]/.test(w.t))) { const e = ends.find(c => Math.abs(c.x - w.x1) < 1.3 * H); if (e) { e.x += (w.x1 - e.x) / ++e.n; } else ends.push({ x: w.x1, n: 1 }); }
  const cols = ends.filter(e => e.n > 1).sort((a, b) => a.x - b.x), splits = []; for (let k = 1; k < cols.length; k++) splits.push((cols[k - 1].x + cols[k].x) / 2);
  splits.sort((a, b) => Math.abs(a - mid) - Math.abs(b - mid));
  const byEnd = split !== null; if (byEnd) mid = split;
  // ---- pounds, thousands or millions, from the headings above the figures
  const rows = []; let unit = null, currency = "GBP";
  const lineText = l => l.w.map(w => w.t).join(" "), bodyAt = L.findIndex(l => /^\W*(fixed|non.?current|current|tangible|intangible|called up share capital not) ?(assets|paid)?/i.test(lineText(l)) && !/liabilit/i.test(lineText(l)));
  const heads = L.slice(0, bodyAt > 0 ? bodyAt : Math.max(6, Math.round(L.length * 0.3))).map(lineText).join(" \n ");
  if (/(^|\s)[£€$EFf]?\s?[^\w\s,.]{0,2}(000|O00|0O0)[’'`]?s?(?=\s|$)|thousands/i.test(heads)) unit = 1000;
  else if (/(^|\s)[£€$]\s?m(illion)?s?(?=\s|$)|in millions/i.test(heads)) unit = 1e6;
  else if (/(^|\s)[£€$](?=\s|$)|(^|\s)GBP(?=\s|$)/.test(heads)) unit = 1;   // a bare pound sign over the figures
  if (/(^|\s)(US)?\$/.test(heads) && !/£/.test(heads)) currency = "USD"; else if (/€/.test(heads) && !/£/.test(heads)) currency = "EUR";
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
    const at = n => byEnd ? n.x : n.cx, A = nums.filter(n => at(n) < mid), B = nums.filter(n => at(n) >= mid), c = head ? (curLeft ? A : B) : solo ? nums : nums.slice(0, 1), p = head ? (curLeft ? B : A) : solo ? [] : nums.slice(1, 2);
    rows.push({ label: lab.join(" ").toLowerCase().replace(/[^a-z&/()'\- ]/g, " ").replace(/\s+/g, " ").replace(/^[^a-z]+/, "").replace(/^([a-z]{1,2} )+(?=[a-z-]{4})/, "").replace(/\bduc\b|\bduo\b/g, "due").replace(/\bonc\b|\bono\b/g, "one").replace(/\b(vear|ycar|yoar|vcar|yearr)\b/g, "year").replace(/\bcarnings\b/g, "earnings").replace(/\b(asscts|assots|asseis)\b/g, "assets").replace(/\b(ner|nct|nel)\b(?= (current|assets|liab))/g, "net").trim(), cur: c.map(n => n.v), prev: p.map(n => n.v), y: l.c });
  }
  rows.forEach((r, i) => { const n = rows[i + 1]; if (n && /less( current)?$/.test(r.label) && /^(current )?liabilit/.test(n.label) && n.cur.length && ![...r.cur, ...r.prev].some(v => v)) { r.cur = []; r.prev = []; } });
  // ---- walk down the page
  const f = {}, pr = {}, items = { fixed: [], current: [], credShort: [], credLong: [], equity: [], currentPrior: [] }, blank = { fixed: [], current: [] }; let sec = null, before = "", beforeAt = -9;
  const last = a => a.length ? a[a.length - 1] : null;
  const put = (k, r, how) => { const v = last(r.cur), q = last(r.prev); if (!(k in f) && v !== null) f[k] = how ? how(v) : v; if (!(k in pr) && q !== null) pr[k] = how ? how(q) : q; };
  const abs = Math.abs;
  // several lines of the same kind (cash, and cash held with restrictions) are added together
  const more = (k, r) => { if (!r.cur.length && !r.prev.length) return; const v = r.cur.length ? r.cur[0] : null, q = r.prev.length ? r.prev[0] : null; if (v !== null) f[k] = (f[k] || 0) + v; if (q !== null) pr[k] = (pr[k] || 0) + q; };
  rows.forEach((r, idx) => {
    let own = r.label; const s = (idx - beforeAt <= 2 && !r.done ? before + " " : "") + own, has = r.cur.length > 0, t = re => re.test(own) || (has && re.test(s));
    const net = re => { const mt = (own.match(re) || s.match(re) || [""])[0]; return v => /liabilit|deficit/.test(mt) && !/asset/.test(mt) && v > 0 ? -v : v; };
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
    else if (t(/(creditors|payables).*(within|less than) (one|1)|due within one year|within one year/) && !/debtor|receivable/.test(s) || (lost && (has || /amounts? falling due within one/.test(s)))) { if (has && last(r.cur) < 0) f.shortNeg = true; put("credShort", r, abs); sec = "credShort"; }
    else if (t(/(creditors|payables).*after|(after|more than) (more than )?(one|1) year/) && !/debtor|receivable/.test(s)) { if (has && !("credLong" in f) && last(r.cur) > 0 && f.shortNeg) f.longPos = last(r.cur); put("credLong", r, abs); sec = "credLong"; }
    else if (has && sec === "credShort" && /^provisions?/.test(own)) { /* a line of short-term debts, counted below */ }
    else if (has && /net assets.*(excluding|before)/.test(own)) { /* a subtotal before pensions */ }
    else if (has && /(post.?employment|pension|retirement).*(benefit|asset|surplus)/.test(own) && !/liab|deficit/.test(own) && last(r.cur) > 0 && sec !== "fixed" && sec !== "current") f.pension = last(r.cur);
    else if (t(/provisions? for|^provisions?|deferred tax(ation)?( liabilit)?|pension (liab|scheme|def)|defined benefit/) && sec !== "current" && sec !== "fixed") { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); sec = has ? "after" : "prov"; }
    else if (t(/accruals and deferred income/) && (sec === "after" || sec === "credLong")) { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); }
    else if (t(/net (assets|liabilit|\(?liab|\(?assets)/)) { put("net", r, net(/net .*/)); sec = "equity"; }
    else if (/^capital and reserves$/.test(own) && !has) sec = "equity";
    else if (t(/total (shareholders?|members?|equity)|shareholders?.{0,3} ?(funds|deficit|equity)|members.{0,3} (funds|interests)|equity shareholders|total equity|capital employed|^capital and reserves$/)) { if (!/attributable/.test(own)) put("equity", r, net(/deficit/)); }
    else if (t(/^capital and reserves|^equity$|^reserves$/) && !has) sec = "equity";
    else if (t(/profit (and|&) loss|p ?& ?l|retained (earnings|profit|loss)|accumulated (loss|deficit|profit)|income and expenditure|revenue reserve/)) { if (sec === "equity" || !sec) put("reserve", r); }
    else if (has && /^prepayments (and|&) accrued/.test(own) && (sec !== "current" || rows.some((q, j) => j < idx && /^current assets/.test(q.label) && q.cur.length))) f.prepaid = last(r.cur);
    else if (/^(fixed|non.?current) assets/.test(own)) { sec = "fixed"; if (has) { put("fixed", r); } }
    else if (/^current assets/.test(own)) { sec = "current"; if (has) put("current", r); }
    else if (/^current liabilit/.test(own)) { sec = "credShort"; if (has) put("credShort", r, abs); }
    else if (/^non.?current liabilit/.test(own)) { sec = "credLong"; if (has) put("credLong", r, abs); }
    else if (sec === "current" && t(/^stocks?|^inventor|work in progress/)) put("stocks", r);
    else if (sec === "current" && t(/debtors|receivable/)) { if (!/after|more than one/.test(s)) more("debtors", r); }
    else if (sec === "current" && t(/cash/)) more("cash", r);
    else hit = false;
    if (has) { r.done = true; beforeAt = -9; }
    if (has && (sec === "fixed" || sec === "current")) {
      const v = last(r.cur);
      if (own.replace(/[^a-z]/g, "").length < 3 && !(/[a-z]{4}/.test(s) && beforeAt === idx - 1)) blank[sec].push(v);
      else if (!/total|^(fixed|non.?current|current) assets/.test(own)) items[sec].push(r.cur[0]);
    }
    if (has && sec === "equity" && own.replace(/[^a-z]/g, "").length > 3 && !/^net |total|shareholders?.{0,3} ?(funds|deficit)|members.{0,3} (funds|interest)|^equity$|capital employed|^capital and reserves/.test(own) && !("equityDone" in f)) items.equity.push(last(r.cur));
    if (has && sec === "equity" && /total|shareholders?.{0,3} ?(funds|deficit)|members.{0,3} (funds|interest)/.test(own)) f.equityDone = 1;
    if (sec === "current" && r.prev.length && !/total|^current assets/.test(own)) { if (own.replace(/[^a-z]/g, "").length < 3 && !(/[a-z]{4}/.test(s) && beforeAt === idx - 1)) f.currentPrior = last(r.prev); else items.currentPrior.push(r.prev[0]); }
    if (sec === "current" && r.prev.length && /^total current assets|^current assets/.test(own)) f.currentPrior = last(r.prev);
    if (has && (sec === "credShort" || sec === "credLong") && !/total assets|net current|accruals and def/.test(own) && !(sec === "credLong" && /provision/.test(own))) items[sec].push(abs(last(r.cur)));
  });
  // ---- several figures on the page can be the one wanted (a line, a subtotal, a total under a repeated heading). Every
  // candidate is tried, and the set that satisfies the balance sheet's own sums wins. "d" marks a figure worked out from others.
  if (f.net === 0) delete f.net; if (f.equity === 0) delete f.equity;   // a smudge read as a dash
  const tol = rows.some(r => [...r.cur, ...r.prev].some(v => v % 1)) ? 0.25 : 2, near = (a, b) => abs(a - b) <= tol, sum = a => a.reduce((x, y) => x + y, 0), derived = {};
  const C = { fixed: [], current: [], credShort: [], credLong: [], provisions: [] };
  const add = (k, v, d) => { if (v === null || v === undefined || !Number.isFinite(v)) return; const h = C[k].find(c => c.v === v); if (h) { if (!d) h.d = null; } else C[k].push({ v, d: d || null }); };
  add("fixed", f.fixed); blank.fixed.forEach(v => add("fixed", v)); if (items.fixed.length) { add("fixed", sum(items.fixed), "items"); if (items.fixed.length === 1) add("fixed", items.fixed[0]); }
  add("current", f.current); blank.current.forEach(v => add("current", v)); if (items.current.length) { add("current", sum(items.current), "items"); if (items.current.length === 1) add("current", items.current[0]); }
  add("credShort", f.credShort); items.credShort.forEach(v => add("credShort", v)); if (items.credShort.length > 1) add("credShort", sum(items.credShort), "items");
  add("credLong", f.credLong); items.credLong.forEach(v => add("credLong", v)); if (items.credLong.length > 1) add("credLong", sum(items.credLong), "items");
  if (f.longPos) add("credLong", -f.longPos);   // printed without brackets beside bracketed debts: money owed to the company
  if ("tl" in f && "credShort" in f) add("credLong", f.tl - f.credShort, "tl");
  if ("talcl" in f && "nca" in f) add("fixed", f.talcl - f.nca, "talcl"); if ("ta" in f && "current" in f) add("fixed", f.ta - f.current, "ta");
  if ("ta" in f && "fixed" in f) add("current", f.ta - f.fixed, "ta"); if ("nca" in f && "credShort" in f) add("current", f.nca + f.credShort, "nca");
  if ("nca" in f && "current" in f) add("credShort", f.current - f.nca, "nca");
  if (!/fixed assets|non.?current assets|tangible/.test(low) || !C.fixed.length) add("fixed", 0);
  const noDebts = !/creditor|credltor|payable|falling due|current liab|loans?|borrowing|overdraft/.test(low.replace(/less current liab|debtors[^\n]*|net current (assets\W*)?liab|receivable[^\n]*/g, "")); if (noDebts && !("credShort" in f)) add("credShort", 0);
  add("credLong", 0); add("provisions", f.provisions); add("provisions", 0); if (f.pension) add("provisions", (f.provisions || 0) - f.pension);
  const oneDigit = (u, v) => { const p = String(Math.abs(u)), q = String(Math.abs(v)); return u !== v && p.length === q.length && p.length > 3 && [...p].filter((x, i) => x !== q[i]).length === 1; };
  for (const [k, w] of [["credShort", "current" in f && "nca" in f ? f.current - f.nca : NaN], ["current", "nca" in f && "credShort" in f ? f.nca + f.credShort : NaN]]) if (k in f && oneDigit(f[k], w)) { const h = C[k].find(c => c.v === w); if (h && h.d === "nca") h.d = "digit"; }
  if (!("net" in f) && "equity" in f) { f.net = f.equity; derived.net = "equity"; }
  const test = (a, c, l, g, p) => { const q = {}; const e = f.prepaid || 0; q.adds = near(a.v + c.v + e - l.v - g.v - p.v, f.net);
    if ("equity" in f && derived.net !== "equity") q.equity = near(f.equity, f.net);
    if ("nca" in f && !["nca", "digit"].includes(c.d) && !["nca", "digit"].includes(l.d)) q.nca = near(c.v + e - l.v, f.nca);
    if ("talcl" in f && a.d !== "talcl") q.talcl = near(a.v + c.v + e - l.v, f.talcl);
    if ("ta" in f && a.d !== "ta" && c.d !== "ta") q.ta = near(a.v + c.v, f.ta);
    if ("tl" in f && g.d !== "tl") q.tl = near(l.v + g.v + p.v, f.tl) || near(l.v + g.v, f.tl);
    if (!a.d && items.fixed.length > 1 && near(sum(items.fixed), a.v)) q.fixedItems = true;
    if (!c.d && items.current.length > 1 && near(sum(items.current), c.v)) q.currentItems = true;
    if (!l.d && items.credShort.length > 2 && items.credShort.some((v, k) => k > 0 && v === l.v && near(sum(items.credShort.slice(0, k)), v))) q.credItems = true;
    return q; };
  const need = C.fixed.length && C.current.length && C.credShort.length && "net" in f, why = []; let checks = {}, top1 = -99, win = null;
  if (need) for (const a of C.fixed) for (const c of C.current) for (const l of C.credShort) for (const g of C.credLong) for (const p of C.provisions) {
    const q = test(a, c, l, g, p), t = Object.values(q), sc = (q.adds ? 10 : 0) + t.filter(Boolean).length - 3 * t.filter(v => !v).length - sum([a, c, l, g].map(z => !z.d ? 0 : z.d === "items" ? 0.3 : z.d === "digit" ? 0.6 : 1.5));
    if (sc > top1) { top1 = sc; checks = q; win = { a, c, l, g, p }; } }
  if (win) { for (const [k, z] of [["fixed", win.a], ["current", win.c], ["credShort", win.l], ["credLong", win.g], ["provisions", win.p]]) { f[k] = z.v; if (z.d) derived[k] = z.d; } }
  if (win && f.pension && f.provisions < (win.p.v + f.pension) && near(win.p.v, win.p.v) && C.provisions[C.provisions.length - 1] === win.p) { f.provisions = win.p.v + f.pension; f.fixed += f.pension; }   // a pension surplus is an asset, not a negative debt
  const good = Object.values(checks).filter(Boolean).length, wrong = Object.entries(checks).filter(([, v]) => !v).map(([k]) => k), worked = Object.keys(derived).filter(k => derived[k] !== "items" && derived[k] !== "digit" && !(k === "net" && derived.net === "equity")).length;
  if (!need) why.push("not every main figure was found"); if (need && !checks.adds) why.push("the figures don't add up"); if (wrong.length) why.push("these don't agree: " + wrong.join(", "));
  if (unit === null) why.push("the page doesn't say whether figures are pounds or thousands");
  if (yr && !head && !solo) why.push("the year columns weren't found"); if (good < 2 + worked) why.push("too few cross-checks");
  // current assets and short-term debts must both be read off the page and agree with a third figure: a pair worked out from
  // each other can mix two years and still add up
  const fixedDigit = win && [win.c, win.l].filter(z => z.d === "digit").length === 1 && checks.adds && checks.talcl && checks.equity && !win.a.d && items.current.length > 0 && near(sum(items.current), win.c.v) && (items.current.length > 1 || blank.current.some(v => near(v, win.c.v)));
  if (win && [win.c, win.l].some(z => z.d && z.d !== "items" && !(z.d === "digit" && fixedDigit))) why.push("current assets or short-term debts weren't read directly");
  if (win && !(checks.nca || fixedDigit || (noDebts && checks.adds && checks.currentItems && win.a.v === 0) || (checks.ta && (checks.tl || checks.credItems)))) why.push("nothing on the page confirms current assets and short-term debts");
  if (win && items.current.length > 1 && !checks.currentItems && !(win.c.d === "items" && (checks.nca || checks.ta))) why.push("the lines under current assets don't add up to their total");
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
async function readPdf(bytes, opts) {
  const o = opts || {}, lib = { ...LIB, ...(o.lib || {}) }, say = o.onProgress || (() => {}), t0 = performance.now(), maxPages = o.maxPages || 160;
  const pdfjs = await import(lib.pdf); pdfjs.GlobalWorkerOptions.workerSrc = lib.pdfWorker;
  if (/^https?:/.test(lib.pdfWorker) && new URL(lib.pdfWorker).origin !== location.origin) pdfjs.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([`import "${lib.pdfWorker}";`], { type: "text/javascript" }));
  const pdf = await pdfjs.getDocument({ data: bytes, isEvalSupported: false }).promise, N = Math.min(pdf.numPages, maxPages);
  const /* "print" drawing doesn't wait for the screen, so reading carries on when the visitor looks at another tab */
  draw = async (k, dpi, part) => { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: dpi / 72 }), c = document.createElement("canvas"); c.width = v.width; c.height = v.height * (part || 1); const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); await pg.render({ canvasContext: x, viewport: v, intent: "print" }).promise; pg.cleanup(); return c; };
  const out = { pages: pdf.numPages, scanned: true, page: null, ms: 0, tried: [] }, done = r => { out.ms = Math.round(performance.now() - t0); return r ? { ...r, ...out } : { ok: false, why: [out.why0 || "no balance sheet page was found"], ...out }; };
  // some PDFs carry real text: use it, no picture reading needed
  const texts = [];
  for (let k = 1; k <= N; k++) { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: 3 }), c = await pg.getTextContent();
    texts.push(c.items.filter(i => i.str && i.str.trim()).flatMap(i => { const [x, y] = v.convertToViewportPoint(i.transform[4], i.transform[5]), h = Math.hypot(i.transform[2], i.transform[3]) * 3, w = i.width * 3, parts = i.str.split(/(\s+)/), len = i.str.length || 1; let at = 0; const r = []; for (const p of parts) { if (p.trim()) r.push({ t: p, x0: x + w * at / len, x1: x + w * (at + p.length) / len, y0: y - h, y1: y }); at += p.length; } return r; })); }
  const hasText = texts.filter(t => t.length > 40).length > N / 2; let best = null;
  const attempt = (words, k) => { if (o.keep) (out.words || (out.words = [])).push({ page: k, words: words.map(w => [w.t, Math.round(w.x0), Math.round(w.y0), Math.round(w.x1), Math.round(w.y1)]) }); const r = parseBalanceSheet(words, o); out.tried.push([k, r.ok, r.why.join("; ")]); if (r.ok) { out.page = k; return r; } if (!best || Object.values(r.checks).filter(Boolean).length > Object.values(best.r.checks).filter(Boolean).length) best = { r, k }; return null; };
  if (hasText) { out.scanned = false; for (let k = 1; k <= N; k++) if (pageScore(texts[k - 1].map(w => w.t).join(" ")) >= 5) { const r = attempt(texts[k - 1], k); if (r) return done(r); } if (best) { out.page = best.k; return done(best.r); } return done(null); }
  // scans: read just the top of every page to find the balance sheet by its title, and read that page with care
  say("Reading the scanned accounts"); const Q = await pool(lib, "quick"); let W = pool(lib, "careful"), next = 1, stop = null; const full = new Set();
  const careful = async k => { if (full.has(k) || stop) return; full.add(k); const w = (await W)[full.size % 2]; for (const dpi of [220, 300]) { const { data } = await w.recognize(await draw(k, dpi), {}, { text: true, blocks: true }); if (stop) return; if (pageScore(data.text) < 4) return; const r = attempt(wordsOf(data), k); if (r) { stop = r; return; } } };
  const jobs = [];
  await Promise.all(Q.map(async w => { while (next <= N && !stop) { const k = next++; say(`Looking for the balance sheet: page ${k} of ${pdf.numPages}`); const { data } = await w.recognize(await draw(k, 100, 0.4), {}, { text: true }); if (o.keep) (out.tops || (out.tops = {}))[k] = data.text.replace(/\s+/g, " ").slice(0, 160);
    if (TITLE.test(data.text) && !NOT_TITLE.test(data.text.slice(0, 250))) jobs.push(careful(k)); } }));
  out.searchMs = Math.round(performance.now() - t0); await Promise.all(jobs); if (stop) return done(stop);
  // no luck by title: short accounts get every page read in full
  if (N <= 16) for (let k = 1; k <= N && !stop; k++) await careful(k);
  if (stop) return done(stop);
  if (best) { out.page = best.k; return done(best.r); }
  return done(null);
}
return { number, lines, pageScore, parseBalanceSheet, readPdf, LIB };
});
