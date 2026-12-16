// Run from the repo root: node v5/directions.js .
// Which way does each input push the v4 score? Partial dependence on 400 real test companies (model/parity_v4.jsonl):
// set one input to each value on a grid (its 5th to 95th percentile in these companies), keep everything else as filed,
// average the score. Also: the share of companies where the input's own contribution (TreeSHAP) agrees with the expected direction.
const fs = require("fs"), R = process.argv[2];
const MODEL = JSON.parse(fs.readFileSync(R + "/model/model.json", "utf8"));
const E = require(require("path").resolve(R, "model/engine.js"))(MODEL, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
const rows = fs.readFileSync(R + "/model/parity_v4.jsonl", "utf8").trim().split("\n").map(l => JSON.parse(l)).map(r => ({ ...r, x: r.x.map(v => v === null ? NaN : v) }));
const F = MODEL.features;
const CHECK = { X4: ["Current ratio (current assets / short-term debt)", "down"], X10: ["Equity / assets", "down"], X2: ["Liabilities / assets", "up"],
  X40: ["Quick ratio", "down"], X3: ["Working capital / assets", "down"], X6: ["Accumulated profit / assets", "down"], cash_change: ["Change in cash / assets", "down"],
  age: ["Company age (years)", "down"], sh01_24m: ["Share issues in the last 24 months", "?"], raised_ta: ["New equity raised / assets", "?"],
  months_since_raise: ["Months since last share issue", "?"], never_raised: ["Never issued new shares (1 = yes)", "?"], days_late: ["Days late filing these accounts", "up"],
  cash_left_m: ["Months of cash left", "down"], tm01_24m: ["Directors leaving in 24 months", "up"], n_directors: ["Number of directors", "?"] };
const q = (a, p) => { const s = a.filter(Number.isFinite).sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * (s.length - 1)))] : NaN; };
const out = {};
for (const [k, [label, want]] of Object.entries(CHECK)) {
  const j = F.indexOf(k); if (j < 0) continue;
  const vals = rows.map(r => r.x[j]);
  const grid = [...new Set([0.05, 0.25, 0.5, 0.75, 0.95].map(p => q(vals, p)))];
  const pd = grid.map(g => rows.reduce((s, r) => { const x = r.x.slice(); x[j] = g; return s + E.predict(x); }, 0) / rows.length);
  // SHAP sign vs value: among companies with a known value, correlation between the value's rank and its contribution
  const pairs = rows.map(r => [r.x[j], r.contrib[j]]).filter(([v]) => Number.isFinite(v));
  const rk = a => { const o = a.map((v, i) => [v, i]).sort((x, y) => x[0] - y[0]); const r = Array(a.length); o.forEach(([, i], n) => r[i] = n); return r; };
  const rv = rk(pairs.map(p => p[0])), rc = rk(pairs.map(p => p[1])), n = pairs.length, m = (n - 1) / 2;
  const cov = rv.reduce((s, v, i) => s + (v - m) * (rc[i] - m), 0), vr = rv.reduce((s, v) => s + (v - m) ** 2, 0);
  const rho = cov / vr;
  const dir = pd[pd.length - 1] > pd[0] + 0.005 ? "up" : pd[pd.length - 1] < pd[0] - 0.005 ? "down" : "flat";
  out[k] = { label, expected: want, grid: grid.map(v => +v.toFixed(3)), mean_score: pd.map(v => +v.toFixed(3)), direction_low_to_high: dir,
             spearman_value_vs_contribution: +rho.toFixed(2), n_known: n, matches_expected: want === "?" ? null : dir === want || dir === "flat" ? (dir === want) : false };
}
console.log(JSON.stringify(out, null, 1));
