// assets/data/ready.json, the accounts read ahead of time: every one must balance, be complete enough to score, and carry the dates that decide when it stops being used
import fs from "fs"; import { createRequire } from "module"; const need = createRequire(import.meta.url), bad = [];
const D = JSON.parse(fs.readFileSync(new URL("../assets/data/ready.json", import.meta.url))), K = Object.keys(D);
if (K.length < 100) bad.push("too few companies: " + K.length);
for (const c of K) { if (D[c].finance === true && Object.keys(D[c]).length === 1) continue; const x = D[c], v = x.v, b = v && v.bs, z = n => n || 0, say = t => bad.push(`${c}: ${t}`);
  if (!/^([A-Z]{2}\d{6}|\d{8})$/.test(c)) say("not a company number"); if (!/^\d{4}-\d\d-\d\d$/.test(x.madeUp) || !/^\d{4}-\d\d-\d\d$/.test(x.filed) || x.filed <= x.madeUp) say("dates");
  if (!b) { say("no figures"); continue; } for (const k of ["fixed", "current", "credShort", "equity"]) if (!Number.isFinite(b[k])) say("no " + k);
  const size = z(b.fixed) + z(b.current), gap = Math.abs(size - z(b.credShort) - z(b.credLong) - z(b.provisions) - b.equity); if (gap > Math.max(5000, size * 0.001)) say(`doesn't balance, by ${gap}`);
  if (z(b.stocks) + z(b.debtors) + z(b.cash) > z(b.current) * 1.02 + 5000) say("current assets are less than their parts"); if (!["GBP", "USD", "EUR"].includes(b.currency)) say("currency");
  if (v.big && v.big.group !== b.group) say("group or company?"); if (![undefined, null, "helper"].includes(v.how)) say("how it was read"); if (!(v.page > 0 && v.page <= v.pages)) say("page"); }
console.log(`${K.length} companies read ahead of time, ${K.filter(c => D[c].v && D[c].v.how === "helper").length} by a helper`); console.log(bad.length ? "FAIL\n" + bad.slice(0, 20).join("\n") : "PASS"); process.exit(bad.length ? 1 : 0);
