"""Dry run of v5 training and export on made-up companies, so the real run is one press of a button.

Builds files in exactly the shape the Kaggle collection writes (v5_records_<sector>.jsonl, v5_people, v5_sample) and v4's
(records_*.jsonl, people_*.jsonl), plus phase 1 inputs and Gazette petitions, then runs v5/train.py and v5/export_site.py
unchanged. No real company, no API call. Checks: the test companies never reach a model before the end, v4's own test
companies are never used, every pre-registered outcome is reported, the shipping rule is applied, and the exported trees
score exactly as LightGBM does. Run from the repo root: python3 tests/test_v5_dryrun.py  (needs lightgbm, scikit-learn)
"""
import os, sys, json, random, tempfile, hashlib, datetime as dt, math
REPO = os.path.abspath(os.path.dirname(__file__) + "/..")
ROOT = tempfile.mkdtemp(prefix="v5dry_"); os.environ["RUNWAY_ROOT"] = ROOT; os.environ["CH_API_KEY"] = ""
os.makedirs(f"{ROOT}/v5", exist_ok=True)
SECTORS = ["tech", "info_comm", "wholesale_retail", "construction", "professional"]
rng = random.Random(11)
def is_test(num): return int(hashlib.sha256(num.encode()).hexdigest(), 16) % 5 == 0
def day(lo, hi): return lo + dt.timedelta(days=rng.randrange((hi - lo).days))

