// Checks the split grants files against the single file they came from: for every company number and normalised name in
// iuk_v4.json, the page's shard rules (copied from check.html at run time) must give exactly the same grant inputs.
// Run from the repo root: node tests/test_iuk_shards.mjs
import fs from "fs";
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const RunwayEngine = require("../model/engine.js");
const E = RunwayEngine(JSON.parse(fs.readFileSync("model/model.json")), {});
const page = fs.readFileSync("check.html", "utf8");
const grab = name => page.match(new RegExp(`const ${name} = [^\\n]+`))[0];
const { iukKey, iukNorm, iukIds } = new Function(`${grab("iukKey")}\n${grab("iukNorm")}\n${grab("iukIds")}\nreturn { iukKey, iukNorm, iukIds };`)();
const ALL = JSON.parse(fs.readFileSync("assets/data/iuk_v4.json"));
const shard = id => JSON.parse(fs.readFileSync(`assets/data/iuk/${id}.json`));
const iukFor = (number, name) => { const [c, n] = iukIds(number, name); return { crn: shard(c), name: shard(n) }; };
const filed = new Date("2030-01-01T00:00:00Z");
const same = (a, b) => (Number.isNaN(a) && Number.isNaN(b)) || a === b;
let n = 0, bad = 0;
const check = (number, name) => {
  const a = E.grants(ALL, number, name, filed), b = E.grants(iukFor(number, name), number, name, filed); n++;
  if (!same(a.iuk_grant, b.iuk_grant) || !same(a.iuk_total, b.iuk_total)) { bad++; if (bad < 5) console.log("differs:", number, name, a, b); }
};
for (const k of Object.keys(ALL.crn)) check(k, "no such name ltd");
for (const k of Object.keys(ALL.name)) check("00000000", k);
for (const k of Object.keys(ALL.crn).slice(0, 500)) check(String(+k || k), Object.keys(ALL.name)[n % 2000] + " Limited");
console.log(`${n} lookups | ${bad} differ`); process.exit(bad ? 1 : 0);
