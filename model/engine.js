// Runway scoring engine: a line-for-line port of the notebook (logistic regression, cleaning rules,
// group SHAP drivers with worst-quarter thresholds) plus the lever table's rule warnings.
const RunwayEngine = (MODEL, LEVERS) => {
  const F = MODEL.features;
  const num = v => (v === "" || v === null || v === undefined || Number.isNaN(+v)) ? NaN : +v;
  // A zero denominator with a positive numerator (e.g. no short-term debt) is the best possible value: return +Infinity,
// which cleaning caps at the training 99th percentile. 0/0 stays missing.
  const div = (a, b) => (Number.isNaN(a) || Number.isNaN(b)) ? NaN : b === 0 ? (a > 0 ? Infinity : a < 0 ? -Infinity : NaN) : a / b;
  const nil = v => { const n = num(v); return Number.isNaN(n) ? 0 : n; };   // blank liability lines in small accounts mean nil

  // Same formulas as the Ratios tab of the data template
  function ratios(i) {
    const fa = num(i.fixed), ca = num(i.current), st = num(i.stocks), de = num(i.debtors);
    const cl = num(i.credShort), cd = nil(i.credLong), pr = nil(i.provisions);
    const re = num(i.reserve), sf = num(i.equity);
    const ta = fa + ca, tl = cl + cd + pr;
    return {
      X2: div(tl, ta), X3: div(ca - cl, ta), X4: div(ca, cl), X6: div(re, ta),
      X8: div(sf, tl), X10: div(sf, ta), X40: div(ca - st - de, cl), X51: div(cl, ta),
      _ta: ta,
    };
  }

  function score(i) {
    const raw = ratios(i);
    const missing = F.filter(x => Number.isNaN(raw[x]));
    const clean = {}, z = {}, sv = {};
    let logit = MODEL.intercept;
    for (const x of F) {
      let v = Number.isNaN(raw[x]) ? MODEL.median[x] : raw[x] === Infinity ? MODEL.hi[x] : raw[x] === -Infinity ? MODEL.lo[x] : raw[x];
      v = Math.min(Math.max(v, MODEL.lo[x]), MODEL.hi[x]);
      clean[x] = v;
      z[x] = (v - MODEL.mean[x]) / MODEL.scale[x];
      sv[x] = MODEL.coef[x] * z[x];
      logit += sv[x];
    }
    const risk = 1 / (1 + Math.exp(-logit));
    const band = risk >= MODEL.high_cut ? "High" : risk >= MODEL.medium_cut ? "Medium" : "Low";

    // Group drivers: summed SHAP per group, named only if the ratio is in the worst quarter
    const breach = x => {
      const v = raw[x];
      if (Number.isNaN(v)) return 0;
      const [dir, t] = MODEL.driver_thresholds[x];
      return (dir === "below" ? t - v : v - t) / MODEL.scale[x];
    };
    const groups = {};
    for (const x of F) (groups[MODEL.drivers[x][1]] ||= []).push(x);
    let drivers = [];
    for (const [g, xs] of Object.entries(groups)) {
      const gs = xs.reduce((s, x) => s + sv[x], 0);
      if (gs <= 0) continue;
      const best = xs.reduce((a, b) => breach(b) > breach(a) ? b : a);
      if (breach(best) > 0) drivers.push({ id: MODEL.drivers[best][0], ratio: best, value: raw[best], push: gs });
    }
    drivers.sort((a, b) => b.push - a.push);
    const modelTop3 = drivers.slice(0, 3).map(d => d.id);   // what the notebook reports

    // Rule warnings (outside the model)
    const cash = num(i.cash), prior = num(i.cashPrior);
    let runway = { band: null, months: null, burn: null, state: null };
    if (!Number.isNaN(cash) && cash <= 0) runway = { band: "High", months: 0, burn: null, state: "noCash" };
    else if (!Number.isNaN(cash) && !Number.isNaN(prior)) {
      const burn = (prior - cash) / 12;
      if (burn > 0) runway = { burn, months: cash / burn, band: cash / burn < 6 ? "High" : cash / burn <= 12 ? "Medium" : "Low", state: "burn" };
      else runway = { burn, months: null, band: "Low", state: burn === 0 ? "flat" : "rose" };
    }
    const rules = [];
    if (runway.band === "High" || runway.band === "Medium") rules.push("R01");
    if (i.goingConcern === "yes") rules.push("R02");
    if (num(i.equity) < 0) rules.push("R03");

    // Lever table show condition: D08 (accumulated losses) only alongside a short runway (R01 at Medium/High).
    // The lever table also allows the P&L drivers D09 and D10, which this app does not use, as it reads balance sheets only.
    drivers = drivers.filter(d => d.id !== "D08" || rules.includes("R01")).slice(0, 3);

    const severe = rules.includes("R02") || rules.includes("R03") || runway.band === "High" || raw.X2 > 1;
    const seen = new Set();
    const cards = [...drivers.map(d => ({ ...LEVERS[d.id], kind: "model", d })), ...rules.map(r => ({ ...LEVERS[r], kind: "rule" }))]
      .map(c => ({ ...c, levers: c.levers.filter(l => !seen.has(l) && seen.add(l)) }));
    return { raw, clean, missing, risk, band, sv, drivers, modelTop3, rules, runway, severe, cards };
  }
  return { ratios, score };
};
if (typeof module !== "undefined") module.exports = RunwayEngine;
