# Why the register-weighted AUC was 0.53 for v5.1 and 0.86 for v5 (wholesale and retail). Writes real_mix/gap.json, totals only.
# Needs the per-company test scores, which are not in this repo: results_v5.json and results_v51.json as saved by the Kaggle runs, and
# sector_map.tsv.gz (release "reference-data"). Those files don't say which group each company was drawn from or its weight, so both are
# worked out: the group from the register of 15 December 2026, and the weights as the ones that reproduce the published tenth-by-tenth
# failure rates and mean scores. "moved" counts failed companies that had to be put back from dissolved to insolvent to match them.
# The rebuild is close for wholesale and retail (0.857 and 0.525 against 0.860 and 0.527) and looser for construction v5.1 (0.62 against 0.63).
# Usage: python real_mix/gap.py RESULTS_DIR SECTOR_MAP
import gzip, json, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize
from sklearn.metrics import roc_auc_score
DIR, MAP = sys.argv[1:3]; status = {}
with gzip.open(MAP, "rt") as f:
    f.readline(); f.readline()
    for l in f: a = l.rstrip("\n").split("\t"); status[a[0]] = a[2]
def group(n):
    s = status.get(n)
    return "dissolved" if s is None else "active" if s.startswith(("Active", "Live but", "Voluntary")) else "insolvent"
def load(v, sec):
    d = json.load(open(f"{DIR}/results_{v}.json")); g = pd.DataFrame(d["test_scores"]); g = g[g.sector == sec].reset_index(drop=True); X = d["test_secondary"][sec]
    g["s"], g["g"], g["wc"] = g["s_" + v], g.company_number.map(group), 1 / g.groupby("company_number").company_number.transform("size")
    T = X["calibration_deciles_" + v]; rate, mean = (np.array([t[k] for t in T]) for k in ("failure_rate", "mean_score")); q = pd.qcut(g.s.rank(method="first"), 10, labels=False).values
    y, s, wc = g.label.values, g.s.values, g.wc.values; pub = X[f"auc_{v}_reweighted_to_universe"]
    def wt(p, G): return np.where(G == "insolvent", 1, np.where(G == "dissolved", np.exp(p[0]), np.exp(p[1]))) * wc
    def loss(p, G): w = wt(p, G); W = np.bincount(q, w, 10); return 1e4 * (max(p) > 7) * max(p) + 1e6 * (((np.bincount(q, w * y, 10) / W - rate) ** 2).sum() + ((np.bincount(q, w * s, 10) / W - mean) ** 2).sum())
    def fit(G, st): return min((minimize(loss, x, args=(G,), method="Nelder-Mead", options=dict(xatol=1e-7, fatol=1e-10, maxiter=1500)) for x in st), key=lambda o: o.fun)
    G = g.g.values.astype(object); b = fit(G, [(3.5, 3), (5, 4.5)]); moved = 0
    while True:
        tries = []
        for c in g[(g.label == 1) & (G == "dissolved")].company_number.unique(): G2 = G.copy(); G2[(g.company_number == c).values] = "insolvent"; tries.append((fit(G2, [b.x]).fun, G2))
        best = min(tries, key=lambda t: t[0])
        if best[0] > .7 * b.fun: break
        G = best[1]; b = fit(G, [b.x]); moved += 1
    g["g"], g["w"] = G, wt(b.x, G); return g, {"dissolved": float(np.exp(b.x[0])), "active": float(np.exp(b.x[1])), "insolvent": 1.0}, pub, moved
auc = lambda g, w: float(roc_auc_score(g.label, g.s, sample_weight=g[w])) if 0 < g.label.sum() < len(g) else np.nan
def boot(g, w, n=2000):   # companies resampled within the groups they were drawn from
    y, s, W = g.label.values, g.s.values, g[w].values; ix = {c: np.array(i) for c, i in g.groupby("company_number").indices.items()}; rng = np.random.default_rng(1); o = []
    ids = [x for _, x in g.groupby([*(["src"] if "src" in g else []), "g"]).company_number.unique().items()]
    for _ in range(n): p = np.concatenate([ix[c] for x in ids for c in rng.choice(x, len(x))]); o.append(roc_auc_score(y[p], s[p], sample_weight=W[p]) if 0 < y[p].sum() < len(p) else np.nan)
    return [round(auc(g, w), 3), *np.nanpercentile(o, [2.5, 97.5]).round(3).tolist()]
vs = lambda g, k: g[(g.label == 1) | (g.g == k)].reset_index(drop=True); out = {}
# companies incorporated 2008 to 2019 with an insolvent status today (sector map); the other two sizes follow from the weights
INS = {"wholesale_retail": 6715, "construction": 9009}
for sec in INS:
    P = {}
    for v in ("v5", "v51"):
        g, W, pub, moved = load(v, sec); f = g[g.label == 1]; c = f.groupby("company_number").agg(w=("w", "sum"), g=("g", "first")); P[v] = (g, W)
        big = c.sort_values("w", ascending=False).index[:40]; loo = [auc(g[g.company_number != k], "w") for k in big]
        out[f"{sec} {v}"] = {"published": pub, "rebuilt": round(auc(g, "w"), 3), "range": boot(g, "w")[1:], "weights_relative_to_insolvent": {k: round(x, 1) for k, x in W.items()}, "moved": moved,
          "failed_companies": len(c), "effective_failed_companies": round(c.w.sum() ** 2 / (c.w ** 2).sum(), 1), "dissolved_failed_companies": int((c.g == "dissolved").sum()), "their_share_of_failure_weight": round(c.w[c.g == "dissolved"].sum() / c.w.sum(), 3),
          "one_company_left_out": [round(min(loo), 3), round(max(loo), 3)], "vs_active_equal_weights": boot(vs(g, "active"), "wc"), "vs_quietly_dissolved_equal_weights": boot(vs(g, "dissolved"), "wc")}
    a, W5 = P["v5"]; b, _ = P["v51"]; g = pd.concat([a.assign(src="v5"), b.assign(src="v51", s=b.s_v5)], ignore_index=True)   # the same model, v5, on both tests
    for k in (1, .5, 1.5):
        I = INS[sec] * k; wi = max(1, (I - 2000) / 4000); size = {"insolvent": I, "dissolved": W5["dissolved"] * wi * 4000 + 4000, "active": W5["active"] * wi * 4000 + 2500}
        drawn = {"insolvent": 800 + min(600, max(I - 6000, 0)), "dissolved": 1200, "active": 1300}
        g["W"] = g.g.map(lambda x: size[x] / drawn[x]) * g.wc; key = f"{sec} both tests together" + ("" if k == 1 else f", insolvent count x{k}")
        out[key] = {"auc": boot(g, "W")} if k != 1 else {"auc": boot(g, "W"), "vs_active": boot(vs(g, "active"), "W"), "vs_quietly_dissolved": boot(vs(g, "dissolved"), "W"), "vs_active_equal_weights": boot(vs(g, "active"), "wc"),
            "vs_quietly_dissolved_equal_weights": boot(vs(g, "dissolved"), "wc"), "register_sizes_used": {x: round(y) for x, y in size.items()}}
json.dump(out, open("real_mix/gap.json", "w"), indent=1); print(json.dumps(out, indent=1))
