"""Accounts that tag creditors and debtors as current / non-current financial instruments and give no current-assets
total (found on a real filing, Dec 2026): the model's reader must read the balance sheet. The website's reader is checked
on the same document in tests/test_reader_fi.mjs. Run from the repo root: python3 tests/test_reader_fi.py"""
import json, re, datetime as dt
from lxml import etree
src = open("v4/runway_v4.py").read()
sec = src[src.index("# ======================================================================= reading accounts"):src.index("# ======================================================================= one company")]
g = {"re": re, "dt": dt, "etree": etree}; exec(sec, g)
doc = g["read_doc"](open("tests/fixtures/eos_fi_doc.xhtml", "rb").read()); want = json.load(open("tests/fixtures/eos_fi_expected.json"))
bs = g["balance_sheet"](doc, dt.date(2026, 3, 31))
got = {k: bs and bs.get(k) for k in want}; print(got)
ok = bs is not None and all(got[k] is not None and abs(got[k] - v) <= 1 for k, v in want.items()) and bs["balanced_as_read"] == 1
print("PASS" if ok else "FAIL"); raise SystemExit(0 if ok else 1)
