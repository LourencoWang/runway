// The PDF accounts reader: group accounts, units, the right year for sales and profit, the going concern heading, and what
// assets/scan.js does with them. Pages here are made up. Run from the repo root: node tests/test_pdf_reader.mjs
import { createRequire } from "module";
import fs from "fs";
const P = createRequire(import.meta.url)("../assets/pdf-reader.js"), bad = []; let n = 0;
const is = (got, want, what) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(`${what}: got ${JSON.stringify(got)}, wanted ${JSON.stringify(want)}`); };
// each line: a label, then [text, right edge] pairs
const page = rows => rows.flatMap(([label, ...figs], k) => { const y = 100 + k * 40; let x = 100; const w = String(label).split(" ").filter(Boolean).map(t => { const o = { t, x0: x, x1: x + t.length * 12, y0: y, y1: y + 20 }; x = o.x1 + 8; return o; }); return [...w, ...figs.map(([t, r]) => ({ t, x0: r - t.length * 12, x1: r, y0: y, y1: y + 20 }))]; });
const two = [1200, 1500], four = [900, 1080, 1300, 1500];
const sheet = (title, unit, cols, sets) => { const f = v => v < 0 ? `(${Math.abs(v).toLocaleString("en-GB")})` : v.toLocaleString("en-GB"), at = k => sets.map((s, i) => [f(s[k]), cols[i]]);
  return page([["Example Trading Limited"], ...title, ["", ...sets.map((_, i) => [unit, cols[i]])], ["Fixed assets"], ["Tangible assets", ...at("fixed")], ["Current assets"], ["Stocks", ...at("stocks")], ["Debtors", ...at("debtors")], ["Cash at bank and in hand", ...at("cash")], ["", ...at("current")],
    ["Creditors: amounts falling due within one year", ...at("short")], ["Net current assets", ...at("nca")], ["Total assets less current liabilities", ...at("talcl")], ["Net assets", ...at("net")], ["Capital and reserves"], ["Called up share capital", ...at("cap")], ["Profit and loss account", ...at("res")], ["Total equity", ...at("net")]]); };
const S = (k, d = 1) => { const o = { fixed: 40000 * k, stocks: 10000 * k, debtors: 15000 * k, cash: 5000 * k, short: -12000 * k, cap: 1000 }; for (const q in o) o[q] = Math.round(o[q] / d); o.current = o.stocks + o.debtors + o.cash; o.nca = o.current + o.short; o.talcl = o.fixed + o.nca; o.net = o.talcl; o.res = o.net - o.cap; return o; };
const yrs = [["2025", 1200], ["2024", 1500]], M = "2025-12-31", G = { madeUp: M, group: true }, A = S(3), B = S(2), title = t => [[t], ["", ...yrs]];
const read = (w, o) => P.parseBalanceSheet(w, o || { madeUp: M });
if (!P.sheetBasis) { console.log("FAIL: this reader can't tell whose balance sheet it is"); process.exit(1); }

