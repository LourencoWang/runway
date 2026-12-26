// The small-company model's score for each company with its ratios held still and its assets moved from 3 to 12 million in 1% steps.
// Usage: node big2/small.js FEATURES.json OUT.json. Only model 4 can be worked out here (sterling, the sectors it covers, no filing history).
const fs = require("fs"), S = require("../assets/score-core.js"), core = S.create ? S : S.RunwayScore, E = core.create(core.loadModels()).E || core.create(core.loadModels());
const MONEY = ["fixed", "current", "stocks", "debtors", "cash", "credShort", "credLong", "provisions", "equity", "reserve", "cashPrior", "prepaid"], out = {};
const steps = []; for (let a = 3e6; a <= 12e6; a *= 1.01) steps.push(a);
for (const r of JSON.parse(fs.readFileSync(process.argv[2]))) {
  const ta = (r.b.fixed || 0) + (r.b.current || 0), sector = E.sectorOf(r.sic); if (!(ta >= 3e6 && ta <= 12e6) || r.cur !== "GBP" || !E.covered(sector, { sector, big: null, v5: null })) continue;
  const at = a => { const i = { sector, madeUp: r.made, filed: r.filed, incorporated: r.inc, kind: "full", goingConcern: "unknown", big: null, v5: null };
    for (const k of MONEY) i[k] = r.b[k] === null || r.b[k] === undefined ? "" : r.b[k] * a / ta;
    for (const k of core.COUNTS || []) i[k] = 0; i.daysLate = 0; i.sh01Dates = []; const s = E.score(i); return [s.risk, s.S.medium, s.S.high]; };
  try { out[r.co] = { own: at(ta), path: steps.map(at) }; } catch (e) { out.err = String(e.stack).slice(0, 300); }
}
if (out.err) { console.log(out.err); delete out.err; }
fs.writeFileSync(process.argv[3], JSON.stringify({ steps, out })); console.log("companies with both scores", Object.keys(out).length);
