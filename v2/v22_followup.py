# Follow-up to v22_trial.py, run straight after it in the same notebook session.
# 1. For information only: the change-inputs model (RSD) on the test set, even though v2.1 (RS) won on validation.
# 2. A better real-world percentage. The website used Platt scaling on out-of-fold training scores, shifted to 52.9 per
#    10,000 (all companies in England and Wales). The weighted test check showed that understates risk badly for UK tech
#    companies. Here the same Platt fit is redone with sampling weights on the TRAINING companies only (every
#    insolvent-status company, 60,000 of the dissolved and 15,000 of the active ones were sampled), so it is anchored
#    to the real failure rate of this population. The test set is used only to check it afterwards.
from sklearn.linear_model import LogisticRegression as _LR

s_rsd = fit(*CANDS["RSD"], final)(te2)
oof_rsd = oof_scores(*CANDS["RSD"], final)
fu = {"rsd_test_auc": [round(x, 4) for x in boot(y, s_rsd)], "rsd_minus_rs": [round(x, 4) for x in pdiff(y, s_rsd, s_old)],
      "rsd_bands": bands(s_rsd, oof_rsd)}

wt = lambda df: np.array([w_of(st.get(n)) for n in df["company_number"]], float)
w_tr = wt(final); ok_tr = ~np.isnan(w_tr)
oof_rs = oof_scores(*CANDS["RS"], final)
cal = _LR(C=1e6, max_iter=1000).fit(lg(oof_rs[ok_tr]).reshape(-1, 1), final["label"].values[ok_tr], sample_weight=w_tr[ok_tr])
A, B = float(cal.intercept_[0]), float(cal.coef_[0][0])
pop_train = float(np.sum(w_tr[ok_tr] * final["label"].values[ok_tr]) / np.sum(w_tr[ok_tr]))
fu["weighted_calibration"] = {"a": A, "b": B, "train_weighted_failure_rate": round(pop_train, 4)}
p_new = 1 / (1 + np.exp(-(A + B * lg(s_old))))
rows = []
for lo, hi in [(0, .02), (.02, .04), (.04, .08), (.08, .15), (.15, .3), (.3, 1)]:
    k = m & (p_new >= lo) & (p_new < hi)
    if k.sum():
        rows.append({"shown": f"{lo:.0%} to {hi:.0%}", "companies": int(k.sum()), "failed": int(y[k].sum()),
                     "mean_shown": round(float(p_new[k].mean()), 4), "weighted_observed": round(float(np.sum(w[k] * y[k]) / np.sum(w[k])), 4)})
fu["weighted_calibration"]["test_check"] = rows
fu["weighted_calibration"]["test_weighted_mean_shown"] = round(float(np.sum(w[m] * p_new[m]) / np.sum(w[m])), 4)
fu["weighted_calibration"]["test_weighted_observed"] = round(pop_rate, 4)
print(json.dumps(fu, indent=1, default=float))
print("RUNWAY_V22F_JSON:" + json.dumps(fu, separators=(",", ":"), default=float))
