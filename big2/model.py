# The second big-company model (big2/PLAN.md).
#   python3 big2/model.py practice FIRST.json            compares the candidates on the first study's stored data
#   python3 big2/model.py lock TRAIN.json LOCK.pkl       chooses by the plan's rule on the corrected data, fits, sets the cut-offs
#   python3 big2/model.py test LOCK.pkl FRESH.json       scores the fresh test, once (big2/open_test.sh)
import collections, datetime as dt, json, os, pickle, re, subprocess, sys, warnings
import numpy as np
warnings.filterwarnings("ignore")
from sklearn.linear_model import LogisticRegressionCV
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); D = dt.date.fromisoformat
n = lambda v: np.nan if v is None else float(v); Z = lambda v: 0. if v is None else float(v); clip = lambda v: v if np.isnan(v) else max(-20., min(20., v))
BASE = ["size", "lev", "eq", "cr", "cashcl", "cash", "res", "wc", "cl", "dcash", "deq", "dta", "delay", "prof", "turn"]
CAND = {"A": (BASE, "fresh"), "B": (BASE, "all"), "C": (BASE + ["age"], "all"), "D": (["eq", "lev", "res", "cr", "cashcl", "prof", "delay", "age"], "all"), "E": (BASE + ["age"], "4m")}
LINE, LOW = 7.5e6, 4e6

def inputs(r):   # big/fit.py's inputs, plus age: days from the year-end to the scoring date
    b, p = r["b"], r["p"]; ta = Z(b["fixed"]) + Z(b["current"]); ta = ta if ta > 0 else np.nan; cu, cl = Z(b["current"]), Z(b["credShort"]); tl = cl + Z(b["credLong"]) + Z(b["provisions"]); eq, ca = n(b["equity"]), n(b["cash"]); pta = Z(p["fixed"]) + Z(p["current"]) if p else np.nan
    o = dict(lev=tl / ta, eq=eq / ta, cr=np.log((cu + 1) / (cl + 1)), cashcl=ca / (cl + 1), cash=ca / ta, res=n(b["reserve"]) / ta, wc=(cu - cl) / ta, cl=cl / ta, dcash=(ca - n(b["cashPrior"])) / ta,
             deq=(eq - n(p["equity"])) / ta if p else np.nan, dta=(ta - pta) / ta if p else np.nan, prof=n(r["pbt"]) / ta, turn=n(r["turn"]) / ta)
    return {**{k: clip(v) for k, v in o.items()}, "size": np.log(ta), "delay": float((D(r["filed"]) - D(r["made"])).days), "age": float((D(r["before"]) - D(r["made"])).days)}

class Data:
    def __init__(s, rows, groups_ok=True):
        # a GROUP company counts only when the page used is headed as the group's (PLAN.md); groups_ok=False keeps them all
        s.rows = R = [r for r in rows if not groups_ok or r["cat"] != "GROUP" or r["head"] == "group"]; X = [inputs(r) for r in R]
        s.X = {k: np.array([x[k] for x in X]) for k in BASE + ["age"]}; s.y = np.array([r["y"] for r in R]); s.assets = np.exp(s.X["size"]); s.line, s.low = s.assets >= LINE, s.assets >= LOW
        s.old = np.array([(D(r["before"]) - D(r["filed"])).days > 366 for r in R]); s.grp = np.array([r["head"] == "group" for r in R]); s.g = sisters(R)

def sisters(R):   # matched sets, joined where two failed companies share notice day, year-end and filing day
    par = {}
    def find(a):
        while par.get(a, a) != a: a = par[a]
        return a
    ss = collections.defaultdict(list)
    for r in R:
        if r["y"]: ss[(r["before"], r["made"], r["filed"])].append(r["m"])
    for v in ss.values():
        for q in v[1:]:
            if find(q) != find(v[0]): par[find(q)] = find(v[0])
    return np.array([find(r["m"]) for r in R])