// ---- 1. group accounts
let r = read(sheet(title("Balance sheet"), "£", two, [A, B])); is([r.ok, r.basis, r.balanceSheet.fixed], [true, "company", 120000], "one company's accounts, as before");
r = read(sheet(title("Company balance sheet"), "£", two, [A, B])); is([r.ok, r.basis], [true, "company"], "a company sheet in one company's accounts is still read");
for (const t of ["Consolidated balance sheet", "Consolidated statement of financial position", "Group balance sheet", "Group statement of financial position", "Statement of consolidated financial position"]) { r = read(sheet(title(t), "£", two, [A, B]), G); is([r.ok, r.basis, r.balanceSheet.fixed], [true, "group", 120000], t); }
r = read(sheet(title("Consolidated balance sheet"), "£", two, [A, B]), { ...G, swap: true }); is([r.ok, r.basis, r.balanceSheet.fixed], [true, "group", 80000], "last year's figures from the group's sheet");
for (const t of ["Company balance sheet", "Parent company statement of financial position", "Company statement of financial position", "Balance sheet of the company", "Charity balance sheet"]) { r = read(sheet(title(t), "£", two, [A, B]), G); is([r.ok, r.basis, !!r.held], [false, "company", false], "group accounts, " + t); }
r = read(sheet(title("Balance sheet"), "£", two, [A, B]), G); is([r.ok, r.basis, r.held], [false, null, true], "group accounts, a sheet that doesn't say whose it is");
r = read(sheet(title("Balance sheet"), "£", two, [A, B]), { ...G, assumeGroup: true }); is([r.ok, r.basis], [true, "group"], "the same with other evidence");
is(P.basisOf(["Smith Holdings Group", "Balance sheet"]), null, "a company with Group in its name"); is(P.basisOf(["Registered company number 1", "Balance sheet as at 31 December 2025"]), null, "the words registered company");
const side = (labels, ys) => [["Consolidated and company balance sheets"], ["", ...labels.map((t, i) => [t, four[i]])], ["", ...ys.map((t, i) => [t, four[i]])]];
r = read(sheet(side(["Group", "Group", "Company", "Company"], ["2025", "2024", "2025", "2024"]), "£", four, [A, B, S(9), S(8)]), G); is([r.ok, r.basis, r.balanceSheet.fixed, r.balanceSheet.cashPrior], [true, "group", 120000, 10000], "group and company side by side");
r = read(sheet(side(["Group", "Group", "Company", "Company"], ["2025", "2024", "2025", "2024"]), "£", four, [A, B, S(9), S(8)]), { ...G, swap: true }); is([r.ok, r.balanceSheet.fixed], [true, 80000], "side by side, last year");
r = read(sheet(side(["Group", "Company", "Group", "Company"], ["2025", "2025", "2024", "2024"]), "£", four, [A, S(9), B, S(8)]), G); is(r.ok, false, "side by side in turns: refused");
{ // outside owners of subsidiaries are part of a group's net assets
  const w = sheet(title("Consolidated balance sheet"), "£", two, [A, B]), y = Math.max(...w.map(q => q.y0)), last = w.filter(q => q.y0 === y); for (const q of last) if (/\d/.test(q.t)) q.t = q.x1 === 1200 ? "174,000" : "116,000"; else q.t = q.t === "Total" ? "Shareholders" : "funds";
  for (const q of w) if (q.t === "173,000") q.t = "168,000"; w.filter(q => /^17[34],000$/.test(q.t)).slice(-1).forEach(q => q.t = "169,000");
  w.push(...page([["Non-controlling interests", ["5,000", 1200], ["0", 1500]], ["", ["174,000", 1200], ["116,000", 1500]]]).map(q => ({ ...q, y0: q.y0 + y - 60, y1: q.y1 + y - 60 }))); r = read(w, G); is([r.ok, r.balanceSheet.equity], [true, 174000], "non-controlling interests"); }

{ // the layout big groups use: totals with no words beside them, and only "total equity and liabilities" at the foot
  const big = page([["Consolidated statement of financial position"], ["", ...yrs], ["", ["£000", 1200], ["£000", 1500]], ...[["Non-current assets"], ["Goodwill", 800, 900], ["Plant", 200, 100], ["", 1000, 1000], ["Current assets"], ["Inventories", 272, 265], ["Trade and other receivables", 106, 147], ["Cash and cash equivalents", 183, 308], ["", 561, 720], ["Total assets", 1561, 1720],
    ["Equity"], ["Share capital", 100, 100], ["Retained earnings", 400, 420], ["", 500, 520], ["Non-current liabilities"], ["Borrowings", 360, 491], ["Lease liabilities", 109, 31], ["Provisions", 15, 18], ["", 484, 540], ["Current liabilities"], ["Trade and other payables", 464, 542], ["Borrowings", 69, 112], ["Provisions", 44, 6], ["", 577, 660], ["Total equity and liabilities", 1561, 1720]]
    .map(([l, ...v]) => [l, ...v.map((x, i) => [x.toLocaleString("en-GB"), two[i]])])]);
  r = read(big, G); const b = r.balanceSheet; is([r.ok, b.fixed, b.current, b.credShort, b.credLong, b.equity], [true, 1e6, 561000, 577000, 484000, 500000], "a big group's layout"); }

const lone = [["Balance sheet"], ["", ["2025", 1200]]]; is([read(sheet(lone, "£", [1200], [A])).ok, read(sheet(lone, "£", [1200], [A]), { madeUp: M, swap: true }).ok], [true, false], "a first year has no last year's figures");

