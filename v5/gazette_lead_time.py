# How early do Gazette notices warn? Uses the monthly files behind the site's "On the public record" panel
# (release gazette-warnings-data, built by v5/gazette_warnings.py). Companies are matched across notices on their exact
# normalised name (every notice has one; only about half print a company number).
#   python v5/gazette_lead_time.py DIR_WITH_MONTHLY_JSONL_GZ
import sys, gzip, glob, json, re, statistics, datetime as dt, collections

def norm_name(s):
    s = str(s or "").lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\b(limited|ltd|plc|llp|public limited company)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)

FAIL = {"2452": "winding-up order", "2441": "creditors' voluntary liquidation", "2410": "administration", "2421": "receivership"}
d = sys.argv[1]
rows = [json.loads(l) for f in sorted(glob.glob(f"{d}/*.jsonl.gz")) for l in gzip.open(f, "rt")]
first, last = min(r["published"] for r in rows), max(r["published"] for r in rows)
by = collections.defaultdict(list)
for r in {r["id"]: r for r in rows}.values():
    k = norm_name(r["title"])
    if len(k) >= 3: by[k].append((r["published"], r["code"]))
D = lambda s: dt.date.fromisoformat(s)
end = D(last)
out = {"notices": len(rows), "from": first, "to": last, "companies": len(by)}

# 1. Petitions advertised at least 9 months before the end of the data: what happened next?
pets = []
for k, ev in by.items():
    ev.sort()
    for date, code in ev:
        if code != "2450" or (end - D(date)).days < 270: continue
        later = [(d2, c2) for d2, c2 in ev if d2 >= date and c2 != "2450"]
        fail = next(((d2, c2) for d2, c2 in later if c2 in FAIL and (D(d2) - D(date)).days <= 270), None)
        dismissed = any(c2 == "2461" for d2, c2 in later)
        pets.append({"fail": fail, "dismissed": dismissed, "days": (D(fail[0]) - D(date)).days if fail else None})
        break                                                            # first petition per company
n = len(pets); fails = [p for p in pets if p["fail"]]
out["petitions"] = {"n": n, "followed_by_insolvency_within_9_months": round(len(fails) / n, 3),
                    "dismissed": round(sum(p["dismissed"] and not p["fail"] for p in pets) / n, 3),
                    "median_days_to_insolvency": statistics.median(p["days"] for p in fails),
                    "quartile_days": [round(q) for q in statistics.quantiles([p["days"] for p in fails], n=4)],
                    "insolvency_type": dict(collections.Counter(FAIL[p["fail"][1]] for p in fails).most_common())}

# 2. Insolvencies at least 12 months after the start of the data: how many had a petition first, and how early?
pre = collections.defaultdict(lambda: [0, []])
for k, ev in by.items():
    ev.sort()
    f = next(((date, code) for date, code in ev if code in FAIL), None)
    if not f or (D(f[0]) - D(first)).days < 365: continue
    p = [date for date, code in ev if code == "2450" and date <= f[0] and (D(f[0]) - D(date)).days <= 365]
    t = FAIL[f[1]]; pre[t][0] += 1
    if p: pre[t][1].append((D(f[0]) - D(min(p))).days)
out["insolvencies_with_petition_first"] = {t: {"n": c, "share": round(len(L) / c, 3), "median_days_warning": statistics.median(L) if L else None}
                                           for t, (c, L) in sorted(pre.items(), key=lambda x: -x[1][0])}
allc = sum(c for c, _ in pre.values()); allL = [x for _, L in pre.values() for x in L]
out["insolvencies_with_petition_first"]["all"] = {"n": allc, "share": round(len(allL) / allc, 3), "median_days_warning": statistics.median(allL)}
print(json.dumps(out, indent=1))