def ranks(X, K, i): return {k: (lambda c: (np.sort(c[~np.isnan(c)]), bool(np.isnan(c).any())))(X[k][i]) for k in K}
def table(X, K, i, rf):
    o = []
    for k in K:
        s, m = rf[k]; v = X[k][i]; na = np.isnan(v); o.append(np.where(na, .5, np.searchsorted(s, v) / len(s)))
        if m: o.append(na.astype(float))
    return np.array(o).T
def fit(d, name, i):
    K, who = CAND[name]; i = i[~d.old[i]] if who == "fresh" else i[d.low[i]] if who == "4m" else i
    rf = ranks(d.X, K, i); A = table(d.X, K, i, rf)
    m = make_pipeline(StandardScaler(), LogisticRegressionCV(Cs=[.001, .003, .01, .03, .1, .3, 1], cv=list(GroupKFold(5).split(A, d.y[i], d.g[i])), scoring="roc_auc", class_weight="balanced", max_iter=3000))
    m.fit(A, d.y[i]); return m, rf, K
def score(M, d, i=None): m, rf, K = M; i = np.arange(len(d.y)) if i is None else i; return m.predict_proba(table(d.X, K, i, rf))[:, 1]
def crossval(d, name, reps=5):
    P = np.zeros((reps, len(d.y)))
    for s in range(reps):
        u = np.unique(d.g); f = dict(zip(u, np.random.RandomState(s).permutation(len(u)) % 5)); fo = np.array([f[x] for x in d.g])
        for k in range(5): b = np.where(fo == k)[0]; P[s, b] = score(fit(d, name, np.where(fo != k)[0]), d, b)
    return P.mean(0)
def auc(s, d, mask, s2=None, B=1000):   # point and 95% range, resampling matched sets; with s2, the difference
    y = d.y; f, go = int(y[mask].sum()), int((1 - y[mask]).sum())
    if min(f, go) < 5: return None, (None, None), f, go
    a = lambda i: roc_auc_score(y[i], s[i]) - (roc_auc_score(y[i], s2[i]) if s2 is not None else 0)
    u = np.unique(d.g[mask]); ix = [np.where((d.g == x) & mask)[0] for x in u]; r = np.random.RandomState(0); v = []
    for _ in range(B):
        i = np.concatenate([ix[j] for j in r.randint(0, len(u), len(u))])
        if 0 < y[i].sum() < len(i): v.append(a(i))
    return float(a(np.where(mask)[0])), tuple(float(q) for q in np.percentile(v, [2.5, 97.5])), f, go
def show(t): return f"{t[2]} failed, {t[3]} going: too few" if t[0] is None else f"{t[0]:.3f} ({t[1][0]:.3f} to {t[1][1]:.3f}), {t[2]} failed, {t[3]} going"
def views(d):
    b = d.line; return {"7.5m or more, any age": b, "  filed in the last year": b & ~d.old, "  older": b & d.old, "  not a group page": b & ~d.grp, "  group, consolidated page": b & d.grp, "4m to 7.5m": d.low & ~b, "all sizes": b | True}
def compare(d):
    P = {k: crossval(d, k) for k in CAND}; S = {k: auc(P[k], d, d.line) for k in CAND}
    for v, m in views(d).items():
        print(v)
        for k in CAND: print(f"   {k} {show(auc(P[k], d, m))}")
    for k in CAND:
        if k != "A": print(f"{k} less A, 7.5m or more, any age:", show(auc(P[k], d, d.line, P["A"])))
    best = max(v[0] for v in S.values()); pick = "D" if S["D"][0] >= best - .005 else max(S, key=lambda k: (round(S[k][0], 4), k == "C"))
    print("chosen by the plan's rule:", pick); return P, pick
def cutoffs(p, d): return [float(q) for q in np.quantile(p[d.line & (d.y == 0)], [.7, .9])]   # medium, high

