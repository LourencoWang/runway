"""Dry run of v7/search.py on made-up companies (the files tests/test_v5_dryrun.py builds), plus the leak test on the new clues:
filings dated after the accounts must not change a single clue. Run from the repo root: python3 tests/test_v7_dryrun.py"""
import os, sys, json, random, re
s = open("tests/test_v5_dryrun.py").read().replace("os.path.dirname(__file__)", "'tests'"); exec(s[:s.index("# ---- run the real scripts, unchanged")])
import datetime as dt
g = {"STAGE": "export", "__name__": "__main__", "REPO_DIR": REPO, "HOURS": float(os.environ.get("HOURS", .06))}
for f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/cues.py"): exec(open(f"{REPO}/{f}").read(), g)
sys.modules["__main__"]._spread = g["_spread"]; sys.modules["__main__"]._company, sys.modules["__main__"]._open = g["_company"], g["_open"]   # so the worker processes can find them
# new companies in v7's shape, some locked
with open(f"{ROOT}/v7_records.jsonl", "w") as fh, open(f"{ROOT}/v7_people.jsonl", "w") as fp:
    for i in range(900):
        r, p = company(newnum(), rng.choice(SECTORS), "v5"); r.update(cohort=rng.choice(["old", "mid", "new"]), test=False, stratum=r["stratum"] if r["stratum"] else "active")
        r["locked"] = int(hashlib.sha256(("v7-lock|" + r["company_number"]).encode()).hexdigest(), 16) % 10 < 3; fh.write(json.dumps(r) + "\n"); p["apps_fetched"] = True; p["officers"][0]["apps"] = [{"company_number": x, "on": "2012-01-01", "off": None} for x in rng.sample(sorted(nums), 3)]; fp.write(json.dumps(p) + "\n")
for sec in SECTORS:
    for co in ("old", "mid", "new"): json.dump({k: {"universe": 5000, "list": []} for k in ("insolvent", "dissolved", "active")}, open(f"{ROOT}/v7_cell_{sec}_{co}.json", "w"))
# made-up downloads for every company: a filing history that goes on after the accounts, and a small electronic document
db = g["_db"]; D = g["D"]; rr = random.Random(3)
def doc(o):
    d1, d0 = o["made_up"], (D(o["made_up"]) - dt.timedelta(days=365)).isoformat(); f = lambda n, c, v: "" if v is None else f'<ix:nonFraction name="core:{n}" contextRef="{c}" unitRef="GBP" decimals="0" {"sign=" + chr(34) + "-" + chr(34) if v < 0 else ""}>{abs(v):.0f}</ix:nonFraction>'
    ctx = "".join(f'<xbrli:context id="{c}"><xbrli:period><xbrli:instant>{x}</xbrli:instant></xbrli:period></xbrli:context>' for c, x in (("a", d1), ("b", d0)))
    b = "".join(f(n, "a", o.get(k)) + f(n, "b", None if o.get(k) is None else o[k] * .9) for n, k in (("FixedAssets", "fixed"), ("CurrentAssets", "current"), ("CashBankOnHand", "cash"), ("Debtors", "debtors"), ("CreditorsDueWithinOneYear", "cl"), ("CreditorsDueAfterOneYear", "cd"), ("Equity", "equity"), ("OtherCreditors", "cl")))
    return f'<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:core="x"><body>{ctx}{b}<p>{"The directors note a material uncertainty and time to pay with HMRC." if (o.get("equity") or 0) < 0 else "Approved by the board on 1 March 2020"}</p></body></html>'.encode()
key = lambda u, p=None, a=None: u + "?" + json.dumps(p or {}, sort_keys=True) + str(a)
def save(num, obs, late=0):
    items = []
    for j, o in enumerate(obs):
        m = f"https://doc.test/{num}/{j}"; items.append({"category": "accounts", "type": "AA", "date": o["filed"], "description": "accounts-with-accounts-type-micro-entity", "description_values": {"made_up_date": o["made_up"]}, "links": {"document_metadata": m}})
        db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (key(m), json.dumps({"resources": {"application/xhtml+xml": {}}, "links": {"document": m + "/content"}}).encode())); db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (key(m + "/content", None, "application/xhtml+xml"), doc(o)))
        for t in ("TM01", "AD01", "CS01", "MR01"): items.append({"category": "x", "type": t, "date": (D(o["filed"]) - dt.timedelta(days=rr.randrange(5, 900))).isoformat(), "description_values": {}})
    db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (key(g["API"] + f"/company/{num}/filing-history", {"items_per_page": 100, "start_index": 0}), json.dumps({"items": items, "total_count": len(items)}).encode())); return items
