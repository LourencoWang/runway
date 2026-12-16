// Runway v4 scoring engine: a line-for-line port of v4/runway_v4.py's inputs (build, add_v3_features) and the shipped
// LightGBM model (trees exported by v4/export_site.py), with per-input contributions by TreeSHAP (the same algorithm
// LightGBM uses for pred_contrib), grouped drivers, sector percentiles and the lever table's rule warnings.
// The parity test (model/parity.js) checks inputs, scores and contributions against Python on 400 test companies.
const RunwayEngine = (MODEL, LEVERS) => {
  const F = MODEL.features, FI = Object.fromEntries(F.map((x, k) => [x, k]));
  const num = v => (v === "" || v === null || v === undefined || Number.isNaN(+v)) ? NaN : +v;
  const nil = v => { const n = num(v); return Number.isNaN(n) ? 0 : n; };
  // As in the model: a zero denominator gives +Infinity only when the numerator is positive; otherwise missing.
  const div = (a, b) => (Number.isNaN(a) || Number.isNaN(b)) ? NaN : b === 0 ? (a > 0 ? Infinity : NaN) : a / b;

  // Which inputs belong together when explaining a score, and the lever card each group maps to
  const GROUPS = {
    Liquidity: { features: ["X4", "X40", "X3"], card: { X4: "D01", X40: "D02", X3: "D03" } },
    Leverage: { features: ["X2", "X10", "X8"], card: { X2: "D04", X10: "D05", X8: "D06" } },
    "Short-term debt": { features: ["X51"], card: { X51: "D07" } },
    "Track record": { features: ["X6"], card: { X6: "D08" } },
    Cash: { features: ["cash_change", "cash_left_m"], card: { cash_change: "D15", cash_left_m: "D15" } },
    "Filing record": { features: ["days_late", "prev_days_late", "conf_late_24m", "gaz1_24m"], card: { days_late: "D12", prev_days_late: "D12", conf_late_24m: "D12", gaz1_24m: "D12" } },
    "Leadership changes": { features: ["tm01_24m", "ad01_24m", "aud_24m"], card: { tm01_24m: "D13", ad01_24m: "D13", aud_24m: "D13" } },
    "Secured borrowing": { features: ["mr01_24m"], card: { mr01_24m: "D14" } },
  };

  const date = s => { if (!s) return null; const d = new Date(String(s).slice(0, 10) + "T00:00:00Z"); return Number.isNaN(+d) ? null : d; };
  // months_between(a, b) in the model
  const months = (a, b) => (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + (b.getUTCMonth() - a.getUTCMonth()) + (b.getUTCDate() - a.getUTCDate()) / 30.4;
  const RATES = (MODEL.bank_rate || []).map(([d, r]) => [date(d), r]);   // v4 only: v5 has no Bank Rate inputs
  const bankRate = d => { if (!RATES.length) return NaN; let r = RATES[0][1]; for (const [a, b] of RATES) if (a <= d) r = b; return r; };

  // Sector from SIC codes: the first sector, in the model's order, that any of the codes belongs to (sector_of in the model).
  // Real estate was dropped from v4 before any data was collected, so it's recognised only to say it isn't covered.
  function sectorOf(sics) {
    const codes = new Set((sics || []).map(String));
    for (const s of MODEL.sector_order) if (MODEL.sector_sics[s].some(c => codes.has(c))) return s;
    if ((MODEL.sector_sics.real_estate || []).some(c => codes.has(c))) return "real_estate";
    return null;
  }
  const covered = s => MODEL.ship_sectors.includes(s);

  // Directors serving and venture-debt charges public on the filing date (add_v3_features in the model)
  function people(p, filed) {
    if (!p || !filed) return { n_directors: NaN, vd_lender: NaN };
    let vd = NaN, nd = NaN;
    if (Array.isArray(p.charges)) {
      const covid = d => d >= date("2020-06-27") && d <= date("2021-04-05");
      const pub = c => { const d = date(c); return d && new Date(+d + (covid(new Date(+d + 21 * 864e5)) ? 31 : 21) * 864e5); };
      vd = p.charges.some(c => pub(c.created) && pub(c.created) <= filed && (c.entitled || []).some(n => MODEL.vd_names.some(v => String(n).toLowerCase().includes(v)))) ? 1 : 0;
    }
    if (Array.isArray(p.directors)) {
      const serving = p.directors.filter(x => date(x.on) && date(x.on) <= filed && (!date(x.off) || date(x.off) > filed)).length;
      nd = serving ? serving : NaN;
    }
    return { n_directors: nd, vd_lender: vd };
  }
  // Innovate UK grant offers started on or before the filing date, by company number or normalised name (load_grants)
  const norm = s => String(s || "").toLowerCase().replace(/\b(limited|ltd)\b|[^a-z0-9]/g, "");
  function grants(IUK, number, name, filed) {
    if (!IUK || !filed) return { iuk_grant: NaN, iuk_total: NaN };
    const k = /^\d+$/.test(String(number || "")) ? String(number).padStart(8, "0") : String(number || "").toUpperCase();
    const g = [...(IUK.crn[k] || []), ...(IUK.name[norm(name)] || [])].filter(([d]) => date(d) <= filed);
    return { iuk_grant: g.length ? 1 : 0, iuk_total: Math.log1p(g.reduce((s, [, a]) => s + a, 0)) };
  }

  // The model's inputs, same formulas as build() and add_v3_features()
  function features(i) {
    const fixed = nil(i.fixed), cur = num(i.current), cl = num(i.credShort);
    const ta = fixed + cur, tl = cl + nil(i.credLong) + nil(i.provisions);
    const eq = num(i.equity), cash = num(i.cash), prior = num(i.cashPrior);
    const madeUp = date(i.madeUp), filed = date(i.filed), inc = date(i.incorporated);
    const sh = (i.sh01Dates || []).map(date).filter(d => d && filed && d <= filed).sort((a, b) => a - b);
    const raised = num(i.raised);
    let cashLeft = NaN;
    if (!Number.isNaN(cash) && !Number.isNaN(prior)) {
      const burn = (prior - cash) / 12;
      cashLeft = burn <= 0 ? 60 : Math.min(Math.max(cash / burn - (madeUp && filed ? months(madeUp, filed) : 0), -24), 60);
    }
    const f = {
      X2: div(tl, ta), X3: div(cur - cl, ta), X4: div(cur, cl), X6: div(num(i.reserve), ta),
      X8: div(eq, tl), X10: div(eq, ta), X40: div(cur - nil(i.stocks) - num(i.debtors), cl), X51: div(cl, ta),
      days_late: num(i.daysLate), sh01_24m: num(i.sh01), mr01_24m: num(i.mr01), tm01_24m: num(i.tm01),
      cash_change: div(cash - prior, ta), age: (inc && madeUp) ? months(inc, madeUp) / 12 : num(i.age),
      acc_micro: i.kind === "micro" ? 1 : 0, acc_full: i.kind === "full" ? 1 : 0,
      conf_late_24m: num(i.confLate), aud_24m: num(i.aud), ad01_24m: num(i.ad01), gaz1_24m: num(i.gaz1),
      ds_withdrawn_24m: num(i.dsWithdrawn), prev_days_late: num(i.prevDaysLate),
      raised_ta: !Number.isNaN(raised) && ta > 0 ? raised / ta : NaN,
      never_raised: i.sh01Dates ? (sh.length ? 0 : 1) : NaN,
      months_since_raise: !filed ? NaN : sh.length ? months(sh[sh.length - 1], filed) : inc ? months(inc, filed) : NaN,
      cash_left_m: cashLeft,
      vd_lender: num(i.vdLender), n_directors: num(i.nDirectors), iuk_grant: num(i.iukGrant), iuk_total: num(i.iukTotal),
      bank_rate: filed ? bankRate(filed) : NaN, bank_rate_chg: filed ? bankRate(filed) - bankRate(new Date(+filed - 365 * 864e5)) : NaN,
    };
    for (const s of (MODEL.new_sectors || MODEL.sector_order.filter(x => x !== "tech"))) f["sec_" + s] = i.sector === s ? 1 : 0;
    if (i.v5) Object.assign(f, v5Inputs(i.v5, ta, cur, cl, eq, num(i.debtors), i.petitions));
    f._ta = ta;
    return f;
  }
  // v5's new inputs, the same formulas as extra_for() in v5/phase1_inputs.py, from the raw facts the lookup returns
  // (filing.v5) and this year's figures as they stand on the page
  const lg = v => (v === null || v === undefined || Number.isNaN(v)) ? NaN : Math.sign(v) * Math.log1p(Math.abs(v));
  const ratio = (a, b) => (a === null || a === undefined || Number.isNaN(a) || b === null || b === undefined || Number.isNaN(b) || b === 0) ? NaN : a / b;
  const has = v => v !== null && v !== undefined && !Number.isNaN(v);
  function v5Inputs(r, ta, cur, cl, eq, debtors, petitions) {
    const o = { delay_days: num(r.delay_days), delay_prev: num(r.delay_prev), delay_trend: num(r.delay_trend), period_m: num(r.period_m),
      n_prev_accts: num(r.n_prev_accts), kind_down: num(r.kind_down), aa01_24m: num(r.aa01_24m),
      petition_24m: has(petitions) ? petitions : NaN };
    o.period_odd = has(r.period_m) ? (Math.abs(r.period_m - 12) > 1.5 ? 1 : 0) : NaN;
    for (const k of ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax",
                     "dirloan_ta", "turnover_ta", "margin", "roa", "gc_heading", "gc_mu"]) o[k] = NaN;
    if (!r.read) return o;
    const bp = r.prior;
    if (bp && has(bp.current)) {
      const tp = (has(bp.fixed) ? bp.fixed : 0) + bp.current;
      o.d_equity_ta = has(eq) && has(bp.equity) ? ratio(eq - bp.equity, ta) : NaN;
      o.g_ta = lg(ta) - lg(tp); o.g_current = lg(cur) - lg(bp.current);
      o.g_cl = has(cl) && has(bp.cl) ? lg(cl) - lg(bp.cl) : NaN;
      o.g_debtors = has(debtors) && has(bp.debtors) ? lg(debtors) - lg(bp.debtors) : NaN;
    }
    o.gc_heading = num(r.gc_heading); o.gc_mu = num(r.gc_mu);
    o.employees = has(r.employees) ? r.employees : NaN;
    o.g_emp = has(r.employees) && has(r.employees_prior) ? lg(r.employees) - lg(r.employees_prior) : NaN;
    if (has(r.tax)) { o.tax_ta = ratio(Math.abs(r.tax), ta); o.tax_cl = ratio(Math.abs(r.tax), cl); }
    o.g_tax = has(r.tax) && has(r.tax_prior) ? lg(Math.abs(r.tax)) - lg(Math.abs(r.tax_prior)) : NaN;
    if (has(r.dir_loans)) o.dirloan_ta = ratio(Math.abs(r.dir_loans), ta);
    if (has(r.turnover)) o.turnover_ta = ratio(r.turnover, ta);
    if (has(r.profit) && has(r.turnover) && r.turnover !== 0) o.margin = ratio(r.profit, r.turnover);
    if (has(r.profit)) o.roa = ratio(r.profit, ta);
    return o;
  }
  const vec = raw => F.map(x => raw[x] === Infinity ? 1e12 : raw[x] === -Infinity ? -1e12 : raw[x]);

  // ---- LightGBM: walk each tree (missing values follow each split's learned default) and add up the leaves
  const leaf = n => n[0] === -1;
  function goLeft(n, v) {
    const [, thr, dl, mt] = n;
    if (mt === 2 && Number.isNaN(v)) return !!dl;
    if (mt === 1 && (Number.isNaN(v) || Math.abs(v) <= 1e-35)) return !!dl;
    if (Number.isNaN(v)) v = 0;
    return v <= thr;
  }
  const SETS = MODEL.ensembles || [MODEL.trees];   // v5: three seeds, the score is the mean of their probabilities
  function rawScore(x, T = SETS[0]) {
    let s = 0;
    for (const t of T) { let n = t[0]; while (!leaf(n)) n = t[goLeft(n, x[n[0]]) ? n[4] : n[5]]; s += n[1]; }
    return s;
  }
  // ---- TreeSHAP (Lundberg et al. 2018; LightGBM's Tree::TreeSHAP), in log-odds, one value per input plus the base value
  function treeShap(t, x, phi) {
    const cnt = n => leaf(n) ? n[2] : n[6];
    const extend = (path, d, zf, of, fi) => {
      path[d] = { f: fi, z: zf, o: of, w: d === 0 ? 1 : 0 };
      for (let i = d - 1; i >= 0; i--) { path[i + 1].w += of * path[i].w * (i + 1) / (d + 1); path[i].w = zf * path[i].w * (d - i) / (d + 1); }
    };
    const unwind = (path, d, pi) => {
      const of = path[pi].o, zf = path[pi].z; let next = path[d].w;
      for (let i = d - 1; i >= 0; i--) {
        if (of !== 0) { const tmp = path[i].w; path[i].w = next * (d + 1) / ((i + 1) * of); next = tmp - path[i].w * zf * (d - i) / (d + 1); }
        else path[i].w = path[i].w * (d + 1) / (zf * (d - i));
      }
      for (let i = pi; i < d; i++) { path[i].f = path[i + 1].f; path[i].z = path[i + 1].z; path[i].o = path[i + 1].o; }
    };
    const unwoundSum = (path, d, pi) => {
      const of = path[pi].o, zf = path[pi].z; let next = path[d].w, total = 0;
      for (let i = d - 1; i >= 0; i--) {
        if (of !== 0) { const tmp = next * (d + 1) / ((i + 1) * of); total += tmp; next = path[i].w - tmp * zf * ((d - i) / (d + 1)); }
        else if (zf !== 0) total += (path[i].w / zf) / ((d - i) / (d + 1));
      }
      return total;
    };
    const rec = (ni, parent, d, zf, of, fi) => {
      const path = parent.slice(0, d).map(e => ({ ...e }));
      extend(path, d, zf, of, fi);
      const n = t[ni];
      if (leaf(n)) {
        for (let i = 1; i <= d; i++) { const w = unwoundSum(path, d, i), e = path[i]; phi[e.f] += w * (e.o - e.z) * n[1]; }
        return;
      }
      const hot = goLeft(n, x[n[0]]) ? n[4] : n[5], cold = hot === n[4] ? n[5] : n[4], w = cnt(n);
      let iz = 1, io = 1, k = 0;
      for (; k <= d; k++) if (path[k].f === n[0]) break;
      if (k !== d + 1) { iz = path[k].z; io = path[k].o; unwind(path, d, k); d -= 1; }
      rec(hot, path, d + 1, cnt(t[hot]) / w * iz, io, n[0]);
      rec(cold, path, d + 1, cnt(t[cold]) / w * iz, 0, n[0]);
    };
    rec(0, [], 0, 1, 1, -1);
  }
  const expected = T => T.reduce((s, t) => s + t.filter(leaf).reduce((a, n) => a + n[1] * n[2] / t[0][6], 0), 0);
  const EXPECTED = SETS.reduce((s, T) => s + expected(T), 0) / SETS.length;
  // per-input contributions in log-odds; with several tree sets, their average (as export_site.py's pred_contrib)
  function contributions(x) {
    const phi = new Array(F.length).fill(0);
    for (const T of SETS) { const p = new Array(F.length).fill(0); for (const t of T) treeShap(t, x, p); p.forEach((v, j) => { phi[j] += v / SETS.length; }); }
    return { phi, base: EXPECTED };
  }
  const predict = x => SETS.reduce((s, T) => s + 1 / (1 + Math.exp(-rawScore(x, T))), 0) / SETS.length;

  // Share of the sector's training companies scoring below this one (0 to 100)
  const percentile = (s, p) => { const q = MODEL.sectors[s].pct; let k = 0; while (k < q.length - 1 && q[k + 1] <= p) k++; return k; };

  function score(i) {
    const raw = features(i), x = vec(raw), sector = i.sector;
    const S = MODEL.sectors[sector] || MODEL.sectors.tech;
    const missing = F.filter(k => !k.startsWith("sec_") && Number.isNaN(raw[k]));
    const risk = predict(x);
    const { phi } = contributions(x);
    const sv = Object.fromEntries(F.map((k, j) => [k, phi[j]]));
    const band = risk >= S.high ? "High" : risk >= S.medium ? "Medium" : "Low";
    const pct = MODEL.sectors[sector] ? percentile(sector, risk) : null;

    // A group is named only if its inputs together push the score up AND one of them is in the riskiest quarter of the
    // sector's training companies, so a debt-free firm is never told its debt is the problem.
    const spread = k => { const lo = S.lo[k], hi = S.hi[k]; return (lo !== null && hi !== null && hi > lo) ? hi - lo : 1; };
    const breach = k => {
      const t = S.risk_quarter[k], v = raw[k];
      if (!t || Number.isNaN(v)) return -Infinity;
      const w = Number.isFinite(v) ? v : (v > 0 ? S.hi[k] : S.lo[k]);
      return (t.dir === "below" ? t.value - w : w - t.value) / spread(k);
    };
    let drivers = [];
    for (const [g, { features: xs, card }] of Object.entries(GROUPS)) {
      const push = xs.reduce((s, k) => s + (sv[k] || 0), 0);
      if (push <= 0) continue;
      const best = xs.reduce((a, b) => breach(b) > breach(a) ? b : a);
      if (breach(best) > 0) drivers.push({ id: card[best], group: g, feature: best, value: raw[best], push });
    }
    drivers.sort((a, b) => b.push - a.push);

    // Rule warnings (outside the model)
    const cash = num(i.cash), prior = num(i.cashPrior);
    // Monthly burn over the accounts' own length (first accounts or a changed year-end can be 6 or 18 months), else 12.
    // Display and rule warnings only: the model's own input, cash_left_m in features(), stays on 12 months as in training.
    const per = num(i.periodMonths), pm = per >= 3 && per <= 24 ? per : 12;
    let runway = { band: null, months: null, burn: null, state: null };
    // zero cash only counts as a runway problem when there's evidence of burn (cash fell from a positive figure)
    if (!Number.isNaN(cash) && cash <= 0) runway = !Number.isNaN(prior) && prior > cash && prior > 0
      ? { band: "High", months: 0, burn: (prior - cash) / pm, state: "noCash" } : { band: null, months: null, burn: null, state: "zeroCash" };
    else if (!Number.isNaN(cash) && !Number.isNaN(prior)) {
      const burn = (prior - cash) / pm;
      if (burn > 0) runway = { burn, months: cash / burn, band: cash / burn < 6 ? "High" : cash / burn <= 12 ? "Medium" : "Low", state: "burn" };
      else runway = { burn, months: null, band: "Low", state: burn === 0 ? "flat" : "rose" };
    }
    runway.periodMonths = pm;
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
    return { raw, x, missing, risk, band, pct, sector, S, sv, drivers, rules, runway, severe, cards };
  }
  return { features, score, predict, contributions, vec, sectorOf, covered, people, grants, GROUPS, v5Inputs };
};
if (typeof module !== "undefined") module.exports = RunwayEngine;
