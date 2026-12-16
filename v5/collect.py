# Runway v5, phase 2: collect never-seen companies for every status, up to 3 filings each, with the phase 1 inputs.
# Runs on Kaggle in 12-hour sessions (each session's output attached to the next), after v4's functions are defined:
#   STAGE = "v5"; exec(runway_v4.py); exec(v5/phase1_inputs.py); exec(v5/collect.py)   (key: Kaggle secret CH_API_KEY)
# Rules are in v5/PREREGISTRATION_v5.md. Output per sector: v5_records_<sector>.jsonl (one line per company, with its
# observations) and v5_people_<sector>.jsonl (directors and charges), plus v5_sample_<sector>.json (strata and shares drawn).
import hashlib, random
GH = globals().get("GH", "https://raw.githubusercontent.com/LourencoWang/runway/main/")
# every company any earlier version sampled: tech from v2.1/v3/v4 (list in the repo), the other sectors from v4's records here
SEEN = set(requests.get(GH + "v5/seen_tech.txt", timeout=120).text.split()) | set(V1_NUMBERS)
for p in glob.glob(f"{ROOT}/records_*.jsonl"): SEEN |= {r.get("company_number") for r in jsonl(p)}
assert len(SEEN) > 90000, f"seen list too short ({len(SEEN)}): attach v4 run 3's output and add v5/seen_tech.txt"
def is_test(num): return int(hashlib.sha256(num.encode()).hexdigest(), 16) % 5 == 0
PER_STRATUM = globals().get("PER_STRATUM", 4000)
# Amendment 4 (16 Dec 2026): a separate tech test set first: tech companies incorporated 2020 to 2022, a range no version of
# Runway ever sampled. Every one is a test company (never trained on). The run stops once it is collected, so the tech
# result can be worked out before the rest of collection carries on (it carries on once results_v5_tech_young.json exists).
YOUNG = "tech_young"
YOUNG_PER = {"insolvent": 2000, "dissolved": 1000, "active": 1500}
V5_SECTORS = globals().get("V5_SECTORS", [YOUNG, "tech", "info_comm", "wholesale_retail", "construction", "professional"])
class YoungDone(Exception): pass
OBS_FROM, OBS_TO, OUTCOME_END = dt.date(2014, 1, 1), dt.date(2025, 11, 30), dt.date(2026, 11, 30)

def young_universe():
    path = f"{ROOT}/universe_{YOUNG}.csv"
    if os.path.exists(path): return pd.read_csv(path, dtype=str)
    rows = []
    for sic in SECTORS["tech"]:
        for y in (2020, 2021, 2022):
            for it in search_range(sic, f"{y}-01-01", f"{y}-12-31"):
                rows.append({"company_number": it.get("company_number"), "status": it.get("company_status"),
                             "sic": ",".join(it.get("sic_codes") or []), "name": it.get("company_name", "")})
    u = pd.DataFrame(rows, columns=["company_number", "status", "sic", "name"]).drop_duplicates("company_number")
    u = u[u["sic"].map(sector_of) == "tech"]; u = u[~u["company_number"].isin(V1_NUMBERS)]
    u.to_csv(path, index=False); sync(force=True); log(f"universe {YOUNG}: {len(u):,} companies"); return u

def v5_sample(sec):
    path = f"{ROOT}/v5_sample_{sec}.json"
    if os.path.exists(path): return json.load(open(path))
    u = young_universe() if sec == YOUNG else build_universe(sec)   # v4's file where present; on Kaggle tech is rebuilt from the advanced search
    u = u[~u["company_number"].isin(SEEN)]
    strata = {"insolvent": u[u["status"].isin(INSOLVENT_STATUSES)], "dissolved": u[u["status"] == "dissolved"], "active": u[u["status"] == "active"]}
    rng = random.Random(5); pick, shares = [], {}
    for name, g in strata.items():
        nums = sorted(g["company_number"]); rng.shuffle(nums); take = nums[:YOUNG_PER[name] if sec == YOUNG else PER_STRATUM]
        pick += [(n, name) for n in take]; shares[name] = {"universe": len(nums), "drawn": len(take)}
    out = {"sector": sec, "shares": shares, "companies": pick}
    json.dump(out, open(path, "w")); sync(force=True)
    log(f"v5 sample {sec}: " + json.dumps(shares)); return out

