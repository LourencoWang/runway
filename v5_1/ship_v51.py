# Runway v5.1: put the model that passed its test on the website, in the sectors listed in its ship_sectors (construction,
# wholesale and retail; v5_1/PREREGISTRATION_v5_1.md, "What ships"). v5 keeps the other sectors; v4 stays the fallback when a
# filing lacks the electronic details v5 and v5.1 need (v5.1 didn't pass the bar for scoring without them).
# Usage (in the repo): python3 v5_1/ship_v51.py site_v51.json parity_v51.jsonl results_v51.json
# Writes model/site_model_v51.js (const MODEL_V51, loaded after model/site_model_v5.js), model/model_v51.json and
# model/parity_v51.jsonl.
import json, os, shutil, sys
site = json.load(open(sys.argv[1])); R = json.load(open(sys.argv[3]))
assert site["version"] == "5.1" and len(site["ensembles"]) == 3 and site["max_walk_diff"] < 1e-9, "not a v5.1 export"
assert site["variant"] == "without_bank_rate" and not {"bank_rate", "bank_rate_chg"} & set(site["features"])
assert sorted(site["ship_sectors"]) == sorted(R["ship_sectors"]) and site["ship_sectors"] and "tech" not in site["ship_sectors"]
assert not R["scores_without_electronic_details"], "v5.1 scores only filings with electronic details, like v5"
for s in site["ship_sectors"]:   # the AUC weighted to the real mix of companies (incl. ones that close quietly), shown on result pages
    site["sectors"][s]["test"]["auc_universe"] = R["test_secondary"][s]["auc_v51_reweighted_to_universe"]
for s in site["ship_sectors"]:
    t, p = site["sectors"][s]["test"], R["test_primary"][s]
    assert R["ship_detail"][s] and t["auc"] == p["auc_v51"] and p["failed"] >= 50 and p["auc_v51"][1] > 0.60 and p["auc_v51"][0] >= p["auc_v5"][0] - 0.01, s
def clean(v):   # a sector with no failures has no AUC (NaN in Python's JSON); browsers need null
    if isinstance(v, float) and v != v: return None
    if isinstance(v, dict): return {k: clean(x) for k, x in v.items()}
    if isinstance(v, list): return [clean(x) for x in v]
    return v
site = clean(site)
head = ("// The v5.1 model (v5_1/PREREGISTRATION_v5_1.md), for the sectors that passed its test; v5 (model/site_model_v5.js) scores the\n"
        "// other sectors, and v4's model/site_model.js a company whose filing lacks the electronic details both need.\n")
open("model/site_model_v51.js", "w").write(head + "const MODEL_V51 = " + json.dumps(site, separators=(",", ":"), allow_nan=False) + ";\n")
json.dump(site, open("model/model_v51.json", "w"), separators=(",", ":"), allow_nan=False)
shutil.copy(sys.argv[2], "model/parity_v51.jsonl")
print("v5.1 shipped for", site["ship_sectors"], "|", round(os.path.getsize("model/site_model_v51.js") / 1e6, 2), "MB")
for s in site["ship_sectors"]: print(" ", s, site["sectors"][s]["test"])