def position(p, md, hi): return np.where(p < md, p / md, np.where(p < hi, 1 + (p - md) / (hi - md), 2 + (p - hi) / (1 - hi)))
def unposition(t, md, hi): return np.where(t < 1, t * md, np.where(t < 2, md + (t - 1) * (hi - md), hi + (t - 2) * (1 - hi)))
def weight(assets): return np.clip(np.log(np.asarray(assets) / LOW) / np.log(LINE / LOW), 0, 1)   # the big model's share


def node(script, rows):
    a, b = "/tmp/b2_node_in.json", "/tmp/b2_node_out.json"; json.dump(rows, open(a, "w")); subprocess.run(["node", os.path.join(ROOT, "big2", script), a, b], check=True, stdout=subprocess.DEVNULL); return json.load(open(b))
def edge(d, M, p, cut):   # the plan's section on the 7.5m line; p: the big model's scores for d, cut: its cut-offs
    J = node("small.js", d.rows); steps, S = np.array(J["steps"]), J["out"]; at = np.searchsorted(steps, LINE); w = weight(steps); jump, worst, ix, own = [], [], [], []
    for i, r in enumerate(d.rows):
        if r["co"] not in S: continue
        X = {k: np.full(len(steps), d.X[k][i]) for k in d.X}; X["size"] = np.log(steps); m, rf, K = M; big = position(m.predict_proba(table(X, K, np.arange(len(steps)), rf))[:, 1], *cut)
        q = np.array(S[r["co"]]["path"], float); sm = np.array([position(np.array(a), b, c) for a, b, c in q], float); jump.append(abs(big[at] - sm[at - 1])); worst.append(np.abs(np.diff(w * big + (1 - w) * sm)).max())
        if d.low[i] and not d.line[i]: ix.append(i); o = S[r["co"]]["own"]; own.append(float(position(np.array(o[0]), o[1], o[2])))
    jump, worst, ix, own = np.array(jump), np.array(worst), np.array(ix, int), np.array(own); print(f"7.5m line, {len(jump)} companies of 3m to 12m with both scores (small model 4, no filing history)")
    print(f"   today's switch moves the position by {np.median(jump):.2f} of a level (middle), more than half a level for {np.mean(jump > .5):.0%}, worst {jump.max():.2f}")
    print(f"   blended: largest single 1% step {worst.max():.3f} (limit 0.10): {'met' if worst.max() <= .1 else 'MISSED'}")
    full = lambda v: (lambda z: (z.__setitem__(ix, v), z)[1])(np.zeros(len(d.y))); mk = np.zeros(len(d.y), bool); mk[ix] = True; pb = position(p[ix], *cut); wi = weight(d.assets[ix])
    for nm, v in (("small model", own), ("big model", pb), ("blend", wi * pb + (1 - wi) * own)): print(f"   4m to 7.5m, {nm}: {show(auc(full(v), d, mk))}")
    return float(worst.max())
def levels(p, d, cut, mask):
    for nm, k in (("High", p >= cut[1]), ("Medium", (p >= cut[0]) & (p < cut[1])), ("Low", p < cut[0])): print(f"   {nm}: failed {(k & mask & (d.y == 1)).sum() / max(1, (mask & (d.y == 1)).sum()):.0%}, going {(k & mask & (d.y == 0)).sum() / max(1, (mask & (d.y == 0)).sum()):.0%}")
def counts(rows): return dict(collections.Counter(f"{r['src']} {r['cat']} {'failed' if r['y'] else 'going'}" for r in rows))

def lock(train, summary, out):
    rows = json.load(open(train)); gone = set(json.load(open(summary))["displaced"])
    rows = [r for r in rows if r["src"] != "fresh" and not (r["src"] == "first" and (r["co"] in gone or r["cat"] == "GROUP"))]   # old readings of group accounts never get in
    print("training", counts(rows)); d = Data(rows); print("companies used", len(d.y), "failed", int(d.y.sum())); P, pick = compare(d); cut = cutoffs(P[pick], d); M = fit(d, pick, np.arange(len(d.y)))
    print("cut-offs (medium, high)", cut); levels(P[pick], d, cut, d.line); edge(d, M, P[pick], cut); pickle.dump(dict(M=M, pick=pick, cut=cut, eqmid=float(np.nanmedian(d.X["eq"]))), open(out, "wb")); print("locked:", pick)

