# Re-read every filing used in v5 training with the fixed reader (pre-registration amendments 1 and 2): the balance sheet
# figures and the phase 1 inputs, which depend on them. Run once after collection, before v5/train.py, with the
# reader-fixes-v5 version of runway_v4.py loaded, so training and the website read accounts the same way.
#   STAGE = "export"; exec(runway_v4.py); exec(v5/phase1_inputs.py); exec(v5/reread.py); counts = reread_all()
# Writes v5_reread_<sector>.jsonl (same shape as v5_records_<sector>.jsonl) and v4_reread.pkl (v4 training and
# validation rows). api_get reads the download cache first; the number of live calls is reported.
import os, json, time, datetime as dt, pandas as pd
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

REREAD_WORKERS = globals().get("REREAD_WORKERS", 8)
REREAD_HOURS = globals().get("REREAD_HOURS", MAX_HOURS - 1)        # leave an hour for training inside Kaggle's 12-hour limit

def _reread_rows(items, counts, label):
    """items: (key, num, made_up, filed). Re-read in parallel; returns {key: new or None}. Prints progress every 500 rows.
    Stops early (returns what it has) when the time budget is used up, so the run can end cleanly and save its output."""
    from concurrent.futures import ThreadPoolExecutor
    out, t0, c0 = {}, time.time(), stats["calls"]
    def one(it):
        local = {"no_document": 0, "unreadable_now": 0}
        try: return it[0], reread_one(it[1], it[2], it[3], local), local
        except RuntimeError: raise
        except Exception as e: return it[0], None, {**local, "error_" + type(e).__name__: 1}
    with ThreadPoolExecutor(REREAD_WORKERS) as pool:
        for b in range(0, len(items), 500):
            if (time.time() - T0) / 3600 > REREAD_HOURS: counts["stopped_for_time"] = True; break
            for key, new, local in pool.map(one, items[b:b + 500]):
                out[key] = new
                for k, v in local.items(): counts[k] = counts.get(k, 0) + v
            with _dbl: _db.commit()                                  # keep fetched documents even if the run is cut short
            n = len(out); rate = n / max(1.0, time.time() - t0)
            log(f"re-read {label}: {n:,}/{len(items):,} rows ({rate * 60:.0f} a minute, live calls {stats['calls'] - c0:,})")
    return out

def reread_all():
    """Resumable: a sector whose v5_reread_<sector>.jsonl exists, and v4_reread.pkl, are kept from an earlier run.
    Returns counts; counts["complete"] is False if the time budget ran out (then don't train; run again to continue)."""
    assert "fix_reserve_sign" in globals() and "current_from_parts" in globals(), "load the fixed reader (reader-fixes-v5) first"
    calls0 = stats["calls"]; counts = {"rows": 0, "rows_changed": 0, "no_document": 0, "unreadable_now": 0, "kept_from_earlier_run": []}
    for sec in V5_SECTORS:
        src, dst = f"{ROOT}/v5_records_{sec}.jsonl", f"{ROOT}/v5_reread_{sec}.jsonl"
        if not os.path.exists(src): continue
        if os.path.exists(dst): counts["kept_from_earlier_run"].append(sec); continue
        seen, recs = set(), []
        for r in reversed(jsonl(src)):                         # newest line per company
            if r.get("error") or r["company_number"] in seen: continue
            seen.add(r["company_number"]); recs.append(r)
        items = [((i, j), r["company_number"], o["made_up"], o["filed"]) for i, r in enumerate(recs) if not r.get("drop")
                 for j, o in enumerate(r["obs"]) if not o.get("drop")]
        new = _reread_rows(items, counts, sec)
        if counts.get("stopped_for_time"): break
        for (i, j), _, _, _ in items:
            o = recs[i]["obs"][j]; counts["rows"] += 1; nw = new[(i, j)]
            if nw is None: o["drop"] = "unreadable on re-read"; continue
            _diff(o, nw, counts); o.update(nw)
        for r in recs:
            if not r.get("drop") and not any(not o.get("drop") for o in r["obs"]): r["drop"] = "no readable accounts"
        with open(dst + ".tmp", "w") as fh:
            for r in recs: fh.write(json.dumps(r, default=str) + "\n")
        os.replace(dst + ".tmp", dst); sync(force=True)
        log(f"re-read {sec} done: " + json.dumps(counts))
    V4S = list(globals().get("V4_SECTORS") or SECTOR_ORDER)            # amendment 5: the early tech result re-reads only v4's tech rows
    RR = f"{ROOT}/v4_reread.pkl" if set(V4S) >= set(SECTOR_ORDER) else f"{ROOT}/v4_reread_{'_'.join(sorted(V4S))}.pkl"
    if not counts.get("stopped_for_time"):
        if os.path.exists(RR): counts["kept_from_earlier_run"].append(os.path.basename(RR))
        else:
            v4 = [r for r in gather("records") if r.get("sector") in V4S and r.get("sector") in SECTOR_ORDER and not r.get("drop") and r.get("filed") and r["filed"] <= "2023-12-31"]
            items = [(k, r["company_number"], r["made_up"], r["filed"]) for k, r in enumerate(v4)]
            new = _reread_rows(items, counts, "v4")
            if not counts.get("stopped_for_time"):
                rows = []
                for k, r in enumerate(v4):
                    counts["rows"] += 1; nw = new[k]
                    if nw is None: rows.append({"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"], "drop": "unreadable on re-read"}); continue
                    _diff(r, nw, counts); rows.append({"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"], **nw})
                pd.DataFrame(rows).to_pickle(RR + ".tmp"); os.replace(RR + ".tmp", RR)
    sync(force=True)
    counts["live_calls"] = stats["calls"] - calls0; counts["complete"] = not counts.get("stopped_for_time")
    print("RUNWAY_V5_REREAD:" + json.dumps(counts), flush=True)
    if not counts["complete"]: print("RUNWAY_V5_REREAD_PARTIAL: time budget used; output saved. Run the same cell again to continue.", flush=True)
    return counts
