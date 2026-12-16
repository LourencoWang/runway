# Runway v5: put the exported model on the website (run in the repo, after v5/export_site.py and only for sectors that
# passed the pre-registered test). Writes model/site_model.js and model/model.json with v5, keeps the lever cards, and
# saves v4's files as model/*_v4.* so the change can be undone. Usage: python3 v5/ship_site.py path/to/site_v5.json
import json, os, re, shutil, sys
site = json.load(open(sys.argv[1]))
assert site["version"] == "5" and len(site["ensembles"]) == 3 and site["ship_sectors"], "not a v5 export with at least one shipped sector"
if "bank_rate" in site:   # the Bank Rate version shipped (amendment 3): keep the live table's later rate changes
    live = {d: r for d, r in json.load(open("model/model.json")).get("bank_rate", [])}
    live.update({d: r for d, r in site["bank_rate"]})
    site["bank_rate"] = sorted([[d, r] for d, r in live.items()])
js = open("model/site_model.js").read()
levers = js[js.index("const LEVERS"):]
for f in ("site_model.js", "model.json"):
    if not os.path.exists(f"model/{f.replace('.', '_v4.')}"): shutil.copy(f"model/{f}", f"model/{f.replace('.', '_v4.')}")
head = ("// The v5 model and lever cards for the check page (the same data as model.json and levers.json), kept in its own file\n"
        "// so browsers can reuse it between visits instead of downloading it with every page.\n")
open("model/site_model.js", "w").write(head + "const MODEL = " + json.dumps(site, separators=(",", ":")) + ";\n" + levers)
json.dump(site, open("model/model.json", "w"), separators=(",", ":"))
print("shipped sectors:", site["ship_sectors"], "| file", round(os.path.getsize("model/site_model.js") / 1e6, 2), "MB")
print("Next: bump the worker cache key (runway-lookup.cache/v9), deploy the worker from this commit, update accuracy.html with the results, run every test.")
