// Checks the browser engine against Python (v4/export_site.py) on 400 test companies: every model input, the score,
// and every per-input contribution (TreeSHAP). Run: node parity.js  (from the model/ folder of the repo)
const fs = require("fs");
const RunwayEngine = require("./engine.js");
const MODEL = JSON.parse(fs.readFileSync(__dirname + "/model.json", "utf8"));
const E = RunwayEngine(MODEL, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
const same = (a, b) => (a === null && Number.isNaN(b)) || (a !== null && Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a)));
let n = 0, worstP = 0, worstC = 0, worstSum = 0; const bad = {};
for (const line of fs.readFileSync(__dirname + "/parity_v4.jsonl", "utf8").trim().split("\n")) {
  const { in: r, x, p, contrib } = JSON.parse(line);
  const i = { fixed: r.fixed, current: r.current, stocks: r.stocks, debtors: r.debtors, cash: r.cash, credShort: r.cl, credLong: r.cd,
    provisions: r.prov, equity: r.equity, reserve: r.reserve, cashPrior: r.cash_prior, raised: r.raised, madeUp: r.made_up, filed: r.filed,
    incorporated: r.created, kind: r.kind, daysLate: r.days_late, prevDaysLate: r.prev_days_late, sh01: r.sh01_24m, mr01: r.mr01_24m,
    tm01: r.tm01_24m, confLate: r.conf_late_24m, aud: r.aud_24m, ad01: r.ad01_24m, gaz1: r.gaz1_24m, dsWithdrawn: r.ds_withdrawn_24m,
    sh01Dates: r.sh01_dates, nDirectors: r.n_directors, vdLender: r.vd_lender, iukGrant: r.iuk_grant, iukTotal: r.iuk_total, sector: r.sector };
  const v = E.vec(E.features(i));
  MODEL.features.forEach((f, k) => { if (!same(x[k], v[k])) (bad[f] ||= []).push([r.company_number, x[k], v[k]]); });
  const xs = x.map(z => z === null ? NaN : z);
  worstP = Math.max(worstP, Math.abs(E.predict(xs) - p), Math.abs(E.score(i).risk - p));
  const { phi, base } = E.contributions(xs);
  phi.forEach((c, k) => { worstC = Math.max(worstC, Math.abs(c - contrib[k])); });
  worstC = Math.max(worstC, Math.abs(base - contrib[contrib.length - 1]));
  worstSum = Math.max(worstSum, Math.abs(1 / (1 + Math.exp(-(base + phi.reduce((a, b) => a + b, 0)))) - p));
  n++;
}
for (const [f, l] of Object.entries(bad)) console.log(`input ${f}: ${l.length} differ, e.g. ${JSON.stringify(l.slice(0, 3))}`);
console.log(`${n} companies | inputs differing: ${Object.keys(bad).length} | largest score difference ${worstP.toExponential(2)} | largest contribution difference ${worstC.toExponential(2)} | contributions add up to the score within ${worstSum.toExponential(2)}`);
process.exit(!Object.keys(bad).length && worstP < 1e-9 && worstC < 1e-6 ? 0 : 1);
