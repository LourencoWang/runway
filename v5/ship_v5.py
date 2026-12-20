# Runway v5, amendment 6: put the final run's model on the website for the sectors that passed it (not tech, which keeps its
# early fit in model/site_model_tech.js). v4 (model/site_model.js) stays as the fallback when a filing lacks the details v5 needs.
# Usage (in the repo): python3 v5/ship_v5.py site_v5.json parity_v5.jsonl results_v5.json
# Writes model/site_model_v5.js (const MODEL_V5, loaded by check.html), model/model_v5.json and model/parity_v5.jsonl.
import json, os, shutil, sys
site = json.load(open(sys.argv[1])); R = json.load(open(sys.argv[3]))
assert site["version"] == "5" and len(site["ensembles"]) == 3 and site["max_walk_diff"] < 1e-9, "not a v5 final export"
assert site["variant"] == "without_bank_rate" and "bank_rate" not in site and not {"bank_rate", "bank_rate_chg"} & set(site["features"])
assert "tech" not in site["ship_sectors"] and site["ship_sectors"], "the final run never ships tech (amendment 6)"
assert R.get("amendment_6_version_count") and R["chosen_variant"] == site["variant"] and sorted(R["ship_sectors"]) == sorted(site["ship_sectors"])
for s, v in site["sectors"].items(): v["test"]["n"] = v["test"]["companies"]     # check.html reads test.n, as in v4's file
site["scope"] = "final run, amendment 6"
head = ("// The v5 model from the final run (v5 amendment 6), for the sectors that passed it; tech uses model/site_model_tech.js and\n"
        "// v4's model/site_model.js scores a company when its filing lacks the details v5 needs. Kept in its own file so browsers can reuse it.\n")
open("model/site_model_v5.js", "w").write(head + "const MODEL_V5 = " + json.dumps(site, separators=(",", ":")) + ";\n")
json.dump(site, open("model/model_v5.json", "w"), separators=(",", ":"))
shutil.copy(sys.argv[2], "model/parity_v5.jsonl")
print("v5 shipped for", site["ship_sectors"], "|", round(os.path.getsize("model/site_model_v5.js") / 1e6, 2), "MB")
for s in site["ship_sectors"]: print(" ", s, site["sectors"][s]["test"])
