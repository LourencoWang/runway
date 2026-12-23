# The tested big-company model, written out for the website: python3 big/export_site.py  (reads /tmp/bigmodel.pkl from exam.py)
import json, pickle, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from fit import *
sys.modules.setdefault('bigfit', sys.modules['fit'])
m, rf = pickle.load(open('/tmp/bigmodel.pkl', 'rb')); sc, lr = m[0], m[-1]; R, X, y, g = load('practice')
sig = lambda v: float(f'{v:.5g}'); big = np.exp(X['size']) >= 7.5e6; inputs, c = [], 0
for k in FULL:
    s, miss = rf[k]; n = len(s); P = np.linspace(0, 1, 301)
    # each point: the input's value and the share of training companies below it
    v = np.unique([sig(s[int(round(p * (n - 1)))]) for p in P]); q = [round(float(np.searchsorted(s, x, 'left') / n), 5) for x in v]
    d = dict(k=k, v=v.tolist(), q=q, hi=round(float(np.searchsorted(s, v[-1], 'right') / n), 5), mean=round(float(sc.mean_[c]), 6), w=round(float(lr.coef_[0][c] / sc.scale_[c]), 6)); c += 1
    if miss: d.update(mmean=round(float(sc.mean_[c]), 6), mw=round(float(lr.coef_[0][c] / sc.scale_[c]), 6)); c += 1
    inputs.append(d)
P = m.predict_proba(T(X, FULL, np.arange(len(y)), rf))[:, 1]; hi, md = np.quantile(P[big & (y == 0)], [.9, .7])
UP = {'lev', 'cl', 'delay', 'size', 'turn'}
q4 = {k: (lambda a: dict(dir='above' if k in UP else 'below', value=sig(np.quantile(a, .75 if k in UP else .25)), median=sig(np.median(X[k][big & (y == 0) & ~np.isnan(X[k])]))))(X[k][big & ~np.isnan(X[k])]) for k in FULL}
M = dict(version='big-1', min_assets=7.5e6, intercept=round(float(lr.intercept_[0]), 6), medium=round(float(md), 4), high=round(float(hi), 4), inputs=inputs, quarter=q4,
         test=dict(auc=[.88, .83, .93], failed=53, going=286, equity_alone=.73), n_train=int(len(y)), failed_train=int(y.sum()), excluded_sic2=['64', '65', '66', '68', '84', '94'], excluded_sic=['74990', '98000', '99999'])
open('model/site_model_big.js', 'w').write('// The big-company model (big/PLAN.md), made by big/export_site.py. Do not edit by hand.\nconst MODEL_BIG = ' + json.dumps(M, separators=(',', ':')) + ';\n')
Q, U, z, h = load('exam'); json.dump([dict(r=r, p=float(p)) for r, p in zip(Q + R, np.r_[m.predict_proba(T(U, FULL, np.arange(len(z)), rf))[:, 1], P])], open('/tmp/big_parity.json', 'w'))
print(os.path.getsize('model/site_model_big.js'), M['medium'], M['high'], json.dumps(q4))
