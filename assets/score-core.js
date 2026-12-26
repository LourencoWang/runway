// RunwayCheck's rating logic, shared by the check page (check.html), the My companies page (companies.html) and Node scripts (the
// daily alert job, tests/test_score_core.mjs). It turns a Companies House lookup (the Worker's /lookup answer) into what the check
// page shows: which model scores it, the band and score, or why it isn't rated, plus the dated facts beside it.
// Moved out of check.html on 20 Dec 2026 without changing a line of the logic: check.html now calls these functions, and
// tests/test_check_page_scores.py --check and tests/test_score_core.mjs prove the scores, bands and wording are unchanged.
// Browser: load after model/site_model*.js and model/engine.js; it defines window.RunwayScore. Node: require() it (CommonJS).
(function (root, factory) {
  const S = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = S; else root.RunwayScore = S;
})(typeof self !== "undefined" ? self : this, function (root) {
"use strict";
const NODE = typeof module !== "undefined" && !!module.exports && typeof window === "undefined";

// ---- dates and numbers (as on the check page)
const ymd = t => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
const todayISO = () => ymd(new Date());
const addMonths = (iso, n) => { const t = new Date(iso + "T00:00:00"); if (Number.isNaN(+t)) return ""; const d = t.getDate(); t.setDate(1); t.setMonth(t.getMonth() + n); t.setDate(Math.min(d, new Date(t.getFullYear(), t.getMonth() + 1, 0).getDate())); return ymd(t); };
const fmtDate = d => { const t = new Date(d + "T00:00:00"); return Number.isNaN(+t) ? "" : t.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }); };
// UK number format only: 12000, 12,000, 12,000.50, £12,000, -12,000 or (12,000). Anything else (12.000,00, 12k, 1,2000)
// is unreadable rather than guessed, because a wrong guess can change the result by a factor of a thousand.
const parse = s => {
  s = String(s ?? "").trim(); if (!s) return "";
  let neg = false;
  if (/^\(.*\)$/.test(s)) { neg = true; s = s.slice(1, -1).trim(); }
  if (s.startsWith("-")) { neg = true; s = s.slice(1).trim(); }
  s = s.replace(/^£/, "").replace(/\s/g, "");
  if (!/^(\d{1,3}(,\d{3})+|\d+)(\.\d{1,2})?$/.test(s)) return NaN;
  const v = Number(s.replace(/,/g, "")); return neg ? -v : v;
};
// A score, always with two decimals (the owner's choice, 23 Dec 2026). One very close to a cut-off can look level with it; the
// risk level beside it is worked out from the full score.
const fmtRisk = v => v.toFixed(2);
const money = v => v === null || v === undefined ? "" : (v < 0 ? `(${Math.round(-v).toLocaleString("en-GB")})` : Math.round(v).toLocaleString("en-GB"));

const MONEY = ["fixed","current","stocks","debtors","cash","credShort","credLong","provisions","equity","reserve","cashPrior"];
const COUNTS = ["prevDaysLate","tm01","mr01","sh01","confLate","ad01","gaz1","aud","dsWithdrawn"];
const OTHER = ["goingConcern","madeUp","filed","incorporated","kind","sector"];
const SECTOR_NAMES = { tech: "tech", info_comm: "information and communication", construction: "construction", professional: "professional services", wholesale_retail: "wholesale and retail", real_estate: "real estate", other: "other" };
// Companies House status words as a phrase ("is in liquidation"), for messages
const STATUS_PHRASE = { liquidation: "is in liquidation", administration: "is in administration", receivership: "is in receivership", "insolvency proceedings": "has insolvency proceedings under way", dissolved: "is dissolved", "voluntary arrangement": "has a voluntary arrangement with its creditors", closed: "is closed", "converted closed": "has been converted or closed", removed: "has been removed from the register" };
// Names of the form's boxes, for messages when there is no page to read the labels from (the check page passes its own labels)
const BOX_NAMES = { fixed: "fixed assets", current: "current assets", stocks: "stocks", debtors: "debtors due within a year", cash: "cash at bank",
  credShort: "creditors due within one year", credLong: "creditors due after one year", provisions: "provisions", equity: "total shareholders' funds",
  reserve: "profit and loss reserve", cashPrior: "cash at the previous year-end", prevDaysLate: "days late, previous accounts", tm01: "directors or secretaries leaving",
  mr01: "new charges registered", sh01: "share allotments", confLate: "late confirmation statements", ad01: "registered office changes", gaz1: "strike-off notices",
  aud: "auditor changes", dsWithdrawn: "withdrawn strike-off applications" };
const boxNameDefault = id => BOX_NAMES[id] || id;

// ---- filing deadlines
// deadlines that fell between 27 Jun 2020 and 5 Apr 2021 were extended by 3 months
const covidDue = d => d && d >= "2020-06-27" && d <= "2021-04-05" ? addMonths(d, 3) : d;
function accountsDue(i) {
  // Companies House: first accounts covering more than 12 months are due 21 months after incorporation or 3 months after the
  // accounting date, whichever is later; everything else 9 months after the accounting date. A period ending 12 to 18 months
  // after incorporation is taken to be the first. Changed accounting dates and extensions can't be seen here.
  if (!i.madeUp) return "";
  if (i.incorporated && i.madeUp > addMonths(i.incorporated, 12) && i.madeUp <= addMonths(i.incorporated, 18)) {
    const a = addMonths(i.incorporated, 21), b = addMonths(i.madeUp, 3); return covidDue(a > b ? a : b);
  }
  return covidDue(addMonths(i.madeUp, 9));
}
// Days late against the real deadline: the lookup's own figure while the dates are the ones it read (it also sees changes of
// accounting date), otherwise worked out from the dates here, including the 2020-21 COVID extension
function lateDays(i, X) {
  if (X && X.madeUp === i.madeUp && X.filed === i.filed && X.daysLate !== null) return X.daysLate;
  const due = accountsDue(i); return due && i.filed ? Math.max(0, Math.round((new Date(i.filed) - new Date(due)) / 864e5)) : "";
}
// Accounts over 18 months old only mean an out-of-date score once newer accounts were due: a company can be 18 to 21
// months past its balance sheet date and still on time (audit, 20 Dec 2026: Forge Soft 15538946)
function stale(madeUp, due, today) {
  const now = today ? +new Date(today + "T00:00:00") : Date.now();
  if (!madeUp || (now - new Date(madeUp + "T00:00:00")) / 864e5 <= 548) return false;
  return !due || due < (today || todayISO());
}