def company(num, sec, source):
    """One made-up company: a hidden 'health' drives its figures, its filing record and whether it fails."""
    health = rng.gauss(0, 1); created = day(dt.date(2008, 1, 1), dt.date(2016, 1, 1))
    def obs(filed):
        made_up = filed - dt.timedelta(days=rng.randrange(150, 330))
        ta = math.exp(rng.gauss(12, 1.2)); eq = ta * (0.3 + 0.25 * health + rng.gauss(0, 0.2))
        cur = ta * rng.uniform(0.4, 0.9); cl = max(ta - eq, ta * 0.05) * rng.uniform(0.6, 1.0); cash = cur * rng.uniform(0.05, 0.6)
        late = max(0, int(rng.gauss(-10 - 25 * health, 20)))
        p = 1 / (1 + math.exp(-(-3.2 - 1.6 * health + rng.gauss(0, 0.5))))
        fail = rng.random() < p
        o = {"made_up": made_up.isoformat(), "filed": filed.isoformat(), "kind": rng.choice(["micro", "small", "full"]),
             "age": (made_up - created).days / 365.25, "drop": None,
             "fixed": ta - cur, "current": cur, "stocks": None, "debtors": cur - cash, "cash": cash, "cl": cl, "cd": max(ta - eq - cl, 0), "prov": None,
             "equity": eq, "reserve": eq - 100, "cash_prior": cash * rng.uniform(0.6, 1.5), "raised": None, "balanced_as_read": 1, "plugged": None,
             "days_late": late, "prev_days_late": max(0, late + rng.randrange(-20, 20)), "sh01_24m": rng.randrange(0, 2), "mr01_24m": int(rng.random() < 0.1),
             "tm01_24m": rng.randrange(0, 2), "conf_late_24m": int(late > 20), "aud_24m": 0, "ad01_24m": int(rng.random() < 0.2), "gaz1_24m": int(late > 60),
             "ds_withdrawn_24m": 0,
             # phase 1 inputs
             "d_equity_ta": 0.1 * health + rng.gauss(0, 0.1), "g_ta": rng.gauss(0.05, 0.3), "g_current": rng.gauss(0, 0.3), "g_cl": rng.gauss(0, 0.3),
             "g_debtors": rng.gauss(0, 0.3), "employees": rng.randrange(1, 60), "g_emp": rng.gauss(0, 0.3), "tax_ta": abs(rng.gauss(0.05 - 0.02 * health, 0.03)),
             "tax_cl": abs(rng.gauss(0.1, 0.05)), "g_tax": rng.gauss(0, 0.4), "dirloan_ta": abs(rng.gauss(0, 0.05)), "turnover_ta": abs(rng.gauss(1.5, 0.5)),
             "margin": rng.gauss(0.05 + 0.03 * health, 0.05), "roa": rng.gauss(0.05 + 0.04 * health, 0.05), "gc_heading": int(health < -2 and rng.random() < 0.5),
             "gc_mu": int(health < -1.8), "delay_days": (filed - made_up).days, "delay_prev": float((filed - made_up).days + rng.randrange(-30, 30)),
             "delay_trend": float(rng.randrange(-30, 30)), "period_m": 12.0, "period_odd": 0, "kind_down": 0, "n_prev_accts": rng.randrange(0, 8), "aa01_24m": 0}
        return o, fail, filed
    lo, hi = (dt.date(2014, 1, 1), dt.date(2025, 11, 30)) if source == "v5" else (dt.date(2012, 1, 1), dt.date(2024, 12, 31))
    rows = [obs(day(lo, hi)) for _ in range(rng.choice([1, 2, 3]) if source == "v5" else 1)]
    fail_date = None
    failed_rows = [r for r in rows if r[1]]
    if failed_rows:
        last = max(failed_rows, key=lambda r: r[2]); fail_date = last[2] + dt.timedelta(days=rng.randrange(30, 340))
        rows = [r for r in rows if r[2] < fail_date]
    rec = {"company_number": num, "sector": sec, "name": f"MADE UP {num} LTD", "created": created.isoformat(),
           "status": "liquidation" if fail_date else rng.choice(["active", "dissolved"]), "fail_date": fail_date.isoformat() if fail_date else None,
           "case_type": "creditors-voluntary-liquidation" if fail_date else None, "sh01_dates": [day(created, dt.date(2025, 1, 1)).isoformat()] if rng.random() < 0.4 else []}
    people = {"company_number": num, "officers": [{"on": created.isoformat(), "off": None, "apps": []} for _ in range(rng.randrange(1, 4))], "charges": []}
    labels = [int(fail_date is not None and (fail_date - f).days <= 366) for _, _, f in rows]
    if source == "v5":
        rec.update({"stratum": "insolvent" if fail_date else rec["status"], "test": is_test(num), "date_of_cessation": None, "obs": []})
        for (o, _, f), lab in zip(rows, labels):
            o["label12"] = lab; o["label24"] = int(fail_date is not None and (fail_date - f).days <= 731) if f <= dt.date(2024, 11, 30) else None
            rec["obs"].append(o)
        if not rec["obs"]: rec["drop"] = "no eligible accounts"
        return rec, people
    o, _, f = rows[0] if rows else (None, None, None)
    if o is None: return {**rec, "drop": "no eligible accounts"}, people
    rec.update({k: v for k, v in o.items() if not k.startswith(("d_", "g_")) and k not in ("employees", "tax_ta", "tax_cl", "dirloan_ta", "turnover_ta", "margin", "roa",
                "gc_heading", "gc_mu", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m")})
    rec["label"] = labels[0]
    p1 = {k: o[k] for k in o if k.startswith(("d_", "g_")) or k in ("employees", "tax_ta", "tax_cl", "dirloan_ta", "turnover_ta", "margin", "roa",
          "gc_heading", "gc_mu", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m")}
    return rec, people, p1

# ---- write the files
import pandas as pd
nums = set(); p1rows = []; v4_test_nums = []
def newnum():
    while True:
        n = f"{rng.randrange(10**7, 10**8):08d}"
        if n not in nums: nums.add(n); return n
for sec in SECTORS:
    v5r, v5p, shares = [], [], {"insolvent": {"universe": 9000, "drawn": 0}, "dissolved": {"universe": 40000, "drawn": 0}, "active": {"universe": 60000, "drawn": 0}}
    for _ in range(700):
        r, p = company(newnum(), sec, "v5"); v5r.append(r); v5p.append(p); shares[r["stratum"]]["drawn"] += 1
    with open(f"{ROOT}/v5_records_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(r) + "\n" for r in v5r)
    with open(f"{ROOT}/v5_people_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(p) + "\n" for p in v5p)
    json.dump({"sector": sec, "shares": shares, "companies": [[r["company_number"], r["stratum"]] for r in v5r]}, open(f"{ROOT}/v5_sample_{sec}.json", "w"))
    v4r, v4p = [], []
    for _ in range(500):
        out = company(newnum(), sec, "v4"); r, p = out[0], out[1]; v4r.append(r); v4p.append(p)
        if len(out) == 3: p1rows.append({"company_number": r["company_number"], "made_up": r["made_up"], "filed": r["filed"], **out[2]})
        if r.get("filed", "") > "2023-12-31": v4_test_nums.append(r["company_number"])
    with open(f"{ROOT}/records_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(r) + "\n" for r in v4r)
    with open(f"{ROOT}/people_{sec}.jsonl", "w") as fh: fh.writelines(json.dumps(p) + "\n" for p in v4p)
# amendment 4: the fresh tech test set (tech companies incorporated 2020 to 2022), all test, never trained on
yr, yp = [], []
for _ in range(600):
    r, p = company(newnum(), "tech", "v5")
    r["created"] = day(dt.date(2020, 1, 1), dt.date(2022, 12, 31)).isoformat(); r["test"] = True; r["young_tech_test"] = True
    r["obs"] = [o for o in r["obs"] if o["filed"] > r["created"]]
    if not r["obs"]: r["drop"] = "no eligible accounts"
    yr.append(r); yp.append(p)
young_nums = {r["company_number"] for r in yr if not r.get("drop")}
with open(f"{ROOT}/v5_records_tech_young.jsonl", "w") as fh: fh.writelines(json.dumps(r) + "\n" for r in yr)
with open(f"{ROOT}/v5_people_tech_young.jsonl", "w") as fh: fh.writelines(json.dumps(p) + "\n" for p in yp)
pd.DataFrame(p1rows).to_pickle(f"{ROOT}/v5/phase1_features.pkl")
gz = [{"company_number": n, "code": "2450", "published": day(dt.date(2016, 1, 1), dt.date(2025, 11, 1)).isoformat()} for n in rng.sample(sorted(nums), 300)]
with open(f"{ROOT}/v5/gazette.jsonl", "w") as fh: fh.writelines(json.dumps(g) + "\n" for g in gz)

# ---- run the real scripts, unchanged
g = {"STAGE": "export", "__name__": "v5dry"}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g)
exec(open(f"{REPO}/v5/train.py").read(), g)
R = json.load(open(f"{ROOT}/results_v5.json"))
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond: bad.append(what)
feat = pd.read_pickle(f"{ROOT}/v5_features.pkl")
check("stopped" not in R, "training ran (enough made-up failures)")
check(not (set(feat.loc[feat["source"] == "v4", "company_number"]) & set(v4_test_nums)), "v4's own test companies (filed 2024-25) never used")
check(set(feat.loc[feat["test"] & ~feat["young"], "company_number"]) == {n for n in feat.loc[(feat["source"] == "v5") & ~feat["young"], "company_number"] if is_test(n)}, "test set is exactly the SHA-256 rule")
check(set(feat.loc[feat["young"], "company_number"]) <= young_nums and feat.loc[feat["young"], "test"].all(), "fresh tech companies are all test companies")
check(R["rows"]["test"]["rows"] == int((feat["test"] & ~feat["young"]).sum()), "the final run never scores the fresh tech set")
check(set(R["rows"]) == {"fit_to_2022", "check_2023", "test"} and R["rows"]["test"]["rows"] > 0, "rows reported for fit, check and test")
check(set(R["test_primary"]) == set(SECTORS) | {"pooled"}, "primary outcome for every sector and pooled")
for s, v in R["test_primary"].items():
    check(len(v["auc_v5"]) == 3 and v["auc_v5"][1] <= v["auc_v5"][2] and len(v["diff_v5_minus_v4"]) == 3, f"{s}: AUC with a 95% interval and the paired difference")
check(all(set(v) >= {"auc_v5_reweighted_to_universe", "failures_caught_in_riskiest_10pct", "calibration_deciles_v5", "auc_struck_off_vs_failures", "auc_24m_outcome"}
          for v in R["test_secondary"].values()), "every secondary outcome reported")
rule = {s: v["auc_v5"][1] > 0.60 and v["auc_v5"][0] >= v["auc_v4_baseline"][0] for s, v in R["test_primary"].items() if s not in ("pooled", "tech")}   # amendment 6: tech is decided by its early fit
check(R["ship_by_version"]["without_bank_rate"] == rule and sorted(R["ship_sectors"]) == sorted(s for s, ok in R["ship_by_version"][R["chosen_variant"]].items() if ok), "shipping rule applied as written")
check(R["test_primary"]["pooled"]["auc_v5"][0] > 0.65, "the model learns the made-up signal (pooled test AUC > 0.65)")
check(R["not_reread"] == ["tech_young"] + [s for s in SECTORS] + ["v4"], "reports which data was not re-read (all of it, in the dry run)")
import pickle
M = pickle.load(open(f"{ROOT}/model_v5.pkl", "rb"))
has_br = {"bank_rate", "bank_rate_chg"} <= set(M["cols"])
check(len(M["models"]) == 3 and has_br == (R["chosen_variant"] == "with_bank_rate") and "petition_24m" in M["cols"], f"3 seeds, phase 1 inputs in, Bank Rate only in the Bank Rate version ({R['chosen_variant']})")
# amendment 3: both versions and the extra comparison are reported, and the choice follows the written rule
for s, v in R["test_primary"].items():
    check(all(len(v[k]) == 3 for k in ("auc_v5_bank_rate", "auc_v4_no_bank_rate", "diff_v5_minus_v4_no_bank_rate", "diff_v5_bank_rate_minus_v4_no_bank_rate")), f"{s}: Bank Rate version and fair comparison reported")
rule_br = {s: v["auc_v5_bank_rate"][1] > 0.60 and v["auc_v5_bank_rate"][0] >= v["auc_v4_baseline"][0] for s, v in R["test_primary"].items() if s not in ("pooled", "tech")}
want = "with_bank_rate" if sum(rule_br.values()) > sum(rule.values()) else "without_bank_rate"
check(R["chosen_variant"] == want and R["ship_by_version"]["with_bank_rate"] == rule_br, "the version is chosen by the written rule (Bank Rate only if it passes in more sectors, tech not counted: amendment 6)")
check("tech" not in R["ship_sectors"] and set(R["amendment_6_version_count"]["sectors_counted"]) == set(SECTORS) - {"tech"}, "amendment 6: the final run never ships tech and counts only the other four sectors")
# ---- export for the website, unchanged script
exec(open(f"{REPO}/v5/export_site.py").read(), g)
S = json.load(open(f"{ROOT}/site_v5.json"))
check(len(S["ensembles"]) == 3 and S["features"] == M["cols"] and set(S["sectors"]) == set(SECTORS), "site file: 3 tree sets, inputs, every sector")
check(S["max_walk_diff"] < 1e-9, f"tree walk equals LightGBM (max diff {S['max_walk_diff']:.1e})")
par = [json.loads(l) for l in open(f"{ROOT}/parity_v5.jsonl")]
check(len(par) > 50 and all("p" in r and "x" in r and len(r["x"]) == len(S["features"]) for r in par), "parity rows for the browser test")
# ---- the browser engine scores the exported model exactly as Python does (three tree sets, contributions)
import subprocess
js = """const fs = require("fs"); const RunwayEngine = require(process.argv[2]);
const M = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const E = RunwayEngine(M, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
let wp = 0, wc = 0, n = 0;
for (const l of fs.readFileSync(process.argv[4], "utf8").trim().split("\\n")) {
  const r = JSON.parse(l), x = r.x.map(v => v === null ? NaN : v);
  wp = Math.max(wp, Math.abs(E.predict(x) - r.p));
  const { phi } = E.contributions(x); phi.forEach((v, j) => { wc = Math.max(wc, Math.abs(v - r.contrib[j])); }); n++;
}
console.log(JSON.stringify({ n, wp, wc }));"""
open(f"{ROOT}/par.js", "w").write(js)
o = json.loads(subprocess.run(["node", f"{ROOT}/par.js", f"{REPO}/model/engine.js", f"{ROOT}/site_v5.json", f"{ROOT}/parity_v5.jsonl"], capture_output=True, text=True, check=True).stdout)
check(o["n"] > 50 and o["wp"] < 1e-9 and o["wc"] < 1e-6, f"browser engine matches Python on {o['n']} test rows (score diff {o['wp']:.1e}, contribution diff {o['wc']:.1e})")
check(all("risk_quarter" in v and v["risk_quarter"] for v in S["sectors"].values()), "driver thresholds exported for every sector")
# ---- amendment 3: force the Bank Rate version (dry run only) and check it exports and scores the same in the browser
g2 = {"STAGE": "export", "__name__": "v5dry", "V5_FORCE_VARIANT": "with_bank_rate"}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g2); exec(open(f"{REPO}/v5/train.py").read(), g2)
R2 = json.load(open(f"{ROOT}/results_v5.json")); M2 = pickle.load(open(f"{ROOT}/model_v5.pkl", "rb"))
check(R2["chosen_variant"] == "with_bank_rate" and {"bank_rate", "bank_rate_chg"} <= set(M2["cols"]) and M2["variant"] == "with_bank_rate", "Bank Rate version: model saved with the Bank Rate inputs")
exec(open(f"{REPO}/v5/export_site.py").read(), g2)
S2 = json.load(open(f"{ROOT}/site_v5.json"))
check(S2["variant"] == "with_bank_rate" and S2["bank_rate"][-1] == ["2025-08-07", 4.0] and S2["features"] == M2["cols"], "Bank Rate version: site file carries the rate table")
for s, v in S2["sectors"].items(): check(v["test"]["auc"] == R2["test_primary"][s]["auc_v5_bank_rate"], f"{s}: site shows the Bank Rate version's test AUC")
o2 = json.loads(subprocess.run(["node", f"{ROOT}/par.js", f"{REPO}/model/engine.js", f"{ROOT}/site_v5.json", f"{ROOT}/parity_v5.jsonl"], capture_output=True, text=True, check=True).stdout)
check(o2["n"] > 50 and o2["wp"] < 1e-9 and o2["wc"] < 1e-6, f"Bank Rate version: browser engine matches Python ({o2['wp']:.1e}, {o2['wc']:.1e})")
js2 = """const RunwayEngine = require(process.argv[2]); const M = JSON.parse(require("fs").readFileSync(process.argv[3], "utf8"));
const E = RunwayEngine(M, new Proxy({}, { get: (t, k) => ({ id: k, label: k, explanation: "", levers: [] }) }));
const f = E.features({ sector: "tech", filed: "2023-06-01", madeUp: "2022-12-31", incorporated: "2015-01-01", fixed: 1000, current: 50000, cash: 20000, credShort: 30000, equity: 21000 });
console.log(JSON.stringify([f.bank_rate, f.bank_rate_chg]));"""
open(f"{ROOT}/br.js", "w").write(js2)
br = json.loads(subprocess.run(["node", f"{ROOT}/br.js", f"{REPO}/model/engine.js", f"{ROOT}/site_v5.json"], capture_output=True, text=True, check=True).stdout)
check(br == [4.5, 3.5], f"Bank Rate version: the page computes Bank Rate as training does ({br})")
# ---- amendment 4: the early tech result, on the fresh tech set only
g3 = {"STAGE": "export", "__name__": "v5dry", "V5_EARLY_TECH": True}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g3); exec(open(f"{REPO}/v5/train.py").read(), g3)
E3 = json.load(open(f"{ROOT}/results_v5_tech_young.json")); M3 = pickle.load(open(f"{ROOT}/model_v5_tech.pkl", "rb"))
er, et = E3["early_rows"], E3["early_tech"]
check(er["fresh_tech_companies"] > 300 and er["fresh_tech_failed"] >= 2, f"early run scores the fresh tech set ({er['fresh_tech_companies']} companies, {er['fresh_tech_failed']} failed)")
fin3 = g3["final"]; check(not (set(fin3["company_number"]) & young_nums) and not fin3["test"].any(), "early run never trains on a test company")
check(all(len(et[k]) == 3 for k in ("auc_v5", "auc_v4_baseline", "auc_v5_bank_rate", "auc_v4_no_bank_rate", "diff_v5_minus_v4", "diff_v5_minus_v4_no_bank_rate")), "early run reports both versions and both baselines with intervals")
ok3 = lambda k: et[k][1] > 0.60 and et[k][0] >= et["auc_v4_baseline"][0]
want3 = "without_bank_rate" if ok3("auc_v5") else "with_bank_rate" if ok3("auc_v5_bank_rate") else None
check(E3["early_tech_ships"] == (want3 or "no: tech keeps v4") and M3["passed"] == (want3 is not None), f"early tech rule applied as written ({E3['early_tech_ships']})")
yv = [json.loads(l) for l in open(f"{ROOT}/young_v4_rows.jsonl")]
check(len(yv) == et["rows"] and yv[0]["features"] == g3["V4_COLS"] and len(yv[0]["x"]) == len(g3["V4_COLS"]), "fresh tech inputs exported in the v4 order for the website model")
check(not os.path.exists(f"{ROOT}/results_v5.json") or json.load(open(f"{ROOT}/results_v5.json")).get("chosen_variant"), "early run leaves the final results alone")
# ---- v5 amendment 5: the early tech result trained on tech rows only
g4 = {"STAGE": "export", "__name__": "v5dry", "V5_EARLY_TECH": True, "V5_SECTORS": ["tech_young", "tech"], "V4_SECTORS": ["tech"]}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g4); exec(open(f"{REPO}/v5/train.py").read(), g4)
E4 = json.load(open(f"{ROOT}/results_v5_tech_young.json"))
check(set(g4["final"]["sector"]) == {"tech"} and set(E4["early_rows"]["train_by_sector"]) == {"tech"}, "amendment 5: early run trains on tech rows only")
check(E4["early_rows"]["fresh_tech_companies"] == er["fresh_tech_companies"], "amendment 5: same fresh tech set scored")
# ---- export the tested tech model for the website (v5/export_tech.py): rows rebuilt, nothing refit
M4 = pickle.load(open(f"{ROOT}/model_v5_tech.pkl", "rb"))
if M4["passed"] and M4["variant"] == "without_bank_rate":
    g6 = {"STAGE": "export", "__name__": "v5dry", "V5_EARLY_TECH": True, "V5_NO_FIT": True, "V5_SECTORS": ["tech_young", "tech"], "V4_SECTORS": ["tech"]}
    mt = os.path.getmtime(f"{ROOT}/model_v5_tech.pkl")
    exec(open(f"{REPO}/v4/runway_v4.py").read(), g6); exec(open(f"{REPO}/v5/train.py").read(), g6)
    check(os.path.getmtime(f"{ROOT}/model_v5_tech.pkl") == mt, "export run does not refit the tested model")
    exec(open(f"{REPO}/v5/export_tech.py").read(), g6)
    ST = json.load(open(f"{ROOT}/site_v5_tech.json")); SL = json.load(open(f"{ROOT}/results_v5_tech_site.json"))
    check(ST["ship_sectors"] == ["tech"] and list(ST["sectors"]) == ["tech"] and ST["features"] == M4["cols"] and len(ST["ensembles"]) == 3, "tech export: one sector, the tested model's inputs, three tree sets")
    check(ST["sectors"]["tech"]["test"]["auc"] == E4["early_tech"]["auc_v5"], "tech export: shows the early tech result")
    check(SL["auc_v5"] == E4["early_tech"]["auc_v5"] and len(SL["auc_v4_as_on_site"]) == 3, "v4 as on the site scored on the same fresh tech companies")
    o6 = json.loads(subprocess.run(["node", f"{ROOT}/par.js", f"{REPO}/model/engine.js", f"{ROOT}/site_v5_tech.json", f"{ROOT}/parity_v5_tech.jsonl"], capture_output=True, text=True, check=True).stdout)
    check(o6["n"] > 20 and o6["wp"] < 1e-9 and o6["wc"] < 1e-6, f"tech export: browser engine matches Python on {o6['n']} fresh tech rows ({o6['wp']:.1e}, {o6['wc']:.1e})")
else: print("note: made-up data did not pass the early tech rule, so the export step is not exercised this run", flush=True)
g5 = {"STAGE": "export", "__name__": "v5dry", "V4_SECTORS": ["tech"]}
exec(open(f"{REPO}/v4/runway_v4.py").read(), g5)
try: exec(open(f"{REPO}/v5/train.py").read(), g5); check(False, "the final run refuses a tech-only setting")
except AssertionError as e: check("every sector" in str(e), "the final run refuses a tech-only setting")
print("PASS" if not bad else "FAIL", flush=True)
sys.exit(1 if bad else 0)
