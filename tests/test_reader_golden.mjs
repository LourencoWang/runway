// The website's reader on the same real filings: same figures as the model's reader (it never forces a balance).
// Run from the repo root: node tests/test_reader_golden.mjs
import { balanceSheetFrom } from "../worker/worker.js";
import fs from "fs";
const cases = JSON.parse(fs.readFileSync(new URL("./fixtures/reader_golden.json", import.meta.url)));
const map = { fixed: "fixed", current: "current", cl: "credShort", cd: "credLong", prov: "provisions", equity: "equity", reserve: "reserve" };
const bad = [];
for (const c of cases) {
  const f = { ...c.facts }; if (c.dimensioned_equity.res !== undefined) f["Reserve|Equity"] = c.dimensioned_equity.res;
  const facts = { [c.made_up]: f }; Object.defineProperty(facts, "_eq", { value: { eqbal: { [c.made_up]: c.dimensioned_equity }, issued: {} }, enumerable: false });
  const bs = balanceSheetFrom(facts, c.made_up);
  if (!c.balances) { if (bs.balanced) bad.push([c.id, "should not claim to balance"]); continue; }   // the model plugs these; the website must not
  const wrong = Object.entries(map).filter(([k, j]) => (c.expected[k] === null) !== (bs[j] === null) || (c.expected[k] !== null && Math.abs(c.expected[k] - bs[j]) > 1));
  if (wrong.length || !bs.balanced) bad.push([c.id, wrong.map(w => w[0]).join(",")]);
}
console.log(`${cases.length - bad.length} of ${cases.length} real filings read as expected`);
for (const b of bad.slice(0, 10)) console.log("  FAIL", b);
console.log(bad.length ? "FAIL" : "PASS");
