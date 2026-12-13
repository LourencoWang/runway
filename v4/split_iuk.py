# Splits assets/data/iuk_v4.json (Innovate UK grant offers, 1.8 MB) into small files so the check page downloads only the
# two it needs for a company: c<last two characters of the company number>.json and n<first character of the normalised
# name>.json. Every possible file is written (empty when nothing matches), so a missing file always means a failed download.
# The page (check.html: iukIds, loadIUK, iukFor) uses the same rules. Run from the repo root: python3 v4/split_iuk.py
import json, os, re, string
src = "assets/data/iuk_v4.json"; out = "assets/data/iuk"
J = json.load(open(src)); os.makedirs(out, exist_ok=True)
for f in os.listdir(out): os.remove(f"{out}/{f}")
safe = lambda s: "".join(ch if ch in string.ascii_uppercase + string.digits else "_" for ch in s)
crn_id = lambda k: "c" + safe(k[-2:].upper()).rjust(2, "_")
name_id = lambda k: "n" + (k[:1] if k[:1] and k[:1] in string.ascii_lowercase + string.digits else "_")
shards = {f"c{a}{b}": {} for a in string.digits for b in string.digits}
shards.update({f"n{ch}": {} for ch in string.ascii_lowercase + string.digits + "_"})
for k, v in J["crn"].items(): shards.setdefault(crn_id(k), {})[k] = v
for k, v in J["name"].items(): shards.setdefault(name_id(k), {})[k] = v
for sid, d in shards.items(): json.dump(d, open(f"{out}/{sid}.json", "w"), separators=(",", ":"), sort_keys=True)
assert sum(len(d) for s, d in shards.items() if s[0] == "c") == len(J["crn"]) and sum(len(d) for s, d in shards.items() if s[0] == "n") == len(J["name"])
sz = sorted(os.path.getsize(f"{out}/{f}") for f in os.listdir(out))
print(f"{len(sz)} files, largest {sz[-1] / 1e3:.1f} KB, median {sz[len(sz) // 2] / 1e3:.1f} KB (was {os.path.getsize(src) / 1e6:.2f} MB)")
