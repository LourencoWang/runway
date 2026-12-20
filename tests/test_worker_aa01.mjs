// A change of accounting date (AA01) must never be read as the latest accounts (audit, 20 Dec 2026: Calvert Construction
// 09164582 and MyHealthBox 12815497 were shown the AA01's date and told their accounts were "filed on paper").
// Runs worker lookup() against a fake Companies House, no network.
import { lookup } from "../worker/worker.js";

const ctx = (id, date) => `<xbrli:context id="${id}"><xbrli:entity><xbrli:identifier scheme="x">09164582</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>${date}</xbrli:instant></xbrli:period></xbrli:context>`;
const f = (name, ref, v) => `<ix:nonFraction name="core:${name}" contextRef="${ref}" unitRef="GBP" decimals="0">${v}</ix:nonFraction>`;
const doc = d => `<html><body>${ctx("c1", d)}${f("FixedAssets","c1","1,000")}${f("CurrentAssets","c1","20,000")}${f("CashBankOnHand","c1","5,000")}${f("CreditorsDueWithinOneYear","c1","15,000")}${f("Equity","c1","6,000")}</body></html>`;

const acct = (type, desc, madeUp, filed, id) => ({ category: "accounts", type, description: desc, date: filed,
  description_values: { made_up_date: madeUp }, links: { document_metadata: `https://doc.test/meta/${id}` }, transaction_id: id });

function fakeFetch(filings, docs, sizes = {}) {
  const calls = [];
  const fn = async (url) => {
    url = String(url); calls.push(url);
    const ok = body => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    if (/\/company\/\w+$/.test(url)) return ok({ company_name: "TEST LTD", company_status: "active", date_of_creation: "2014-08-01", sic_codes: ["41201"] });
    if (url.includes("/filing-history")) return ok({ items: filings, total_count: filings.length });
    if (url.includes("/officers") || url.includes("/charges")) return ok({ items: [], total_results: 0 });
    const m = url.match(/meta\/(\w+)$/);
    if (m) {
      const id = m[1];
      if (!docs[id]) return ok({ resources: { "application/pdf": { content_length: 1000 } }, links: { document: `https://doc.test/content/${id}` } });
      return ok({ resources: { "application/xhtml+xml": { content_length: sizes[id] || 5000 } }, links: { document: `https://doc.test/content/${id}` } });
    }
    const c = url.match(/content\/(\w+)$/);
    if (c) return new Response(docs[c[1]], { status: 200 });
    return new Response("{}", { status: 404 });
  };
  fn.calls = calls;
  return fn;
}

const bad = [];
// 1. Calvert-like: AA01 filed last, real accounts before it
{
  const filings = [
    acct("AA01", "change-account-reference-date-company-previous-shortened", "2025-01-30", "2025-10-21", "aa01x"),
    acct("AA", "accounts-with-accounts-type-total-exemption-full", "2024-01-30", "2025-01-24", "acc24"),
    acct("AA", "accounts-with-accounts-type-total-exemption-full", "2023-01-30", "2023-10-20", "acc23"),
  ];
  globalThis.fetch = fakeFetch(filings, { acc24: doc("2024-01-30"), acc23: doc("2023-01-30") });
  const r = await lookup("09164582", "test-key", true);
  if (r.filing.madeUp !== "2024-01-30") bad.push(`latest accounts date ${r.filing.madeUp}, expected 2024-01-30`);
  if (!r.balanceSheet) bad.push("balance sheet not read");
  if (r.notes.some(n => /paper/i.test(n))) bad.push("still says paper");
  if (!/acc24/.test(r.company.accountsLink || "")) bad.push("accounts link points to the wrong filing: " + r.company.accountsLink);
  if (r.filing.kindLabel !== "Small, full (total exemption)") bad.push("kind label " + r.filing.kindLabel);
  if (r.filing.kind !== "full") bad.push("model kind changed: " + r.filing.kind);   // model input stays as trained
  if (r.history.length !== 1 || r.history[0].filing.madeUp !== "2023-01-30") bad.push("history wrong: " + JSON.stringify(r.history.map(h => h.filing.madeUp)));
}
// 2. An amended set of old accounts filed recently is not "the latest"
{
  const filings = [
    acct("AAMD", "accounts-amended-with-accounts-type-micro-entity", "2022-03-31", "2025-06-01", "amd22"),
    acct("AA", "accounts-with-accounts-type-micro-entity", "2024-03-31", "2024-12-01", "acc24"),
  ];
  globalThis.fetch = fakeFetch(filings, { acc24: doc("2024-03-31"), amd22: doc("2022-03-31") });
  const r = await lookup("12815497", "test-key", false);
  if (r.filing.madeUp !== "2024-03-31") bad.push(`amended old accounts chosen: ${r.filing.madeUp}`);
}
// 3. Only an AA01 and PDF accounts: honest wording, no "paper" only
{
  const filings = [
    acct("AA01", "change-account-reference-date-company-previous-extended", "2025-03-31", "2025-05-01", "aa01y"),
    acct("AA", "accounts-with-accounts-type-full", "2024-03-31", "2024-12-01", "pdf24"),
  ];
  globalThis.fetch = fakeFetch(filings, {});
  const r = await lookup("08804411", "test-key", false);
  if (r.filing.madeUp !== "2024-03-31") bad.push("PDF case picked " + r.filing.madeUp);
  if (!r.notes.some(n => /as a PDF or on paper/.test(n))) bad.push("PDF note missing: " + JSON.stringify(r.notes));
}
// 4. A very large tagged document is skipped with a note, not a failed lookup
{
  const filings = [acct("AA", "accounts-with-accounts-type-group", "2024-12-31", "2025-09-01", "big24")];
  const ff = fakeFetch(filings, { big24: doc("2024-12-31") }, { big24: 40 * 1024 * 1024 });
  globalThis.fetch = ff;
  const r = await lookup("00450103", "test-key", false);
  if (r.balanceSheet !== null) bad.push("huge document was read");
  if (!r.notes.some(n => /too large/.test(n))) bad.push("no too-large note");
  if (ff.calls.some(u => u.includes("/content/big24"))) bad.push("huge document was downloaded");
}
// 5. Officers failing doesn't fail the lookup
{
  const filings = [acct("AA", "accounts-with-accounts-type-small", "2024-12-31", "2025-09-01", "s24")];
  const base = fakeFetch(filings, { s24: doc("2024-12-31") });
  globalThis.fetch = async (u) => { if (String(u).includes("/officers")) throw new Error("network"); return base(u); };
  const r = await lookup("01234567", "test-key", false);
  if (!r.balanceSheet || r.people.directors !== null) bad.push("officers failure not handled");
}
console.log(bad.length ? "FAIL: " + bad.join("; ") : "PASS");
process.exit(bad.length ? 1 : 0);
