"""Dry run of v5.1 training and the test (v5_1/train.py) on made-up companies, so the real run is one press of a button.

Builds v5's made-up files exactly as tests/test_v5_dryrun.py does, then the v5.1 ones: a fresh test set for four sectors
(v51_records_<sector>.jsonl, all test) and AA01 re-processed records for some v5 training companies (v51_fix_<sector>.jsonl).
Checks: only fresh companies are tested; no fresh company is trained on; v5's own test companies are left out; a fixed
company's new record replaces its old one; 1 in 5 training rows are blanked; the shipping rule is applied as written.
Run from the repo root: python3 tests/test_v51_dryrun.py  (needs lightgbm, scikit-learn)
"""
import os, json
_t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_v5_dryrun.py")).read()
exec(_t[:_t.index("# ---- run the real scripts, unchanged")])     # v5's made-up companies, in ROOT
NEW = ["info_comm", "wholesale_retail", "construction", "professional"]
fresh = set(); fixed = {}
for sec in NEW:
    fr, fp, shares = [], [], {"insolvent": {"universe": 3000, "drawn": 0}, "dissolved": {"universe": 90000, "drawn": 0}, "active": {"universe": 90000, "drawn": 0}}
    for _ in range(400):
        r, p = company(newnum(), sec, "v5"); r["test"], r["fresh_v51"] = True, True
        fr.append(r); fp.append(p); shares[r["stratum"]]["drawn"] += 1
        if not r.get("drop"): fresh.add(r["company_number"])
    with open(f"{ROOT}/v51_records_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(r) + "\n" for r in fr)
    with open(f"{ROOT}/v51_people_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(p) + "\n" for p in fp)
    json.dump({"sector": sec, "shares": shares, "companies": [[r["company_number"], r["stratum"]] for r in fr]}, open(f"{ROOT}/v51_sample_{sec}.json", "w"))
for sec in SECTORS:   # AA01 fixes: some v5 training companies, processed again (here: their last observation moved a day)
    old = [r for r in (json.loads(l) for l in open(f"{ROOT}/v5_records_{sec}.jsonl")) if not r.get("test") and not r.get("drop")][:25]
    out = []
    for r in old:
        n = json.loads(json.dumps(r)); n["aa01_fixed"] = True
        o = n["obs"][-1]; o["filed"] = (dt.date.fromisoformat(o["filed"]) + dt.timedelta(days=1)).isoformat()
        fixed[r["company_number"]] = o["filed"]; out.append(n)
    with open(f"{ROOT}/v51_fix_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(r) + "\n" for r in out)

g = {"STAGE": "export", "__name__": "v51dry", "REPO_DIR": REPO}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g)
exec(open(f"{REPO}/v5_1/train.py").read(), g)
R = json.load(open(f"{ROOT}/results_v51.json"))
import pandas as pd
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond: bad.append(what)
feat = pd.read_pickle(f"{ROOT}/v51_features.pkl")
tested = {r["company_number"] for r in R["test_scores"]}
check(tested and tested <= fresh, "only fresh v5.1 companies are tested")
check(not (set(g["final"]["company_number"]) & fresh), "no fresh company is trained on")
v5_test = set(feat.loc[feat["test"] & ~feat["fresh"], "company_number"])
check(not (set(g["final"]["company_number"]) & v5_test) and not (tested & v5_test), "v5's own test companies are neither trained on nor tested")
f = feat[feat["company_number"].isin(fixed)]; have = {(c, str(x)[:10]) for c, x in zip(f["company_number"], f["filed"])}
old_dates = {(c, (dt.date.fromisoformat(v) - dt.timedelta(days=1)).isoformat()) for c, v in fixed.items()}
new_seen = sum((c, v) in have for c, v in fixed.items())
check(len(f) and not (have & old_dates) and new_seen >= 0.8 * len(fixed),
      f"an AA01-fixed company's new record replaces its old one ({new_seen} of {len(fixed)} new rows kept, none of the old)")
check(0.17 < R["blanked_training_rows"]["share"] < 0.23, f"about 1 in 5 training rows blanked ({R['blanked_training_rows']['share']})")
check(set(R["ship_detail"]) == set(NEW) and "tech" not in R["test_primary"], "four sectors decided, tech not tested")
for s in NEW:
    v = R["test_primary"][s]
    want = v["failed"] >= 50 and v["auc_v51"][1] > 0.60 and v["auc_v51"][0] >= v["auc_v5"][0] - 0.01
    check(R["ship_detail"][s] == want, f"{s}: shipping rule as written ({R['ship_detail'][s]})")
    sec = R["test_secondary"][s]
    check(R["ship_detail"][s] and sec["mean_abs_change_when_blanked"]["v51"] < 0.03 or s not in R["scores_without_electronic_details"],
          f"{s}: scoring without electronic details only if blanking moves scores by under 0.03")
check(all(len(R["test_primary"][s]["auc_v51"]) == 3 for s in NEW), "AUC with a 95% range for every sector")
import pickle
M = pickle.load(open(f"{ROOT}/model_v51.pkl", "rb"))
check(len(M["models"]) == 3 and not {"bank_rate", "bank_rate_chg"} & set(M["cols"]) and "petition_24m" in M["cols"], "3 seeds, no Bank Rate, new inputs in")
print("PASS" if not bad else f"FAIL {bad}"); raise SystemExit(1 if bad else 0)
