# Dry run of real_mix on made-up companies: strata, scoring as of the older accounts, outcomes, weights. Run: python real_mix/test_dryrun.py
import copy, gzip, json, os, subprocess, sys, tempfile
import numpy as np
from sklearn.metrics import roc_auc_score
sys.path.insert(0, "real_mix"); sys.argv = ["x", "x"]; import frame as Fr
M = json.load(open("model/model.json")); ck = lambda ok, t: (print("ok  " if ok else "FAIL", t), ok or sys.exit(1)); D = "2026-03-01"
P = "Private Limited Company"; reg = {"00000001": ("Liquidation", P, "2001-01-01", {"47110"}, ["Alpha Shops Ltd", "Old Alpha Ltd"]), "00000002": ("Active", P, "2001-01-01", {"47110"}, ["Beta Shops Ltd"]),
  "00000003": ("Liquidation", P, "2001-01-01", {"47110"}, ["Gamma Shops Ltd"]), "00000004": ("Liquidation", P, "2001-01-01", {"47110"}, ["Unknown Shops Ltd"]), "00000005": ("Active", P, "2015-01-01", {"47110"}, []),
  "00000006": ("Active", P, "2021-01-01", {"41202"}, []), "00000007": ("Active", P, "2021-01-01", {"10110"}, []), "00000008": ("Active", P, "2021-01-01", {"47110"}, [])}
num = {"00000006": [(D, "2441")], "00000003": [(D, "2431")]}; nam = {"oldalpha": [(D, "2441")], "betashops": [(D, "2441")], "zetashops": [(D, "2452")]}
S, c = Fr.strata({**{n: "2025-01-31" for n in reg}, "00000010": "2025-01-31", "00000011": "2025-01-31", "00000012": "2025-01-31"}, reg, {"00000010": "Zeta Shops Limited", "00000011": "Eta Ltd", "00000012": "x"}, num, nam, {"00000008"}, M, lambda n: n != "00000012")
got = {k: [r["company"] for r in v] for k, v in S.items()}
ck(got == {"fail_live|wholesale_retail": ["00000001"], "going|wholesale_retail": ["00000002", "00000003"], "fail_live|construction": ["00000006"], "fail_gone": ["00000010"], "gone": ["00000011"]}, f"strata {got}")
ck(c["left out: used before"] == 1 and c["left out: 2008 to 2019, wholesale_retail"] == 1 and c["left out: insolvent status, no dated notice, wholesale_retail"] == 1, "used, 2008 to 2019 and undated companies are left out and counted")
base = json.load(open("tests/fixtures/score_core_cases.json"))["cases"][0]["lookup"]; W = tempfile.mkdtemp(); rng = np.random.default_rng(1); todo, looks = [], []; k = 0
sizes = {"fail_live|wholesale_retail": 140, "going|wholesale_retail": 20000, "gone": 9000, "fail_gone": 60}
for s, n in (("fail_live|wholesale_retail", 70), ("going|wholesale_retail", 90), ("gone", 60), ("fail_gone", 30)):
    for j in range(n):
        k += 1; co = f"{k:08d}"; bad = "fail" in s; d = copy.deepcopy(base); gone = "gone" in s
        d["company"].update(number=co, name=f"MADE UP {k} LIMITED", sics=["47110" if j % 10 else "10110"], status="dissolved" if gone else "liquidation" if bad else "active", incorporated="2021-05-01" if j % 2 else "2003-05-01", insolvencyHistory=bad)
        d["filing"].update(madeUp="2025-01-31", filed="2025-10-20", incorporated=d["company"]["incorporated"]); e = float(rng.normal(-4000 if bad else 9000, 9000)); d["balanceSheet"].update(equity=e, reserve=e - 100, credShort=51000 - 5000 - e)
        if j % 3 == 0: new = copy.deepcopy(d); new["filing"].update(madeUp="2026-01-31", filed="2026-10-20"); d["history"] = [{"filing": d["filing"], "balanceSheet": d["balanceSheet"]}]; d["filing"], d["balanceSheet"] = new["filing"], {**new["balanceSheet"], "equity": 1}
        todo.append({"company": co, "made_up": "2025-01-31", "reg_status": "gone" if gone else "Active", "sector": None, "notices": [D] if bad else [], "stratum": s, "key": j}); looks.append({"company": co, "status": 200, "d": d})
json.dump({"register": "x", "months": [], "filed": 1, "gone": 1, "sizes": sizes, "left_out": {}, "todo": todo}, open(f"{W}/frame.json", "w"))
with gzip.open(f"{W}/lookups.jsonl.gz", "wt") as f: f.write("\n".join(map(json.dumps, looks)) + "\n")
subprocess.run(["node", "real_mix/score.js", W], check=True); R = [json.loads(l) for l in open(f"{W}/scored.jsonl")]
ck(all(r["filed"] == "2025-10-20" for r in R), "scored on the 2025 accounts, not the newest"); ck({r["version"] for r in R if r["score"] is not None} == {"5.1"}, "version 5.1 scores shops")
subprocess.run([sys.executable, "real_mix/analyse.py", W], check=True, stdout=subprocess.DEVNULL); r = json.load(open(f"{W}/result.json"))["sectors"]["wholesale_retail"]
g = [x for x in R if x["score"] is not None]; w = {"fail_live|wholesale_retail": 2, "going|wholesale_retail": 20000 / 90, "gone": 150, "fail_gone": 2}
ck(abs(r["auc"][0] - roc_auc_score(["fail" in x["stratum"] for x in g], [x["score"] for x in g], sample_weight=[w[x["stratum"]] for x in g])) < 6e-4, f"weighted AUC matches scikit-learn: {r['auc']}, {r['scored']}, {r['decision']}")