// ---- the figures
// First accounts: a company under a year old at its balance sheet date has no previous year-end, so a
// "previous year-end" cash figure can't be a year earlier and would turn into a made-up yearly burn.
// It is left out of the score and the runway (training rows had no prior-year cash for first accounts).
const ageDays = i => i.incorporated && i.madeUp ? Math.round((new Date(i.madeUp) - new Date(i.incorporated)) / 864e5) : null;
function prep(i) {
  const d = ageDays(i), has = i.cashPrior !== "" && !Number.isNaN(i.cashPrior);
  if (d !== null && d >= 0 && d < 365 && has) return { i: { ...i, cashPrior: "" }, note: `These look like the company's first accounts: it was ${d} day${d === 1 ? "" : "s"} old at the balance sheet date, so there's no previous year-end. RunwayCheck left out the previous-year cash figure, so there's no burn rate or runway estimate. To estimate runway, compare two balance sheets a year apart.` };
  if (d !== null && d >= 365 && d < 548 && has) return { i, note: "The company was under 18 months old at the balance sheet date. If these are its first accounts, leave \"Cash at the previous year-end\" blank: there's no earlier year-end, and an opening balance would give a misleading burn rate." };
  return { i, note: "" };
}
function inputsFrom(f, bs) {
  const o = {};
  for (const id of MONEY) o[id] = bs && bs[id] !== null && bs[id] !== undefined ? bs[id] : "";
  for (const id of COUNTS) o[id] = f && f[id] !== undefined && f[id] !== null ? +f[id] : 0;
  o.goingConcern = "unknown"; o.madeUp = f ? f.madeUp : ""; o.filed = f ? f.filed : ""; o.incorporated = f ? (f.incorporated || "") : ""; o.kind = f ? f.kind : "small";
  return o;
}
// Inputs only a Companies House lookup can give the v4 model: every share issue date, equity raised in the year, directors,
// charges, grants and lateness against the company's real deadline (which can move after a change of accounting date)
// What the big-company model needs besides the balance sheet: from the PDF (f.big, assets/scan.js), or from the electronic accounts.
// Group accounts filed electronically are left to the PDF: their tagged figures are often the parent company's alone (checked on 91
// companies, 23 Dec 2026: the two ways then gave the same risk level for 83).
const groupTagged = (f, bs) => !!(f && bs && (f.kindLabel === "Group" || bs.group));
function bigFacts(f, bs, sics) {
  if (!f || !BIG) return null; if (f.big) return f.big;
  if (!bs || !f.v5 || !f.v5.read || groupTagged(f, bs) || !BIG.suits(f.kindLabel, sics) || BIG.assets(bs) < BIG.M.min_assets) return null;
  return { prior: f.v5.prior || null, turnover: f.v5.turnover, profit: f.v5.profit };
}
function extrasFrom(d, f, bs) {
  return { number: d.company.number, name: d.company.name, sics: d.company.sics || [], sh01Dates: d.company.sh01Dates || [], people: d.people || null,
           incorporated: d.company.incorporated || null, status: d.company.status || null, insolvencyHistory: !!d.company.insolvencyHistory,
           office: d.company.office || null, strikeOff: d.company.strikeOff || null, since: d.company.since || null,
           accountsDue: d.company.accountsDue || null, accountsOverdue: !!d.company.accountsOverdue, accountsLink: d.company.accountsLink || null,
           currency: bs ? bs.currency || null : null, periodMonths: bs ? bs.periodMonths || null : null, group: !!(bs && bs.group),
           madeUp: f ? f.madeUp : "", filed: f ? f.filed : "", daysLate: f && f.daysLate !== undefined ? f.daysLate : null,
           prevNone: !!f && f.prevDaysLate === null, dormant: !!(f && f.dormant), raised: bs && bs.raised !== undefined ? bs.raised : null,
           kindLabel: f && f.kindLabel ? f.kindLabel : null,   // Companies House's own accounts type, for display only
           scan: d.scan || null,   // the figures were read from a scanned PDF (assets/scan.js)
           v5: f && f.v5 ? f.v5 : null,
           big: bigFacts(f, bs, d.company.sics),
           solventLiquidation: f ? f.solventLiquidation : null, groupBasis: !!(d.scan && d.scan.basis === "group"), group: !!f && (f.kindLabel === "Group" || !!(bs && bs.group)) };   // v5: raw material for the new inputs (worker v5Raw); unused by the v4 model
}
// Hard checks: figures that can't be right, so no rating is shown until they're fixed
function blockers(i, boxName = boxNameDefault, todayUTC) {
  const b = [], n = k => (i[k] === "" || i[k] === undefined || Number.isNaN(i[k])) ? null : +i[k];
  const bad = [...MONEY, ...COUNTS].filter(id => Number.isNaN(i[id]));
  if (bad.length) b.push(`RunwayCheck can't read the ${bad.map(boxName).join(", ")} box${bad.length > 1 ? "es" : ""}. Use digits with commas for thousands, like 12,000 or 12000.50.`);
  const frac = COUNTS.filter(id => !Number.isNaN(i[id]) && i[id] !== "" && (i[id] < 0 || !Number.isInteger(+i[id])));
  if (frac.length) b.push(`${frac.map(boxName).join(", ").replace(/^./, c => c.toUpperCase())} must be a whole number, 0 or more.`);
  const today = todayUTC || new Date().toISOString().slice(0, 10);
  for (const [k, lab] of [["madeUp", "balance sheet date"], ["filed", "filing date"], ["incorporated", "incorporation date"]]) if (i[k] && i[k] > today) b.push(`The ${lab} is in the future.`);
  if (i.incorporated && i.madeUp && i.incorporated > i.madeUp) b.push("The company was incorporated after its balance sheet date.");
  else if (i.incorporated && i.filed && i.incorporated > i.filed) b.push("The company was incorporated after the accounts were filed.");
  const fx = n("fixed"), cur = n("current"), gbp = v => "£" + Math.round(v).toLocaleString("en-GB");
  if ((fx !== null && fx < 0) || (cur !== null && cur < 0)) b.push("Assets can't be negative: check fixed and current assets.");
  const negOwed = ["credShort", "credLong", "provisions"].filter(k => n(k) !== null && n(k) < 0);
  if (negOwed.length) b.push(`${negOwed.map(boxName).join(", ").replace(/^./, c => c.toUpperCase())}: enter the amount owed as a positive number. Accounts often print liabilities in brackets, but here brackets would turn a debt into an asset.`);
  if (n("cash") !== null && n("cash") < 0) b.push("Cash at bank can't be negative here. If the company is overdrawn, enter cash as 0; the overdraft belongs in creditors due within one year, where the accounts usually already include it.");
  if (n("cashPrior") !== null && n("cashPrior") < 0) b.push("Cash at the previous year-end can't be negative here: enter 0 if the company was overdrawn.");
  if (cur !== null) {
    for (const [k, lab] of [["cash", "Cash at bank"], ["debtors", "Debtors"], ["stocks", "Stocks"]]) { const v = n(k); if (v !== null && v > cur * 1.02 + 1) b.push(`${lab} (${gbp(v)}) is more than current assets (${gbp(cur)}), but it's part of current assets.`); }
    const parts = ["stocks", "debtors", "cash"].map(n).filter(v => v !== null && v > 0).reduce((a, v) => a + v, 0);
    if (!b.length && parts > cur * 1.02 + 1) b.push(`Stocks, debtors and cash add up to ${gbp(parts)}, more than current assets (${gbp(cur)}).`);
  }
  if (fx !== null && cur !== null && fx + cur === 0) b.push("Total assets are zero, so there isn't enough financial information to rank this company. Dormant or empty accounts can't be scored this way.");
  const ta = (fx || 0) + (cur || 0), eq = n("equity"), cs = n("credShort");
  if (ta > 0 && eq !== null && cs !== null) { const implied = ta - cs - (n("credLong") || 0) - (n("provisions") || 0); if (Math.abs(implied - eq) > Math.max(1000, ta * 0.02)) b.push(`The balance sheet doesn't add up: assets less liabilities is ${gbp(implied)}, but shareholders' funds says ${gbp(eq)}. RunwayCheck doesn't score figures that don't add up, because a misread figure could move the score. Check them against the filed accounts and correct them under Your figures.`); }
  if (i.madeUp && i.filed && i.filed < i.madeUp) b.push("The filing date is before the balance sheet date.");
  return b;
}
function imbalance(i) {   // smaller mismatches still get a rating, with a caution next to it
  const ta = (+i.fixed || 0) + (+i.current || 0);
  if (!(ta > 0) || i.equity === "" || i.credShort === "") return null;
  const implied = ta - (+i.credShort || 0) - (+i.credLong || 0) - (+i.provisions || 0);
  return Math.abs(implied - i.equity) > Math.max(1000, ta * 0.02) ? { implied, equity: +i.equity } : null;
}
const currencyBlocker = cur => `These accounts are in ${cur}, not pounds, so they can't be compared with the sterling companies RunwayCheck learned from.`;

