# Runs v5/gazette.py until every month is in. The Gazette's feed sometimes refuses a burst of requests, and a month that
# fails is simply missing, which would undercount petitions. Months already saved are not fetched again. Stops with an
# error (so nothing is trained) if months are still missing after six passes.
# Needs GH (the repo address) and P1 (the folder) defined by the caller.
import os, time, requests, datetime as dt
GZ_MONTHS = [(y, m) for y in range(2011, 2027) for m in range(1, 13) if dt.date(y, m, 1) <= dt.date(2026, 11, 1)]
GZ_SRC = requests.get(GH + "v5/gazette.py").text
for gz_pass in range(1, 7):
    exec(GZ_SRC, globals())
    gz_missing = [f"{y}-{m:02d}" for y, m in GZ_MONTHS if not os.path.exists(f"{P1}/gazette/{y}_{m:02d}.jsonl")]
    print(f"RUNWAY_GZ_PASS {gz_pass}: {len(gz_missing)} months missing {gz_missing[:24]}", flush=True)
    if not gz_missing: break
    time.sleep(120 * gz_pass)
if gz_missing: raise RuntimeError(f"Gazette months still missing after 6 passes: {gz_missing}")
