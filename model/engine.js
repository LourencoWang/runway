// Runway v2.1 scoring engine: a line-for-line port of the v2.1 notebook's feature build and the exported
// logistic regression (cleaning rules, scaler, coefficients), plus grouped drivers and the lever table's rule warnings.
const RunwayEngine = (MODEL, LEVERS) => {
  const F = MODEL.features;
  const num = v => (v === "" || v === null || v === undefined || Number.isNaN(+v)) ? NaN : +v;
  const nil = v => { const n = num(v); return Number.isNaN(n) ? 0 : n; };
  // As in the notebook: a zero denominator gives +Infinity only when the numerator is positive; otherwise missing.
  const div = (a, b) => (Number.isNaN(a) || Number.isNaN(b)) ? NaN : b === 0 ? (a > 0 ? Infinity : NaN) : a / b;

  // Which features belong together when explaining a score, and the lever card each group maps to
  const GROUPS = {
    Liquidity: { features: ["X4", "X40", "X3"], card: { X4: "D01", X40: "D02", X3: "D03" } },
    Leverage: { features: ["X2", "X10", "X8"], card: { X2: "D04", X10: "D05", X8: "D06" } },
    "Short-term debt": { features: ["X51"], card: { X51: "D07" } },
    "Track record": { features: ["X6"], card: { X6: "D08" } },
    Cash: { features: ["cash_change"], card: { cash_change: "D15" } },
    "Filing record": { features: ["days_late", "prev_days_late", "conf_late_24m", "gaz1_24m"], card: { days_late: "D12", prev_days_late: "D12", conf_late_24m: "D12", gaz1_24m: "D12" } },
    "Leadership changes": { features: ["tm01_24m", "ad01_24m", "aud_24m"], card: { tm01_24m: "D13", ad01_24m: "D13", aud_24m: "D13" } },
    "Secured borrowing": { features: ["mr01_24m"], card: { mr01_24m: "D14" } },
  };

  // months_between(a, b) / 12 in the notebook
  const years = (a, b) => ((b.getUTCFullYear() - a.getUTCFullYear()) * 12 + (b.getUTCMonth() - a.getUTCMonth()) + (b.getUTCDate() - a.getUTCDate()) / 30.4) / 12;
  const date = s => { if (!s) return null; const d = new Date(s + "T00:00:00Z"); return Number.isNaN(+d) ? null : d; };
  const daysLate = (madeUp, filed) => (madeUp && filed) ? Math.max(0, Math.round((filed - madeUp) / 864e5) - 274) : NaN;

  // Same formulas as build() in the notebook
  function features(i) {
    const fixed = nil(i.fixed), cur = num(i.current), cl = num(i.credShort);
    const ta = fixed + cur, tl = cl + nil(i.credLong) + nil(i.provisions);
    const eq = num(i.equity);
    const madeUp = date(i.madeUp), filed = date(i.filed), inc = date(i.incorporated);
    const age = (inc && madeUp) ? years(inc, madeUp) : num(i.age);
    const f = {
      X2: div(tl, ta), X3: div(cur - cl, ta), X4: div(cur, cl), X6: div(num(i.reserve), ta),
      X8: div(eq, tl), X10: div(eq, ta), X40: div(cur - nil(i.stocks) - num(i.debtors), cl), X51: div(cl, ta),
      days_late: num(i.daysLate) >= 0 ? num(i.daysLate) : daysLate(madeUp, filed),
      sh01_24m: num(i.sh01), mr01_24m: num(i.mr01), tm01_24m: num(i.tm01),
      cash_change: div(num(i.cash) - num(i.cashPrior), ta), age,
      acc_micro: i.kind === "micro" ? 1 : 0, acc_full: i.kind === "full" ? 1 : 0,
      conf_late_24m: num(i.confLate), aud_24m: num(i.aud), ad01_24m: num(i.ad01), gaz1_24m: num(i.gaz1),
      ds_withdrawn_24m: num(i.dsWithdrawn), prev_days_late: num(i.prevDaysLate),
    };
    f._ta = ta;
    return f;
  }

  function score(i) {
    const raw = features(i);
    const R = MODEL.rules;
    const missing = F.filter(x => Number.isNaN(raw[x]));
    const clean = {}, sv = {};
    let logit = MODEL.intercept;
    F.forEach((x, k) => {
      let v = raw[x] === Infinity ? R.hi[x] : raw[x] === -Infinity ? R.lo[x] : Number.isNaN(raw[x]) ? R.median[x] : raw[x];
      v = Math.min(Math.max(v, R.lo[x]), R.hi[x]);
      clean[x] = v;
      sv[x] = MODEL.coef[k] * (v - MODEL.mean[k]) / MODEL.scale[k];
      logit += sv[x];
    });
    const risk = 1 / (1 + Math.exp(-logit));
    const band = risk >= MODEL.high_cut ? "High" : risk >= MODEL.medium_cut ? "Medium" : "Low";

    // A group is named only if its features together push the score up AND one of them is in the riskiest
    // quarter of training companies, so a debt-free firm is never told its debt is the problem.
    const sd = x => MODEL.scale[F.indexOf(x)] || 1;
    const breach = x => {
      const t = MODEL.driver_thresholds[x], v = raw[x];
      if (!t || Number.isNaN(v)) return -Infinity;
      const w = Number.isFinite(v) ? v : (v > 0 ? R.hi[x] : R.lo[x]);
      return (t.dir === "below" ? t.value - w : w - t.value) / sd(x);
    };
    let drivers = [];
    for (const [g, { features: xs, card }] of Object.entries(GROUPS)) {
      const push = xs.reduce((s, x) => s + (sv[x] || 0), 0);
      if (push <= 0) continue;
      const best = xs.reduce((a, b) => breach(b) > breach(a) ? b : a);
      if (breach(best) > 0) drivers.push({ id: card[best], group: g, feature: best, value: raw[best], push });
    }
    drivers.sort((a, b) => b.push - a.push);

    // Rule warnings (outside the model)
    const cash = num(i.cash), prior = num(i.cashPrior);
    let runway = { band: null, months: null, burn: null, state: null };
    // zero cash only counts as a runway problem when there's evidence of burn (cash fell from a positive figure)
    if (!Number.isNaN(cash) && cash <= 0) runway = !Number.isNaN(prior) && prior > cash && prior > 0
      ? { band: "High", months: 0, burn: (prior - cash) / 12, state: "noCash" } : { band: null, months: null, burn: null, state: "zeroCash" };
    else if (!Number.isNaN(cash) && !Number.isNaN(prior)) {
      const burn = (prior - cash) / 12;
      if (burn > 0) runway = { burn, months: cash / burn, band: cash / burn < 6 ? "High" : cash / burn <= 12 ? "Medium" : "Low", state: "burn" };
      else runway = { burn, months: null, band: "Low", state: burn === 0 ? "flat" : "rose" };
    }
    const rules = [];
    if (runway.band === "High" || runway.band === "Medium") rules.push("R01");
    if (i.goingConcern === "yes") rules.push("R02");
    if (num(i.equity) < 0) rules.push("R03");

    // Lever table show condition: D08 (accumulated losses) only alongside a short runway
    // D15 (cash fell) overlaps with the runway rule R01, so only R01 is shown when both fire
    // With negative equity the R03 card already says liabilities exceed assets, so a "thin cushion" style leverage card would contradict it
    drivers = drivers.filter(d => (d.id !== "D08" || rules.includes("R01")) && (d.id !== "D15" || !rules.includes("R01")) && !(rules.includes("R03") && ["D04", "D05", "D06"].includes(d.id))).slice(0, 3);
    const severe = rules.includes("R02") || rules.includes("R03") || runway.band === "High" || raw.X2 > 1;
    const seen = new Set();
    const cards = [...drivers.map(d => ({ ...LEVERS[d.id], kind: "model", d })), ...rules.map(r => ({ ...LEVERS[r], kind: "rule" }))]
      .map(c => ({ ...c, levers: c.levers.filter(l => !seen.has(l) && seen.add(l)) }));
    return { raw, clean, missing, risk, band, sv, drivers, rules, runway, severe, cards };
  }
  return { features, score, GROUPS };
};
if (typeof module !== "undefined") module.exports = RunwayEngine;