// ---- data files: Innovate UK grants and Gazette insolvency notices, split into small files
// Innovate UK grants (v4/split_iuk.py): each company needs only the file for the last two characters of its number and the one
// for the first character of its normalised name. Until both have arrived the grant inputs stay unknown, exactly as when the
// single grants file used to fail to load.
const iukKey = n => /^\d+$/.test(String(n || "")) ? String(n).padStart(8, "0") : String(n || "").toUpperCase();
const iukNorm = s => String(s || "").toLowerCase().replace(/\b(limited|ltd)\b|[^a-z0-9]/g, "");
const iukIds = (number, name) => ["c" + iukKey(number).slice(-2).replace(/[^A-Z0-9]/g, "_").padStart(2, "_"), "n" + (/^[a-z0-9]/.test(iukNorm(name)) ? iukNorm(name)[0] : "_")];
// Gazette insolvency notices over the last two years (v5/gazette_warnings.py), rebuilt every day
const gzNorm = s => String(s || "").toLowerCase().replace(/&/g, " and ").replace(/\(.*?\)/g, " ").replace(/\b(limited|ltd|plc|llp|public limited company)\b/g, " ").replace(/[^a-z0-9]/g, "");
const gzIds = (number, name) => ["c" + iukKey(number).slice(-2), ...(gzNorm(name).length >= 3 ? ["n" + gzNorm(name)[0]] : [])];
// The loaded files, one store per page (or per Node job). get(path) must answer like fetch(path).
function dataStore(get) {
  const go = get || (u => fetch(u));
  const IUK_DATA = new Map(), IUK_P = new Map(), GZ_DATA = new Map(), GZ_P = new Map();
  let GZ_META = null, GZ_MP = null;
  const loadShard = id => IUK_P.get(id) || IUK_P.set(id, go(`/assets/data/iuk/${id}.json`).then(r => r.ok ? r.json() : null)
    .then(j => { if (j) IUK_DATA.set(id, j); else IUK_P.delete(id); }).catch(() => { IUK_P.delete(id); })).get(id);
  const loadIUK = (number, name) => Promise.all(iukIds(number, name).map(loadShard));
  function iukFor(number, name) {
    const [c, n] = iukIds(number, name);
    return IUK_DATA.has(c) && IUK_DATA.has(n) ? { crn: IUK_DATA.get(c), name: IUK_DATA.get(n) } : null;
  }
  const gzFetch = f => go(`/assets/data/gazette/${f}`).then(r => r.ok ? r.json() : r.status === 404 ? {} : null).catch(() => null);
  const gzShard = id => GZ_P.get(id) || GZ_P.set(id, gzFetch(id + ".json").then(j => { if (j) GZ_DATA.set(id, j); else GZ_P.delete(id); })).get(id);
  const loadGazette = (number, name) => Promise.all([...gzIds(number, name).map(gzShard),
    GZ_MP || (GZ_MP = gzFetch("meta.json").then(j => { GZ_META = j; if (!j) GZ_MP = null; }))]);
  return { IUK_DATA, GZ_DATA, loadIUK, iukFor, loadGazette, gzMeta: () => GZ_META,
           load: (number, name) => Promise.all([loadIUK(number, name), loadGazette(number, name)]) };
}
// v5 input petition_24m: winding-up petitions (Gazette code 2450) printed with this company number in the 24 months before the
// filing date, as in v5/train.py; null until the notices have loaded
function petitionsFor(X, filed, GZ) {
  if (!X || !X.number || !filed || !GZ) return null;
  const id = gzIds(X.number, X.name)[0]; if (!GZ.has(id)) return null;
  const f = new Date(filed + "T00:00:00Z"), lo = new Date(+f - 731 * 864e5);
  return (GZ.get(id)[iukKey(X.number)] || []).filter(([code, date]) => code === "2450" && new Date(date + "T00:00:00Z") >= lo && new Date(date + "T00:00:00Z") < f).length;
}
// Warnings on the public record (not model inputs): insolvency notices in The Gazette over the last two years, plus a strike-off
// under way and insolvency in its past (from the lookup). They sit beside the score and never change it. Standing rule: a warning
// that predicts something carries its measured evidence (petitions: results/gazette_warnings.md); anything untested is shown only
// as a dated fact, in the filing record. A move of the registered office to an insolvency practitioner's address is untested, so
// it is not a warning (see v5/PREREGISTRATION_office_move.md for the test that would earn it one).
// Returns null while the notices haven't loaded (unknown), else a list of { level, head, body, date, link }
function publicRecord(X, GZ, today) {
  if (!X || !X.number) return [];
  const daysAgo = iso => ((today ? +new Date(today + "T00:00:00") : Date.now()) - new Date(iso + "T00:00:00")) / 864e5;
  const ids = gzIds(X.number, X.name);
  if (!GZ || !ids.every(id => GZ.has(id))) return null;
  const num = iukKey(X.number), seen = new Set(), notices = [];
  for (const [code, date, id] of GZ.get(ids[0])[num] || []) if (!seen.has(id)) { seen.add(id); notices.push({ code, date, id, byName: false }); }
  // notices that print no company number, matched on the exact name; never older than the company itself
  if (ids[1]) for (const [code, date, id] of GZ.get(ids[1])[gzNorm(X.name)] || []) if (!seen.has(id) && (!X.incorporated || date >= X.incorporated)) { seen.add(id); notices.push({ code, date, id, byName: true }); }
  notices.sort((a, b) => b.date.localeCompare(a.date));
  const TEXT = {
    "2452": ["severe", "A court ordered it to be wound up", "A winding-up order means a court has put the company into compulsory liquidation."],
    "2450": ["severe", "A petition to wind it up was advertised", "A creditor (often HMRC) has asked a court to close the company because it says it hasn't been paid. In 2025 and 2026, about 6 in 10 companies with a petition advertised became insolvent within nine months, most within weeks; others paid or settled."],
    "2410": ["severe", "Administrators were appointed", "The company is being run by insolvency practitioners on behalf of its creditors."],
    "2421": ["severe", "Receivers were appointed", "A lender has appointed receivers to recover what it is owed."],
    "2441": ["severe", "Its shareholders voted to wind it up because it can't pay its debts", "This is a creditors' voluntary liquidation: the company is insolvent and a liquidator is closing it."],
    "2431": ["info", "Its shareholders voted to wind it up while it can still pay its debts", "This is a members' voluntary liquidation, a solvent closure. It is not insolvency."],
    "2461": ["info", "A petition to wind it up was dismissed", "The court threw out a winding-up petition, often because the debt was paid."] };
  const out = [];
  for (const n of notices) {
    const t = TEXT[n.code]; if (!t) continue;
    let [level, head, body] = t;
    if (n.code === "2450") { const dis = notices.find(m => m.code === "2461" && m.date >= n.date); if (dis) { level = "info"; head = "A petition to wind it up was advertised, then dismissed"; body = `It was dismissed on ${fmtDate(dis.date)}, often a sign the debt was paid. ` + body.split(". ").slice(0, 1).join(". ") + "."; } }
    if (n.code === "2461" && notices.some(m => m.code === "2450" && m.date <= n.date)) continue;   // already said with its petition
    // a notice without a company number, matched on the name alone, could be about another company with the same name:
    // never shown as "serious" (audit, 20 Dec 2026)
    if (n.byName) { if (level === "severe") level = "warn"; head = "Possibly this company: " + head.charAt(0).toLowerCase() + head.slice(1); }
    out.push({ level, head, date: n.date, body: body + (n.byName ? " The notice prints no company number, so it was matched on the exact company name: check it's the same company." : ""), link: `https://www.thegazette.co.uk/notice/${encodeURIComponent(n.id)}` });
  }
  const active = !X.status || X.status === "active";
  const so = X.strikeOff;
  if (active && so && so.proposed && !so.stopped && daysAgo(so.proposed) < 365)
    out.push(so.voluntary ? { level: "warn", head: "Its directors have applied to close it", date: so.proposed, body: "This is a voluntary strike-off: the company will be removed from the register unless someone objects. Companies do this when they have stopped trading; they must not owe money they can't pay." }
      : { level: "warn", head: "Companies House has proposed striking it off", date: so.proposed, body: "This usually happens when accounts or other filings are overdue. Unless it is stopped, the company will be removed from the register and dissolved." });
  const severe = out.some(o => o.level === "severe");
  if (active && !severe && X.insolvencyHistory)
    out.push({ level: "info", head: "Companies House records insolvency proceedings in its past", date: null, body: "For example a voluntary arrangement with its creditors. It is still listed as active." });
  return out;
}

