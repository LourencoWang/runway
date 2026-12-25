// Accounts types, interim accounts, going-concern sections and solvent winding-up (25 Dec 2026).
// Runs the worker against a fake Companies House, no network. Descriptions are the strings in Companies House's own
// api-enumerations repo (filing_history_descriptions.yml), including its spelling "subsiduary".
import { lookup, accountsPdf, parseIxbrl } from "../worker/worker.js";
const bad = [], check = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad.push(what); };
const acct = (kind, madeUp, filed, id, type = "AA") => ({ category: "accounts", type, description: `accounts-with-accounts-type-${kind}`, date: filed,
  description_values: { made_up_date: madeUp }, links: { document_metadata: `https://doc.test/meta/${id}` }, transaction_id: id });
const liq = (type, description, date, extra = {}) => ({ category: "insolvency", type, description, date, ...extra });
let calls = 0;
function web(filings, status = "active") {
  calls = 0;
  globalThis.fetch = async url => {
    url = String(url); calls++;
    const ok = b => new Response(JSON.stringify(b), { status: 200 });
    if (/\/company\/\w+$/.test(url)) return ok({ company_name: "TEST PLC", company_status: status, date_of_creation: "2002-08-01", sic_codes: ["70100"] });
    if (url.includes("/filing-history")) { const items = url.includes("category=accounts") ? filings.filter(f => f.category === "accounts") : filings; return ok({ items, total_count: items.length }); }
    if (/officers|charges/.test(url)) return ok({ items: [], total_results: 0 });
    const m = url.match(/meta\/(\w+)$/);
    if (m) return ok({ resources: { "application/pdf": { content_length: 1000 } }, links: { document: `https://doc.test/content/${m[1]}` } });
    return new Response("%PDF", { status: 200 });
  };
}

// 1. Every accounts type Companies House uses
const LABELS = { dormant: "Dormant", full: "Full", "full-group": "Group", group: "Group", medium: "Full", "medium-group": "Group", small: "Small", "small-group": "Group", "micro-entity": "Micro-entity",
  "partial-exemption": "Small (partial exemption)", "total-exemption-full": "Small, full (total exemption)", "total-exemption-small": "Small (total exemption)",
  "audit-exemption-subsiduary": "Subsidiary, audit exempt", "audit-exemption-subsidiary": "Subsidiary, audit exempt", "filing-exemption-subsiduary": "Subsidiary, filing exempt",
  "audited-abridged": "Small", "unaudited-abridged": "Small" };
for (const [kind, label] of Object.entries(LABELS)) {
  web([acct(kind, "2025-12-31", "2026-09-01", "a25")]);
  const r = await lookup("01234567", "k", false);
  check(r.filing && r.filing.kindLabel === label, `${kind} is shown as ${label}` + (r.filing && r.filing.kindLabel !== label ? ", got " + r.filing.kindLabel : ""));
}
web([acct("audit-exemption-subsiduary", "2025-12-31", "2026-09-01", "a25")]);
check((await lookup("01234567", "k", false)).filing.kind === "small", "the model's own accounts type is unchanged for audit-exempt subsidiaries");

