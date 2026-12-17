# Runway v5, amendments 4 and 5: put the tech model that passed the early tech result on the website, next to v4.
# Tech companies are scored by v5; every other sector keeps v4 (model/site_model.js, unchanged).
# Usage (in the repo): python3 v5/ship_tech.py site_v5_tech.json parity_v5_tech.jsonl results_v5_tech_site.json
# Writes model/site_model_tech.js (const MODEL_TECH, loaded by check.html), model/model_tech.json and model/parity_v5_tech.jsonl.
import json, os, shutil, sys
site = json.load(open(sys.argv[1]))
assert site["version"] == "5" and site.get("scope") == "tech" and site["ship_sectors"] == ["tech"] and list(site["sectors"]) == ["tech"], "not the v5 tech export"
assert len(site["ensembles"]) == 3 and site["variant"] == "without_bank_rate" and site["max_walk_diff"] < 1e-9
t = site["sectors"]["tech"]["test"]; t["n"] = t["companies"]          # check.html reads test.n, as in v4's file
site["v4_as_on_site"] = json.load(open(sys.argv[3]))["auc_v4_as_on_site"]   # amendment 4: the v4 model as on the site, same companies
head = ("// The v5 model for tech companies (v5 amendments 4 and 5: it passed the early tech result), loaded by the check page next to\n"
        "// v4's model/site_model.js, which still scores every other sector. Kept in its own file so browsers can reuse it.\n")
open("model/site_model_tech.js", "w").write(head + "const MODEL_TECH = " + json.dumps(site, separators=(",", ":")) + ";\n")
json.dump(site, open("model/model_tech.json", "w"), separators=(",", ":"))
shutil.copy(sys.argv[2], "model/parity_v5_tech.jsonl")
print("tech model shipped:", round(os.path.getsize("model/site_model_tech.js") / 1e6, 2), "MB | test", t)