// The words the check page puts in its band box for each state ("Higher risk" for the top band)
const bandLabel = o => o.state === "scored" ? `${o.band === "High" ? "Higher" : o.band} risk` : o.state === "waiting" ? "Waiting" : o.state === "blocked" ? "Check the figures" : "Not rated";

// ---- why a company has no rating, in the short words of the portfolio check
// a company read from a PDF is scored only up to the law's limit for a medium-sized balance sheet: the model learned from smaller ones
const SCAN_MAX = 27e6;
// Group accounts get a score only when the whole group's own balance sheet was read from the filed PDF (scan.basis "group") and it is
// big enough for the big-company model. The electronic figures of a group are often the parent company's alone (audit, 24 Dec 2026).
const groupReady = X => !!(X.big && X.scan && X.groupBasis);
const WHY = {
  group: "No score for now: RunwayCheck can't yet read group accounts reliably",
  tooBig: "No score: too big for this model, which learned mostly from small companies",
  dormant: "No score: dormant accounts, so there is nothing to rate",
  noBalanceSheet: "No readable balance sheet (accounts filed as a PDF or on paper)",
  noAccounts: "No accounts filed yet",
  missing: "No score: some of the balance sheet couldn't be read from the accounts",
  blocked: first => "No score: the figures read from the accounts don't add up. " + first,
  currency: cur => `No score: the accounts are in ${cur}, not pounds`,
};

