# Typical warning time for the website: across every test company rated High that entered insolvency within a year,
# how long passed between filing the accounts Runway scored and the insolvency date.
# Run inside the v2.1 notebook after section 10, with one line:
#   exec(requests.get("<raw URL of this file>").text)
# Uses the same final model and the same bands as the website (High = top 10% of out-of-fold training scores).
# Nothing is refit on test data and nothing in the model changes.
from sklearn.model_selection import StratifiedKFold

kind, cols, gb = CANDIDATES[CHOSEN]
final = pd.concat([tr, va])
rules = fit_rules(final[cols])
pipe = make(kind, cols, gb).fit(clean(final[cols], rules), final["label"])
oof = np.zeros(len(final))
for a, b in StratifiedKFold(5, shuffle=True, random_state=SEED).split(final, final["label"]):
    fa, fb = final.iloc[a], final.iloc[b]
    r2 = fit_rules(fa[cols]); m2 = make(kind, cols, gb).fit(clean(fa[cols], r2), fa["label"])
    oof[b] = m2.predict_proba(clean(fb[cols], r2))[:, 1]
HIGH, MED = np.percentile(oof, 90), np.percentile(oof, 70)

t = te.copy()
t["score"] = pipe.predict_proba(clean(t[cols], rules))[:, 1]
t["band"] = np.where(t["score"] >= HIGH, "High", np.where(t["score"] >= MED, "Medium", "Low"))
t["months"] = [(pd.Timestamp(f) - pd.Timestamp(d)).days / 30.44 if isinstance(f, str) else np.nan for f, d in zip(t["fail_date"], t["filed"])]
out = {"high_cut": float(HIGH), "medium_cut": float(MED)}
for band in ["High", "Medium", "Low", "All"]:
    m = t[(t["label"] == 1) & ((t["band"] == band) if band != "All" else True)]["months"].dropna()
    out[band] = {"failed": int(len(m)), "median_months": round(float(m.median()), 1),
                 "q25": round(float(m.quantile(.25)), 1), "q75": round(float(m.quantile(.75)), 1),
                 "share_over_6m": round(float((m > 6).mean()), 3), "share_over_3m": round(float((m > 3).mean()), 3)}
print("RUNWAY_WARNING_JSON:" + json.dumps(out, separators=(",", ":")))
