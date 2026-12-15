# Re-read every collected v5 balance sheet with the fixed reader (figures check, Dec 2026: loss reserves filed without
# their minus sign, and micro-entity accruals lines). Run once, after collection is complete and before any v5 training,
# with the reader-fixes-v5 version of runway_v4.py loaded, so training and the website read accounts the same way.
# api_get reads the download cache first, so this makes almost no live calls; the count is reported.
#   STAGE = "v5"; exec(runway_v4.py); exec(v5/phase1_inputs.py); exec(v5/collect.py); exec(v5/reread.py)
#   counts = reread_balance_sheets(recs)
BS_KEYS = ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve",
           "cash_prior", "raised", "balanced_as_read", "plugged"]

def reread_balance_sheets(recs):
    """Recompute the balance sheet figures of every kept observation in place. Returns counts of what changed, per field."""
    assert "fix_reserve_sign" in globals() and "separate_accruals" in globals(), "load the fixed reader (reader-fixes-v5) first"
    calls0 = stats["calls"]
    counts = {"observations": 0, "changed": 0, "no_document": 0, "unreadable_now": 0, **{k: 0 for k in BS_KEYS}}
    for r in recs:
        if r.get("drop"): continue
        accts, _ = accounts_list(all_filings(r["company_number"]) or [])
        for o in r["obs"]:
            if o.get("drop"): continue
            counts["observations"] += 1
            a = next((x for x in accts if x["made_up"].isoformat() == o["made_up"] and x["filed"].isoformat() == o["filed"]), None)
            meta = api_get(a["meta"]) if a else None
            if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): counts["no_document"] += 1; continue
            content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
            bs = balance_sheet(read_doc(content) if content else None, a["made_up"])
            if not bs: counts["unreadable_now"] += 1; continue
            diff = [k for k in BS_KEYS if bs.get(k) != o.get(k)]
            for k in diff: counts[k] += 1; o[k] = bs.get(k)
            counts["changed"] += bool(diff)
    counts["live_calls"] = stats["calls"] - calls0
    return counts
