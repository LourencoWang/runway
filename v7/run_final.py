# Kaggle notebook 4, run ONCE: the exam (v7/PLAN.md). No key, no Companies House calls. Attach the newest outputs of notebook 1 (data and the website's models), 2 (v7_model.pkl) and 3 (v7_live_model.pkl).
import requests, sys, types
_m = types.ModuleType("kaggle_secrets"); _m.UserSecretsClient = lambda: types.SimpleNamespace(get_secret=lambda k: ""); sys.modules["kaggle_secrets"] = _m
STAGE = "export"; HOURS = 10.5; GH = "https://raw.githubusercontent.com/LourencoWang/runway/v7/"
for _f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/cues.py"):
    _r = requests.get(GH + _f, timeout=120); _r.raise_for_status(); exec(_r.text, globals())
import glob as _g, os as _o      # everything needed must be here before the box is opened
_need = {f: _g.glob(f"{ROOT}/{f}") + _g.glob(f"/kaggle/input/**/{f}", recursive=True) for f in ("v7_model.pkl", "v7_live_model.pkl", "v7_records.jsonl", "v7_people.jsonl", "model_v5.pkl", "model_v51.pkl", "model_v5_tech.pkl")}
print("RUNWAY_V7_EXAM_FILES:", {k: [(p, _o.path.getsize(p)) for p in v] for k, v in _need.items()}, flush=True); assert all(_need.values()), "something is missing; the box stays shut"
for _f in ("model_v5.pkl", "model_v51.pkl", "model_v5_tech.pkl"):
    if not _o.path.exists(f"{ROOT}/{_f}"): import shutil as _s; _s.copy(_need[_f][0], f"{ROOT}/{_f}")
_r = requests.get(GH + "v7/final.py", timeout=120); _r.raise_for_status(); exec(_r.text, globals())
for _p in _g.glob(f"{ROOT}/*"):
    if not _o.path.basename(_p).startswith("v7_final"): import shutil as _s; _s.rmtree(_p, ignore_errors=True) if _o.path.isdir(_p) else _o.remove(_p)
