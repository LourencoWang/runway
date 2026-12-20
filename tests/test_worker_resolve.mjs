// /resolve: a company's website or LinkedIn page -> its UK company number (worker/worker.js). Runs the worker against a fake
// web and a fake Companies House, no network. Also checks that the daily alert job's requests (X-Runway-Job: alerts) are
// not written to the usage log, and that /health answers without touching Companies House.
// Run from the repo root: node tests/test_worker_resolve.mjs
import worker, { resolve, findNumbers, pageText, safeUrl, slugWords, siteWords, nameMatchesSite } from "../worker/worker.js";

const KNOWN = { "01234567": "ACME WIDGETS LIMITED", SC123456: "THISTLE TECH LTD", "00098765": "OLD FIRM LIMITED" };
const html = (body, type = "text/html; charset=utf-8", extra = {}) => new Response(body, { status: 200, headers: { "Content-Type": type, ...extra } });
const redirect = to => new Response(null, { status: 301, headers: { Location: to } });

// sites: { "https://host/path": Response factory }. Records every URL asked for, so the test can prove what was (not) fetched.
function fakeWeb(sites) {
  const calls = [];
  const fn = async (url, init = {}) => {
    url = String(url); calls.push(url);
    if (url.startsWith("https://api.company-information.service.gov.uk/")) {
      const m = url.match(/\/company\/(\w+)$/);
      if (m) return KNOWN[m[1]] ? new Response(JSON.stringify({ company_name: KNOWN[m[1]], company_status: "active" }), { status: 200 })
        : new Response("{}", { status: 404 });
      if (url.includes("/search/companies")) {
        const q = decodeURIComponent(url.match(/q=([^&]*)/)[1]);
        return new Response(JSON.stringify({ total_results: 2, items: [
          { company_number: "01234567", title: q.toUpperCase() + " LIMITED", company_status: "active", date_of_creation: "2015-01-01", address_snippet: "1 High Street" },
          { company_number: "07654321", title: q.toUpperCase() + " HOLDINGS LTD", company_status: "dissolved", date_of_creation: "2009-01-01", address_snippet: "" }] }), { status: 200 });
      }
      return new Response("{}", { status: 404 });
    }
    if (/linkedin\.com/i.test(url)) throw new Error("LinkedIn must never be fetched");
    if (init.redirect !== "manual") throw new Error("redirects must be followed by hand, to check each address");
    const f = sites[url.replace(/\?.*$/, "").replace(/\/$/, "")] || sites[url];
    return f ? f(init) : new Response("not here", { status: 404, headers: { "Content-Type": "text/html" } });
  };
  fn.calls = calls;
  return fn;
}

const bad = [];
const check = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad.push(what); };

