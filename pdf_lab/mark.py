# Marks results. Usage: python pdf_lab/mark.py results/*.jsonl [--group practice|exam]
import collections, json, sys
grp = sys.argv[sys.argv.index("--group") + 1] if "--group" in sys.argv else None; files = [a for a in sys.argv[1:] if a.endswith(".jsonl")]
KEYS = {"current": ["CurrentAssets"], "equity": ["NetAssetsLiabilities", "Equity"], "cash": ["CashBankOnHand", "CashBankInHand", "CashCashEquivalents"], "nca": ["NetCurrentAssetsLiabilities"], "talcl": ["TotalAssetsLessCurrentLiabilities"]}
C = collections.defaultdict(collections.Counter); wrong = []
for f in files:
    for l in open(f):
        t = json.loads(l); r = t["r"]
        if grp and t["group"] != grp: continue
        k = t["set"] + ("" if t["set"] == "marked" else " " + t["category"]); c = C[k]; c["all"] += 1
        if r.get("err") or r.get("err2"): c["no pdf or error"] += 1; continue
        if t["set"] == "marked" and r["madeUp"] != t["made_up"]: c["different accounts"] += 1; continue
        c["tried"] += 1
        if not r["ok"]: c["refused"] += 1; continue
        c["read"] += 1
        if t["set"] == "marked":
            b = {**r["bs"]}; b["nca"] = (b["current"] or 0) + (b.get("prepaid") or 0) - (b["credShort"] or 0); b["talcl"] = (b["fixed"] or 0) + b["nca"]; miss = []
            for q, names in KEYS.items():
                v = next((t["facts"][n] for n in names if n in t["facts"]), None)
                if v is not None and b.get(q) is not None and abs(abs(v) - abs(b[q])) > max(2, 1.01 * (r["unit"] or 1)): miss.append((q, v, b[q]))
            c["right" if not miss else "WRONG"] += 1
            if miss: wrong.append((t["company"], r["page"], miss))
for k, c in sorted(C.items()): print(k, dict(c), f"read {c['read'] / max(1, c['tried']):.0%}")
print("wrong:", *wrong[:40], sep="\n  ")
