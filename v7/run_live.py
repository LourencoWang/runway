# Kaggle notebook 3 (no key, no Companies House calls): the live score. Needs notebook 1 attached.
import requests, sys, types
_m = types.ModuleType("kaggle_secrets"); _m.UserSecretsClient = lambda: types.SimpleNamespace(get_secret=lambda k: ""); sys.modules["kaggle_secrets"] = _m
_src7 = lambda p: requests.get(GH + p, timeout=120).text
STAGE = "export"; HOURS = 10.5; GH = "https://raw.githubusercontent.com/LourencoWang/runway/v7/"
for _f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/cues.py", "v7/live.py"):
    _r = requests.get(GH + _f, timeout=120); _r.raise_for_status(); exec(_r.text, globals())
import glob as _g, os as _o      # keep only what the next session needs (the downloads live in notebook 1's output)
for _p in _g.glob(f"{ROOT}/*"):
    if not _o.path.basename(_p).startswith("v7_"):
        import shutil as _s; _s.rmtree(_p, ignore_errors=True) if _o.path.isdir(_p) else _o.remove(_p)
for _p in _g.glob(f"{ROOT}/v7_records*") + _g.glob(f"{ROOT}/v7_people*") + _g.glob(f"{ROOT}/v7_cell*"): _o.remove(_p)