// ---- 2. units
const Mn = S(30000, 1e6);
for (const u of ["£m", "£'m", "£’m", "£million", "£M"]) { r = read(sheet(title("Balance sheet"), u, two, [Mn, S(20000, 1e6)]), { madeUp: M, full: true }); is([r.unit, r.ok, r.balanceSheet.fixed], [1e6, true, 1.2e9], "heading " + u); }
r = read(sheet([["Balance sheet"], ["", ...yrs], ["", ["£", 1200], ["£", 1500]]], "m", two, [Mn, S(20000, 1e6)]), { madeUp: M, full: true }); is([r.unit, r.ok], [1e6, true], "a pound sign with the m on the line below");
r = read(sheet(title("Balance sheet"), "£", two, [Mn, S(20000, 1e6)]), { madeUp: M, full: true }); is([r.ok, r.why.some(t => /too small/.test(t))], [false, true], "full accounts with tiny totals and a bare pound sign");
r = read(sheet(title("Balance sheet"), "£", two, [Mn, S(20000, 1e6)])); is(r.ok, true, "a small company's tiny totals are fine");
r = read(sheet(title("Balance sheet"), "£000", two, [A, B]), { madeUp: M, full: true }); is([r.ok, r.unit], [true, 1000], "thousands");
r = read([...sheet(title("Balance sheet"), "£", two, [A, B]), { t: "em", x0: 1300, x1: 1324, y0: 100, y1: 120 }]); is(r.unit, 1, "a smudge read as em is not millions");

// ---- 3. this year's sales and profit
const pl = (heads, rows, unit = "£") => page([["Income statement"], ...heads, ["Note", ...rows[0].slice(1).filter(f => f[2] !== 0).map(f => [unit, f[1]])], ...rows, ["Cost of sales"]]), two2 = [["", ["2025", 1200], ["2024", 1500]]];
const get = (w, u = 1, m = M) => { const q = P.profitLoss(w, u, m); return q && [q.turnover, q.profit]; };
is(get(pl(two2, [["Turnover", ["3", 800], ["8,062,837", 1200], ["8,297,881", 1500]], ["(Loss)/profit before taxation", ["(225,339)", 1200], ["567,205", 1500]]])), [8062837, -225339], "two columns and a note number");
is(get(pl([["", ["2024", 1200], ["2025", 1500]]], [["Turnover", ["800,000", 1200], ["900,000", 1500]], ["Profit before tax", ["8,000", 1200], ["9,000", 1500]]])), [900000, 9000], "last year printed first");
const six = [900, 1020, 1140, 1300, 1420, 1540], sixH = [["", ["2025", 1020], ["2024", 1420]]], six6 = v => v.map((t, i) => [t, six[i]]);
is(get(pl(sixH, [["Revenue", ["2", 700], ...six6(["1,412", "-", "1,412", "1,518", "-", "1,518"])], ["Loss before taxation", ...six6(["(148)", "(317)", "(465)", "(138)", "(15)", "(153)"])]], "£m"), 1e6), [1412e6, -465e6], "before special items, special items, total: this year's total");
is(get(pl(sixH, [["Revenue", ...six6(["1,412", "7", "1,300", "1,518", "-", "1,518"])]], "£m"), 1e6), null, "three columns that don't add up: left out");
is(get(pl([["Year ended 31 December"]], [["Turnover", ["800,000", 1200], ["900,000", 1500]]])), null, "no years over the columns: left out");
is(get(pl(two2, [["Turnover", ["800,000", 1200], ["900,000", 1500]]], "£000"), 1), null, "a different unit from the balance sheet: left out");
is(get(pl(two2, [["Loss before tax", ["1,234", 1200], ["2,345", 1500]]])), [null, -1234], "a loss printed without brackets");
const inc = (t, page_, v) => ({ page: page_, words: [...pl(two2, [["Turnover", [v, 1200], ["900,000", 1500]]]).filter(w => w.y0 > 100), ...page([[t]])] }), IO = { madeUp: M, unit: 1, page: 20, group: true };
is(P.incomeFrom([inc("Company income statement", 21, "111,000"), inc("Consolidated income statement", 18, "800,000")], IO).turnover, 800000, "group accounts: the group's sales, not the parent's");
is(P.incomeFrom([inc("Company income statement", 21, "111,000")], IO), null, "only the parent's own: left out");
is(P.incomeFrom([inc("Income statement", 22, "111,000")], IO), null, "unlabelled and after the group's balance sheet: left out"); is(P.incomeFrom([inc("Income statement", 18, "800,000")], IO).turnover, 800000, "unlabelled and before it");

