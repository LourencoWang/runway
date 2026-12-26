// The live big-company model (big-1) on the same companies and figures. Usage: node big2/live.js FEATURES.json OUT.json
const fs = require("fs"), path = require("path"), d = path.join(__dirname, "../model"), B = require(d + "/big.js")(new Function(fs.readFileSync(d + "/site_model_big.js", "utf8") + ";return MODEL_BIG")()), out = {};
if (B.M.version !== "big-1") throw new Error("the live model file has changed: use the one from before this study");
for (const r of JSON.parse(fs.readFileSync(process.argv[2]))) out[r.co] = B.score({ ...r.b, madeUp: r.made, filed: r.filed, prior: r.p, turnover: r.turn, profit: r.pbt }).risk;
fs.writeFileSync(process.argv[3], JSON.stringify(out));
