# Re-read every filing used in v5 training with the fixed reader (pre-registration amendments 1 and 2): the balance sheet
# figures and the phase 1 inputs, which depend on them. Run once after collection, before v5/train.py, with the
# reader-fixes-v5 version of runway_v4.py loaded, so training and the website read accounts the same way.
#   STAGE = "export"; exec(runway_v4.py); exec(v5/phase1_inputs.py); exec(v5/reread.py); counts = reread_all()
# Writes v5_reread_<sector>.jsonl (same shape as v5_records_<sector>.jsonl) and v4_reread.pkl (v4 training and
# validation rows). api_get reads the download cache first; the number of live calls is reported.
import os, json, datetime as dt, pandas as pd
BS_KEYS = ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve",
           "cash_prior", "raised", "balanced_as_read", "plugged"]
V5_SECTORS = globals().get("V5_SECTORS", ["tech_young", "tech", "info_comm", "wholesale_retail", "construction", "professional"])   # tech_young: amendment 4

def reread_one(num, made_up, filed, counts):
    """Fresh balance sheet and phase 1 inputs for one filing, or None if it can't be read now."""
    accts, _ = accounts_list(all_filings(num) or [])
    a = next((x for x in accts if x["made_up"].isoformat() == made_up and x["filed"].isoformat() == filed), None)
    meta = api_get(a["meta"]) if a else None
    if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): counts["no_document"] += 1; return None
    content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
    bs = balance_sheet(read_doc(content) if content else None, a["made_up"])
    if not bs: counts["unreadable_now"] += 1; return None
    new = {k: bs.get(k) for k in BS_KEYS}
    new.update({k: v for k, v in extra_for({"company_number": num, "made_up": made_up, "filed": filed}).items()
                if k not in ("company_number", "made_up", "filed")})
    return new

def _diff(old, new, counts):
    changed = [k for k in BS_KEYS if new.get(k) != old.get(k)]
    for k in changed: counts["changed_" + k] = counts.get("changed_" + k, 0) + 1
    counts["rows_changed"] += bool(changed)

def reread_all():
    assert "fix_reserve_sign" in globals() and "current_from_parts" in globals(), "load the fixed reader (reader-fixes-v5) first"
    calls0 = stats["calls"]; counts = {"rows": 0, "rows_changed": 0, "no_document": 0, "unreadable_now": 0}
    for sec in V5_SECTORS:
        src = f"{ROOT}/v5_records_{sec}.jsonl"
        if not os.path.exists(src): continue
        seen, out = set(), []
        for r in reversed(jsonl(src)):                         # newest line per company
            if r.get("error") or r["company_number"] in seen: continue
            seen.add(r["company_number"])
            if not r.get("drop"):
                for o in r["obs"]:
                    if o.get("drop"): continue
                    counts["rows"] += 1
                    new = reread_one(r["company_number"], o["made_up"], o["filed"], counts)
                    if new is None: o["drop"] = "unreadable on re-read"; continue
                    _diff(o, new, counts); o.update(new)
                if not any(not o.get("drop") for o in r["obs"]): r["drop"] = "no readable accounts"
            out.append(r)
        with open(f"{ROOT}/v5_reread_{sec}.jsonl", "w") as fh:
            for r in out: fh.write(json.dumps(r, default=str) + "\n")
        log(f"re-read {sec}: " + json.dumps(counts))
    v4 = [r for r in gather("records") if r.get("sector") in SECTOR_ORDER and not r.get("drop") and r.get("filed") and r["filed"] <= "2023-12-31"]
    rows = []
    for r in v4:
        counts["rows"] += 1
        new = reread_one(r["company_number"], r["made_up"], r["filed"], counts)
        if new is None: rows.append({"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"], "drop": "unreadable on re-read"}); continue
        _diff(r, new, counts); rows.append({"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"], **new})
    pd.DataFrame(rows).to_pickle(f"{ROOT}/v4_reread.pkl"); sync(force=True)
    counts["live_calls"] = stats["calls"] - calls0
    print("RUNWAY_V5_REREAD:" + json.dumps(counts), flush=True)
    return counts
