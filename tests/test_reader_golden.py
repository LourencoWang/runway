"""Real filings from the reader audit (Dec 2026): the model's reader must give the expected figures.
Run from the repo root: python3 tests/test_reader_golden.py"""
import json, re, datetime as dt
from lxml import etree
src = open("v4/runway_v4.py").read()
sec = src[src.index("# ======================================================================= reading accounts"):src.index("# ======================================================================= one company")]
g = {"re": re, "dt": dt, "etree": etree}; exec(sec, g)
cases = json.load(open("tests/fixtures/reader_golden.json")); bad = []
for c in cases:
    doc = {"facts": {c["made_up"]: c["facts"]}, "eqbal": {c["made_up"]: c["dimensioned_equity"]}, "issued": {}}
    bs = g["balance_sheet"](doc, dt.date.fromisoformat(c["made_up"]))
    wrong = [k for k, v in c["expected"].items() if (v is None) != (bs[k] is None) or (v is not None and abs(v - bs[k]) > 1)]
    if wrong or bool(bs["balanced_as_read"]) != c["balances"]: bad.append((c["id"], wrong))
print(f"{len(cases) - len(bad)} of {len(cases)} real filings read as expected")
for b in bad[:10]: print("  FAIL", b)
print("PASS" if not bad else "FAIL")
