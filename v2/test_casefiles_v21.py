# Describes how the final v2.1 model sorted the 2,021 test companies, for the website's hit rates and case files.
# Run inside the v2.1 notebook after section 10, with one line:
#   exec(requests.get("<raw URL of this file>").text)
# It uses only the already-scored test set: nothing is refit or changed, and the bands are the website's
# (High = top 10% of out-of-fold training scores, Medium = next 20%).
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
bands = t.groupby("band")["label"].agg(companies="count", failed="sum").reindex(["High", "Medium", "Low"])
bands["failure_rate"] = bands["failed"] / bands["companies"]
print(bands.to_string()); print("Overall failure rate:", round(t["label"].mean(), 4))
share_caught = bands.loc["High", "failed"] / t["label"].sum()
print("Share of all test failures rated High:", round(share_caught, 4))

def name(num):
    p = api_get(f"/company/{num}") or {}
    return p.get("company_name")
t["months_to_case"] = [(pd.Timestamp(f) - pd.Timestamp(d)).days / 30.44 if isinstance(f, str) else None for f, d in zip(t["fail_date"], t["filed"])]
hits = t[(t["label"] == 1) & (t["band"] == "High")].sort_values("score", ascending=False)
misses = t[(t["label"] == 1) & (t["band"] == "Low")].sort_values("score")
false_alarms = t[(t["label"] == 0) & (t["band"] == "High")]
keep = ["company_number", "filed", "made_up", "fail_date", "case_type", "score", "months_to_case"]
out = {
    "bands": {b: {"companies": int(r.companies), "failed": int(r.failed), "rate": float(r.failure_rate)} for b, r in bands.iterrows()},
    "overall_rate": float(t["label"].mean()), "share_failures_high": float(share_caught),
    "false_alarms_high": int(len(false_alarms)),
    "hits": [{**{k: (None if pd.isna(r[k]) else r[k]) for k in keep}, "name": name(r["company_number"])} for _, r in hits.head(25).iterrows()],
    "misses": [{**{k: (None if pd.isna(r[k]) else r[k]) for k in keep}, "name": name(r["company_number"])} for _, r in misses.head(5).iterrows()],
}
with open(f"{RUN}/v21_test_casefiles.json", "w") as fh: json.dump(out, fh, default=str)
print("RUNWAY_CASES_JSON:" + json.dumps(out, default=str, separators=(",", ":")))
