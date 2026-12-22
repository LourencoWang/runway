// Reads the balance sheet out of accounts filed as a PDF or on paper (usually scans: pictures of pages), in the visitor's
// browser, with free tools: pdf.js draws the pages, Tesseract turns the pictures into words. Nothing is sent anywhere.
// Two parts: parseBalanceSheet(words, opts) is plain logic over words with positions (tested in tests/test_pdf_reader.mjs);
// readPdf(bytes, opts) finds the right page and feeds it. A result is only used when its figures check each other
// (result.ok): a misread figure must give no score, never a wrong one.
(function (root, factory) { const P = factory(); if (typeof module !== "undefined" && module.exports) module.exports = P; else root.RunwayPdf = P; })(typeof self !== "undefined" ? self : this, function () {
"use strict";
const CDN = "https://cdn.jsdelivr.net/npm/";
const LIB = { pdf: CDN + "pdfjs-dist@4.10.38/build/pdf.min.mjs", pdfWorker: CDN + "pdfjs-dist@4.10.38/build/pdf.worker.min.mjs", wasm: CDN + "pdfjs-dist@4.10.38/",
  tess: CDN + "tesseract.js@7.0.0/dist/tesseract.min.js", tessWorker: CDN + "tesseract.js@7.0.0/dist/worker.min.js", core: CDN + "tesseract.js-core@7.0.0", lang: CDN + "@tesseract.js-data/eng@1.0.0/4.0.0_best_int" };

// ---- numbers as printed in accounts: 1,234  (1,234)  -  £1,234  1.234 (a comma misread)  {1,234) (a bracket misread)
function number(t) {
  let s = String(t).replace(/[£€$]/g, "").replace(/[‘’'`"“”]/g, "").trim();
  if (/^[-–—_~]{1,3}$/.test(s)) return 0;
  const neg = /^[-–—]?[([{]|[)\]}]$/.test(s) || /^[-–—]\d/.test(s);
  s = s.replace(/[()[\]{}|]/g, "").replace(/^[-–—]/, "").replace(/[.,;:]+$/, "").replace(/\s/g, "");
  if (/^(nil|nif)$/i.test(s)) return 0;
  if (/^[\dOolISB.,]+$/.test(s) && /\d/.test(s)) s = s.replace(/[Oo]/g, "0").replace(/[lI]/g, "1");
  if (/^\d{1,3}([.,]\d{3})+$/.test(s)) s = s.replace(/[.,]/g, "");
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

function parseBalanceSheet(words, opts) {
  const o = opts || {}, L = lines(words), H = L.h, all = L.map(l => l.w.map(w => w.t).join(" ")).join("\n"), low = all.toLowerCase();
  const width = Math.max(...words.map(w => w.x1), 1);
  // ---- which columns belong to which year
  const yr = o.madeUp ? +o.madeUp.slice(0, 4) : null; let head = null;
  for (const l of L) { const ys = l.w.map(w => ({ w, y: +((w.t.match(/(20\d\d)\D{0,2}$/) || [])[1] || 0) })).filter(a => a.y > 2000 && a.w.x0 > width * 0.3);
    if (ys.length >= 2) { const a = ys[0], b = ys[ys.length - 1]; if (a.y !== b.y && Math.abs(a.y - b.y) <= 2 && (!yr || [a.y, b.y].includes(yr))) { head = { a, b }; break; } } }
  let mid = Infinity, curLeft = true, left = width * 0.35;
  if (head) { const ca = (head.a.w.x0 + head.a.w.x1) / 2, cb = (head.b.w.x0 + head.b.w.x1) / 2; mid = (ca + cb) / 2; curLeft = head.a.y > head.b.y; }
  // ---- pounds, thousands or millions, from the headings above the figures
  const top = [], rows = []; let started = false;
  let unit = 1, currency = "GBP";
  const heads = L.slice(0, Math.max(4, L.findIndex(l => l.w.filter(w => w.x0 > left && number(w.t) !== null && /\d[.,]\d{3}|\d{3}/.test(w.t) && !/20\d\d/.test(w.t)).length >= 1) + 1)).map(l => l.w.map(w => w.t).join(" ")).join(" \n ");
  if (/(^|\s)[£€$EFf]?\s?[^\w\s,.]{0,2}(000|O00|0O0)[’'`]?s?(?=\s|$)|thousands/i.test(heads)) unit = 1000;
  else if (/(^|\s)[£€$]\s?m(illion)?s?(?=\s|$)|in millions/i.test(heads)) unit = 1e6;
  if (/(^|\s)(US)?\$/.test(heads) && !/£/.test(heads)) currency = "USD"; else if (/€/.test(heads) && !/£/.test(heads)) currency = "EUR";
  // ---- rows: a label, then this year's figures and last year's
  let noteX = null;
  for (const l of L) { const n = l.w.find(w => /^notes?$/i.test(w.t) && w.x0 > width * 0.25); if (n) { noteX = (n.x0 + n.x1) / 2; break; } }
  for (const l of L) {
    const nums = [], lab = [];
    for (const w of l.w) { const v = number(w.t), isDash = v === 0 && !/\d/.test(w.t), cx = (w.x0 + w.x1) / 2;
      if (v !== null && w.x0 > left * (isDash ? 1.25 : 1) && !(noteX !== null && Math.abs(cx - noteX) < 2.2 * H && Math.abs(v) < 100)) nums.push({ v, x: w.x1, cx, t: w.t }); else lab.push(w.t); }
    // a lone small number left of bigger ones is a note number
    while (nums.length > 1 && Math.abs(nums[0].v) < 40 && !/[,.(]/.test(nums[0].t) && nums[0].v !== 0 && nums.slice(1).some(n => Math.abs(n.v) >= 100)) lab.push(nums.shift().t);
    const A = nums.filter(n => n.cx < mid), B = nums.filter(n => n.cx >= mid), c = head ? (curLeft ? A : B) : nums.slice(0, 1), p = head ? (curLeft ? B : A) : nums.slice(1, 2);
    rows.push({ label: lab.join(" ").toLowerCase().replace(/[^a-z&/()'\- ]/g, " ").replace(/\s+/g, " ").trim(), cur: c.map(n => n.v), prev: p.map(n => n.v), y: l.c });
  }
  // ---- walk down the page
  const f = {}, pr = {}, items = { fixed: [], current: [] }, blank = { fixed: [], current: [] }; let sec = null, before = "", beforeAt = -9;
  const last = a => a.length ? a[a.length - 1] : null;
  const put = (k, r, how) => { const v = last(r.cur), q = last(r.prev); if (!(k in f) && v !== null) f[k] = how ? how(v) : v; if (!(k in pr) && q !== null) pr[k] = how ? how(q) : q; };
  const abs = Math.abs;
  rows.forEach((r, idx) => {
    const own = r.label, s = (idx - beforeAt <= 2 && !r.done ? before + " " : "") + own, has = r.cur.length > 0, t = re => re.test(own) || (has && re.test(s));
    const net = re => { const mt = (own.match(re) || s.match(re) || [""])[0]; return v => /liabilit|deficit/.test(mt) && !/asset/.test(mt) && v > 0 ? -v : v; };
    if (!has) { before = own.length > 2 ? own : before; beforeAt = own.length > 2 ? idx : beforeAt; }
    let hit = true;
    if (t(/total (non.?current|fixed) assets/)) { put("fixed", r); }
    else if (t(/total current assets/)) { put("current", r); }
    else if (t(/total assets less current/)) { put("talcl", r); sec = "after"; }
    else if (t(/net current (assets|liabilit|\(?liab)/) || t(/net current/)) { put("nca", r, net(/net current.*/)); sec = "after"; }
    else if (t(/total assets/)) { put("ta", r); sec = null; }
    else if (t(/total current liabilit/)) { put("credShort", r, abs); sec = "after"; }
    else if (t(/total non.?current liabilit/)) { put("credLong", r, abs); }
    else if (t(/total liabilit/) && !/equity/.test(s)) { put("tl", r, abs); }
    else if (t(/creditors.*(within|less than) (one|1)|due within one year|within one year/) && !/debtor/.test(s)) { put("credShort", r, abs); sec = has ? "after" : "credShort"; }
    else if (t(/creditors.*after|(after|more than) (more than )?(one|1) year/) && !/debtor/.test(s)) { put("credLong", r, abs); sec = has ? "after" : "credLong"; }
    else if (t(/provisions? for|^provisions?|deferred tax(ation)?( liabilit)?|pension (liab|scheme|def)|defined benefit/) && sec !== "current" && sec !== "fixed") { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); sec = has ? "after" : "prov"; }
    else if (t(/accruals and deferred income/) && sec === "after") { const v = last(r.cur); if (v !== null) f.provisions = (f.provisions || 0) + abs(v); }
    else if (t(/net (assets|liabilit|\(?liab|\(?assets)/)) { put("net", r, net(/net .*/)); sec = "equity"; }
    else if (/^capital and reserves$/.test(own) && !has) sec = "equity";
    else if (t(/total (shareholders?|members?|equity)|shareholders?.{0,3} ?(funds|deficit|equity)|members.{0,3} (funds|interests)|equity shareholders|total equity|capital employed|^capital and reserves$/)) { if (!/attributable/.test(own)) put("equity", r, net(/deficit/)); }
    else if (t(/^capital and reserves|^equity$|^reserves$/) && !has) sec = "equity";
    else if (t(/profit (and|&) loss|p ?& ?l|retained (earnings|profit|loss)|accumulated (loss|deficit|profit)|income and expenditure|revenue reserve/)) { if (sec === "equity" || !sec) put("reserve", r); }
    else if (/^(fixed|non.?current) assets/.test(own)) { sec = "fixed"; if (has) { put("fixed", r); } }
    else if (/^current assets/.test(own)) { sec = "current"; if (has) put("current", r); }
    else if (/^current liabilit/.test(own)) { sec = "credShort"; if (has) put("credShort", r, abs); }
    else if (/^non.?current liabilit/.test(own)) { sec = "credLong"; if (has) put("credLong", r, abs); }
    else if (sec === "current" && t(/^stocks?|^inventor|work in progress/)) put("stocks", r);
    else if (sec === "current" && t(/debtors|receivable/)) { if (!/after|more than one/.test(s)) put("debtors", r); }
    else if (sec === "current" && t(/cash/)) put("cash", r);
    else hit = false;
    if (has) { r.done = true; beforeAt = -9; }
    if (has && (sec === "fixed" || sec === "current")) {
      const v = last(r.cur);
      if (own.replace(/[^a-z]/g, "").length < 3 && !(/[a-z]{4}/.test(s) && beforeAt === idx - 1)) blank[sec].push(v);
      else if (!/total|^(fixed|non.?current|current) assets/.test(own)) items[sec].push(r.cur[0]);
    }
    if (has && sec === "credShort" && !hit && own.replace(/[^a-z]/g, "").length < 3) put("credShort", r, abs);
  });
  // ---- fill gaps from the rest of the page, and remember which figures were worked out rather than read
  const near = (a, b) => abs(a - b) <= Math.max(3, abs(b) * 0.002), sum = a => a.reduce((x, y) => x + y, 0), derived = {};
  const fill = (k, vals) => { if (k in f) return; for (const [v, d] of vals) if (v !== null && v !== undefined && Number.isFinite(v)) { f[k] = v; if (d) derived[k] = d; return; } };
  const pick = sc => { const it = items[sc], b = blank[sc].filter(v => v > 0), t = sum(it); return b.find(v => near(t, v)) ?? null; };
  fill("fixed", [[pick("fixed"), null]]); fill("current", [[pick("current"), null]]);
  fill("net", [["equity" in f ? f.equity : null, "equity"]]);
  fill("fixed", [["talcl" in f && "nca" in f ? f.talcl - f.nca : null, "talcl"], ["ta" in f && "current" in f ? f.ta - f.current : null, "ta"], [items.fixed.length ? sum(items.fixed) : null, "items"], [/fixed assets|non.?current assets|tangible/.test(low) ? null : 0, "none"]]);
  fill("current", [[items.current.length ? sum(items.current) : null, "items"], ["nca" in f && "credShort" in f ? f.nca + f.credShort : null, "nca"], ["ta" in f && "fixed" in f ? f.ta - f.fixed : null, "ta"]]);
  fill("credShort", [["nca" in f && "current" in f ? f.current - f.nca : null, "nca"]]);
  if (!("credLong" in f) && "tl" in f && "credShort" in f) { f.credLong = f.tl - f.credShort; derived.credLong = "tl"; }
  if (!("credLong" in f)) f.credLong = 0; if (!("provisions" in f)) f.provisions = 0;
  if ("tl" in f && "credShort" in f && near(f.credShort + f.credLong, f.tl)) f.provisions = 0;   // "total non-current liabilities" already holds them
  // ---- the figures must check each other
  const need = ["fixed", "current", "credShort", "net"].every(k => k in f), why = [], checks = {};
  if (need) {
    let gap = f.fixed + f.current - f.credShort - f.credLong - f.provisions - f.net;
    if (!near(gap + f.net, f.net) && f.provisions && near(gap + f.provisions + f.net, f.net)) { f.provisions = 0; gap = 0; }
    checks.adds = near(gap + f.net, f.net) || abs(gap) <= 3;
    if ("equity" in f && derived.net !== "equity") checks.equity = near(f.equity, f.net);
    if ("nca" in f && derived.current !== "nca" && derived.credShort !== "nca") checks.nca = near(f.current - f.credShort, f.nca);
    if ("talcl" in f && derived.fixed !== "talcl") checks.talcl = near(f.fixed + f.current - f.credShort, f.talcl);
    if ("ta" in f && derived.fixed !== "ta" && derived.current !== "ta") checks.ta = near(f.fixed + f.current, f.ta);
    if (derived.fixed !== "items" && items.fixed.length > 1) { if (near(sum(items.fixed), f.fixed)) checks.fixedItems = true; }
    if (derived.current !== "items" && items.current.length > 1) { if (near(sum(items.current), f.current)) checks.currentItems = true; }
  }
  const good = Object.values(checks).filter(Boolean).length, wrong = Object.entries(checks).filter(([, v]) => !v).map(([k]) => k), worked = Object.keys(derived).filter(k => derived[k] !== "none").length;
  if (!need) why.push("not every main figure was found"); if (need && !checks.adds) why.push("the figures don't add up"); if (wrong.length) why.push("these don't agree: " + wrong.join(", "));
  if (yr && !head) why.push("the year columns weren't found"); if (good < 2 + worked) why.push("too few cross-checks");
  const parts = ["stocks", "debtors", "cash"].filter(k => k in f);
  if (need && sum(parts.map(k => f[k])) > f.current * 1.02 + 1) { why.push("current assets don't cover their parts"); }
  const ok = !why.length, bs = {};
  for (const [k, from] of [["fixed", "fixed"], ["current", "current"], ["stocks", "stocks"], ["debtors", "debtors"], ["cash", "cash"], ["credShort", "credShort"], ["credLong", "credLong"], ["provisions", "provisions"], ["equity", "net"], ["reserve", "reserve"]]) bs[k] = from in f ? f[from] * unit : null;
  bs.cashPrior = "cash" in pr ? pr.cash * unit : null;
  return { ok, why, balanceSheet: bs, unit, currency, checks, derived, rows, text: all };
}

// ---- the browser half
const load = src => new Promise((y, n) => { const s = document.createElement("script"); s.src = src; s.onload = y; s.onerror = () => n(new Error("couldn't load " + src)); document.head.appendChild(s); });
const wordsOf = d => { const o = []; for (const b of d.blocks || []) for (const p of b.paragraphs || []) for (const l of p.lines || []) for (const w of l.words || []) o.push({ t: w.text, x0: w.bbox.x0, y0: w.bbox.y0, x1: w.bbox.x1, y1: w.bbox.y1, conf: w.confidence }); return o; };
let POOL = null;
async function pool(lib) {
  if (POOL) return POOL;
  POOL = (async () => { if (typeof Tesseract === "undefined") await load(lib.tess);
    const n = Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1));
    return Promise.all(Array.from({ length: n }, async () => { const w = await Tesseract.createWorker("eng", 1, { workerPath: lib.tessWorker, corePath: lib.core, langPath: lib.lang }); await w.setParameters({ tessedit_pageseg_mode: "6", preserve_interword_spaces: "1" }); return w; })); })();
  try { return await POOL; } catch (e) { POOL = null; throw e; }
}
async function readPdf(bytes, opts) {
  const o = opts || {}, lib = { ...LIB, ...(o.lib || {}) }, say = o.onProgress || (() => {}), t0 = performance.now(), maxPages = o.maxPages || 80;
  const pdfjs = await import(lib.pdf); pdfjs.GlobalWorkerOptions.workerSrc = lib.pdfWorker;
  if (/^https?:/.test(lib.pdfWorker) && new URL(lib.pdfWorker).origin !== location.origin) pdfjs.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([`import "${lib.pdfWorker}";`], { type: "text/javascript" }));
  const pdf = await pdfjs.getDocument({ data: bytes, isEvalSupported: false }).promise, N = Math.min(pdf.numPages, maxPages);
  const /* "print" drawing doesn't wait for the screen, so reading carries on when the visitor looks at another tab */
  draw = async (k, dpi) => { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: dpi / 72 }), c = document.createElement("canvas"); c.width = v.width; c.height = v.height; const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); await pg.render({ canvasContext: x, viewport: v, intent: "print" }).promise; pg.cleanup(); return c; };
  const out = { pages: pdf.numPages, scanned: true, page: null, ms: 0, tried: [] }, done = r => { out.ms = Math.round(performance.now() - t0); return r ? { ...r, ...out } : { ok: false, why: [out.why0 || "no balance sheet page was found"], ...out }; };
  // some PDFs carry real text: use it, no picture reading needed
  const texts = [];
  for (let k = 1; k <= N; k++) { const pg = await pdf.getPage(k), v = pg.getViewport({ scale: 3 }), c = await pg.getTextContent();
    texts.push(c.items.filter(i => i.str && i.str.trim()).flatMap(i => { const [x, y] = v.convertToViewportPoint(i.transform[4], i.transform[5]), h = Math.hypot(i.transform[2], i.transform[3]) * 3, w = i.width * 3, parts = i.str.split(/(\s+)/), len = i.str.length || 1; let at = 0; const r = []; for (const p of parts) { if (p.trim()) r.push({ t: p, x0: x + w * at / len, x1: x + w * (at + p.length) / len, y0: y - h, y1: y }); at += p.length; } return r; })); }
  const hasText = texts.filter(t => t.length > 40).length > N / 2; let best = null;
  const attempt = (words, k) => { const r = parseBalanceSheet(words, o); out.tried.push([k, r.ok, r.why.join("; ")]); if (r.ok) { out.page = k; return r; } if (!best || Object.values(r.checks).filter(Boolean).length > Object.values(best.r.checks).filter(Boolean).length) best = { r, k }; return null; };
  if (hasText) { out.scanned = false; for (let k = 1; k <= N; k++) if (pageScore(texts[k - 1].map(w => w.t).join(" ")) >= 5) { const r = attempt(texts[k - 1], k); if (r) return done(r); } if (best) { out.page = best.k; return done(best.r); } return done(null); }
  // scans: a quick, rough read of each page to find the balance sheet, then a careful read of that page
  say("Reading the scanned accounts"); const W = await pool(lib); let next = 1, stop = null; const found = [];
  const careful = async (w, k) => { let r = null; for (const dpi of [250, 330]) { const { data } = await w.recognize(await draw(k, dpi), {}, { text: true, blocks: true }); r = attempt(wordsOf(data), k); if (r) return r; } return null; };
  await Promise.all(W.map(async w => { while (next <= N && !stop) { const k = next++; say(`Looking for the balance sheet: page ${k} of ${pdf.numPages}`); const { data } = await w.recognize(await draw(k, 90), {}, { text: true }); const sc = pageScore(data.text); if (sc >= 4) { found.push([k, sc]); if (sc >= 5 && !stop) { const r = await careful(w, k); if (r && !stop) stop = r; } } } }));
  if (stop) return done(stop);
  for (const [k, sc] of found.sort((a, b) => b[1] - a[1] || a[0] - b[0])) if (sc < 5) { const r = await careful(W[0], k); if (r) return done(r); }
  if (best) { out.page = best.k; return done(best.r); }
  return done(null);
}
return { number, lines, pageScore, parseBalanceSheet, readPdf, LIB };
});
