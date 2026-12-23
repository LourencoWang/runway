// Scores a big company from its accounts (big/PLAN.md): the same inputs and sums as big/fit.py. f: { fixed, current, credShort,
// credLong, provisions, equity, reserve, cash, cashPrior, madeUp, filed, prior: { fixed, current, equity } | null, turnover, profit }
(function (root, make) { const v = make(); if (typeof module !== "undefined" && module.exports) module.exports = v; else root.RunwayBig = v; })(this, function () {
"use strict";
return function (M) {
  const num = v => v === null || v === undefined || v === "" || Number.isNaN(+v) ? NaN : +v, z = v => Number.isNaN(num(v)) ? 0 : +v, clip = v => Number.isNaN(v) ? v : Math.max(-20, Math.min(20, v));
  const assets = f => z(f.fixed) + z(f.current), day = s => Date.parse(String(s) + "T00:00:00Z") / 864e5;
  function features(f) {
    const ta = assets(f) > 0 ? assets(f) : NaN, cu = z(f.current), cl = z(f.credShort), tl = cl + z(f.credLong) + z(f.provisions), eq = num(f.equity), ca = num(f.cash), p = f.prior;
    const o = { lev: tl / ta, eq: eq / ta, cr: Math.log((cu + 1) / (cl + 1)), cashcl: ca / (cl + 1), cash: ca / ta, res: num(f.reserve) / ta, wc: (cu - cl) / ta, cl: cl / ta, dcash: (ca - num(f.cashPrior)) / ta,
      deq: p ? (eq - num(p.equity)) / ta : NaN, dta: p ? (ta - assets(p)) / ta : NaN, prof: num(f.profit) / ta, turn: num(f.turnover) / ta };
    for (const k in o) o[k] = clip(o[k]);
    o.size = Math.log(ta); o.delay = day(f.filed) - day(f.madeUp); return o;
  }
  // the share of training companies below this value (fit.py's rank), from the points kept in the model file
  function rank(d, x) {
    const v = d.v, q = d.q, n = v.length; if (Number.isNaN(x)) return .5; if (x <= v[0]) return 0; if (x > v[n - 1]) return d.hi;
    let a = 0, b = n - 1; while (b - a > 1) { const c = (a + b) >> 1; if (v[c] < x) a = c; else b = c; }
    return q[a] + (q[b] - q[a]) * (x - v[a]) / (v[b] - v[a]);
  }
  function score(f) {
    const x = features(f), push = {}; let t = M.intercept;
    for (const d of M.inputs) { const miss = Number.isNaN(x[d.k]); let c = d.w * (rank(d, x[d.k]) - d.mean); if ("mw" in d) c += d.mw * ((miss ? 1 : 0) - d.mmean); push[d.k] = c; t += c; }
    const risk = 1 / (1 + Math.exp(-t)); return { risk, band: risk >= M.high ? "High" : risk >= M.medium ? "Medium" : "Low", x, push };
  }
  const bad = (k, v) => { const t = M.quarter[k]; return !!t && Number.isFinite(v) && (t.dir === "below" ? v < t.value : v > t.value); };
  // the kinds of company it was tested on: full, group or audit-exempt subsidiary accounts, outside finance, property and public bodies
  const suits = (kindLabel, sics) => { const s = String((sics || [])[0] || ""); return ["Full", "Group", "Subsidiary, audit exempt"].includes(kindLabel) && !!s && !M.excluded_sic2.includes(s.slice(0, 2)) && !M.excluded_sic.includes(s); };
  return { features, score, assets, bad, suits, M };
};
});