import glob
keep = None
for p in glob.glob(f"{ROOT}/v5_records_*.jsonl") + [f"{ROOT}/v7_records.jsonl"]:
    for l in open(p):
        r = json.loads(l); o = [x for x in r.get("obs", []) if x.get("filed")]
        if o: it = save(r["company_number"], o); keep = keep or (r, o, it)
for p in glob.glob(f"{ROOT}/records_*.jsonl"):
    for l in open(p):
        r = json.loads(l)
        if r.get("filed"): save(r["company_number"], [r])
db.commit()
bad = []
def check(c, w): print(("ok   " if c else "FAIL ") + w, flush=True); bad.append(w) if not c else None
r, o, it = keep; a = min(o, key=lambda x: x["filed"]); one = lambda items: g["cue_row"](r["company_number"], a["made_up"], a["filed"], items, doc(a), D(r["created"]))
after = [{"category": "gazette", "type": t, "date": (D(a["filed"]) + dt.timedelta(days=k)).isoformat(), "description_values": {}} for k, t in ((1, "GAZ1"), (30, "TM01"), (60, "LIQ03"), (90, "600"), (5, "AD01"))]
A, B = one(it), one(it + after + [{"category": "insolvency", "type": "600", "date": a["filed"], "description_values": {}}])
check(A is not None and len(A) > 120 and json.dumps(A, default=str) == json.dumps(B, default=str), f"filings made after the accounts change none of the {len(A or {})} clues")
import pandas as pd
gzf = f"{ROOT}/gz_test.jsonl"; open(gzf, "w").write("".join(json.dumps(x) + "\n" for x in ({"company_number": "11111111", "published": "2018-01-01"}, {"company_number": "22222222", "published": "2021-01-01"})))
dz = g["director_cues"](pd.DataFrame({"company_number": ["1", "1", "2"], "filed": ["2019-06-01", "2017-06-01", "2019-06-01"]}), {"1": {"apps_fetched": True, "officers": [{"on": "2010-01-01", "off": None, "apps": [{"company_number": "11111111", "on": "2011-01-01"}, {"company_number": "22222222", "on": "2011-01-01"}, {"company_number": "33333333", "on": "2020-01-01"}]}]}}, gzf)
check(list(dz["n_failed_before"].fillna(-1)) == [1, 0, -1] and list(dz["n_sisters"].fillna(-1)) == [2, 2, -1], "a director's other company counts as failed only from its first notice, and only once they had joined it")
exec(open(f"{REPO}/v7/search.py").read(), g); R = g["R7"]
lock = {json.loads(l)["company_number"] for l in open(f"{ROOT}/v7_records.jsonl") if json.loads(l)["locked"]}
check(lock and not lock & set(g["d"]["company_number"]), f"none of the {len(lock)} locked companies is ever used"); check(abs(R["leak_checks"]["shuffled_answers"] - .5) < .06, "shuffled answers score about 0.5"); check(R["clue_cover"]["v5"] > .9, "clues are read from the saved downloads")
check(R["result"]["now"] >= R["result"]["live_recipe"] - .01, "the search does not end up worse than where it started"); check(os.path.exists(f"{ROOT}/v7_state.json") and os.path.exists(f"{ROOT}/v7_model.pkl"), "state and model saved")
# ---- lenders and the live score
ref = [("quick cash", str(i), "2015-01-01", int(i < 30)) for i in range(40)] + [("big bank", "b%d" % i, "2015-01-01", int(i < 2)) for i in range(40)] + [("late lender", "c%d" % i, "2018-12-01", 1) for i in range(40)]
pz = lambda n: {"charges": [{"created_on": "2014-01-01", "entitled": [n]}]}
lz = g["lender_cues"](pd.DataFrame({"company_number": ["x", "y", "z", "w"], "filed": ["2019-01-01"] * 4}), {"x": pz("Quick Cash Ltd"), "y": pz("Big Bank PLC"), "z": pz("Late Lender Limited"), "w": {"charges": [{"created_on": "2018-12-28", "entitled": ["Quick Cash Ltd"]}]}}, ref)["l_record"].tolist()
check(lz[0] > 1.4 > 1 > lz[1] and lz[2] == 1 and lz[3] != lz[3], f"a lender's record uses only outcomes known a year earlier, and only charges already public ({[round(v, 2) for v in lz]})")
ar = lambda day, extra=[]: g["after_row"](a["made_up"], a["filed"], day, [f for f in it if f["date"] <= a["filed"]] + after + extra, D(r["created"]))
d40 = (D(a["filed"]) + dt.timedelta(days=40)).isoformat(); u, v = ar(d40), ar(d40, [{"category": "officers", "type": "TM01", "date": (D(d40) + dt.timedelta(days=1)).isoformat(), "description_values": {}}, {"category": "insolvency", "type": "600", "date": d40, "description_values": {}}])
check(u == v and u["s_director_left"] == 1 and u["s_strike_off"] == 1, "the live clues see what was filed by that day and nothing later, and never insolvency filings")
newer = [{"category": "accounts", "type": "AA", "date": d40, "description": "x", "description_values": {"made_up_date": (D(a["made_up"]) + dt.timedelta(days=365)).isoformat()}, "links": {"document_metadata": "m"}}]
check(ar(d40, newer) is None, "no live row once newer accounts are in")
# ---- failures spreading
psc = lambda t, n, day: {"type": t, "date": day, "description_values": {"psc_name": n}}
ow = [psc("PSC02", "Alpha Holdings Limited", "2017-01-01"), psc("PSC02", "Beta Group Ltd", "2018-01-01"), psc("PSC07", "Alpha Holdings Limited", "2019-01-01"), psc("PSC02", "Gamma Parent Ltd", "2021-01-01"), psc("PSC01", "Mr A Person", "2017-01-01")]
check(set(g["owners"](ow, "2018-06-01")) == {"alpha holdings", "beta group"} and set(g["owners"](ow, "2020-01-01")) == {"beta group"}, "a corporate owner counts from its filing until its removal, and people don't count")
import tempfile
tg = tempfile.mktemp(); open(tg, "w").write("".join(json.dumps({"company_number": n, "code": c, "published": x, "title": t}) + "\n" for n, c, x, t in (("77", "2441", a["filed"], "BETA GROUP LIMITED"), ("78", "2450", "2012-01-01", "ALPHA HOLDINGS LIMITED"), ("79", "2441", (D(a["filed"]) - dt.timedelta(days=1)).isoformat(), "Delta Parent (UK) Limited"))))
old_sp = dict(g["_SP"]); g["spread_setup"](tg); g["_SP"]["code"]["Z1"] = "99"; g["_SP"]["size"]["99"] = 1000; g["_SP"]["days"]["99"] = sorted((D(a["filed"]) - dt.timedelta(days=k)).isoformat() for k in (0, 1, 100, 400, 900))
sv = g["_get"]
def sp(name): g["_get"] = lambda u, p=None, *z: {"items": [psc("PSC02", name, a["filed"])], "total_count": 1}; return g["_spread"](("Z1", [(a["made_up"], a["filed"])]))[0]
q1, q2, q3 = sp("Beta Group Ltd"), sp("Alpha Holdings Limited"), sp("Delta Parent (UK) Limited"); g["_get"] = sv; g["_SP"].clear(); g["_SP"].update(old_sp)
check((q1["p_owner_failed"], q2["p_owner_failed"], q3["p_owner_failed"]) == (0, 0, 1), "an owner's failure counts only if published before the accounts were filed, and a petition alone isn't one")
check(q1["p_code_rate"] == 2.0 and abs(q1["p_code_trend"] - 7 / 6) < 1e-9, f"the activity's failures count only the year before the filing day ({q1['p_code_rate']}, {round(q1['p_code_trend'], 3)})")
sys.modules["__main__"]._after = g["_after"]; g["_src7"] = lambda p: open(f"{REPO}/{p}").read(); g["R7"].clear(); g.pop("d")
g3 = {"STAGE": "export", "__name__": "__main__", "REPO_DIR": REPO, "HOURS": 1, "_src7": g["_src7"]}
for f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/cues.py"): exec(open(f"{REPO}/{f}").read(), g3)
m_ = sys.modules["__main__"]; m_._spread = g3["_spread"]; m_._company, m_._open, m_._after = g3["_company"], g3["_open"], g3["_after"]
exec(open(f"{REPO}/v7/live.py").read(), g3); Q = g3["R7"]; sn = g3["SN"]
check({"score_stuck_on_filing_day", "live_score", "by_days_since_filing", "live_shuffled_answers"} <= set(Q) and abs(Q["live_shuffled_answers"] - .5) < .07 and not lock & set(sn["company_number"]), "the live score is judged on the same days, passes the shuffle check and never sees a locked company")
fdl = {x["company_number"]: x["fail_date"] for x in g3["d"][["company_number", "fail_date"]].to_dict("records") if str(x["fail_date"])[:4].isdigit()}
check(all(dd < fdl[n] for n, dd in zip(sn["company_number"], sn["day"]) if n in fdl) and sn["day"].max() < "2025-11-30", "no live row on or after a failure, or with an unfinished year after it")
# a company that closes, or enters insolvency, 100 days after filing is scored on days 0 and 90 only
def lives(extra):
    g3["_get"], old_ = (lambda u, p=None, *z: {"items": [f for f in it if f["date"] <= a["filed"]] + extra, "total_count": len(it) + 1} if (p or {}).get("start_index", 0) == 0 else None), g3["_get"]
    try: return [x.get("s_days", x) for x in g3["_after"]((r["company_number"], r["created"], [(a["made_up"], a["filed"])], "2030-01-01", ()))]
    finally: g3["_get"] = old_
