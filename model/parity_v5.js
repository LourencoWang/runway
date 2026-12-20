// Checks the browser engine against Python (v5/export_site.py) on the final run's test companies: the score and every per-input
// contribution of the v5 final model (amendment 6), every v4-style input worked out from the company's figures, and that a full page
// score runs. Run: node parity_v5.js  (from the model/ folder of the repo)
const fs = require("fs");
const RunwayEngine = require("./engine.js");
const M = JSON.parse(fs.readFileSync(__dirname + "/model_v5.json", "utf8"));
const LEVERS = JSON.parse(fs.readFileSync(__dirname + "/levers.json", "utf8"));
const E = RunwayEngine(M, LEVERS);
const P1 = new Set(["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta",
  "turnover_ta", "margin", "roa", "gc_heading", "gc_mu", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down",
  "n_prev_accts", "aa01_24m", "petition_24m"]);   // v5's new inputs come from raw facts the lookup returns (tests/test_v5_inputs_parity.py)
const same = (a, b) => (a === null && Number.isNaN(b)) || (a !== null && Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a)));
let n = 0, wp = 0, wc = 0, scored = 0; const bad = {};
for (const line of fs.readFileSync(__dirname + "/parity_v5.jsonl", "utf8").trim().split("\n")) {
  const { in: r, x, p, contrib } = JSON.parse(line);
  const xs = x.map(z => z === null ? NaN : z);
  wp = Math.max(wp, Math.abs(E.predict(xs) - p));
  const { phi } = E.contributions(xs); phi.forEach((c, k) => { wc = Math.max(wc, Math.abs(c - contrib[k])); });
  const i = { fixed: r.fixed, current: r.current, stocks: r.stocks, debtors: r.debtors, cash: r.cash, credShort: r.cl, credLong: r.cd,
    provisions: r.prov, equity: r.equity, reserve: r.reserve, cashPrior: r.cash_prior, raised: r.raised, madeUp: r.made_up, filed: r.filed,
    incorporated: r.created, kind: r.kind, daysLate: r.days_late, prevDaysLate: r.prev_days_late, sh01: r.sh01_24m, mr01: r.mr01_24m,
    tm01: r.tm01_24m, confLate: r.conf_late_24m, aud: r.aud_24m, ad01: r.ad01_24m, gaz1: r.gaz1_24m, dsWithdrawn: r.ds_withdrawn_24m,
    sh01Dates: r.sh01_dates, nDirectors: r.n_directors, vdLender: r.vd_lender, iukGrant: r.iuk_grant, iukTotal: r.iuk_total, sector: r.sector };
  const v = E.vec(E.features(i));
  M.features.forEach((f, k) => { if (!P1.has(f) && !same(x[k], v[k])) (bad[f] ||= []).push([r.company_number, x[k], v[k]]); });
  const s = E.score(i); if (s && typeof s.risk === "number" && s.band && s.sector === r.sector) scored++;
  n++;
}
for (const [f, l] of Object.entries(bad)) console.log(`input ${f}: ${l.length} differ, e.g. ${JSON.stringify(l.slice(0, 3))}`);
console.log(`${n} final-run test companies | v4-style inputs differing: ${Object.keys(bad).length} | largest score difference ${wp.toExponential(2)} | largest contribution difference ${wc.toExponential(2)} | full page score ran on ${scored}`);
process.exit(!Object.keys(bad).length && wp < 1e-9 && wc < 1e-6 && scored === n ? 0 : 1);
