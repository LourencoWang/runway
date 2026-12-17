// Why v5 (tech) only scores companies whose accounts were read electronically.
// Blanks groups of v5 inputs on the 120 parity companies and reports how the score and band move.
// v5 was trained only on companies with these facts, so it treats "missing" as a warning sign.
// Run: node v5/missing_facts_check.js
const fs=require("fs"), RE=require(require("path").join(__dirname, "../model/engine.js"));
const M=JSON.parse(fs.readFileSync(require("path").join(__dirname, "../model/model_tech.json"))), L=JSON.parse(fs.readFileSync(require("path").join(__dirname, "../model/levers.json"))), E=RE(M,L);
const S=M.sectors.tech, band=p=>p>=S.high?"High":p>=S.medium?"Medium":"Low";
const rows=fs.readFileSync(require("path").join(__dirname, "../model/parity_v5_tech.jsonl"),"utf8").trim().split("\n").map(JSON.parse);
const F=M.features, idx=f=>F.indexOf(f);
const DOC=["d_equity_ta","g_ta","g_current","g_cl","g_debtors","employees","g_emp","tax_ta","tax_cl","g_tax","dirloan_ta","turnover_ta","margin","roa","gc_heading","gc_mu"];
const HIST=["delay_days","delay_prev","delay_trend","period_m","period_odd","kind_down","n_prev_accts","aa01_24m"];
const ALL=[...DOC,...HIST,"petition_24m"];
function test(name, cols){ let up=0,down=0,flipHigh=0,sum=0,mx=0;
  for(const r of rows){ const x=r.x.map(z=>z===null?NaN:z); const p0=E.predict(x); const y=x.slice(); cols.forEach(c=>{const k=idx(c); if(k>=0) y[k]=NaN;}); const p1=E.predict(y);
    sum+=p1-p0; mx=Math.max(mx,Math.abs(p1-p0)); if(band(p1)!==band(p0)){ if(p1>p0) up++; else down++; } if(band(p1)==="High"&&band(p0)!=="High") flipHigh++; }
  console.log(name.padEnd(28), "mean change", (sum/rows.length).toFixed(3), "| largest", mx.toFixed(3), "| bands up", up, "down", down, "| newly High", flipHigh, "of", rows.length); }
test("no v5 facts at all", ALL);
test("document not read", DOC);
test("filing-history facts only", HIST);
test("petitions unknown", ["petition_24m"]);
for (const c of ["delay_days","n_prev_accts","aa01_24m","gc_heading","gc_mu","kind_down","delay_prev","delay_trend","period_m"]) test("only "+c, [c]);
console.log("cut-offs", S.medium.toFixed(3), S.high.toFixed(3));
const GROWTH=["d_equity_ta","g_ta","g_current","g_cl","g_debtors"];
test("doc not read, growth kept", DOC.filter(c=>!GROWTH.includes(c)));
test("only growth missing", GROWTH);
test("only gc missing", ["gc_heading","gc_mu"]);
test("staff+tax+profit missing", ["employees","g_emp","tax_ta","tax_cl","g_tax","dirloan_ta","turnover_ta","margin","roa"]);
for (const c of GROWTH) test("only "+c, [c]);
