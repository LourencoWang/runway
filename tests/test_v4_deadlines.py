# v4 filing-deadline rules (amendments 3 and 4) and the lateness recompute, on made-up filing histories.
# Run: python3 tests/test_v4_deadlines.py
import datetime as dt, json, os, sys
src = open(os.path.join(os.path.dirname(__file__), "..", "v4", "runway_v4.py")).read()
seg = src[src.index("def add_months"):src.index("def observe(")] + src[src.index("def accounts_list"):src.index("def process(num, sector):")]
D = lambda s: dt.date.fromisoformat(str(s)[:10]) if s and str(s)[:4].isdigit() else None
FIL = {}
from concurrent.futures import ThreadPoolExecutor
ns = {"ThreadPoolExecutor": ThreadPoolExecutor, "log": print, "dt": dt, "D": D, "acc_kind": lambda d: "small", "all_filings": lambda n: FIL.get(n, [])}
exec(seg, ns)
due, A = ns["due_date"], (lambda m: {"made_up": D(m), "filed": None})
bad = 0
def ok(c, m):
    global bad; bad += not c; print(("ok  " if c else "FAIL"), m)
ok(due(A("2024-06-30"), [], D("2023-01-10"), []) == D("2024-10-10"), "first accounts over 12 months: 21 months from incorporation")
ok(due(A("2023-12-31"), [], D("2023-01-10"), []) == D("2024-09-30"), "first accounts of 12 months or less: 9 months")
ok(due(A("2023-03-31"), [], D("2023-01-10"), []) == D("2023-12-31"), "short first period: 9 months")
ok(due(A("2018-12-31"), [], D("2015-01-01"), []) == D("2019-09-30"), "early accounts missing from the record: not treated as first")
ok(due(A("2021-12-31"), [A("2020-12-31")], D("2015-01-01"), []) == D("2022-09-30"), "ordinary accounts: 9 calendar months")
ok(due(A("2019-05-31"), [A("2018-05-31")], D("2015-01-01"), []) == D("2020-02-29"), "month-end clamping in a leap year")
ok(due(A("2019-12-31"), [A("2018-12-31")], D("2015-01-01"), []) == D("2020-12-30"), "COVID window: 30 Sep 2020 deadline gets 3 more months")
ok(due(A("2020-06-30"), [A("2019-06-30")], D("2015-01-01"), []) == D("2021-06-30"), "COVID window: 31 Mar 2021 deadline gets 3 more months")
ok(due(A("2020-07-31"), [A("2019-07-31")], D("2015-01-01"), []) == D("2021-04-30"), "deadline after 5 Apr 2021: no extension")
ok(ns["conf_grace"](D("2020-07-01")) == 42 and ns["conf_grace"](D("2019-07-01")) == 14, "confirmation statements: 42 days in the window, 14 otherwise")
ok(ns["charge_public"](D("2020-07-01")) == D("2020-08-01") and ns["charge_public"](D("2022-07-01")) == D("2022-07-22"), "charges count from 31 days in the window, 21 otherwise")
def acc(m, f): return {"category": "accounts", "description": "x", "date": f, "description_values": {"made_up_date": m}, "links": {"document_metadata": "x"}}
FIL["1"] = [acc("2018-12-31", "2019-09-01"), acc("2019-12-31", "2020-12-15"), {"type": "CS01", "date": "2020-08-20", "description_values": {"made_up_date": "2020-07-20"}}]
rec = {"company_number": "1", "created": "2015-01-01", "made_up": "2019-12-31", "filed": "2020-12-15", "days_late": 77, "prev_days_late": 0, "conf_late_24m": 1, "drop": None}
ch = ns["refresh_lateness"]([rec])
ok(rec["days_late"] == 0 and rec["prev_days_late"] == 0 and rec["conf_late_24m"] == 0 and ch == {"days_late": 1, "prev_days_late": 0, "conf_late_24m": 1, "records": 1, "no_history": 0}, "recompute changes exactly the stale values: " + json.dumps(ch))
print("PASS" if not bad else f"{bad} FAILED"); sys.exit(1 if bad else 0)
