// Test double for assets/score-core.js (written by another agent in parallel). Only the shape of RunwayScore.fromLookup's
// answer matters to the job offer page; tests set window.SCORE_DOUBLE to choose what it returns.
window.RunwayScore = {
  calls: [], loads: [],
  dataStore() { const self = this; return { load(number, name) { self.loads.push(number); return Promise.resolve(); } }; },
  fromLookup(d, opts) {
    this.calls.push({ number: d.company.number, hasData: !!(opts && opts.data && opts.data.load), today: opts && opts.today });
    const o = window.SCORE_DOUBLE || { rated: true, band: "High", score: 0.91, model: 5 };
    return Object.assign({ why_not_rated: null, sector: "tech", made_up: d.filing ? d.filing.madeUp : null, filed: d.filing ? d.filing.filed : null,
      status: d.company.status }, o);
  },
};