// 2. Interim and initial accounts are never the yearly accounts
{
  const amended = { ...acct("interim", "2026-07-31", "2026-11-02", "int26b", "AAMD"), description: "accounts-amended-with-accounts-type-interim" };
  const filings = [amended, acct("interim", "2026-07-31", "2026-10-23", "int26"), acct("group", "2026-01-31", "2026-06-10", "y26"), acct("interim", "2025-07-31", "2025-10-20", "int25"),
    acct("group", "2025-01-31", "2025-06-11", "y25"), acct("group", "2024-01-31", "2024-06-09", "y24"), acct("initial", "2003-03-31", "2003-05-01", "ini")];
  web(filings);
  const r = await lookup("04412362", "k", true);
  check(r.filing.madeUp === "2026-01-31" && r.filing.kindLabel === "Group" && /y26/.test(r.company.accountsLink), "the yearly accounts are the latest, not the interim ones: " + r.filing.madeUp);
  check(r.filing.v5.period_m === 12 && r.filing.v5.n_prev_accts === 2 && r.filing.v5.delay_prev === 130.5, "last year's accounts are the yearly ones: " + JSON.stringify(r.filing.v5));
  check(!r.company.since.some(e => e.kind === "accounts"), "interim accounts are not listed as newer accounts");
  const p = await accountsPdf("04412362", "k");
  check(p.status === 200 && p.headers.get("X-Made-Up") === "2026-01-31", "/accounts-pdf picks the same accounts: " + p.headers.get("X-Made-Up"));
  const b = await accountsPdf("04412362", "k", "2026-01-01");
  check(b.headers.get("X-Made-Up") === "2025-01-31", "and with an earlier cut-off date too");
  web([acct("interim", "2026-05-31", "2026-07-26", "int26")]);
  const o = await lookup("01003142", "k", true);
  check(o.filing === null && (await accountsPdf("01003142", "k")).status === 404, "only interim accounts on file: no accounts, not a score");
}
{
  // history: electronic yearly accounts either side of interim ones
  const ctx = (id, d) => `<xbrli:context id="${id}"><xbrli:period><xbrli:instant>${d}</xbrli:instant></xbrli:period></xbrli:context>`, f = (n, v) => `<ix:nonFraction name="core:${n}" contextRef="c" unitRef="GBP">${v}</ix:nonFraction>`;
  const dates = { y26: "2026-01-31", int25: "2025-07-31", y25: "2025-01-31", y24: "2024-01-31" };
  web([acct("full", dates.y26, "2026-06-10", "y26"), acct("interim", dates.int25, "2025-10-20", "int25"), acct("full", dates.y25, "2025-06-11", "y25"), acct("full", dates.y24, "2024-06-09", "y24")]);
  const base = globalThis.fetch;
  globalThis.fetch = async (url, o) => {
    const m = String(url).match(/(meta|content)\/(\w+)$/); if (!m) return base(url, o);
    return m[1] === "meta" ? new Response(JSON.stringify({ resources: { "application/xhtml+xml": { content_length: 900 } }, links: { document: "https://doc.test/content/" + m[2] } }))
      : new Response(`<html>${ctx("c", dates[m[2]])}${f("FixedAssets", "1,000")}${f("CurrentAssets", "20,000")}${f("CashBankOnHand", "5,000")}${f("CreditorsDueWithinOneYear", "15,000")}${f("Equity", "6,000")}</html>`);
  };
  const r = await lookup("04412362", "k", true);
  check(r.history.map(h => h.filing.madeUp).join() === "2025-01-31,2024-01-31", "history holds yearly accounts only: " + r.history.map(h => h.filing.madeUp));
}

// 3. Going concern: the auditors' section, not a mention
const H = "Material uncertainty related to going concern", DRAW = "We draw attention to note 2 in the financial statements, which indicates that the company incurred a net loss. These events indicate that a material uncertainty exists that may cast significant doubt on the company's ability to continue as a going concern. Our opinion is not modified in respect of this matter.";
const CLEAN = "Based on the work we have performed, we have not identified any material uncertainties relating to events or conditions that may cast significant doubt on the company's ability to continue as a going concern.";
const gc = body => parseIxbrl(`<html><body>${body}</body></html>`)._x;
const clean = gc(`<h3>Conclusions relating to going concern</h3><p>${CLEAN}</p>`);
check(clean.gc_section === 0, "the standard clean audit sentence is not a warning");
check(clean.gc_mu === 1 && clean.gc_heading === 0, "the model's own inputs are exactly as before (gc_mu still fires, as trained)");
const yes = { "a heading": `<p>Basis for our opinion.</p><h3>${H}</h3><p>${DRAW}</p>`, "a bold heading in parts": `<p><b>Material uncertainty</b> <span>related to going&nbsp;concern</span></p><p>${DRAW}</p>`,
  "capitals": `<div>${H.toUpperCase()}</div><div>${DRAW}</div>`, "a heading over two lines": `<div>Material uncertainty related</div><div>to going concern</div><div>${DRAW}</div>`,
  "a numbered heading": `<p>4. ${H}:</p><p>${DRAW}</p>`, "a heading running into its text": `<p>... for our opinion. <b>${H}</b> ${DRAW}</p>` };
for (const [k, v] of Object.entries(yes)) check(gc(v).gc_section === 1, `${k} is found`);
const no = { "a mention in a sentence": `<p>Except for the matter described in the ${H} section, there are no key audit matters.</p>`,
  "a mention split over lines": `<div>as described in the</div><div>${H}</div><div>section of our report.</div>`,
  "a heading followed by a denial": `<h3>${H}</h3><p>We have not identified any material uncertainties that cast doubt on going concern.</p>`,
  "a policy note": "<p>The directors have considered whether there is any material uncertainty related to going concern and concluded there is none.</p>" };
