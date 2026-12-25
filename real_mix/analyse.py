# The one look at the results, as real_mix/PLAN.md says. Usage: python real_mix/analyse.py WORK
import collections, datetime as dt, json, sys
import numpy as np
W = sys.argv[1]; D = dt.date.fromisoformat; F = json.load(open(f"{W}/frame.json")); R = [json.loads(l) for l in open(f"{W}/scored.jsonl")]
def outcome(r):
    if r.get("now") is None: return "lookup failed"
    if "2008-01-01" <= (r["incorporated"] or "") < "2020-01-01": return "formed 2008 to 2019"
    if not r.get("filed"): return "accounts not found"
    if not "2025-09-20" <= r["filed"] <= "2025-12-10": return "filed outside the two months"
    f = D(r["filed"]); ds = [(D(x) - f).days for x in r["notices"]]; real = r["history"] or r["now"] not in ("active", "dissolved")
    if real and any(x <= 0 for x in ds): return "insolvent before filing"
    if real and any(0 < x <= 366 for x in ds): return "insolvent"
    if r["reg_status"] == "gone": return "unknown: insolvency history, no notice" if r["history"] and not ds else "quiet"
    return "going"
def auc(y, s, w):   # weighted, ties count half
    o = np.argsort(s, kind="stable"); y, s, w = y[o], s[o], w[o]; _, k = np.unique(s, return_inverse=True)
    n = np.bincount(k, w * (1 - y)); f = np.bincount(k, w * y); return float((f * (np.cumsum(n) - n / 2)).sum() / (f.sum() * n.sum())) if f.sum() * n.sum() > 0 else float("nan")
looked = collections.Counter(r["stratum"] for r in R)
for r in R: r["y"], r["w"] = outcome(r), F["sizes"][r["stratum"]] / looked[r["stratum"]]
def boot(g, col, n=2000, seed=1):
    st = np.array([r["stratum"] for r in g]); ix = [np.where(st == s)[0] for s in sorted(set(st))]; rng = np.random.default_rng(seed)
    y, s, w = np.array([r["y"] == "insolvent" for r in g], float), np.array([r[col] for r in g], float), np.array([r["w"] for r in g])
    dr = [auc(y[p], s[p], w[p]) for p in (np.concatenate([rng.choice(i, len(i)) for i in ix]) for _ in range(n))]
    return [round(auc(y, s, w), 3), *np.nanpercentile(dr, [2.5, 97.5]).round(3).tolist()] if 0 < y.sum() < len(y) else None
out = {"frame": {k: F[k] for k in ("register", "months", "filed", "gone", "sizes", "left_out")}, "looked_up": dict(looked), "sectors": {}}
for sec in ("wholesale_retail", "construction"):
    A = [r for r in R if r.get("site_sector") == sec]; ok = {"insolvent", "going", "quiet"}
    B = [r for r in A if r["y"] in ok]; g = [r for r in B if r["score"] is not None and r["version"] == "5.1"]
    for r in g: r["neg_eq"] = -r["eq_ta"]
    f = [r for r in g if r["y"] == "insolvent"]; sub = lambda t: [r for r in g if t(r)]; n = lambda x: dict(collections.Counter(r["y"] for r in x))
    e = {"outcomes": n(A), "scored": n(g), "not_scored_why": {y: dict(collections.Counter(str(r["why"] or "model " + str(r["version"]))[:70] for r in B if r["y"] == y and r not in g)) for y in ok},
         "real_mix_share": {y: round(sum(r["w"] for r in g if r["y"] == y) / max(sum(r["w"] for r in g), 1e-9), 4) for y in ok}}
    if f:
        w = np.array([r["w"] for r in f]); m = boot(g, "score")
        e.update(auc=m, auc_vs_going=boot(sub(lambda r: r["y"] != "quiet"), "score"), auc_vs_quiet=boot(sub(lambda r: r["y"] != "going"), "score"),
                 auc_before_2008=boot(sub(lambda r: r["incorporated"] < "2008"), "score"), auc_from_2020=boot(sub(lambda r: r["incorporated"] >= "2020"), "score"),
                 auc_equity_over_assets=boot([r for r in g if r["eq_ta"] is not None], "neg_eq"), effective_failures=round(float(w.sum() ** 2 / (w ** 2).sum()), 1), largest_failure_weight_share=round(float(w.max() / w.sum()), 3),
                 levels={y: {b: round(sum(r["w"] for r in g if r["y"] == y and r["band"] == b) / max(sum(r["w"] for r in g if r["y"] == y), 1e-9), 3) for b in ("Low", "Medium", "High")} for y in ok})
        e["decision"] = "undecided" if len(f) < 50 else "keep" if m[1] > .6 else "experimental" if m[0] >= .6 else "pause"
    out["sectors"][sec] = e
json.dump(out, open(f"{W}/result.json", "w"), indent=1); print(json.dumps(out, indent=1))
