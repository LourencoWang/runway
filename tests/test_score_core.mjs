// Scores saved companies in Node with the shared rating logic (assets/score-core.js) and checks the results equal what the real
// check page showed for them: the 40 companies of tests/fixtures/check_page_scores.json (single lookups and the portfolio table)
// and the branch-by-branch cases of tests/fixtures/score_core_cases.json (written from the page by tests/test_score_core_page.py).
// Also checks the extra facts My companies and the alert job read (accounts due, directors leaving, Gazette notices).
// Run from the repo root: node tests/test_score_core.mjs
import { createRequire } from "module";
import { execFileSync } from "child_process";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const RS = require(path.join(ROOT, "assets/score-core.js"));
const models = RS.loadModels(path.join(ROOT, "model"));
// the data files as the page fetches them, read from disk
const get = u => Promise.resolve(fs.existsSync(path.join(ROOT, u)) ? new Response(fs.readFileSync(path.join(ROOT, u))) : new Response("", { status: 404 }));
const bad = [];
const check = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad.push(what); };
const score = async d => { const DS = RS.dataStore(get); await DS.load(d.company.number, d.company.name); return RS.fromLookup(d, { models, data: DS }); };

// 1. the check page fixture: the same synthetic lookups the page test uses
const fx = JSON.parse(fs.readFileSync(path.join(ROOT, "tests/fixtures/check_page_scores.json"), "utf8"));
const bodies = JSON.parse(execFileSync("python3", [path.join(ROOT, "tests/test_check_page_scores.py"), "--companies"], { cwd: ROOT, encoding: "utf8" }));
let same = 0; const diff = [];
for (const d of bodies) {
  const want = fx.single[d.company.number]; if (!want) continue;
  const o = await score(d), got = { bigScore: o.score_text || "-", band: RS.bandLabel(o) };
  if (got.bigScore === want.bigScore && got.band === want.band) same++; else diff.push([d.company.number, want, got]);
}
check(!diff.length && same === Object.keys(fx.single).length, `check page fixture: ${same} of ${Object.keys(fx.single).length} companies score and band as the page showed${diff.length ? " " + JSON.stringify(diff.slice(0, 3)) : ""}`);
// the portfolio table: score to two decimals and band, per company number
const rows = fx.batch.split("\n").filter(l => /^\w{8}\t/.test(l)).map(l => l.split("\t"));
let rs = 0; const rdiff = [];
for (const [num, , , sc, band] of rows) {
  const o = await score(bodies.find(b => b.company.number === num));
  if ((o.score === null ? "" : o.score.toFixed(2)) === sc && (o.band || "") === band) rs++; else rdiff.push([num, sc, band, o.score, o.band]);
}
check(rows.length === 20 && !rdiff.length, `portfolio table: ${rs} of ${rows.length} rows match${rdiff.length ? " " + JSON.stringify(rdiff.slice(0, 3)) : ""}`);

// 2. every branch, as the page showed it
const cases = JSON.parse(fs.readFileSync(path.join(ROOT, "tests/fixtures/score_core_cases.json"), "utf8")).cases;
for (const c of cases) {
  const o = await score(c.lookup), got = { bigScore: o.score_text || "-", band: RS.bandLabel(o) };
  check(got.bigScore === c.page.bigScore && got.band === c.page.band, `${c.label}: page ${c.page.bigScore} ${c.page.band}, Node ${got.bigScore} ${got.band}`);
  check(o.rated === (o.state === "scored") && (o.rated ? !o.why_not_rated && o.band && o.model : !!o.why_not_rated && o.band === null), `${c.label}: rated ${o.rated}${o.why_not_rated ? ", why: " + o.why_not_rated.slice(0, 70) : ""}`);
}
const byLabel = l => cases.find(c => c.label === l).lookup;

// 3. the facts beside the score
const today = "2026-12-20";
const t = RS.fromLookup(byLabel("tech, v5 facts"), { models, today });
check(t.model === 5 && t.sector === "tech" && t.made_up === "2025-12-31" && t.filed === "2026-06-30" && t.accounts_due === "2027-09-30" && t.accounts_overdue === false && t.status === "active",
  "dates, status and the model that scored it");
check(t.directors_active === 1 && t.director_left === "2026-09-01", "one director serving, one left on 1 Sep 2026 (within 12 months)");
check(RS.fromLookup(byLabel("tech, v5 facts"), { models, today: "2027-10-01" }).director_left === null, "a director who left over 12 months ago isn't reported");
check(t.gazette === null && t.charges_outstanding === 0, "no Gazette data given: notices unknown (null); no charges registered: 0");
const nc = JSON.parse(JSON.stringify(byLabel("tech, v5 facts"))); nc.people.charges = [{ created: "2020-01-01", entitled: ["A BANK"] }];
check(RS.fromLookup(nc, { models, today }).charges_outstanding === null, "charges listed without their status (today's lookup): outstanding unknown (null)");
const g = JSON.parse(JSON.stringify(byLabel("tech, no v5 facts")));
g.company.strikeOff = { proposed: "2026-11-01", voluntary: false }; g.company.accountsOverdue = true;
g.people.charges = [{ created: "2020-01-01", status: "outstanding", entitled: ["A BANK"] }, { created: "2019-01-01", status: "fully-satisfied", entitled: [] }];
const go = RS.fromLookup(g, { models, today, gazette: new Map() });
check(go.accounts_overdue === true && go.charges_outstanding === 1, "overdue accounts and outstanding charges are read");
const DSg = RS.dataStore(get); await DSg.load(g.company.number, g.company.name);
const gz = RS.fromLookup(g, { models, today, data: DSg }).gazette;
check(Array.isArray(gz) && gz.some(x => x.severity === "warn" && /striking it off/.test(x.type) && x.date === "2026-11-01"), "a proposed strike-off is listed with the Gazette notices");

// 4. Node and the browser load the same model files
check(models.MODEL && models.MODEL_TECH && models.MODEL_V5 && models.LEVERS && typeof models.RunwayEngine === "function", "models loaded from model/site_model*.js");
console.log(bad.length ? `FAIL (${bad.length})` : "PASS");
process.exit(bad.length ? 1 : 0);