def v5_process(num, sec, stratum):
    prof = api_get(f"/company/{num}")
    if not prof: return {"company_number": num, "drop": "no profile"}
    created = D(prof.get("date_of_creation")); status = prof.get("company_status", "")
    young = sec == YOUNG
    rec = {"company_number": num, "sector": "tech" if young else sec, "stratum": stratum, "test": True if young else is_test(num),
           "young_tech_test": young, "status": status, "name": prof.get("company_name", ""),
           "created": created.isoformat() if created else None, "sics": prof.get("sic_codes") or [],
           "date_of_cessation": prof.get("date_of_cessation"), "fail_date": None, "case_type": None, "obs": []}
    if prof.get("has_insolvency_history"):
        fd, ct = insolvency_start(num); rec["fail_date"] = fd.isoformat() if fd else None; rec["case_type"] = ct
    filings = all_filings(num); accts, aa01 = accounts_list(filings)
    rec["sh01_dates"] = sorted(str(f["date"])[:10] for f in filings if f.get("type") == "SH01" and f.get("date"))
    fail = D(rec["fail_date"]) if rec["case_type"] in FAIL_CASE_TYPES else None
    elig = [a for a in accts if OBS_FROM <= a["filed"] <= OBS_TO and (fail is None or a["filed"] < fail)
            and a["filed"] + dt.timedelta(days=366) <= OUTCOME_END]
    if not elig: rec["drop"] = "no eligible accounts"; return rec
    r = random.Random(f"v5-{num}"); chosen = []
    if fail is not None: chosen.append(elig[-1]); elig = elig[:-1]
    r.shuffle(elig); chosen += elig[:3 - len(chosen)]
    for a in sorted(chosen, key=lambda x: x["filed"]):
        o = observe(num, a, accts, filings, created, aa01)
        if o.get("drop"): rec["obs"].append({"made_up": a["made_up"].isoformat(), "filed": a["filed"].isoformat(), "drop": o["drop"]}); continue
        o["label12"] = int(fail is not None and (fail - a["filed"]).days <= 366)
        o["label24"] = int(fail is not None and (fail - a["filed"]).days <= 731) if a["filed"] + dt.timedelta(days=731) <= OUTCOME_END else None
        o.update({k: v for k, v in extra_for({"company_number": num, "made_up": a["made_up"].isoformat(), "filed": a["filed"].isoformat()}).items()
                  if k not in ("company_number", "made_up", "filed")})
        rec["obs"].append(o)
    if not any(not o.get("drop") for o in rec["obs"]): rec["drop"] = "no readable accounts"
    return rec

def v5_collect():
    for sec in V5_SECTORS:
        s = v5_sample(sec)
        strat = {n: k for n, k in s["companies"]}
        run_batch([n for n, _ in s["companies"]], lambda n: v5_process(n, sec, strat[n]), f"{ROOT}/v5_records_{sec}.jsonl", f"v5 {sec} companies")
        kept = [r["company_number"] for r in jsonl(f"{ROOT}/v5_records_{sec}.jsonl") if not r.get("drop")]
        run_batch(kept, people, f"{ROOT}/v5_people_{sec}.jsonl", f"v5 {sec} directors and charges")
        recs = [r for r in jsonl(f"{ROOT}/v5_records_{sec}.jsonl") if not r.get("drop")]
        obs = [o for r in recs for o in r["obs"] if not o.get("drop")]
        summary = {"sector": sec, "companies": len(recs), "test_companies": sum(r["test"] for r in recs), "observations": len(obs),
                   "failed_12m": sum(o["label12"] for o in obs), "live_calls": stats["calls"]}
        print("RUNWAY_V5_COLLECT:" + json.dumps(summary), flush=True)
        if sec == YOUNG and not os.path.exists(f"{ROOT}/results_v5_tech_young.json"): sync(force=True); raise YoungDone()

try:
    v5_collect(); print("RUNWAY_V5_DONE", flush=True)
except YoungDone:
    print("RUNWAY_V5_YOUNG_TECH_DONE: the young tech test set is collected and saved. Next: the early tech result (v5/train.py with "
          "V5_EARLY_TECH = True), then start collection again to finish the other sectors.", flush=True)
except OutOfTime as e:
    print(f"RUNWAY_V5_PAUSED: {e}. Everything so far is saved; start the next run with this run's output attached.", flush=True)
except RuntimeError as e:
    # 16 Dec 2026: Companies House refused the key for a while after ~61,000 calls; the run crashed and Kaggle kept none
    # of its output. A refused key now ends the run cleanly like the time limit, so the work so far is kept.
    if "API key rejected" not in str(e): raise
    sync(force=True)
    print(f"RUNWAY_V5_PAUSED: Companies House refused the key ({e}). Everything so far is saved; wait an hour, "
          "then start the next run with this run's output attached.", flush=True)