ev = lambda t, c: [{"type": t, "category": c, "date": (D(a["filed"]) + dt.timedelta(days=100)).isoformat(), "description_values": {}}]
Lv = [lives([]), lives(ev("GAZ2", "gazette")), lives(ev("600", "insolvency"))]
check(len(Lv[0]) == 8 and Lv[1] == Lv[2] == [0, 90], f"a company that has closed or is already insolvent is no longer scored ({Lv})")
g["d"], g["BASE"], g["fit_lgb"] = g3["d"], g3["BASE"], g3["fit_lgb"]
# ---- the exam, on the made-up locked companies, with stand-ins for the website's models
import pickle
base = {"models": [g["fit_lgb"](g["np"].arange(len(g["d"])), g["BASE"], g["BASEP"], 1)], "cols": g["BASE"]}
for f in ("model_v5.pkl", "model_v51.pkl", "model_v5_tech.pkl"): pickle.dump(base, open(f"{ROOT}/{f}", "wb"))
g2 = {"STAGE": "export", "__name__": "__main__", "REPO_DIR": REPO}
for f in ("v4/runway_v4.py", "v5/phase1_inputs.py", "v7/cues.py"): exec(open(f"{REPO}/{f}").read(), g2)
sys.modules["__main__"]._spread = g2["_spread"]; sys.modules["__main__"]._company, sys.modules["__main__"]._open, sys.modules["__main__"]._after = g2["_company"], g2["_open"], g2["_after"]
exec(open(f"{REPO}/v7/final.py").read(), g2); o = g2["out"]
check(set(g2["L"]["company_number"]) <= lock and o["all"]["study_mix"]["failed"] > 5 and set(o["passes"]) <= set(SECTORS), "the exam uses only locked companies and reports every sector")
check({"all", "by_days_since_filing", "passes"} <= set(o.get("live_score", {})) and set(g2["LS"]["company_number"]) <= lock, "the exam also scores the live score, on locked companies only")
check(all(len(v) == 10 for v in o["failure_rate_by_step"].values()), "the exam reports the real failure rate at each step of the score")
try: exec(open(f"{REPO}/v7/final.py").read(), g2); check(False, "the exam can't be taken twice")
except AssertionError as e: check("has been taken" in str(e), "the exam can't be taken twice")
print("PASS" if not bad else "FAIL"); sys.exit(bool(bad))
