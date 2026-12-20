# Runway v5.1: collect the fresh test set and re-process v5's companies with the AA01 fix (v5_1/PREREGISTRATION_v5_1.md).
# Runs on Kaggle in 12-hour sessions, each session's output attached to the next (resumable), after v4's and v5's functions:
#   STAGE = "v51"; exec(v4/runway_v4.py); exec(v5/phase1_inputs.py); exec(v5_1/collect.py)   (key: Kaggle secret CH_API_KEY)
# Writes under ROOT, per sector: v51_sample_<sector>.json, v51_records_<sector>.jsonl, v51_people_<sector>.jsonl (fresh test
# companies) and v51_fix_<sector>.jsonl, v51_fixpeople_<sector>.jsonl (v5 companies processed again with the AA01 fix).
import random
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
# v5's collection functions (v5_sample, v5_process and the SEEN list), without running v5's collection
_src = requests.get(GH + "v5/collect.py", timeout=120).text
exec(_src[:_src.index("def v5_collect")], globals())

# ---- the AA01 fix: a change of accounting date form is never taken for a company's accounts (its date still counts as an AA01)
_accounts_list_v5 = accounts_list
def accounts_list(filings):
    accts, _ = _accounts_list_v5([f for f in filings if f.get("type") != "AA01"])
    _, aa01 = _accounts_list_v5(filings)
    return accts, aa01
def has_aa01_as_accounts(filings):
    """True if v5's accounts list held an AA01 form (so v5 may have picked it as accounts)."""
    return any(f.get("type") == "AA01" and f.get("category") == "accounts" and (f.get("description_values") or {}).get("made_up_date")
               and f.get("date") and (f.get("links") or {}).get("document_metadata") for f in filings)

V51_SECTORS = globals().get("V51_SECTORS", ["info_comm", "wholesale_retail", "construction", "professional"])   # tech: no fresh failures exist
V51_PER = globals().get("V51_PER", {"insolvent": 600, "dissolved": 400, "active": 500})
FIX_SECTORS = globals().get("FIX_SECTORS", ["tech", "info_comm", "wholesale_retail", "construction", "professional"])

# every company any version sampled: SEEN (v1 to v4, v5/collect.py) plus every company in v5's samples, test and training
SEEN51 = set(SEEN)
for p in glob.glob(f"{ROOT}/v5_sample_*.json"): SEEN51 |= {n for n, _ in json.load(open(p))["companies"]}
assert len(SEEN51) > len(SEEN) + 50000, f"v5's samples are missing ({len(SEEN51):,}): attach the v5 notebook's output"

def v51_sample(sec):
    path = f"{ROOT}/v51_sample_{sec}.json"
    if os.path.exists(path): return json.load(open(path))
    u = build_universe(sec); u = u[~u["company_number"].isin(SEEN51)]
    strata = {"insolvent": u[u["status"].isin(INSOLVENT_STATUSES)], "dissolved": u[u["status"] == "dissolved"], "active": u[u["status"] == "active"]}
    rng = random.Random(51); pick, shares = [], {}
    for name, g in strata.items():
        nums = sorted(g["company_number"]); rng.shuffle(nums); take = nums[:V51_PER[name]]
        pick += [(n, name) for n in take]; shares[name] = {"universe": len(nums), "drawn": len(take)}
    out = {"sector": sec, "shares": shares, "companies": pick}
    json.dump(out, open(path, "w")); sync(force=True)
    print("RUNWAY_V51_SAMPLE:" + json.dumps({"sector": sec, "shares": shares}), flush=True); return out

def v51_process(num, sec, stratum):
    rec = v5_process(num, sec, stratum)
    rec["test"], rec["fresh_v51"] = True, True          # every fresh company is a test company (never trained on)
    return rec

def v51_fix(rec, sec):
    """A v5 company processed again with the AA01 fix, if its filing history could have fooled v5; else None."""
    num = rec["company_number"]
    if not has_aa01_as_accounts(all_filings(num)): return None
    new = v5_process(num, sec, rec.get("stratum"))
    new["test"], new["aa01_fixed"] = rec.get("test", False), True   # v5's test or training status stays as it was
    return new

def v51_collect():
    for sec in V51_SECTORS:
        s = v51_sample(sec); strat = {n: k for n, k in s["companies"]}
        run_batch([n for n, _ in s["companies"]], lambda n: v51_process(n, sec, strat[n]), f"{ROOT}/v51_records_{sec}.jsonl", f"v5.1 {sec} test companies")
        kept = [r["company_number"] for r in jsonl(f"{ROOT}/v51_records_{sec}.jsonl") if not r.get("drop")]
        run_batch(kept, people, f"{ROOT}/v51_people_{sec}.jsonl", f"v5.1 {sec} directors and charges")
        recs = [r for r in jsonl(f"{ROOT}/v51_records_{sec}.jsonl") if not r.get("drop")]
        obs = [o for r in recs for o in r["obs"] if not o.get("drop")]
        print("RUNWAY_V51_COLLECT:" + json.dumps({"sector": sec, "companies": len(recs), "observations": len(obs),
              "failed_12m": sum(o["label12"] for o in obs), "live_calls": stats["calls"]}), flush=True)
    for sec in FIX_SECTORS:
        # v5's training companies only: v5's test companies are not used by v5.1 (newest line per company wins)
        old = {r["company_number"]: r for r in jsonl(f"{ROOT}/v5_records_{sec}.jsonl") if not r.get("error") and not r.get("test")}
        out = f"{ROOT}/v51_fix_{sec}.jsonl"
        def one(num): return v51_fix(old[num], sec) or {"company_number": num, "unchanged": True}
        run_batch(sorted(old), one, out, f"v5.1 {sec} AA01 check")
        fixed = [r for r in jsonl(out) if r.get("aa01_fixed")]
        need = [r["company_number"] for r in fixed if not r.get("drop")]
        run_batch(need, people, f"{ROOT}/v51_fixpeople_{sec}.jsonl", f"v5.1 {sec} directors and charges (AA01 fixes)")
        was_kept = sum(1 for r in fixed if not old[r["company_number"]].get("drop"))
        print("RUNWAY_V51_AA01:" + json.dumps({"sector": sec, "checked": len(old), "had_aa01_in_accounts": len(fixed),
              "kept_now": sum(1 for r in fixed if not r.get("drop")), "kept_before": was_kept,
              "failed_obs_now": sum(o["label12"] for r in fixed if not r.get("drop") for o in r["obs"] if not o.get("drop")),
              "failed_obs_before": sum(o.get("label12", 0) for r in fixed for o in old[r["company_number"]].get("obs", []) if not o.get("drop"))}), flush=True)

if globals().get("V51_RUN", True):
    try:
        v51_collect(); print("RUNWAY_V51_DONE", flush=True)
    except OutOfTime as e:
        print(f"RUNWAY_V51_PAUSED: {e}. Everything so far is saved; start the next run with this run's output attached.", flush=True)
    except RuntimeError as e:
        if "API key rejected" not in str(e): raise
        sync(force=True)
        print(f"RUNWAY_V51_PAUSED: Companies House refused the key ({e}). Everything so far is saved; wait an hour, "
              "then start the next run with this run's output attached.", flush=True)