for (const [k, v] of Object.entries(no)) check(gc(v).gc_section === 0, `${k} is not`);
{
  const ctx = `<xbrli:context id="c"><xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period></xbrli:context>`, f = (n, v) => `<ix:nonFraction name="core:${n}" contextRef="c" unitRef="GBP">${v}</ix:nonFraction>`;
  web([acct("full", "2025-12-31", "2026-09-01", "a25")]);
  const base = globalThis.fetch, doc = `<html>${ctx}${f("FixedAssets", "1,000")}${f("CurrentAssets", "20,000")}${f("CreditorsDueWithinOneYear", "15,000")}${f("Equity", "6,000")}<h3>${H}</h3><p>${DRAW}</p></html>`;
  globalThis.fetch = async (url, o) => /meta\//.test(url) ? new Response(JSON.stringify({ resources: { "application/xhtml+xml": { content_length: 900 } }, links: { document: "https://doc.test/content/a25" } })) : /content\//.test(url) ? new Response(doc) : base(url, o);
  check((await lookup("01234567", "k", false)).filing.v5.gc_section === 1, "the lookup returns it as filing.v5.gc_section");
}

// 4. Solvent or insolvent winding-up
const year = acct("full", "2025-12-28", "2026-08-18", "a25");
const sol = d => liq("LIQ01", "liquidation-voluntary-declaration-of-solvency", d), app = d => liq("600", "liquidation-voluntary-appointment-of-liquidator", d);
const res = (type, words, d) => ({ category: "resolution", type: "RESOLUTIONS", description: "resolution", date: d, resolutions: [{ category: "insolvency", type, description: words }] });
const sp = d => res("LRESSP", "liquidation-voluntary-special-resolution-to-wind-up-case-start-date", d), ex = d => res("LRESEX", "liquidation-voluntary-extraordinary-resolution-to-wind-up", d);
const cases = [
  ["a members' voluntary liquidation", [app("2026-10-02"), sp("2026-10-02"), sol("2026-10-02")], true],
  ["an old one on form 4.70", [liq("4.70", "liquidation-voluntary-declaration-of-solvency", "2012-03-01")], true],
  ["a Scottish one", [liq("LIQ01(Scot)", "liquidation-voluntary-declaration-of-solvency-scotland", "2026-10-02")], true],
  ["a Northern Irish one", [liq("4.71(NI)", "liquidation-declaration-of-solvency-northern-ireland", "2026-10-02")], true],
  ["a creditors' voluntary liquidation", [liq("LIQ02", "liquidation-voluntary-statement-of-affairs", "2026-10-05"), app("2026-10-02"), ex("2026-10-02")], false],
  ["a court winding-up", [liq("COCOMP", "liquidation-compulsory-winding-up-order", "2026-10-02")], false],
  ["administration turned into liquidation", [liq("AM22", "liquidation-in-administration-move-to-creditors-voluntary-liquidation", "2026-10-02")], false],
  ["solvent, then turned into a creditors' one", [liq("LIQ02", "liquidation-voluntary-statement-of-affairs", "2026-11-20"), app("2026-10-02"), sp("2026-10-02"), sol("2026-10-02")], false],
  ["solvent, then wound up by the court", [liq("COCOMP", "liquidation-compulsory-winding-up-order", "2026-12-01"), sol("2026-10-02")], false],
  ["both kinds on the same day", [ex("2026-10-02"), sol("2026-10-02")], null],
  ["an insolvent filing before the declaration", [sol("2026-10-02"), liq("COCOMP", "liquidation-compulsory-winding-up-order", "2026-01-02")], null],
  ["only a liquidator's appointment", [app("2026-10-02"), sp("2026-10-02")], null],
];
for (const [what, items, want] of cases) {
  web([...items, year], "liquidation");
  const got = (await lookup("00451593", "k", false)).filing.solventLiquidation;
  check(got === want, `${what}: ${want}` + (got === want ? "" : `, got ${got}`));
}
check(calls === 5, "no extra Companies House requests: " + calls);
web([sol("2026-10-02"), year], "active");
check((await lookup("00451593", "k", false)).filing.solventLiquidation === null, "a company not in liquidation: null");

console.log(bad.length ? `FAIL: ${bad.length}` : "PASS"); if (bad.length) process.exit(1);
