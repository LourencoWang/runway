# Dry run of real_mix on made-up companies: strata, scoring as of the older accounts, outcomes, weights. Run: python real_mix/test_dryrun.py
import copy, gzip, json, os, subprocess, sys, tempfile
import numpy as np
from sklearn.metrics import roc_auc_score
sys.path.insert(0, "real_mix"); sys.argv = ["x", "x"]; import frame as Fr
M = json.load(open("model/model.json")); ck = lambda ok, t: (print("ok  " if ok else "FAIL", t), ok or sys.exit(1)); D = "2026-03-01"
P = "Private Limited Company"
def row(n, name, inc="01/01/2001", sic="47110 - Shops", st="Active", made="31/03/2025", cat="MICRO ENTITY", prev=""): return {"CompanyNumber": n, "CompanyName": name, "CompanyStatus": st, "CompanyCategory": P, "IncorporationDate": inc, "Accounts.LastMadeUpDate": made, "Accounts.AccountCategory": cat, "SICCode.SicText_1": sic, "PreviousName_1.CompanyName": prev}
old = [row("1", "ALPHA SHOPS LTD", prev="OLD ALPHA LTD"), row("2", "BETA SHOPS LTD", st="Active - Proposal to Strike off"), row("3", "GAMMA SHOPS LTD"), row("4", "DELTA SHOPS LTD"), row("5", "MIDDLE LTD", inc="01/01/2015"),
  row("6", "BUILDER LTD", inc="01/01/2021", sic="41202 - Building"), row("7", "FOOD LTD", sic="10110 - Meat"), row("8", "SEEN LTD"), row("9", "EARLY LTD"), row("10", "ZETA SHOPS LIMITED"), row("11", "CLOSED SHOPS LTD"), row("12", "SLEEPY LTD", cat="DORMANT")]
now = {f"{k:08d}": ("Active", "2025-03-31", []) for k in range(1, 10)}; now["00000001"] = now["00000003"] = now["00000004"] = ("Liquidation", "2025-03-31", []); now["00000006"] = ("Active", "2026-03-31", [])
num = {"00000006": [(D, "2441")], "00000003": [(D, "2431")], "00000009": [("2025-06-01", "2441"), (D, "2441")]}; nam = {"oldalpha": [(D, "2441")], "betashops": [(D, "2441")], "zetashops": [(D, "2452")]}
S, c = Fr.strata(old, now, num, nam, {"00000008"}, M); got = {k: [r["company"] for r in v] for k, v in S.items()}
ck(got == {"insolvent|wholesale_retail": ["00000001", "00000010"], "going|wholesale_retail": ["00000002", "00000003"], "insolvent|construction": ["00000006"], "quiet|wholesale_retail": ["00000011"]}, f"strata {got}")
ck(S["insolvent|construction"][0]["newer"] and not S["going|wholesale_retail"][0]["newer"] and sum(c.values()) == 5, f"left out and counted: {dict(c)}")
base = json.load(open("tests/fixtures/score_core_cases.json"))["cases"][0]["lookup"]; W = tempfile.mkdtemp(); rng = np.random.default_rng(1); todo, looks = [], []; k = 0
sizes = {"insolvent|wholesale_retail": 200, "going|wholesale_retail": 20000, "quiet|wholesale_retail": 1200}
for s, n in (("insolvent|wholesale_retail", 100), ("going|wholesale_retail", 90), ("quiet|wholesale_retail", 60)):
    for j in range(n):
        k += 1; co = f"{k:08d}"; bad = "insolvent" in s; d = copy.deepcopy(base); gone = "quiet" in s
        d["company"].update(number=co, name=f"MADE UP {k} LIMITED", sics=["47110" if j % 10 else "10110"], status="dissolved" if gone else "liquidation" if bad else "active", incorporated="2021-05-01" if j % 2 else "2003-05-01", insolvencyHistory=bad)
        d["filing"].update(madeUp="2025-01-31", filed="2025-10-20", incorporated=d["company"]["incorporated"]); e = float(rng.normal(-4000 if bad else 9000, 9000)); d["balanceSheet"].update(equity=e, reserve=e - 100, credShort=51000 - 5000 - e)
        if j % 3 == 0: new = copy.deepcopy(d); new["filing"].update(madeUp="2026-01-31", filed="2026-10-20"); d["history"] = [{"filing": d["filing"], "balanceSheet": d["balanceSheet"]}]; d["filing"], d["balanceSheet"] = new["filing"], {**new["balanceSheet"], "equity": 1}
        todo.append({"company": co, "made_up": "2025-01-31", "reg_status": "gone" if gone else "Active", "sector": "wholesale_retail", "inc": d["company"]["incorporated"], "notices": [D] if bad else [], "stratum": s, "key": j}); looks.append({"company": co, "status": 200, "d": d})
json.dump({"register": "x", "day": "2026-01-01", "newest_notice": "x", "companies": 1, "sizes": sizes, "left_out": {}, "todo": todo}, open(f"{W}/frame.json", "w"))
with gzip.open(f"{W}/lookups.jsonl.gz", "wt") as f: f.write("\n".join(map(json.dumps, looks)) + "\n")
subprocess.run(["node", "real_mix/score.js", W], check=True); R = [json.loads(l) for l in open(f"{W}/scored.jsonl")]
ck(all(r["filed"] == "2025-10-20" for r in R), "scored on the 2025 accounts, not the newest"); ck({r["version"] for r in R if r["score"] is not None} == {"5.1"}, "version 5.1 scores shops")
subprocess.run([sys.executable, "real_mix/analyse.py", W], check=True, stdout=subprocess.DEVNULL); r = json.load(open(f"{W}/result.json"))["sectors"]["wholesale_retail"]
g = [x for x in R if x["score"] is not None]; w = {"insolvent|wholesale_retail": 2, "going|wholesale_retail": 20000 / 90, "quiet|wholesale_retail": 20}
ck(abs(r["auc"][0] - roc_auc_score(["insolvent" in x["stratum"] for x in g], [x["score"] for x in g], sample_weight=[w[x["stratum"]] for x in g])) < 6e-4, f"weighted AUC matches scikit-learn: {r['auc']}, {r['scored']}, {r['decision']}")
