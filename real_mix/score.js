// Scores each saved lookup as the website would have on the day the October or November 2025 accounts were filed.
// Usage: node real_mix/score.js WORK
const fs = require("fs"), path = require("path"), zlib = require("zlib"), W = process.argv[2], RS = require("../assets/score-core.js"), ROOT = path.join(__dirname, "..");
const get = async u => { const p = path.join(ROOT, u); return fs.existsSync(p) ? { ok: true, status: 200, json: async () => JSON.parse(fs.readFileSync(p, "utf8")) } : { ok: false, status: 404, json: async () => ({}) }; };
(async () => {
  const S = RS.create(), T = new Map(JSON.parse(fs.readFileSync(`${W}/frame.json`)).todo.map(t => [t.company, t])), out = [];
  for (const line of zlib.gunzipSync(fs.readFileSync(`${W}/lookups.jsonl.gz`)).toString().trim().split("\n")) {
    const { company, status, d } = JSON.parse(line), t = T.get(company), o = { ...t, why: null, score: null, band: null, version: null };
    out.push(o);
    if (status !== 200 || !d || !d.company) { o.why = "lookup failed"; continue; }
    o.now = d.company.status; o.history = !!d.company.insolvencyHistory; o.incorporated = d.company.incorporated; o.site_sector = S.E.sectorOf(d.company.sics || []) || "other";
    const e = [{ filing: d.filing, balanceSheet: d.balanceSheet }, ...(d.history || [])].find(x => x.filing && x.filing.madeUp === t.made_up);
    if (!e) { o.why = "accounts not found"; continue; }
    o.filed = e.filing.filed;
    const store = RS.dataStore(get); await store.load(d.company.number, d.company.name);
    const dd = { ...d, filing: e.filing, balanceSheet: e.balanceSheet }, r = S.fromLookup(dd, { data: store, today: "2026-12-25" });
    if (!r.rated) { o.why = r.why_not_rated; continue; }
    const X = RS.extrasFrom(dd, e.filing, e.balanceSheet), i = S.formFrom(dd); i.v5 = X.v5;
    const rr = S.rate(i, { XD: X, X, data: store, todayUTC: "2026-12-25" }).r;
    if (Math.abs(rr.risk - r.score) > 1e-12) throw new Error("two ways of scoring disagree");
    const ta = (+i.fixed || 0) + (+i.current || 0);
    Object.assign(o, { score: r.score, band: r.band, version: String(rr.version), assets: ta, eq_ta: ta ? +i.equity / ta : null });
  }
  fs.writeFileSync(`${W}/scored.jsonl`, out.map(o => JSON.stringify(o)).join("\n") + "\n");
  console.log("looked up", out.length, "scored", out.filter(o => o.score !== null).length);
})().catch(e => { console.error(e); process.exit(1); });