// ---- 4. going concern
is(P.gcHeading(["Basis for opinion", "Material uncertainty related to going concern", "We draw attention to note 2"]), true, "the auditor's heading");
is(P.gcHeading(["Material uncertainty related to going concern", "We have not identified any material uncertainties"]), false, "the heading followed by a denial");
is(P.gcHeading(["We have not identified any material uncertainties relating to", "events that may cast doubt. In addition to the matter described in the Material uncertainty related to going concern section"]), false, "a sentence that mentions it");
const store = {}, win = { RunwayScore: { BIG: null } }, asked = [];
new Function("window", "localStorage", "fetch", "RunwayPdf", "RunwayScore", "document", "location", fs.readFileSync(new URL("../assets/scan.js", import.meta.url), "utf8"))(win, { getItem: k => store[k], setItem: (k, v) => { store[k] = v; } }, async () => ({ ok: true, headers: { get: () => null }, arrayBuffer: async () => new ArrayBuffer(1) }),
  { readPdf: async (b, o) => { asked.push(o); return { ok: true, balanceSheet: { fixed: 1, current: 1 }, basis: o.group ? "group" : "company", gc: 1, details: { prior: null, staff: null, gc: 0 }, page: 4, pages: 9 }; } }, win.RunwayScore, {}, {});
win.RunwayPdf = {}; const look = kind => ({ company: { number: "0000000" + kind.length, sics: ["62012"] }, balanceSheet: null, notes: ["The latest accounts were filed as a PDF or on paper"], filing: { kindLabel: kind, madeUp: M, filed: "2026-06-01", v5: { read: false } } });
for (const k of ["Group", "Full"]) { const d = look(k); await win.RunwayScan.read(d, { api: "" }); const e = look(k); await win.RunwayScan.read(e, { api: "" });
  for (const z of [d, e]) is([z.filing.v5.gc_heading, z.filing.v5.read, z.scan.basis, z.balanceSheet.group], [1, false, k === "Group" ? "group" : "company", k === "Group"], `scan.js, ${k} accounts: the warning is kept without last year's figures`); }
is(asked.map(o => [o.group, o.full]), [[true, true], [false, true]], "scan.js says when accounts are a group's, and reads each PDF once"); is(Object.keys(store), ["runway-scans-v15"], "older stored readings aren't used");

// big companies' pages whose debts are totalled with no words beside the total: believed only when the whole balance closes
for (const c of JSON.parse(fs.readFileSync(new URL("./fixtures/big_totals.json", import.meta.url)))) {
  const page = swap => c.words.map(w => ({ t: swap && w[0].replace(/[()]/g, "") === swap ? w[0].replace(/\d/, d => (+d + 1) % 10) : w[0], x0: w[1], y0: w[2], x1: w[3], y1: w[4] })), o = { madeUp: c.madeUp, group: c.group, full: true }, r = P.parseBalanceSheet(page(), o);
  is([r.ok, ...Object.keys(c.bs).map(k => k === "credLong" ? r.balanceSheet[k] + r.balanceSheet.provisions : r.balanceSheet[k])], [true, ...Object.values(c.bs)], `${c.name}: debts totalled without words`);
  const show = v => (Math.abs(v) / r.unit).toLocaleString("en-GB", { minimumFractionDigits: r.unit === 1e6 && v % 1e6 ? 1 : 0 });
  for (const k of ["fixed", "credShort", "credLong"]) { const q = P.parseBalanceSheet(page(show(c.bs[k])), o), b = q.balanceSheet, w = c.bs; const off = q.ok ? Math.max(...[[b.fixed, w.fixed], [b.current, w.current], [b.credShort, w.credShort], [b.credLong + b.provisions, w.credLong], [b.equity, w.equity]].map(([x, y]) => Math.abs(x - y))) : 0; is(off <= 0.25 * r.unit, true, `${c.name}: its ${k} total misread is refused, or put right from its own lines`); }
}

for (const b of bad) console.log("  FAIL", b); console.log(`${n - bad.length} of ${n} checks`, bad.length ? "FAIL" : "PASS"); process.exit(bad.length ? 1 : 0);