// 1. Number in the home page footer, written the usual way
{
  globalThis.fetch = fakeWeb({ "https://acme.example.co.uk": () => html(`<html><body><h1>Acme</h1><script>var x="Company number 99999999";</script>
    <footer>&copy; Acme Widgets Ltd. Registered in England &amp; Wales, company no.&nbsp;01234567. VAT 123456789.</footer></body></html>`) });
  const r = await resolve("acme.example.co.uk", "k");
  check(r.status === 200 && r.body.number === "01234567" && r.body.name === "ACME WIDGETS LIMITED" && r.body.found_on === "https://acme.example.co.uk/",
    "number on the home page: " + JSON.stringify(r.body));
  check(!fetch.calls.some(u => /\/(contact|about|privacy|terms)/.test(u)), "no other pages fetched when the home page has it");
}
// 2. Not on the home page; on the contact page the site links to (/contact-us), after a redirect from http to https
{
  globalThis.fetch = fakeWeb({
    "http://thistle.example.com": () => redirect("https://www.thistle.example.com/"),
    "https://www.thistle.example.com": () => html(`<a href="/contact-us">Contact</a><a href="https://other.example.org/about">x</a><p>Welcome</p>`),
    "https://www.thistle.example.com/contact-us": () => html(`<p>Thistle Tech Ltd, Company Registration No: SC 123456, Edinburgh.</p>`),
  });
  const r = await resolve("http://thistle.example.com", "k");
  check(r.status === 200 && r.body.number === "SC123456" && r.body.found_on === "https://www.thistle.example.com/contact-us", "number on /contact (followed the site's own link): " + JSON.stringify(r.body));
  check(!fetch.calls.some(u => u.includes("other.example.org")), "links to other sites are not followed");
}
// 3. No number anywhere, and a number that Companies House doesn't know is not returned
{
  globalThis.fetch = fakeWeb({ "https://nonum.example.com": () => html(`<p>We make things. Company number 55555555.</p>`),
    "https://nonum.example.com/privacy": () => html(`<p>Privacy. Phone 020 7946 0000.</p>`) });
  const r = await resolve("https://nonum.example.com", "k");
  check(r.status === 404 && /couldn't find a company number/.test(r.body.error), "not found: " + JSON.stringify(r.body));
  const pages = fetch.calls.filter(u => u.startsWith("https://nonum.example.com"));
  check(pages.length === 5, `home page plus at most four more (${pages.length})`);
}
// 4. LinkedIn: never fetched, the slug becomes a name search
{
  globalThis.fetch = fakeWeb({});
  const r = await resolve("https://uk.linkedin.com/company/acme-widgets-ltd-2/about/", "k");
  check(r.status === 200 && r.body.from === "linkedin" && r.body.query === "acme widgets ltd" && r.body.choices.length === 2 && r.body.choices[0].number === "01234567",
    "LinkedIn slug turned into a name search: " + JSON.stringify(r.body).slice(0, 160));
  check(!fetch.calls.some(u => /linkedin/i.test(u)), "LinkedIn was not fetched");
  const r2 = await resolve("https://www.linkedin.com/in/someone", "k");
  check(r2.status === 400, "a LinkedIn profile (not a company page) is refused");
}
// 5. Private, local and odd addresses are refused before any request
{
  globalThis.fetch = fakeWeb({});
  for (const t of ["http://localhost/", "http://127.0.0.1/", "http://192.168.1.1/admin", "http://10.0.0.5", "http://[::1]/", "http://2130706433/",
                   "https://intranet.local/", "https://example.co.uk:8443/", "ftp://example.co.uk/", "https://user:pw@example.co.uk/", "http://169.254.169.254/latest/"]) {
    const r = await resolve(t, "k");
    check(r.status === 400, "refused " + t);
  }
  check(fetch.calls.length === 0, "nothing was fetched for refused addresses");
  // a public site that redirects to a private address
  globalThis.fetch = fakeWeb({ "https://sneaky.example.com": () => redirect("http://127.0.0.1:8080/") });
  const r = await resolve("https://sneaky.example.com", "k");
  check(r.status === 502 && !fetch.calls.some(u => u.includes("127.0.0.1")), "a redirect to a private address is not followed");
  // too many redirects
  globalThis.fetch = fakeWeb({ "https://loop.example.com": () => redirect("https://loop.example.com/a"), "https://loop.example.com/a": () => redirect("https://loop.example.com/b"),
    "https://loop.example.com/b": () => redirect("https://loop.example.com/c"), "https://loop.example.com/c": () => redirect("https://loop.example.com/d"),
    "https://loop.example.com/d": () => html("Company number 01234567") });
  const r2 = await resolve("https://loop.example.com", "k");
  check(r2.status === 502 && !fetch.calls.includes("https://loop.example.com/d"), "stops after 3 redirects");
}
// 6. Oversized pages: a declared size over 1 MB is not read at all; a streamed page is read only up to 1 MB
{
  let pulled = 0;
  const big = () => new Response(new ReadableStream({
    pull(c) { if (pulled >= 4 * 1024 * 1024) { c.enqueue(new TextEncoder().encode("Company number 01234567")); c.close(); return; }
      pulled += 64 * 1024; c.enqueue(new Uint8Array(64 * 1024).fill(32)); } }), { status: 200, headers: { "Content-Type": "text/html" } });
  globalThis.fetch = fakeWeb({ "https://huge.example.com": big,
    "https://huge.example.com/about": () => html("Registered in England No. 01234567", "text/html", { "Content-Length": String(5 * 1024 * 1024) }) });
  const r = await resolve("https://huge.example.com", "k");
  check(r.status === 404, "number past the first 1 MB, and on a page declared over 1 MB, is not found: " + JSON.stringify(r.body));
  check(pulled <= 1024 * 1024 + 128 * 1024, `reading stopped at about 1 MB (${Math.round(pulled / 1024)} KB pulled)`);
}
// 7. A slow site times out instead of hanging
{
  globalThis.fetch = async (url, init) => new Promise((res, rej) => init.signal.addEventListener("abort", () => rej(new Error("aborted"))));
  const t0 = Date.now(), r = await resolve("https://slow.example.com", "k", { timeoutMs: 200 });
  check(r.status === 502 && /too long/.test(r.body.error) && Date.now() - t0 < 3000, "slow site times out: " + r.body.error);
}
// 8. Small helpers
check(JSON.stringify(findNumbers(pageText("Registered in Scotland. Registered number: SC123456. Reg. No 1234567. Company No: 12345"))) === '["SC123456","01234567"]', "findNumbers: prefixes and a 7-digit number padded");
check(findNumbers(pageText("Call 01234 567890, company registration number 07123456789")).length === 0, "phone numbers are not company numbers");
check(slugWords("the-good-co%2Duk_123") === "the good co uk", "slug to words");
check(safeUrl("Example.CO.UK/path?x=1").toString() === "https://example.co.uk/path?x=1", "a bare domain gets https://");

// 9. Through the worker: CORS, cache, logging (and alert-job requests not logged), /health
{
  const store = new Map();
  globalThis.caches = { default: { match: async k => store.get(k.url)?.clone(), put: async (k, v) => { store.set(k.url, v); } } };
  const logged = [];
  const web = fakeWeb({ "https://acme.example.co.uk": () => html("<footer>Company number 01234567</footer>") });
  globalThis.fetch = async (url, init) => { if (String(url).includes("supabase.test")) { logged.push(JSON.parse(init.body)); return new Response("", { status: 201 }); } return web(url, init); };
  const env = { CH_API_KEY: "k", SUPABASE_URL: "https://supabase.test", SUPABASE_KEY: "sb_secret_test" };
  const call = async (path, headers = {}) => {
    const waits = []; const ctx = { waitUntil: p => waits.push(p) };
    const res = await worker.fetch(new Request("https://api.runwaycheck.co.uk" + path, { headers: { Origin: "https://runwaycheck.co.uk", ...headers } }), env, ctx);
    await Promise.all(waits); return res;
  };
  let res = await call("/resolve?url=" + encodeURIComponent("https://acme.example.co.uk/?utm=secret"));
  let d = await res.json();
  check(res.status === 200 && d.number === "01234567" && res.headers.get("Access-Control-Allow-Origin") === "https://runwaycheck.co.uk", "worker /resolve answers the site");
  check(logged.length === 1 && logged[0].kind === "resolve" && logged[0].query === "acme.example.co.uk" && logged[0].company_number === "01234567", "logged with the site's address only: " + JSON.stringify(logged[0] && { kind: logged[0].kind, query: logged[0].query }));
  const before = web.calls.length;
  res = await call("/resolve?url=" + encodeURIComponent("https://www.acme.example.co.uk"));
  check(res.status === 200 && web.calls.length === before, "second ask for the same site comes from the cache");
  logged.length = 0;
  res = await call("/lookup?company=01234567&history=0", { "X-Runway-Job": "alerts" });
  await call("/search?q=acme", { "X-Runway-Job": "alerts" });
  check(logged.length === 0, "alert job requests (X-Runway-Job: alerts) are not logged");
  await call("/search?q=acme");
  check(logged.length === 1 && logged[0].kind === "search", "ordinary searches are still logged");
  logged.length = 0; const chBefore = web.calls.length;
  res = await call("/health"); d = await res.json();
  check(res.status === 200 && d.ok === true && logged.length === 0 && web.calls.length === chBefore, "/health answers, no Companies House request, not logged");
  res = await worker.fetch(new Request("https://api.runwaycheck.co.uk/resolve?url=x.com", { headers: { Origin: "https://evil.example" } }), env, { waitUntil() {} });
  check(res.status === 403, "other websites can't use /resolve");
  // a table that doesn't accept kind 'resolve' yet: falls back to a search row
  logged.length = 0;
  globalThis.fetch = async (url, init) => { if (String(url).includes("supabase.test")) { const row = JSON.parse(init.body); logged.push(row); return new Response("", { status: row.kind === "resolve" ? 400 : 201 }); } return web(url, init); };
  await call("/resolve?url=acme.example.co.uk");
  check(logged.length === 2 && logged[1].kind === "search" && logged[1].query === "link: acme.example.co.uk", "falls back to a search row until the table allows 'resolve'");
}
// 10. Lookups without history (My companies, the alert job) are answered from a cached full lookup, so they share one
// Companies House read; a full lookup is never answered from a copy without history
{
  const store = new Map();
  globalThis.caches = { default: { match: async k => store.get(k.url)?.clone(), put: async (k, v) => { store.set(k.url, v); } } };
  const web = fakeWeb({});
  globalThis.fetch = web;
  const call = async (path, headers = {}) => {
    const waits = []; const ctx = { waitUntil: p => waits.push(p) };
    const res = await worker.fetch(new Request("https://api.runwaycheck.co.uk" + path, { headers: { Origin: "https://runwaycheck.co.uk", ...headers } }), { CH_API_KEY: "k" }, ctx);
    await Promise.all(waits); return res;
  };
  const full = { company: { number: "01234567", name: "ACME WIDGETS LIMITED", status: "active" }, filing: { madeUp: "2025-12-31" }, balanceSheet: { cash: 1 }, notes: [],
                 history: [{ filing: { madeUp: "2024-12-31" }, balanceSheet: { cash: 2 } }], people: { directors: [], charges: [] } };
  store.set("https://runway-lookup.cache/v10/01234567", new Response(JSON.stringify(full), { status: 200, headers: { "Content-Type": "application/json" } }));
  let res = await call("/lookup?company=01234567&history=0&v=7", { "X-Runway-Job": "alerts" });
  let d = await res.json();
  check(res.status === 200 && web.calls.length === 0 && res.headers.get("X-Runway-Cache") === "hit" && d.company.name === "ACME WIDGETS LIMITED" && d.balanceSheet.cash === 1
    && Array.isArray(d.history) && d.history.length === 0, "a lookup without history is answered from the cached full lookup (history dropped), no Companies House request");
  res = await call("/lookup?company=01234567&v=7"); d = await res.json();
  check(res.status === 200 && web.calls.length === 0 && res.headers.get("X-Runway-Cache") === "hit" && d.history.length === 1, "the full lookup still comes from its own cache, with its history");
  res = await call("/lookup?company=00098765&history=0&v=7"); d = await res.json();
  check(res.headers.get("X-Runway-Cache") === "miss" && web.calls.length > 0 && store.has("https://runway-lookup.cache/v10/00098765/nohistory"), "an uncached lookup asks Companies House and says miss");
  const n = web.calls.length;
  res = await call("/lookup?company=00098765&v=7"); d = await res.json();
  check(web.calls.length > n && res.headers.get("X-Runway-Cache") === "miss", "a full lookup is not answered from a copy without history");
  const m = web.calls.length;
  res = await call("/lookup?company=00098765&history=0&v=7");
  check(res.headers.get("X-Runway-Cache") === "hit" && web.calls.length === m, "and the copy without history is served from the cache next time");
}
// 11. Page visits (assets/visit.js -> GET /visit): answered with nothing, logged to page_views with the path, the referring
// site's address, a campaign tag, the daily anonymous code and the country; junk is dropped, other websites are refused
{
  const rows = [];
  globalThis.fetch = async (url, init) => { if (String(url).includes("supabase.test")) { rows.push({ url: String(url), row: JSON.parse(init.body) }); return new Response("", { status: 201 }); } return new Response("", { status: 500 }); };
  const env = { CH_API_KEY: "k", SUPABASE_URL: "https://supabase.test/", SUPABASE_KEY: "sb_secret_test" };
  const call = async (path, origin = "https://runwaycheck.co.uk") => {
    const waits = []; const ctx = { waitUntil: p => waits.push(p) };
    const res = await worker.fetch(new Request("https://api.runwaycheck.co.uk" + path, { headers: { Origin: origin } }), env, ctx);
    await Promise.all(waits); return res;
  };
  let res = await call("/visit?p=%2Fcheck.html&r=www.google.com&ref=warwick-society");
  check(res.status === 204 && res.headers.get("Access-Control-Allow-Origin") === "https://runwaycheck.co.uk", "/visit answers 204 to the site");
  const v = rows[0];
  check(rows.length === 1 && v.url.endsWith("/rest/v1/page_views") && v.row.page === "/check.html" && v.row.referrer === "www.google.com" && v.row.ref === "warwick-society"
    && /^[0-9a-f]{16}$/.test(v.row.visitor) && !("ip" in v.row), "a visit is logged to page_views with the path, referring site, campaign tag and the daily code: " + JSON.stringify(v && v.row));
  rows.length = 0;
  await call("/visit?p=" + encodeURIComponent("/check.html?company=01234567") + "&r=" + encodeURIComponent("https://evil/<x>"));
  check(rows.length === 0, "a page with a query string or other junk is not logged");
  await call("/visit?p=%2F&r=" + encodeURIComponent("bad referrer!"));
  check(rows.length === 1 && rows[0].row.page === "/" && rows[0].row.referrer === null, "a bad referrer is dropped, the visit kept");
  rows.length = 0;
  res = await call("/visit?p=%2F", "https://evil.example");
  check(res.status === 403 && rows.length === 0, "other websites can't send visits");
}
// 12. A site that also shows another company's number (a charity partner): the one matching the site's name wins; if none
// matches, the first real company comes back with mismatch: true. Numbers written without leading zeros are read.
{
  check(JSON.stringify(findNumbers(pageText("Marks and Spencer plc. Registered in England and Wales. Registered number 214436."))) === '["00214436"]', "a 6-digit number without leading zeros is read");
  check(nameMatchesSite("MARKS AND SPENCER P.L.C.", siteWords(new URL("https://www.marksandspencer.com"))) && !nameMatchesSite("YOUNG MINDS TRADING LTD", siteWords(new URL("https://www.marksandspencer.com"))), "names are matched against the website's address");
  const profiles = { "01111111": "YOUNG MINDS TRADING LTD", "00214436": "MARKS AND SPENCER P.L.C." };
  const mk = (homeHtml, contactHtml) => async (url) => {
    const u = String(url);
    if (u.includes("/company/")) { const n = u.split("/company/")[1].split(/[/?]/)[0]; return profiles[n] ? new Response(JSON.stringify({ company_name: profiles[n], company_status: "active" }), { status: 200 }) : new Response("{}", { status: 404 }); }
    if (u.includes("/contact")) return new Response(contactHtml, { status: 200, headers: { "Content-Type": "text/html" } });
    if (/^https:\/\/(www\.)?marksandspencer\.com\/?$/.test(u)) return new Response(homeHtml, { status: 200, headers: { "Content-Type": "text/html" } });
    return new Response("not here", { status: 404, headers: { "Content-Type": "text/html" } });
  };
  globalThis.fetch = mk("<p>Shop</p>", "<p>Our charity partner Young Minds Trading Ltd, company number 01111111.</p><footer>Marks and Spencer plc, registered number 214436</footer>");
  let r = await resolve("https://www.marksandspencer.com", "k", { timeoutMs: 2000 });
  check(r.status === 200 && r.body.number === "00214436" && !r.body.mismatch, "the company matching the website wins over a partner's number: " + JSON.stringify(r.body));
  globalThis.fetch = mk("<p>Shop</p>", "<p>Our charity partner Young Minds Trading Ltd, company number 01111111.</p>");
  r = await resolve("https://www.marksandspencer.com", "k", { timeoutMs: 2000 });
  check(r.status === 200 && r.body.number === "01111111" && r.body.mismatch === true, "only a partner's number: returned with mismatch, so the page warns: " + JSON.stringify(r.body));
}
console.log(bad.length ? "FAIL: " + bad.length + " problem(s)" : "PASS");
process.exit(bad.length ? 1 : 0);