// ---- the models: which one scores a company, and the combined engine the check page uses
function globalModels() {
  /* global MODEL, MODEL_TECH, MODEL_V5, MODEL_V51, LEVERS, RunwayEngine */
  return { MODEL: typeof MODEL !== "undefined" ? MODEL : undefined, MODEL_TECH: typeof MODEL_TECH !== "undefined" ? MODEL_TECH : undefined,
           MODEL_V5: typeof MODEL_V5 !== "undefined" ? MODEL_V5 : undefined, MODEL_V51: typeof MODEL_V51 !== "undefined" ? MODEL_V51 : undefined,
           LEVERS: typeof LEVERS !== "undefined" ? LEVERS : undefined,
           RunwayEngine: typeof RunwayEngine !== "undefined" ? RunwayEngine : undefined };
}
// Node: the same files the browser loads (model/site_model*.js), read into a sandbox
function loadModels(dir) {
  const fs = require("fs"), path = require("path"), vm = require("vm");
  const d = dir || path.join(__dirname, "..", "model"), ctx = {};
  vm.createContext(ctx);
  for (const f of ["site_model.js", "site_model_tech.js", "site_model_v5.js", "site_model_v51.js"]) {
    const p = path.join(d, f); if (!fs.existsSync(p)) continue;
    vm.runInContext(fs.readFileSync(p, "utf8") + "\n;for (const k of ['MODEL','LEVERS','MODEL_TECH','MODEL_V5','MODEL_V51']) { try { this[k] = eval(k); } catch (e) {} }", ctx);
  }
  return { MODEL: ctx.MODEL, LEVERS: ctx.LEVERS, MODEL_TECH: ctx.MODEL_TECH, MODEL_V5: ctx.MODEL_V5, MODEL_V51: ctx.MODEL_V51, RunwayEngine: require(path.join(d, "engine.js")) };
}