def test(locked, fresh, first_raw, result):
    import gzip
    if os.path.exists(result): sys.exit("The test has already been opened: " + result)
    L = pickle.load(open(locked, "rb")); rows = json.load(open(fresh)); known = set()
    for l in gzip.open(first_raw, "rt", encoding="utf-8"):
        t = json.loads(l); r = t["r"]
        if t["y"]: known.add((t["before"], r.get("madeUp"), r.get("filed")))
    twins = {r["m"] for r in rows if r["y"] and (r["before"], r["made"], r["filed"]) in known}; d = Data([r for r in rows if r["src"] == "fresh" and r["m"] not in twins])
    open(result, "w").write("{}")   # from here on the test counts as opened
    s, live = score(L["M"], d), node("live.js", d.rows); live = np.array([live[r["co"]] for r in d.rows]); eq = -np.nan_to_num(d.X["eq"], nan=L["eqmid"]); ln = d.line; print("fresh companies", len(d.y), counts(d.rows), "sets left out as likely sisters:", len(twins)); R = {}
    say = lambda k, t: (R.__setitem__(k, dict(auc=t[0], low=t[1][0], high=t[1][1], failed=t[2], going=t[3])), print(f"{k}: {show(t)}"))
    for v, m in {**views(d), "over 27m": d.assets >= 27e6}.items():
        for nm, a in (("new", s), ("live", live)): say(f"{v.strip()} | {nm} model", auc(a, d, m, None, 2000))
        say(f"{v.strip()} | difference", auc(s, d, m, live, 2000))
    say("equity / assets alone", auc(eq, d, ln, None, 2000)); say("age alone", auc(d.X["age"], d, ln, None, 2000)); print("levels, 7.5m or more"); levels(s, d, L["cut"], ln); step = edge(d, L["M"], s, L["cut"])
    a, f, o, z = R["7.5m or more, any age | new model"], R["filed in the last year | difference"], R["older | new model"], R["4m to 7.5m | new model"]; g = R["7.5m or more, any age | difference"]; ge = lambda v, x: v is not None and v > x
    C = {"1 at least 40 failed": a["failed"] >= 40, "2 low end above 0.70": ge(a["low"], .70), "3 beats the live model": ge(g["auc"], 0) and ge(g["low"], -.02), "4 no worse on newer accounts": ge(f["auc"], -.02), "5 older accounts": o["failed"] >= 15 and ge(o["auc"], .65), "line: no jump": step <= .1, "line: 4m to 7.5m on its own": z["failed"] >= 20 and ge(z["low"], .60)}
    for k, v in C.items(): print(k, "MET" if v else "NOT MET")
    ship = all(list(C.values())[:4]); print("The new model", "replaces" if ship else "does not replace", "the live one under the plan's rule"); json.dump(dict(results=R, conditions={k: bool(v) for k, v in C.items()}, replaces=bool(ship), model=L["pick"], cut=L["cut"]), open(result, "w"), indent=1)

if __name__ == "__main__":
    what, a = sys.argv[1], sys.argv[2:]
    if what == "practice":
        d = Data(json.load(open(a[0]))); P, pick = compare(d); cut = cutoffs(P[pick], d); print("cut-offs", cut); levels(P[pick], d, cut, d.line); edge(d, fit(d, pick, np.arange(len(d.y))), P[pick], cut)
        early = d.line & np.array([r["before"] < "2026-01-01" for r in d.rows]); print("notices in 2025 only,", pick, "less A:", show(auc(P[pick], d, early, P["A"])))
        m, rf, K = fit(d, pick, np.arange(len(d.y))); nm = [x for k in K for x in ([k, k + " missing"] if rf[k][1] else [k])]; print("weights", sorted(zip(nm, m[-1].coef_[0].round(2).tolist()), key=lambda t: -abs(t[1])))
    elif what == "lock": lock(*a)
    elif what == "test": test(*a)
