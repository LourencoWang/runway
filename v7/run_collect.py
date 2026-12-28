# Kaggle notebook 1 (has the Companies House key): one line there runs this. It carries on from the last session's output.
import requests, sys
STAGE = "v7"; MAX_HOURS = 10.8; GH = "https://raw.githubusercontent.com/LourencoWang/runway/v7/"
for _f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/collect.py"):
    _r = requests.get(GH + _f, timeout=120); _r.raise_for_status(); exec(_r.text, globals())