// the big-company model: made here so assets/scan.js can use it too; null where its files aren't loaded
const BIG = (() => { try {
  if (typeof MODEL_BIG !== "undefined" && typeof RunwayBig !== "undefined") return RunwayBig(MODEL_BIG);
  if (NODE) { const path = require("path"), d = path.join(__dirname, "..", "model"); return require(path.join(d, "big.js"))(new Function(require("fs").readFileSync(path.join(d, "site_model_big.js"), "utf8") + ";return MODEL_BIG")()); }
} catch (e) {} return null; })();
// what a big company's score names, and what can be done about it
const BIG_CARDS = [
  { id: "B01", inputs: ["lev", "eq", "cl"], label: "Heavy debts for its size", explanation: "Most of what the company owns is matched by what it owes, so there is little to absorb a bad year.", levers: ["Agree longer terms with lenders before any limit is reached", "Ask the owner or parent company to turn loans into shares", "Sell assets the business doesn't need and repay debt"] },
  { id: "B02", inputs: ["cr", "cashcl", "wc", "cash"], label: "Little cash or short-term assets to cover short-term debts", explanation: "What it owes within a year is large next to its cash and what it could quickly turn into cash. Some companies in a group keep their cash with the parent, so check the notes.", levers: ["Build a 13-week cash forecast and review it weekly", "Chase overdue customers and agree payment plans with suppliers early", "Arrange a committed facility before it's needed"] },
  { id: "B03", inputs: ["prof"], label: "Weak profit or a loss", explanation: "Profit before tax was low, or a loss, for a company this size. This was one of the strongest signs in the test.", levers: ["Find which contracts, sites or products lose money and fix or stop them", "Set a dated plan to get back to profit, with monthly checks"] },
  { id: "B04", inputs: ["dcash"], label: "Cash fell sharply", explanation: "Cash at the year-end was well below the year before.", levers: ["Find what drove it: losses, repaying debt or a one-off purchase", "Set a minimum cash level and a plan for when it's reached"] },
  { id: "B05", inputs: ["delay"], label: "Accounts took a long time to file", explanation: "The accounts took longer to reach Companies House than most big companies' do. Companies under strain, or in talks with lenders or auditors, often take longer.", levers: ["Start the audit earlier and settle open points with the auditor and lenders first"] },
  { id: "B07", inputs: ["age"], label: "Old accounts", explanation: "A long time has passed since the date these accounts describe. Companies heading for failure often stop filing, so old accounts were one of the strongest warning signs in the test. It can also just mean the next accounts aren't due yet.", levers: ["File the next accounts early", "Share recent management accounts with lenders and suppliers who ask"] },
  { id: "B06", inputs: ["res", "deq", "dta"], label: "Past losses or a shrinking balance sheet", explanation: "Built-up profits are small or negative, or the company's worth fell over the year.", levers: ["Agree any support from the owner or parent company early, in writing"] },
];
// create(models, {fallbackV5}): the engines. fallbackV5(i) gives the v5 facts for inputs that don't carry their own (the check
// page passes the company it looked up); without it, inputs without v5 facts have none.
function create(models, opts) {
  const M = models || (NODE ? loadModels() : globalModels());
  const { MODEL, MODEL_TECH, MODEL_V5, MODEL_V51, LEVERS } = M, RE = M.RunwayEngine || globalModels().RunwayEngine;
  const fallbackV5 = (opts && opts.fallbackV5) || (() => null);
  const fallbackBig = (opts && opts.fallbackBig) || (() => null);
  const E4 = RE(MODEL, LEVERS);
  // v5 scores tech companies (it passed the early tech result, v5 amendments 4 and 5); every other sector keeps v4
  const E5 = MODEL_TECH ? RE(MODEL_TECH, LEVERS) : null;
  // v5's final run (v5 amendment 6) scores the other sectors that passed it, wholesale and retail among them; v4 stays as the fallback
  const EV = MODEL_V5 ? RE(MODEL_V5, LEVERS) : null;
  const V5_SECTOR = s => !!(EV && s !== "tech" && EV.covered(s));
  // v5.1 (v5_1/PREREGISTRATION_v5_1.md) replaces v5 in the sectors that passed its test (construction, wholesale and retail);
  // it needs the same electronic details as v5, so the fallback when they're missing is unchanged. It counts as model 5 everywhere
  // (bands, accuracy, wording); r.version says which one scored ("5.1")
  const EV51 = MODEL_V51 && EV ? RE(MODEL_V51, LEVERS) : null;
  const V51_SECTOR = s => !!(EV51 && V5_SECTOR(s) && EV51.covered(s));
  const MS = s => (E5 && s === "tech" ? MODEL_TECH : V51_SECTOR(s) ? MODEL_V51 : V5_SECTOR(s) ? MODEL_V5 : MODEL).sectors[s];   // the figures of the model that scores this sector
  // v5 needs the facts behind its new inputs, read from the accounts' electronic filing (filing.v5 with read: true); without them
  // (typed-in figures, accounts filed on paper or as a PDF, an older saved lookup) a tech company is scored by v4 instead, because
  // v5 never learned what those inputs being absent means: with them blanked it rates companies riskier (v5/missing_facts_check.js)
  // (a sector only v5 rates, such as wholesale and retail, then gets no rating at all: v4 wasn't accurate enough there)
  const v5Of = i => { if (!i) return null; if ("v5" in i) return i.v5; return fallbackV5(i); };
  const v5Read = i => { const v = v5Of(i); return !!(v && v.read); };
  const hasV5 = s => (E5 && s === "tech") || V5_SECTOR(s);          // a newer model exists for this sector
  const modelFor = i => bigOf(i) ? 7 : hasV5(i.sector) && v5Read(i) ? 5 : 4;
  const E = { ...E4,
    covered: (s, i) => E4.covered(s) || (V5_SECTOR(s) && (i === undefined || v5Read(i))),   // without i: rated at least sometimes
    score: i => { const m = hasV5(i.sector) && v5Read(i) ? 5 : 4, v51 = m === 5 && V51_SECTOR(i.sector);
      const r = (m === 5 ? (i.sector === "tech" ? E5 : v51 ? EV51 : EV) : E4).score(i); if (r) { r.model = m; r.version = v51 ? "5.1" : String(m); } return r; } };
  // Big companies (assets of £4 million or more) whose accounts came as a PDF: their own model, tested once (big2/PLAN.md), in any
  // industry it was tested on. The facts it needs (filing.big, from assets/scan.js) exist only for those companies.
  const bigOf = i => { const b = !BIG || !i ? null : "big" in i ? i.big : fallbackBig(i); return b && (i.fixed === undefined || BIG.assets(i) >= BIG.M.min_assets) ? b : null; };
  const smallCovered = E.covered, smallScore = E.score;
  E.covered = (s, i) => !!bigOf(i) || smallCovered(s, i);
  E.score = i => { const b = bigOf(i); if (!b) return smallScore(i);
    const r = bigScore(i, b), a = BIG.assets(i), none = { ...i, big: null }; if (a >= BIG.M.full_assets || b.group || !smallCovered(i.sector, none)) return r;
    const s = smallScore(none), m = BIG.blend(r.risk, { risk: s.risk, medium: s.S.medium, high: s.S.high }, a);
    return { ...r, risk: m.risk, band: m.band, S: { ...r.S, medium: m.medium, high: m.high }, blend: m.share }; };
  // the measures shown for these companies, and what is typical for the big companies the model learned from
  const same = { X2: "lev", X10: "eq", X3: "wc", X51: "cl", X6: "res", cash_change: "dcash", big_cashcl: "cashcl", big_prof: "prof", big_turn: "turn", big_delay: "delay", big_deq: "deq", big_dta: "dta", big_age: "age" };
  const BIG_S = BIG && (() => { const Q = BIG.M.quarter, risk_quarter = { X4: { dir: "below", value: Math.exp(Q.cr.value) } }, median = { X4: Math.exp(Q.cr.median) };
    for (const k in same) { risk_quarter[k] = Q[same[k]]; median[k] = Q[same[k]].median; }
    return { medium: BIG.M.medium, high: BIG.M.high, risk_quarter, median, lo: {}, hi: { age: Infinity }, shown: ["X2", "X10", "X4", "X3", "X51", "X6", "cash_change", "big_cashcl", "big_prof", "big_turn", "big_deq", "big_dta", "big_delay", "big_age"] }; })();
  function bigScore(i, b) {
    const r = E4.score(i), x = BIG.score({ ...i, prior: b.prior, turnover: b.turnover, profit: b.profit });
    Object.assign(r.raw, { big_cashcl: x.x.cashcl, big_prof: x.x.prof, big_turn: x.x.turn, big_delay: x.x.delay, big_deq: x.x.deq, big_dta: x.x.dta, big_age: x.x.age });
    const S = BIG_S;
    // a group of inputs is named only if together they push the score up and one is in the riskiest quarter, as for small companies
    const drivers = BIG_CARDS.map(c => { const push = c.inputs.reduce((s, k) => s + x.push[k], 0), k = c.inputs.filter(k => BIG.bad(k, x.x[k])).sort((a, b) => x.push[b] - x.push[a])[0], f = k && (k === "cr" ? "X4" : Object.keys(same).find(z => same[z] === k)); return { ...c, group: c.id, feature: f, value: f ? r.raw[f] : NaN, push }; })
      .filter(c => c.push > 0.05 && c.feature && !(c.id === "B01" && r.rules.includes("R03"))).sort((a, b) => b.push - a.push).slice(0, 3);
    // the cash run-out warning is left out: big companies often keep their cash in a group account, so a low balance alone says little
    const rules = r.rules.filter(k => k !== "R01"), seen = new Set();
    const cards = [...drivers.map(d => ({ id: d.id, label: d.label, explanation: d.explanation, levers: d.levers, kind: "model", d })), ...rules.map(k => ({ ...LEVERS[k], kind: "rule" }))].map(c => ({ ...c, levers: c.levers.filter(l => !seen.has(l) && seen.add(l)) }));
    const sv = {}; for (const k in x.push) sv[k === "cr" ? "X4" : Object.keys(same).find(z => same[z] === k) || k] = x.push[k];
    return { ...r, risk: x.risk, band: x.band, pct: null, S, sv, drivers, rules, missing: [], severe: rules.includes("R02") || rules.includes("R03"), cards, model: 7, version: "Big-2", big: true };
  }
  const v5Only = s => V5_SECTOR(s) && !E4.covered(s);
  // the short reason a sector isn't rated (portfolio check, My companies)
  const notRatedShort = s => v5Only(s) ? `Not rated: ${SECTOR_NAMES[s]} is rated only from accounts filed electronically` : `Not rated: ${SECTOR_NAMES[s] === "other" ? "outside the sectors RunwayCheck covers" : SECTOR_NAMES[s] + " isn't covered"}`;
  // data: a dataStore() (or anything with iukFor and GZ_DATA) for the grant and petition inputs
  function withV4(i, X, data) {
    const o = { ...i };
    o.daysLate = lateDays(i, X);
    if (X) {
      const fd = i.filed ? new Date(i.filed + "T00:00:00Z") : null;
      o.sh01Dates = X.sh01Dates; o.raised = X.raised;
      if (X.filed === i.filed) o.big = X.big || null;
      if (X.v5 && X.filed === i.filed) { const pc = petitionsFor(X, i.filed, data && data.GZ_DATA); o.v5 = X.v5; o.petitions = pc === null ? NaN : pc; }
      const pe = E.people(X.people, fd); o.nDirectors = pe.n_directors; o.vdLender = pe.vd_lender;
      if (X.periodMonths) o.periodMonths = X.periodMonths;   // the accounts' length, for the cash run-out estimate only
      const g = E.grants(data && data.iukFor ? data.iukFor(X.number, X.name) : null, X.number, X.name, fd); o.iukGrant = g.iuk_grant; o.iukTotal = g.iuk_total;
      if (X.prevNone && (i.prevDaysLate === "" || i.prevDaysLate === 0) && X.filed === i.filed) o.prevDaysLate = "";
    }
    return o;
  }
  // The check page's rating decision for the figures in the form, in the page's order (render() in check.html):
  // XD: the looked-up company when its figures haven't been edited; X: the looked-up company when it's the one shown.
  // Returns { state: "uncovered" | "dormant" | "waiting" | "blocked" | "scored", blockers, pp (prep), r (the score) }
  function rate(i, o) {
    const { XD = null, X = null, data = null, boxName, todayUTC } = o || {};
    if (XD && XD.group && !XD.dormant && !groupReady(XD)) return { state: "group" };
    if (!E.covered(i.sector, "big" in i || !X ? i : { ...i, big: X.filed === i.filed ? X.big : null })) return { state: "uncovered" };
    if (XD && XD.dormant) return { state: "dormant" };   // the company did no business, so there is nothing to rate
    const needed = ["fixed","current","credShort","equity"].every(k => i[k] !== "" && !Number.isNaN(i[k]));
    if (!needed && !blockers(i, boxName, todayUTC).length) return { state: "waiting" };
    const bl = blockers(i, boxName, todayUTC);
    if (XD && XD.currency && XD.currency !== "GBP") bl.push(currencyBlocker(XD.currency));
    if (bl.length) return { state: "blocked", blockers: bl };
    if (XD && XD.scan && !XD.big && (+i.fixed || 0) + (+i.current || 0) > SCAN_MAX) return { state: "too_big" };
    const pp = prep(i), r = E.score(withV4(pp.i, X, data));
    return { state: "scored", pp, r };
  }
  // The form as the check page fills it from a lookup and reads it back (lookupCompany() then read() in check.html): amounts
  // rounded to whole pounds, counts as whole numbers, the going concern answer left as not disclosed
  function formFrom(d) {
    const f = d.filing || null, bs = d.balanceSheet || null, i = {};
    const date = v => { v = String(v ?? ""); return /^\d{4}-\d{2}-\d{2}$/.test(v) && ymd(new Date(v + "T00:00:00")) === v ? v : ""; };
    for (const id of MONEY) i[id] = bs && bs[id] !== null && bs[id] !== undefined ? parse(money(bs[id])) : "";
    for (const id of COUNTS) { const v = f ? parse(String(f[id] ?? "")) : ""; i[id] = v === "" ? 0 : v; }
    i.goingConcern = "unknown";
    for (const id of ["madeUp", "filed", "incorporated"]) i[id] = f ? date(f[id]) : "";
    i.kind = !f ? "small" : ["small", "micro", "full"].includes(String(f.kind ?? "")) ? String(f.kind) : "";
    i.sector = E.sectorOf((d.company || {}).sics) || "other";
    return i;
  }
  // Everything My companies and the alert job show for a company, from one lookup: the same rating the check page shows
  function fromLookup(d, o) {
    const { data = null, today, iuk, gazette } = o || {};
    const T = today || todayISO();
    const store = data || { iukFor: () => iuk || null, GZ_DATA: gazette instanceof Map ? gazette : gazette ? new Map(Object.entries(gazette)) : null };
    const c = d.company || {}, f = d.filing || null, bs = d.balanceSheet || null;
    const X = extrasFrom(d, f, bs), i = formFrom(d);
    i.v5 = X.v5 && X.filed === i.filed ? X.v5 : null;   // as the page's fallback for the company it looked up
    const rr = rate(i, { XD: X, X, data: store, todayUTC: today });
    const out = { number: c.number || null, name: c.name || null, state: rr.state, rated: rr.state === "scored", why_not_rated: null, band: null, score: null, score_text: null, model: null,
      sector: i.sector, made_up: (f && f.madeUp) || null, filed: (f && f.filed) || null, accounts_due: c.accountsDue || null, accounts_overdue: !!c.accountsOverdue,
      status: c.status || null, scan: !!X.scan, gazette: null, directors_active: null, director_left: null, charges_outstanding: null, main_worry: null, checked_at: new Date().toISOString() };
    if (rr.state === "scored") {
      const r = rr.r; out.band = r.band; out.score = r.risk; out.score_text = fmtRisk(r.risk, r.S); out.model = r.model;
      out.main_worry = r.cards.length ? (r.cards.find(k => k.kind === "rule") || r.cards[0]).label : r.band === "Low" ? "Nothing stands out" : "No single cause: several smaller signals";
    } else out.why_not_rated = rr.state === "uncovered" ? notRatedShort(i.sector) : rr.state === "dormant" ? WHY.dormant : rr.state === "too_big" ? WHY.tooBig : rr.state === "group" ? WHY.group
      : rr.state === "waiting" ? (bs ? WHY.missing : !f ? WHY.noAccounts : WHY.noBalanceSheet)
      : XD_currency(X) && rr.blockers.length === 1 ? WHY.currency(X.currency) : WHY.blocked(rr.blockers[0]);
    const pr = publicRecord(X, store.GZ_DATA, T);
    out.gazette = pr === null ? null : pr.map(p => ({ date: p.date, type: p.head, severity: p.level }));
    const P = d.people || {};
    if (Array.isArray(P.directors)) {
      out.directors_active = P.directors.filter(x => !x.off || x.off > T).length;
      const yearAgo = addMonths(T, -12), left = P.directors.map(x => x.off).filter(x => x && x <= T && x > yearAgo).sort();
      out.director_left = left.length ? left[left.length - 1] : null;
    }
    // the lookup lists charges without their status today; once it gives one, count the ones still outstanding
    if (Array.isArray(P.charges) && P.charges.every(x => x && typeof x.status === "string")) out.charges_outstanding = P.charges.filter(x => /outstanding/i.test(x.status)).length;
    return out;
  }
  const XD_currency = X => !!(X && X.currency && X.currency !== "GBP");
  return { BIG_S, bigOf, E, E4, E5, EV, EV51, V5_SECTOR, V51_SECTOR, MS, v5Of, v5Read, hasV5, modelFor, v5Only, notRatedShort, withV4, rate, formFrom, fromLookup, models: M };
}

// RunwayScore.fromLookup(lookupJson, {models, today, data | iuk + gazette}): one call, engines made once per set of models
const CACHE = typeof WeakMap !== "undefined" ? new WeakMap() : null;
let DEFAULT = null;
function enginesFor(models) {
  if (!models) return DEFAULT || (DEFAULT = create());
  if (CACHE && CACHE.has(models)) return CACHE.get(models);
  const S = create(models); if (CACHE) CACHE.set(models, S); return S;
}
const fromLookup = (d, o) => enginesFor(o && o.models).fromLookup(d, o);

return { create, fromLookup, BIG, bigFacts, groupTagged, groupReady, bandLabel, loadModels, dataStore, publicRecord, petitionsFor,
  ymd, todayISO, addMonths, fmtDate, parse, money, fmtRisk, covidDue, accountsDue, lateDays, stale, ageDays, prep, inputsFrom, extrasFrom,
  blockers, imbalance, currencyBlocker, iukKey, iukNorm, iukIds, gzNorm, gzIds,
  MONEY, COUNTS, OTHER, SECTOR_NAMES, STATUS_PHRASE, WHY };
});
