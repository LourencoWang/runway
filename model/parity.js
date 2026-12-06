// Checks the browser engine against scores computed in the v2.1 notebook for 40 test-set companies.
// Run: node parity.js   (from the model/ folder of the repo)
const fs = require("fs");
const RunwayEngine = require("./engine.js");
const MODEL = JSON.parse(fs.readFileSync(__dirname + "/model.json", "utf8"));
const E = RunwayEngine(MODEL, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
const keys = ["fixed","current","stocks","debtors","cash","credShort","credLong","provisions","equity","reserve","cashPrior","age","daysLate",
  "sh01","mr01","tm01","confLate","aud","ad01","gaz1","dsWithdrawn","prevDaysLate","kind"];
let worst = 0, n = 0;
for (const line of fs.readFileSync(__dirname + "/parity_rows.jsonl", "utf8").trim().split("\n")) {
  const a = JSON.parse(line), i = Object.fromEntries(keys.map((k, j) => [k, a[j]]));
  worst = Math.max(worst, Math.abs(E.score(i).risk - a[a.length - 1])); n++;
}
console.log(`${n} companies, largest difference from the notebook: ${worst.toExponential(2)}`);
process.exit(worst < 1e-9 ? 0 : 1);
