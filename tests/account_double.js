// A stand-in for assets/account.js (window.RunwayAccount, the shared contract), for browser tests only: no network, rows kept
// in localStorage so they survive a reload. Signed in when localStorage "test-ra-user" is set. Calls are recorded in
// window.__RA_CALLS; openSignIn records its reason in window.__RA_SIGNIN.
(function () {
  const ls = window.localStorage, KEY = "test-ra-rows";
  const rows = () => JSON.parse(ls.getItem(KEY) || "[]"), put = r => ls.setItem(KEY, JSON.stringify(r));
  // "test-ra-down" set: the sign-in library couldn't load (offline), so nobody shows as signed in and unavailable() is true
  const user = () => { const e = ls.getItem("test-ra-user"); return e && !ls.getItem("test-ra-down") ? { id: "00000000-0000-0000-0000-000000000001", email: e } : null; };
  const calls = window.__RA_CALLS = [], subs = [];
  const log = (m, a) => calls.push([m, JSON.parse(JSON.stringify(a === undefined ? null : a))]);
  const need = () => { if (!user()) throw new Error("not signed in"); };
  const clean = o => ({ company_number: String(o.company_number).toUpperCase(), name: o.name ?? null, grp: o.grp || "Clients", note: o.note ?? null,
    amount_owed: o.amount_owed === undefined ? null : o.amount_owed, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), last_state: null });
  window.RunwayAccount = {
    ready: Promise.resolve(),
    user,
    onChange(cb) { subs.push(cb); },
    unavailable() { return !!ls.getItem("test-ra-down"); },
    openSignIn(reason) { log("openSignIn", reason); window.__RA_SIGNIN = reason || ""; },
    signInWithGoogle() {}, signInWithEmail() { return Promise.resolve(); },
    signOut() { ls.removeItem("test-ra-user"); subs.forEach(f => f(null)); return Promise.resolve(); },
    async list() { need(); log("list"); return rows(); },
    async add(o) { need(); log("add", o); const r = rows(); if (r.some(x => x.company_number === String(o.company_number).toUpperCase())) throw Object.assign(new Error("duplicate key value violates unique constraint"), { code: "23505" });
      if (r.length >= 300) throw new Error("limit of 300 companies"); r.push(clean(o)); put(r); return r[r.length - 1]; },
    async update(n, f) { need(); log("update", [n, f]); const r = rows(), x = r.find(y => y.company_number === n); if (!x) throw new Error("not found");
      for (const k of ["name", "grp", "note", "amount_owed"]) if (k in f) x[k] = f[k]; put(r); return x; },
    async remove(n) { need(); log("remove", n); put(rows().filter(x => x.company_number !== n)); },
    async addMany(list) { need(); log("addMany", list); const r = rows(); let added = 0, skipped = 0;
      for (const o of list) { if (r.length >= 300 || r.some(x => x.company_number === String(o.company_number).toUpperCase())) { skipped++; continue; } r.push(clean(o)); added++; }
      put(r); return { added, skipped }; },
    async events() { return []; }, async prefs() { return { email_alerts: true, weekly_digest: false }; }, async setPrefs() {},
    async exportData() { return { watch_items: rows() }; }, async deleteAccount() { put([]); ls.removeItem("test-ra-user"); },
  };
})();
