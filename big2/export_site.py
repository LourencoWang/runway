# The tested second big-company model, written out for the website: python3 big2/export_site.py   (after open_test.sh; reads /tmp/big2-data)
# Also prints the pooled cross-validation quoted on the site (training and test companies together) and saves scores for the parity check.
import json, os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import *
L = pickle.load(open("big2/locked.pkl", "rb")); (m, rf, K), cut = L["M"], L["cut"]; sc, lr = m[0], m[-1]
gone = set(json.load(open("/tmp/big2-data/summary.json"))["displaced"]); tr = [r for r in json.load(open("/tmp/big2-data/train.json")) if not (r["src"] == "first" and (r["co"] in gone or r["cat"] == "GROUP"))]
fr = json.load(open("/tmp/big2-data/fresh.json")); d = Data(tr); sig = lambda v: float(f"{v:.5g}"); inputs_, c = [], 0
for k in K:
    s, miss = rf[k]; N = len(s); v = np.unique([sig(s[int(round(p * (N - 1)))]) for p in np.linspace(0, 1, 301)])
    e = dict(k=k, v=v.tolist(), q=[round(float(np.searchsorted(s, x, "left") / N), 5) for x in v], hi=round(float(np.searchsorted(s, v[-1], "right") / N), 5), mean=round(float(sc.mean_[c]), 6), w=round(float(lr.coef_[0][c] / sc.scale_[c]), 6)); c += 1
    if miss: e.update(mmean=round(float(sc.mean_[c]), 6), mw=round(float(lr.coef_[0][c] / sc.scale_[c]), 6)); c += 1
    inputs_.append(e)
UP = {"lev", "cl", "delay", "size", "turn", "age"}; q4 = {}
for k in K:
    x = d.X[k]; ok = d.line & ~np.isnan(x); q4[k] = dict(dir="above" if k in UP else "below", value=sig(np.quantile(x[ok], .75 if k in UP else .25)), median=sig(np.median(x[ok & (d.y == 0)])))
A = Data(tr + [dict(r, m="f" + str(r["m"])) for r in fr]); P = crossval(A, L["pick"]); T = {v.strip(): auc(P, A, mk) for v, mk in views(A).items()}; [print(k, show(t)) for k, t in T.items()]; pc = cutoffs(P, A); levels(P, A, pc, A.line); print("over a year old:"); levels(P, A, pc, A.line & A.old)
t, u = T["7.5m or more, any age"], T["filed in the last year"]; r2 = lambda t: [round(t[0], 2), round(t[1][0], 2), round(t[1][1], 2)]
M = dict(version="big-2", min_assets=LOW, full_assets=LINE, intercept=round(float(lr.intercept_[0]), 6), medium=round(cut[0], 4), high=round(cut[1], 4), inputs=inputs_, quarter=q4, test=dict(auc=r2(t), failed=t[2], going=t[3], auc_recent=r2(u)),
         n_train=int(len(d.y)), failed_train=int(d.y.sum()), excluded_sic2=["64", "65", "66", "68", "84", "94"], excluded_sic=["74990", "98000", "99999"])
open("model/site_model_big.js", "w").write("// The big-company model (big2/PLAN.md), made by big2/export_site.py. Do not edit by hand.\nconst MODEL_BIG = " + json.dumps(M, separators=(",", ":")) + ";\n")
json.dump([dict(r=r, p=float(p)) for r, p in zip(A.rows, score(L["M"], A))], open("/tmp/big_parity2.json", "w")); print(os.path.getsize("model/site_model_big.js"), M["medium"], M["high"], json.dumps(q4)); print({e["k"]: e["w"] for e in inputs_})
