# Runway v4: five sectors plus tech, one model with sector as an input (see v4/PREREGISTRATION_v4.md).
# Self-contained: runs on Google Colab (Drive storage) or Kaggle (working directory), or locally with CH_API_KEY set.
#
#   STAGE = "smoke"     # a few companies per sector, end to end, to check nothing is broken
#   STAGE = "collect"   # the full download (resumable: run the same cell again after any disconnect)
#   STAGE = "train"     # features, model choice on 2023, one test on 2024-25 (no downloads)
#   exec(requests.get("https://raw.githubusercontent.com/LourencoWang/runway/<commit>/v4/runway_v4.py").text)
import os, sys, json, time, hashlib, zlib, random, re, math, glob, shutil, sqlite3, threading, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests
from lxml import etree

STAGE = globals().get("STAGE", "smoke")
RUN_SECTORS = globals().get("RUN_SECTORS")   # e.g. ["tech", "info_comm"] on Colab and the rest on Kaggle; None = all
SMOKE = STAGE == "smoke"
SEED = 42
T0 = time.time()
MAX_HOURS = globals().get("MAX_HOURS", 11 if os.path.exists("/kaggle") else 1e9)   # Kaggle runs end at 12 hours; stop cleanly first
class OutOfTime(Exception): pass

# ======================================================================= settings (pre-registered)
TECH_SICS = ["64921", "64922", "64929", "64999", "66110", "66120", "66190", "66220", "66290", "66300", "62012", "63110", "63120"]
SECTORS = {
    "tech": TECH_SICS,
    "info_comm": ["58110", "58120", "58130", "58141", "58142", "58190", "58210", "58290", "59111", "59112", "59113", "59120",
                  "59131", "59132", "59133", "59140", "59200", "60100", "60200", "61100", "61200", "61300", "61900", "62011",
                  "62020", "62030", "62090", "63910", "63990"],
    "wholesale_retail": ["45111", "45112", "45190", "45200", "45310", "45320", "45400", "46110", "46120", "46130", "46140", "46150",
                         "46160", "46170", "46180", "46190", "46210", "46220", "46230", "46240", "46310", "46320", "46330", "46341",
                         "46342", "46350", "46360", "46370", "46380", "46390", "46410", "46420", "46431", "46439", "46440", "46450",
                         "46460", "46470", "46480", "46491", "46499", "46510", "46520", "46610", "46620", "46630", "46640", "46650",
                         "46660", "46690", "46711", "46719", "46720", "46730", "46740", "46750", "46760", "46770", "46900", "47110",
                         "47190", "47210", "47220", "47230", "47240", "47250", "47260", "47290", "47300", "47410", "47421", "47429",
                         "47430", "47510", "47520", "47530", "47540", "47591", "47599", "47610", "47620", "47630", "47640", "47650",
                         "47710", "47721", "47722", "47730", "47741", "47749", "47750", "47760", "47770", "47781", "47782", "47789",
                         "47791", "47799", "47810", "47820", "47890", "47910", "47990"],
    "construction": ["41100", "41201", "41202", "42110", "42120", "42130", "42210", "42220", "42910", "42990", "43110", "43120",
                     "43130", "43210", "43220", "43290", "43310", "43320", "43330", "43341", "43342", "43390", "43910", "43999"],
    "professional": ["69101", "69102", "69109", "69201", "69202", "69203", "70100", "70210", "70221", "70229", "71111", "71112",
                     "71121", "71122", "71129", "71200", "72110", "72190", "72200", "73110", "73120", "73200", "74100", "74201",
                     "74202", "74203", "74209", "74300", "74901", "74902", "74909", "74990", "75000"],
    "real_estate": ["68100", "68201", "68202", "68209", "68310", "68320"],
}
DROPPED_SECTORS = {"real_estate"}   # amendment 5: dropped before any download or result, for time
SECTOR_ORDER = [k for k in SECTORS if k not in DROPPED_SECTORS]
RUN_SECTORS = [x for x in (RUN_SECTORS or SECTOR_ORDER) if x not in DROPPED_SECTORS]
NEW_SECTORS = [s for s in SECTOR_ORDER if s != "tech"]
INC_FROM, INC_TO = 2008, 2019
INSOLVENT_STATUSES = ["liquidation", "administration", "receivership", "insolvency-proceedings"]
N_INS, N_DIS, N_ACT = (6, 10, 6) if SMOKE else (2000, 4000, 2500)
TECH_N_DIS, TECH_N_ACT = (10, 6) if SMOKE else (60000, 15000)          # the v2.1 sample rule for tech
FOLLOW_END = {12: dt.date(2025, 11, 30), 24: dt.date(2024, 11, 30)}
FIRST_FILED = dt.date(2012, 1, 1)
FAIL_CASE_TYPES = {"in-administration", "administration-order", "creditors-voluntary-liquidation", "compulsory-liquidation",
                   "receiver-manager", "administrative-receiver", "receivership"}
MIN_TOTAL_ASSETS = 10_000
TRAIN = (dt.date(2012, 1, 1), dt.date(2022, 12, 31)); VAL = (dt.date(2023, 1, 1), dt.date(2023, 12, 31)); TEST = (dt.date(2024, 1, 1), dt.date(2025, 11, 30))
RATIOS = ["X2", "X3", "X4", "X6", "X8", "X10", "X40", "X51"]
SIGNALS = ["days_late", "sh01_24m", "mr01_24m", "tm01_24m", "cash_change", "age", "acc_micro", "acc_full",
           "conf_late_24m", "aud_24m", "ad01_24m", "gaz1_24m", "ds_withdrawn_24m", "prev_days_late"]
FUND = ["raised_ta", "months_since_raise", "never_raised", "cash_left_m"]
BACK = ["vd_lender"]
PEOP = ["n_directors"]   # changelog 2: directors' appointment histories (max_prior_cos, prior_failure, investor_director) dropped
FETCH_APPOINTMENTS = globals().get("FETCH_APPOINTMENTS", False)
GRNT = ["iuk_grant", "iuk_total"]
ECON = ["bank_rate", "bank_rate_chg"]
SECT = [f"sec_{s}" for s in NEW_SECTORS]          # tech is the reference
V1_NUMBERS = {"07893395", "11790747", "08624700", "10076912", "09488169", "03895702", "07435577", "11216750", "09181487", "09204810",
              "08460508", "09904418", "09149847", "09897957", "09998904", "04731221", "09660317", "11752182", "10414152", "09034828"}
VD_NAMES = ["silicon valley bank", "svb", "hsbc innovation", "kreos", "columbia lake", "harbert", "hercules capital", "claret capital",
            "atempo", "bootstrap europe", "triple point", "espresso capital", "viola credit", "pemberton", "blackrock venture",
            "trinity capital", "runa capital credit", "fasanara", "boost&co", "boost capital", "calm waters", "arrow global venture",
            "beechbrook", "shard credit"]
BANK_RATE = [(dt.date.fromisoformat(a), b) for a, b in [
    ("2009-03-05", .5), ("2016-08-04", .25), ("2017-11-02", .5), ("2018-08-02", .75), ("2020-03-11", .25), ("2020-03-19", .1),
    ("2021-12-16", .25), ("2022-02-03", .5), ("2022-03-17", .75), ("2022-05-05", 1.0), ("2022-06-16", 1.25), ("2022-08-04", 1.75),
    ("2022-09-22", 2.25), ("2022-11-03", 3.0), ("2022-12-15", 3.5), ("2023-02-02", 4.0), ("2023-03-23", 4.25), ("2023-05-11", 4.5),
    ("2023-06-22", 5.0), ("2023-08-03", 5.25), ("2024-08-01", 5.0), ("2024-11-07", 4.75), ("2025-02-06", 4.5), ("2025-05-08", 4.25),
    ("2025-08-07", 4.0)]]
DIRECTOR_ROLES = {"director", "corporate-director", "nominee-director", "corporate-nominee-director"}

# ======================================================================= environment and storage
IN_COLAB = "google.colab" in sys.modules
IN_KAGGLE = os.path.exists("/kaggle")
LEGACY = None
if IN_COLAB:
    from google.colab import drive, userdata
    if not os.path.exists("/content/drive/MyDrive"): drive.mount("/content/drive")
    ROOT = "/content/drive/MyDrive/runway_v4"; LOCAL = "/content/v4local"
    LEGACY = "/content/drive/MyDrive/runway_v2/cache"            # v2.1 and v3 responses, read when present
    API_KEY = (userdata.get("CH_API_KEY") or "").strip()
elif IN_KAGGLE:
    ROOT = "/kaggle/working/runway_v4"; LOCAL = ROOT
    from kaggle_secrets import UserSecretsClient
    API_KEY = (UserSecretsClient().get_secret("CH_API_KEY") or "").strip()
else:
    ROOT = os.environ.get("RUNWAY_ROOT", "./runway_v4"); LOCAL = ROOT
    API_KEY = os.environ.get("CH_API_KEY", "")
if len(API_KEY) == 72 and API_KEY[:36] == API_KEY[36:]: API_KEY = API_KEY[:36]
if SMOKE: ROOT += "_smoke"; LOCAL += "_smoke"
os.makedirs(ROOT, exist_ok=True); os.makedirs(LOCAL, exist_ok=True)
if IN_KAGGLE:   # carry on from an earlier Kaggle run whose output was added to this notebook as an input
    for prev in sorted(glob.glob("/kaggle/input/**/runway_v4" + ("_smoke" if SMOKE else ""), recursive=True)):
        for f in glob.glob(prev + "/*"):
            dst = f"{ROOT}/{os.path.basename(f)}"
            if os.path.isdir(f): shutil.copytree(f, dst, dirs_exist_ok=True)      # e.g. v5/ (Gazette files) from an earlier run
            elif not os.path.exists(dst) or os.path.getsize(f) > os.path.getsize(dst): shutil.copy(f, dst)

def log(m): print(f"[{(time.time() - T0) / 60:6.1f} min | live {stats['calls']:,} cached {stats['cached']:,}] {m}", flush=True)
def jsonl(path):
    out = []
    if os.path.exists(path):
        for l in open(path):
            try: out.append(json.loads(l))
            except Exception: pass
    return out
D = lambda s: dt.date.fromisoformat(str(s)[:10]) if s and str(s)[:4].isdigit() else None

# Cache: one SQLite file on fast local disk, copied to ROOT every 10 minutes (Drive copes badly with many small files).
DB_LOCAL, DB_ROOT = f"{LOCAL}/cache.sqlite", f"{ROOT}/cache.sqlite"
if DB_LOCAL != DB_ROOT and os.path.exists(DB_ROOT) and (not os.path.exists(DB_LOCAL) or os.path.getsize(DB_ROOT) > os.path.getsize(DB_LOCAL)):
    shutil.copy(DB_ROOT, DB_LOCAL)
_db = sqlite3.connect(DB_LOCAL, check_same_thread=False, timeout=60)
_db.execute("CREATE TABLE IF NOT EXISTS c (k TEXT PRIMARY KEY, v BLOB)"); _db.commit()
_dbl = threading.Lock(); _last_sync = [time.time()]
def sync(force=False):
    if DB_LOCAL == DB_ROOT:                                   # Kaggle: the cache lives in the output folder; commit so it is kept
        if force or time.time() - _last_sync[0] > 600:
            with _dbl: _db.commit()
            _last_sync[0] = time.time()
        return
    if force or time.time() - _last_sync[0] > 600:
        with _dbl:
            _db.commit()
            try: shutil.copy(DB_LOCAL, DB_ROOT + ".tmp"); os.replace(DB_ROOT + ".tmp", DB_ROOT)
            except OSError as e: print("cache copy to Drive failed, will retry:", type(e).__name__)
        _last_sync[0] = time.time()

# ======================================================================= Companies House client
API = "https://api.company-information.service.gov.uk"
stats = {"calls": 0, "cached": 0, "errors": 0, "drive_slow": 0}

# Old v2.1/v3 downloads live as one small file each in Google Drive. Files Drive hasn't copied to this
# machine yet can take minutes each to arrive (seen 8 Dec: 200 companies took 51 minutes), so a read that
# takes longer than LEGACY_WAIT seconds is abandoned and the response is fetched from Companies House instead.
# The answer is the same either way; only the speed differs.
LEGACY_WAIT = globals().get("LEGACY_WAIT", 4)
_lpool = ThreadPoolExecutor(48)
def _legacy_read_now(p):
    try: return (open(p, "rb").read(),) if os.path.exists(p) else None
    except OSError: return None
def _legacy_read(p):
    if _lpool._work_queue.qsize() > 96:   # Drive is backed up: don't queue behind it
        stats["drive_slow"] += 1; return None
    f = _lpool.submit(_legacy_read_now, p)
    try: return f.result(timeout=LEGACY_WAIT)
    except Exception:
        stats["drive_slow"] += 1
        if stats["drive_slow"] in (1, 100, 1000) or stats["drive_slow"] % 5000 == 0:
            print(f"[Drive slow: {stats['drive_slow']:,} old downloads skipped and fetched from Companies House instead]", flush=True)
        return None
_calls, _tl = [], threading.Lock()
def _throttle():
    with _tl:
        now = time.time()
        while _calls and now - _calls[0] > 300: _calls.pop(0)
        if len(_calls) >= 580: time.sleep(300 - (now - _calls[0]) + 1)
        _calls.append(time.time())
def _key_ok():
    """True if the key still works on a plain company lookup (a large, long-standing company)."""
    for attempt in range(3):
        _throttle(); stats["calls"] += 1
        try: r = requests.get(API + "/company/00445790", auth=(API_KEY, ""), timeout=60)
        except requests.RequestException: time.sleep(30); continue
        if r.status_code == 200: return True
        if r.status_code in (401, 403): return False
        time.sleep(60 * (attempt + 1))
    return False
def api_get(url, params=None, accept=None, raw=False):
    full = url if url.startswith("http") else API + url
    key = full + "?" + json.dumps(params or {}, sort_keys=True) + str(accept)
    with _dbl: row = _db.execute("SELECT v FROM c WHERE k=?", (key,)).fetchone()
    if row is None and LEGACY:   # read-through to the v2.1/v3 per-file cache
        p = f"{LEGACY}/{hashlib.sha1(key.encode()).hexdigest()}.{'bin' if raw else 'json'}"
        row = _legacy_read(p)
    if row is not None:
        stats["cached"] += 1; data = row[0]
        if isinstance(data, bytes) and data[:2] == b"Z:": data = zlib.decompress(data[2:])
        if raw: return data or None
        out = json.loads(data); return None if isinstance(out, dict) and out.get("__404__") else out
    if not API_KEY: raise RuntimeError("No Companies House API key (CH_API_KEY secret).")
    out, last, t_first = None, "no response", time.time()
    attempt = 0
    while out is None:
        # Busy or flaky responses are waited out (up to 3 hours per request) instead of stopping the run;
        # only a rejected key stops it. Another machine using the same key causes 429s, which just slow things down.
        if time.time() - t_first > 3 * 3600: break
        attempt += 1; _throttle(); stats["calls"] += 1
        try:
            r = requests.get(full, params=params, auth=(API_KEY, ""), timeout=60, headers={"Accept": accept} if accept else {})
        except requests.RequestException as e:
            last = type(e).__name__; time.sleep(min(300, 10 * attempt)); continue
        if r.status_code == 200: out = r.content if raw else r.json(); break
        if r.status_code in (404, 410, 416): out = b"" if raw else {"__404__": True}; break
        if r.status_code in (401, 403):
            # One refused file (often an accounts document Companies House won't serve) is not a refused key:
            # check the key on a plain company lookup; if that works, treat just this file as unavailable, like a 404.
            if not _key_ok(): raise RuntimeError(f"API key rejected (HTTP {r.status_code}).")
            stats["forbidden"] = stats.get("forbidden", 0) + 1
            if stats["forbidden"] <= 20 or stats["forbidden"] % 100 == 0:
                print(f"[Companies House refused one file (HTTP {r.status_code}); key still works, skipping it: {full.split('?')[0]}]", flush=True)
            out = b"" if raw else {"__404__": True}; break
        if r.status_code == 400 and attempt >= 3: raise RuntimeError(f"Companies House rejected the request (HTTP 400) for {full}")
        stats["errors"] += 1; last = f"HTTP {r.status_code}"
        if stats["errors"] % 50 == 1: print(f"[Companies House busy: {last}, waiting; {stats['errors']} retries so far]", flush=True)
        time.sleep(min(300, (60 if r.status_code == 429 else 10) * attempt))
    if out is None: raise RuntimeError(f"Companies House kept failing ({last}) for {full}")
    blob = out if raw else json.dumps(out).encode()
    if len(blob) > 2000: blob = b"Z:" + zlib.compress(blob, 6)   # accounts documents shrink about tenfold
    with _dbl: _db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (key, blob))
    sync()
    if raw: return out or None
    return None if isinstance(out, dict) and out.get("__404__") else out

def run_batch(items, fn, path, label, key="company_number", workers=16):
    done = {r.get(key) for r in jsonl(path) if not r.get("error")}   # companies that hit an error are tried again
    todo = [x for x in items if x not in done]
    log(f"{label}: {len(done):,} done, {len(todo):,} to go")
    buf, n = [], 0
    def safe(x):
        try: return fn(x)
        except RuntimeError: raise
        except Exception as e: return {key: x, "drop": f"error {type(e).__name__}", "error": True}
    with ThreadPoolExecutor(workers) as pool:
        for c0 in range(0, len(todo), 1000):
            if (time.time() - T0) / 3600 > MAX_HOURS:
                sync(force=True); raise OutOfTime(f"{label}: stopped at {n:,}/{len(todo):,} to finish inside the time limit")
            for rec in pool.map(safe, todo[c0:c0 + 1000]):
                n += 1; buf.append(json.dumps(rec, default=str) + "\n")
                if n % 200 == 0 or n == len(todo):
                    with open(path, "a") as fh: fh.writelines(buf)
                    buf = []; log(f"{label}: {n:,}/{len(todo):,}")
    sync(force=True)

# ======================================================================= universe and sample
def search_range(sic, start, end, status=None):
    params = {"sic_codes": sic, "incorporated_from": start, "incorporated_to": end, "company_type": "ltd", "size": 5000}
    if status: params["company_status"] = status
    first = api_get("/advanced-search/companies", {**params, "start_index": 0}) or {}
    hits = int(first.get("hits", 0) or 0)
    d0, d1 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if hits > 9500 and (d1 - d0).days > 6:
        mid = d0 + (d1 - d0) / 2
        return search_range(sic, start, mid.isoformat(), status) + search_range(sic, (mid + dt.timedelta(days=1)).isoformat(), end, status)
    items = list(first.get("items", []))
    if hits > 5000: items += (api_get("/advanced-search/companies", {**params, "start_index": 5000}) or {}).get("items", [])
    return items

def sector_of(sics):
    codes = set(str(sics or "").split(","))
    for s in SECTOR_ORDER:
        if codes & set(SECTORS[s]): return s
    return None

V21_UNIVERSE = "/content/drive/MyDrive/runway_v2/v21/universe.csv"
def build_universe(sec):
    path = f"{ROOT}/universe_{sec}.csv"
    if os.path.exists(path): return pd.read_csv(path, dtype=str)
    if sec == "tech" and not SMOKE and os.path.exists(V21_UNIVERSE):   # identical companies and order to v2.1, so its cache is reused
        u = pd.read_csv(V21_UNIVERSE, dtype=str)[["company_number", "status", "sic"]]; u["name"] = ""
    else:
        rows = []
        years = range(2014, 2015) if SMOKE else range(INC_FROM, INC_TO + 1)
        for sic in (SECTORS[sec][:2] if SMOKE else SECTORS[sec]):
            for y in years:
                for it in search_range(sic, f"{y}-01-01", f"{y}-12-31"):
                    rows.append({"company_number": it.get("company_number"), "status": it.get("company_status"),
                                 "sic": ",".join(it.get("sic_codes") or []), "name": it.get("company_name", "")})
        u = pd.DataFrame(rows, columns=["company_number", "status", "sic", "name"]).drop_duplicates("company_number")
    # a company is assigned to the first sector (in SECTOR_ORDER) any of its codes belongs to, so no company is in two sectors
    u = u[u["sic"].map(sector_of) == sec] if sec != "tech" else u
    u = u[~u["company_number"].isin(V1_NUMBERS)]
    u.to_csv(path, index=False); sync(force=True)
    log(f"universe {sec}: {len(u):,} companies")
    return u

def draw_sample(u, sec):
    rng = random.Random(SEED)
    ins = u[u["status"].isin(INSOLVENT_STATUSES)]["company_number"].tolist()
    dis = u[u["status"] == "dissolved"]["company_number"].tolist(); act = u[u["status"] == "active"]["company_number"].tolist()
    if sec == "tech":   # the v2.1 rule, unchanged: every insolvent-status company plus shuffled dissolved and active ones
        rng.shuffle(dis); rng.shuffle(act); pick = (ins[:6] if SMOKE else ins) + dis[:TECH_N_DIS] + act[:TECH_N_ACT]
    else:
        ins, dis, act = sorted(ins), sorted(dis), sorted(act)
        for lst in (ins, dis, act): rng.shuffle(lst)
        pick = ins[:N_INS] + dis[:N_DIS] + act[:N_ACT]
    log(f"sample {sec}: {len(pick):,} ({min(len(ins), len(pick)):,} insolvent-status available {len(ins):,})")
    return pick

# ======================================================================= reading accounts
def _num(el):
    txt = "".join(el.itertext()).strip(); fmt = (el.get("format") or "").lower()
    if "zero" in fmt or "nil" in fmt or txt in ("-", "", "nil"): v = 0.0
    else:
        t = re.sub(r"[^\d.,]", "", txt)
        t = t.replace(".", "").replace(",", ".") if "numcommadecimal" in fmt else t.replace(",", "")
        try: v = float(t) if t else 0.0
        except ValueError: return None
    v *= 10 ** int(el.get("scale") or 0)
    return -v if el.get("sign") == "-" else v

CAP_ALIASES = ["CalledUpShareCapital", "ShareCapital", "CalledUpShareCapitalPaid", "ShareCapitalIssuedFullyPaid"]
PREM_ALIASES = ["SharePremium", "SharePremiumAccount", "SharePremiumReserve"]
EXTRA_CL = ["AccrualsDeferredIncome", "AccrualsAndDeferredIncome", "AccruedLiabilitiesDeferredIncome"]
EXTRA_LT = ["NetDefinedBenefitPensionLiability", "PensionLiabilitiesNet", "DefinedBenefitPensionLiability", "NoncontrollingInterests", "MinorityInterests"]
# Found by the reader audit (3,000 filings, Dec 2026):
FIXED_PARTS = ["PropertyPlantEquipment", "IntangibleAssets", "InvestmentsFixedAssets", "InvestmentProperty", "HeritageAssets"]   # used when no fixed-assets total is tagged
SEP_ASSETS = ["PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal"]                       # micro-entity format line D, part of net current assets
SEP_UNPAID = ["CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset"]                                # micro-entity format line A
SEP_LIABS = ["AccruedLiabilitiesNotExpressedWithinCreditorsSubtotal", "AccrualsDeferredIncomeNotExpressedWithinCreditorsSubtotal"]   # micro-entity accruals line, counted with provisions
ALIASES = {
    "fixed": ["FixedAssets", "NoncurrentAssets"], "current": ["CurrentAssets"],
    "stocks": ["Stocks", "TotalInventories", "Inventories", "StocksInventory"], "debtors": ["Debtors", "TradeDebtorsTradeReceivables", "Debtors|Current"],
    "cash": ["CashBankOnHand", "CashBankInHand", "CashAtBankAndInHand", "CashCashEquivalents"],
    "cl": ["Creditors|WithinOneYear", "CreditorsDueWithinOneYear", "CreditorsAmountsFallingDueWithinOneYear"],
    "cd": ["Creditors|AfterOneYear", "CreditorsDueAfterOneYear", "CreditorsAmountsFallingDueAfterMoreThanOneYear"],
    "prov": ["ProvisionsForLiabilitiesBalanceSheetSubtotal", "ProvisionsForLiabilitiesCharges", "ProvisionsForLiabilities", "TaxationIncludingDeferredTaxationBalanceSheetSubtotal"],
    "equity": ["Equity", "ShareholderFunds", "NetAssetsLiabilities", "NetAssetsLiabilitiesIncludingPensionAssetLiability"],
    "reserve": ["RetainedEarningsAccumulatedLosses", "ProfitLossAccountReserve", "ProfitLossAccount"],
    "nca": ["NetCurrentAssetsLiabilities"], "talcl": ["TotalAssetsLessCurrentLiabilities"],
}
def pick(f, k):
    for a in (ALIASES[k] if isinstance(k, str) else k):
        if a in f: return f[a]
    return None

# v5 (Dec 2026): some software marks the balance sheet's creditors and debtors as current / non-current financial
# instruments instead of "within one year" / "after one year". Only a fact with that one dimension counts.
FI_CUR, FI_NONCUR = re.compile(r"(\w+:)?CurrentFinancialInstruments"), re.compile(r"(\w+:)?Non-currentFinancialInstruments")

def read_doc(content):
    """One pass over an iXBRL document: undimensioned facts by date, dimensioned creditors, equity components, shares issued."""
    try: root = etree.fromstring(content, etree.XMLParser(recover=True, huge_tree=True))
    except Exception: return None
    if root is None: return None
    ctx = {}
    for c in root.iter("{*}context"):
        dims = " ".join(m.text or "" for m in c.iter("{*}explicitMember"))
        inst = c.find(".//{*}instant"); end = c.find(".//{*}endDate")
        ctx[c.get("id")] = (((inst.text if inst is not None else end.text if end is not None else "") or "").strip()[:10], dims, inst is not None)
    facts, eqbal, issued = {}, {}, {}
    for el in root.iter():
        if not isinstance(el.tag, str) or not el.tag.endswith("nonFraction"): continue
        name = (el.get("name") or "").split(":")[-1]; c = ctx.get(el.get("contextRef")); v = _num(el)
        if not c or v is None: continue
        d, dims, inst = c
        comp = "cap" if ("ShareCapital" in dims and "Premium" not in dims) else ("prem" if "SharePremium" in dims else
               ("res" if re.search(r"RetainedEarningsAccumulatedLosses|ProfitLossAccountReserve", dims) else None))
        if not dims: facts.setdefault(d, {}).setdefault(name, v)
        elif "Creditor" in name or "Creditor" in dims:
            if re.search(r"WithinOneYear", dims) or FI_CUR.fullmatch(dims.strip()): facts.setdefault(d, {}).setdefault(name + "|WithinOneYear", v)
            elif re.search(r"AfterOneYear|AfterMoreThanOneYear", dims) or FI_NONCUR.fullmatch(dims.strip()): facts.setdefault(d, {}).setdefault(name + "|AfterOneYear", v)
        elif name == "Debtors" and FI_CUR.fullmatch(dims.strip()): facts.setdefault(d, {}).setdefault("Debtors|Current", v)
        if inst and name == "Equity" and comp: eqbal.setdefault(d, {}).setdefault(comp, v)
        if not inst and re.search(r"IssueOfEquityInstruments|IssueOfShares|IncreaseDecreaseThroughIssueOfShares", name) and not re.search(r"Number|Cost", name):
            if not dims: issued.setdefault(d, v)
            elif comp: issued.setdefault(d + "|" + comp, v)
    return {"facts": facts, "eqbal": eqbal, "issued": issued}

def tidy(bs, f):
    """Deterministic repairs found by the reader audit; the website's reader (worker/worker.js, tidy) does exactly the same."""
    some = lambda names: sum(f[n] for n in names if n in f) if any(n in f for n in names) else None
    if bs["fixed"] is None and some(FIXED_PARTS) is not None: bs["fixed"] = some(FIXED_PARTS)
    sa, sl, su = some(SEP_ASSETS), some(SEP_LIABS), some(SEP_UNPAID)
    if bs["prov"] is not None and bs["prov"] < 0: bs["prov"] = -bs["prov"]   # provisions are liabilities; some software tags them negative
    if sa and bs["current"] is not None: bs["current"] += sa
    if sl: bs["prov"] = (bs["prov"] or 0) + abs(sl)   # sits below net current assets in the micro-entity format, so not a creditor line
    if su and bs["fixed"] is not None: bs["fixed"] += su
    # Negative totals filed without their minus sign (common in Companies House's own web filing): flip a total only when
    # the flipped value makes the arithmetic work and the unflipped one doesn't.
    size = abs(bs["fixed"] or 0) + abs(bs["current"] or 0) + abs(bs["cl"] or 0)
    tol = max(1000, size * 0.01); close = lambda a, b: abs(a - b) <= tol
    c, l, n, t, x = bs["current"], bs["cl"], bs["nca"], bs["talcl"], bs["fixed"]
    if None not in (c, l, n) and not close(c - l, n) and close(c - l, -n): bs["nca"] = n = -n
    if None not in (x, n, t) and not close(x + n, t) and close(x + n, -t): bs["talcl"] = -t
    elif x is None and None not in (n, t) and not close(t, n) and close(t, -n): bs["talcl"] = -t

def fix_equity_sign(bs):
    if bs["equity"] is None or bs["cl"] is None or bs["current"] is None: return
    ta = (bs["fixed"] or 0) + bs["current"]; implied = ta - bs["cl"] - (bs["cd"] or 0) - (bs["prov"] or 0)
    tol = max(1000, abs(ta) * 0.01)
    if abs(implied - bs["equity"]) > tol and abs(implied + bs["equity"]) <= tol: bs["equity"] = -bs["equity"]

def current_from_parts(f, bs):
    """v5: current assets as stocks + debtors + cash + current investments, when only the parts are tagged. Each part
    counts once (the first alias found). The website's reader does exactly the same."""
    parts = [bs["stocks"], bs["debtors"], pick(f, ALIASES["cash"]), f.get("CurrentAssetInvestments")]
    return sum(x for x in parts if x is not None) if any(x is not None for x in parts[1:3]) else None

def fix_reserve_sign(bs, f, eq):
    """v5 (figures check, Dec 2026): a loss reserve filed without its minus sign. Flip it only when share capital (plus
    premium) minus the reserve gives equity and plus the reserve does not. The website's reader does exactly the same."""
    r, e = bs["reserve"], bs["equity"]
    cap = pick(f, CAP_ALIASES) if pick(f, CAP_ALIASES) is not None else eq.get("cap")
    if None in (r, e, cap) or r <= 0: return
    prem = pick(f, PREM_ALIASES) if pick(f, PREM_ALIASES) is not None else (eq.get("prem") or 0)
    rest = e - cap - prem; tol = max(2, 0.005 * max(abs(e), abs(r), abs(cap)))
    if abs(rest + r) <= tol and abs(rest - r) > tol: bs["reserve"] = -r

def separate_accruals(bs, f, gap, ok):
    """v5 (figures check, Dec 2026): micro-entity accounts show accruals as their own line below net current assets. When
    that line is exactly what stops the balance sheet adding up, it joins provisions instead of being folded into creditors
    after one year. The website's reader does exactly the same."""
    a = pick(f, EXTRA_CL)
    if a and not ok(gap()) and bs["cd"] is not None and bs["talcl"] is not None and bs["equity"] is not None:
        g = bs["talcl"] - bs["cd"] - (bs["prov"] or 0) - bs["equity"]
        if abs(g - abs(a)) <= max(2, 0.005 * abs(a)): bs["prov"] = (bs["prov"] or 0) + abs(a)

def balance_sheet(doc, made_up):
    """v2.1 reader plus the improved balancing steps. Only figures dated within a week of the balance sheet date are used."""
    if not doc or not doc["facts"]: return None
    facts = doc["facts"]; dates = sorted(x for x in facts if x)
    near = [x for x in dates if abs((dt.date.fromisoformat(x) - made_up).days) <= 7]
    if not near: return None
    d = made_up.isoformat() if made_up.isoformat() in facts else near[-1]
    f = facts[d]; prior = [x for x in dates if x < d and (dt.date.fromisoformat(d) - dt.date.fromisoformat(x)).days > 200]
    pf = facts[prior[-1]] if prior else {}
    bs = {k: pick(f, k) for k in ALIASES}; bs["cash_prior"] = pick(pf, "cash")
    if bs["reserve"] is None: bs["reserve"] = (doc["eqbal"].get(d) or {}).get("res")   # retained earnings tagged as a component of Equity
    tidy(bs, f)
    if bs["current"] is None and bs["nca"] is not None and bs["cl"] is not None: bs["current"] = bs["nca"] + bs["cl"]
    if bs["current"] is None and bs["nca"] is None: bs["current"] = current_from_parts(f, bs)   # v5: no current-assets total tagged
    if bs["cl"] is None and bs["current"] is not None and bs["nca"] is not None: bs["cl"] = bs["current"] - bs["nca"]
    if bs["fixed"] is None and bs["talcl"] is not None and bs["nca"] is not None: bs["fixed"] = bs["talcl"] - bs["nca"]
    if bs["fixed"] is None and bs["current"] is not None: bs["fixed"] = 0.0
    if bs["cd"] is None and bs["talcl"] is not None and bs["equity"] is not None: bs["cd"] = max(bs["talcl"] - bs["equity"] - (bs["prov"] or 0), 0.0)
    if bs["current"] is None: return None
    fix_equity_sign(bs); fix_reserve_sign(bs, f, doc["eqbal"].get(d) or {})
    ta = (bs["fixed"] or 0) + bs["current"]
    gap = lambda: None if bs["equity"] is None or bs["cl"] is None else ta - bs["cl"] - (bs["cd"] or 0) - (bs["prov"] or 0) - bs["equity"]
    ok = lambda g: g is not None and abs(g) <= max(1000, abs(ta) * 0.01)
    separate_accruals(bs, f, gap, ok)   # a micro-entity accruals line is read as written, so it counts as balancing as read
    bs["balanced_as_read"] = int(ok(gap()))
    if not ok(gap()):
        if bs["nca"] is not None: bs["cl"] = bs["current"] - bs["nca"]
        elif pick(f, EXTRA_CL) is not None: bs["cl"] = (bs["cl"] or 0) + pick(f, EXTRA_CL)
    if not ok(gap()) and bs["talcl"] is not None and bs["equity"] is not None: bs["cd"] = max(bs["talcl"] - bs["equity"] - (bs["prov"] or 0), 0.0)
    if not ok(gap()) and pick(f, EXTRA_LT) is not None: bs["prov"] = (bs["prov"] or 0) + pick(f, EXTRA_LT)
    g = gap()
    if g is not None and not ok(g):
        if g > 0: bs["prov"] = (bs["prov"] or 0) + g
        else: bs["fixed"] = (bs["fixed"] or 0) - g
        bs["plugged"] = abs(g)
    # new equity raised in the year: shares issued as tagged, else the rise in share capital plus premium, else equity minus reserve
    raised = doc["issued"].get(d)
    if raised is None and (d + "|cap") in doc["issued"]: raised = doc["issued"].get(d + "|cap", 0) + doc["issued"].get(d + "|prem", 0)
    if raised is None and prior:
        p = prior[-1]; eb = doc["eqbal"]
        cap_c = pick(f, CAP_ALIASES) if pick(f, CAP_ALIASES) is not None else (eb.get(d) or {}).get("cap")
        cap_p = pick(pf, CAP_ALIASES) if pick(pf, CAP_ALIASES) is not None else (eb.get(p) or {}).get("cap")
        pr_c = pick(f, PREM_ALIASES) if pick(f, PREM_ALIASES) is not None else (eb.get(d) or {}).get("prem")
        pr_p = pick(pf, PREM_ALIASES) if pick(pf, PREM_ALIASES) is not None else (eb.get(p) or {}).get("prem")
        if cap_c is not None and cap_p is not None: raised = (cap_c + (pr_c or 0)) - (cap_p + (pr_p or 0))
        elif None not in (bs["equity"], pick(pf, "equity"), bs["reserve"], pick(pf, "reserve")):
            raised = (bs["equity"] - pick(pf, "equity")) - (bs["reserve"] - pick(pf, "reserve"))
    bs["raised"] = raised; bs["date"] = d
    return bs

# ======================================================================= one company
def months_between(a, b): return (b.year - a.year) * 12 + (b.month - a.month) + (b.day - a.day) / 30.4
def all_filings(num):
    items, start = [], 0
    while True:
        page = api_get(f"/company/{num}/filing-history", {"items_per_page": 100, "start_index": start})
        if not page: break
        batch = page.get("items", []) or []; items += batch; start += len(batch)
        if not batch or start >= int(page.get("total_count", 0) or 0) or start >= 500: break
    return items
def insolvency_start(num):
    data = api_get(f"/company/{num}/insolvency")
    if not data: return None, None
    best = None
    for case in data.get("cases", []) or []:
        ds = [x.get("date") for x in case.get("dates", []) if x.get("date")]
        if ds:
            s = min(dt.date.fromisoformat(x[:10]) for x in ds)
            if best is None or s < best[0]: best = (s, case.get("type", ""))
    return best if best else (None, None)
def acc_kind(desc):
    desc = (desc or "").lower()
    return "micro" if "micro" in desc else "full" if ("full" in desc or "group" in desc) else "small"
def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12); y += d.year; m += 1
    return dt.date(y, m, min(d.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]))
COVID_LO, COVID_HI = dt.date(2020, 6, 27), dt.date(2021, 4, 5)   # amendment 4: Companies etc. (Filing Requirements) (Temporary Modifications) Regulations 2020
def covid(d): return d is not None and COVID_LO <= d <= COVID_HI
def conf_grace(made_up_date): return 42 if covid(made_up_date + dt.timedelta(days=14)) else 14
def charge_public(created_on): return created_on + dt.timedelta(days=31 if covid(created_on + dt.timedelta(days=21)) else 21)
def due_date(a, accts, created, aa01):
    """Companies House deadline for a private company (amendment 3). First accounts covering more than 12 months: the later of
    21 months after incorporation and 3 months after the balance sheet date. Any other accounts, including first accounts
    covering 12 months or less: 9 calendar months after the balance sheet date. After a change of accounting date (AA01) filed
    between 12 months before and 9 months after the balance sheet date: the later of that deadline and 3 months after the AA01."""
    due = add_months(a["made_up"], 9)
    # first accounts: none earlier on the register, and the period can't run past 18 months from incorporation (older
    # companies whose early accounts are missing from the record are not treated as first-time filers)
    first = created and not any(b["made_up"] < a["made_up"] for b in accts) and a["made_up"] <= add_months(created, 18)
    if first and a["made_up"] > add_months(created, 12):
        due = max(add_months(created, 21), add_months(a["made_up"], 3))
    for d in aa01:
        if a["made_up"] - dt.timedelta(days=365) <= d <= a["made_up"] + dt.timedelta(days=274): due = max(due, add_months(d, 3))
    if covid(due): due = add_months(due, 3)   # amendment 4: deadlines from 27 Jun 2020 to 5 Apr 2021 got 3 more months
    return due
def window(filings, end, months=24):
    lo = end - dt.timedelta(days=int(months * 30.44))
    for f in filings:
        d = D(f.get("date"))
        if d and lo <= d <= end: yield f, d
def filing_signals(filings, a, accts, created, aa01, end=None):
    end = end or a["filed"]; w = list(window(filings, end))
    conf_late = sum(1 for f, d in w if f.get("type") in ("CS01", "AR01") and (f.get("description_values") or {}).get("made_up_date")
                    and (d - D(f["description_values"]["made_up_date"])).days > conf_grace(D(f["description_values"]["made_up_date"])))
    ds01 = sorted(d for f, d in w if f.get("type") == "DS01")
    prev = [b for b in accts if b["made_up"] < a["made_up"]]
    pb = max(prev, key=lambda b: b["made_up"]) if prev else None
    return {"days_late": max(0, (a["filed"] - due_date(a, accts, created, aa01)).days),
            "prev_days_late": max(0, (pb["filed"] - due_date(pb, accts, created, aa01)).days) if pb else None,
            "sh01_24m": sum(1 for f, d in w if f.get("type") == "SH01"),
            "mr01_24m": sum(1 for f, d in w if f.get("type") == "MR01"),
            "tm01_24m": sum(1 for f, d in w if f.get("type") in ("TM01", "TM02")),
            "conf_late_24m": conf_late,
            "aud_24m": sum(1 for f, d in w if f.get("category") == "auditors"),
            "ad01_24m": sum(1 for f, d in w if f.get("type") == "AD01"),
            "gaz1_24m": sum(1 for f, d in w if (f.get("type") or "").startswith("GAZ1")),
            "ds_withdrawn_24m": sum(1 for f, d in w if f.get("type") == "DS02" and any(x <= d for x in ds01))}

def observe(num, a, accts, filings, created, aa01):
    meta = api_get(a["meta"])
    if not meta or "application/xhtml+xml" not in (meta.get("resources") or {}): return {"drop": "no iXBRL (paper accounts)"}
    content = api_get(meta["links"]["document"], accept="application/xhtml+xml", raw=True)
    bs = balance_sheet(read_doc(content) if content else None, a["made_up"])
    if not bs: return {"drop": "accounts not readable"}
    rec = {"made_up": a["made_up"].isoformat(), "filed": a["filed"].isoformat(), "kind": a["kind"],
           "age": months_between(created, a["made_up"]) / 12 if created else None, "drop": None}
    rec.update(filing_signals(filings, a, accts, created, aa01))
    rec.update({k: bs.get(k) for k in ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve",
                                       "cash_prior", "raised", "balanced_as_read", "plugged"]})
    return rec

def accounts_list(filings):
    accts = sorted([{"made_up": D((f.get("description_values") or {}).get("made_up_date")), "filed": D(f.get("date")),
                     "meta": (f.get("links") or {}).get("document_metadata"), "kind": acc_kind(f.get("description"))}
                    for f in filings if f.get("category") == "accounts" and (f.get("description_values") or {}).get("made_up_date")
                    and f.get("date") and (f.get("links") or {}).get("document_metadata")], key=lambda a: a["made_up"])
    return accts, [D(f.get("date")) for f in filings if f.get("type") == "AA01" and f.get("date")]

def refresh_lateness(recs, workers=16):
    """Amendments 3 and 4: recompute days_late, prev_days_late and conf_late_24m with the corrected deadline rules, from the
    cached filing histories (the downloads stored them under the old rules). Returns how many values changed."""
    changed = {"days_late": 0, "prev_days_late": 0, "conf_late_24m": 0, "records": 0, "no_history": 0}
    todo = [r for r in recs if not r.get("drop") and r.get("made_up")]
    def one(r):
        filings = all_filings(r["company_number"])
        if not filings: return r, None
        accts, aa01 = accounts_list(filings); created = D(r.get("created")); out = []
        for obs in [r] + ([r["h24"]] if isinstance(r.get("h24"), dict) and r["h24"].get("made_up") else []):
            a = next((x for x in accts if x["made_up"].isoformat() == obs["made_up"] and x["filed"].isoformat() == obs["filed"]), None)
            if a is not None: out.append((obs, filing_signals(filings, a, accts, created, aa01)))
        return r, out
    with ThreadPoolExecutor(workers) as pool:
        for n, (r, out) in enumerate(pool.map(one, todo), 1):
            if out is None: changed["no_history"] += 1
            else:
                for obs, new in out:
                    for k in ("days_late", "prev_days_late", "conf_late_24m"):
                        if obs.get(k) != new[k]: changed[k] += 1; obs[k] = new[k]
                changed["records"] += 1
            if n % 1000 == 0 or n == len(todo): log(f"filing lateness recomputed: {n:,}/{len(todo):,}")
    return changed

def process(num, sector):
    prof = api_get(f"/company/{num}")
    if not prof: return {"company_number": num, "sector": sector, "drop": "no profile"}
    created = D(prof.get("date_of_creation")); status = prof.get("company_status", "")
    fail_date, case_type = None, None
    if prof.get("has_insolvency_history"):
        fail_date, case_type = insolvency_start(num)
        if fail_date is None or case_type not in FAIL_CASE_TYPES: return {"company_number": num, "sector": sector, "drop": f"case type {case_type}"}
    elif status != "active":
        return {"company_number": num, "sector": sector, "drop": "closed without insolvency"}
    filings = all_filings(num)
    accts, aa01 = accounts_list(filings)
    obs = {}
    if fail_date is not None:
        c = [a for a in accts if a["filed"] < fail_date]
        if c:
            a = max(c, key=lambda x: x["filed"]); gap = months_between(a["filed"], fail_date)
            obs = {12: (a, int(gap <= 12)), 24: (a, int(gap <= 24))}
    else:
        r = random.Random(f"{SEED}-{num}")
        e12 = [a for a in accts if FIRST_FILED <= a["filed"] <= FOLLOW_END[12]]
        if e12:
            a12 = r.choice(e12); obs[12] = (a12, 0)
            e24 = [a for a in accts if FIRST_FILED <= a["filed"] <= FOLLOW_END[24]]
            if a12["filed"] <= FOLLOW_END[24]: obs[24] = (a12, 0)
            elif e24: obs[24] = (r.choice(e24), 0)
    if 12 not in obs: return {"company_number": num, "sector": sector, "drop": "no eligible accounts"}
    sh01 = sorted(D(f["date"]) for f in filings if f.get("type") == "SH01" and f.get("date"))
    rec = {"company_number": num, "sector": sector, "name": prof.get("company_name", ""), "created": created.isoformat() if created else None,
           "status": status, "fail_date": fail_date.isoformat() if fail_date else None, "case_type": case_type,
           "sh01_dates": [d.isoformat() for d in sh01]}
    a12, lab12 = obs[12]
    o12 = observe(num, a12, accts, filings, created, aa01); rec.update(o12); rec["label"] = lab12
    if o12.get("drop"): return rec
    if 24 in obs:
        a24, lab24 = obs[24]
        rec["h24"] = {**(o12 if a24 is a12 else observe(num, a24, accts, filings, created, aa01)), "label": lab24}
    return rec

# ======================================================================= directors, charges, grants
def _pages(url, per=100, cap=500):
    items, start = [], 0
    while True:
        page = api_get(url, {"items_per_page": per, "start_index": start})
        if not page: break
        batch = page.get("items", []) or []; items += batch; start += len(batch)
        if not batch or start >= int(page.get("total_results", page.get("total_count", 0)) or 0) or start >= cap: break
    return items
WINDOW = {}
def people(num):
    lo, hi = WINDOW.get(num, (None, None))
    def near(on, off):
        if lo is None: return True
        on, off = D(on), D(off)
        return (on is None or on <= hi + dt.timedelta(days=214)) and (off is None or off >= lo - dt.timedelta(days=731))
    charges = [{"created_on": c.get("created_on"), "entitled": [p.get("name") for p in (c.get("persons_entitled") or [])]}
               for c in _pages(f"/company/{num}/charges")]
    officers = []
    for o in _pages(f"/company/{num}/officers"):
        if o.get("officer_role") not in DIRECTOR_ROLES: continue
        link = ((o.get("links") or {}).get("officer") or {}).get("appointments"); apps = []
        if FETCH_APPOINTMENTS and link and near(o.get("appointed_on"), o.get("resigned_on")):
            for x in (api_get(link, {"items_per_page": 50}) or {}).get("items", []) or []:
                to = x.get("appointed_to") or {}
                apps.append({"company_number": to.get("company_number"), "status": to.get("company_status"),
                             "on": x.get("appointed_on") or x.get("appointed_before"), "off": x.get("resigned_on")})
        officers.append({"on": o.get("appointed_on"), "off": o.get("resigned_on"), "apps": apps})
    return {"company_number": num, "charges": charges, "officers": officers}
def other_case(num):
    d, t = insolvency_start(num)
    return {"company_number": num, "start": d.isoformat() if d else None, "type": t}

def fetch_grants():
    try:
        pg = requests.get("https://www.ukri.org/publications/innovate-uk-funded-projects-since-2004/", timeout=60, headers={"User-Agent": "Mozilla/5.0"}).text
        urls = sorted(set(u for u in re.findall(r'https://www\.ukri\.org/wp-content/uploads/[^"\']+\.xlsx', pg) if "unded" in u))
    except Exception as e:
        urls = []; log(f"grants page unreadable: {type(e).__name__}")
    for u in urls:
        p = f"{ROOT}/iuk_{os.path.basename(u)}"
        if not os.path.exists(p):
            try:
                r = requests.get(u, timeout=600, headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code == 200 and len(r.content) > 100_000: open(p, "wb").write(r.content)
            except Exception as e: log(f"grant file failed: {type(e).__name__}")
    log(f"grant files: {sorted(os.path.basename(p) for p in glob.glob(f'{ROOT}/iuk_*.xlsx'))}")

# ======================================================================= collect
def collect():
    fetch_grants()
    for sec in RUN_SECTORS:
        u = build_universe(sec); sample = draw_sample(u, sec)
        rec_path = f"{ROOT}/records_{sec}.jsonl"
        run_batch(sample, lambda n: process(n, sec), rec_path, f"{sec} companies")
        kept = [r for r in jsonl(rec_path) if not r.get("drop") and r.get("label") is not None]
        for r in kept:
            ds = [D(r["filed"])] + ([D(r["h24"]["filed"])] if isinstance(r.get("h24"), dict) and r["h24"].get("filed") else [])
            WINDOW[r["company_number"]] = (min(ds), max(ds))
        log(f"{sec}: kept {len(kept):,} ({sum(r['label'] for r in kept):,} failed within 12 months)")
        run_batch([r["company_number"] for r in kept], people, f"{ROOT}/people_{sec}.jsonl", f"{sec} directors and charges")
        others = set()
        for r in jsonl(f"{ROOT}/people_{sec}.jsonl"):
            for o in r.get("officers", []) or []:
                for a in o.get("apps", []) or []:
                    if a.get("status") in INSOLVENT_STATUSES and a.get("company_number") != r["company_number"]: others.add(a["company_number"])
        run_batch(sorted(others), other_case, f"{ROOT}/other_{sec}.jsonl", f"{sec} directors' other insolvent companies")
        summary = {"sector": sec, "minutes": round((time.time() - T0) / 60, 1), "live_calls": stats["calls"], "universe": len(u),
                   "sampled": len(sample), "kept": len(kept), "failed": sum(r["label"] for r in kept)}
        json.dump(summary, open(f"{ROOT}/collect_{sec}.json", "w"), default=str)
        print("RUNWAY_V4_COLLECT:" + json.dumps(summary, default=str), flush=True)

# ======================================================================= features and training (no downloads)
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score

NUM_COLS = ["fixed", "current", "stocks", "debtors", "cash", "cl", "cd", "prov", "equity", "reserve", "cash_prior", "raised", "age",
            "days_late", "prev_days_late", "sh01_24m", "mr01_24m", "tm01_24m", "conf_late_24m", "aud_24m", "ad01_24m", "gaz1_24m", "ds_withdrawn_24m"]
def build(df):
    d = df[df["drop"].isna()].copy() if "drop" in df else df.copy()
    for c in NUM_COLS + ["kind", "made_up", "filed", "label", "sector"]:
        if c not in d: d[c] = np.nan
    for c in NUM_COLS: d[c] = pd.to_numeric(d[c], errors="coerce")
    nil = lambda s: s.fillna(0)
    ta = d["fixed"].fillna(0) + d["current"]; tl = d["cl"] + nil(d["cd"]) + nil(d["prov"])
    def div(a, b):
        out = a / b.replace(0, np.nan); out[(b == 0) & (a > 0)] = np.inf; return out
    d["TA"] = ta
    d["X2"] = div(tl, ta); d["X3"] = div(d["current"] - d["cl"], ta); d["X4"] = div(d["current"], d["cl"])
    d["X6"] = div(d["reserve"], ta); d["X8"] = div(d["equity"], tl); d["X10"] = div(d["equity"], ta)
    d["X40"] = div(d["current"] - nil(d["stocks"]) - d["debtors"], d["cl"]); d["X51"] = div(d["cl"], ta)
    d["cash_change"] = div(d["cash"] - d["cash_prior"], ta)
    d["acc_micro"] = (d["kind"] == "micro").astype(int); d["acc_full"] = (d["kind"] == "full").astype(int)
    d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
    for s in NEW_SECTORS: d[f"sec_{s}"] = (d["sector"] == s).astype(int)
    return d
def filters(d):
    d = d[d["TA"] >= MIN_TOTAL_ASSETS]; d = d[d["age"].fillna(0) >= 1]
    return d[d[RATIOS].replace([np.inf, -np.inf], 1.0).notna().sum(axis=1) >= 6]

def bank_rate(d):
    r = BANK_RATE[0][1]
    for a, b in BANK_RATE:
        if a <= d: r = b
    return r
def _norm(s): return re.sub(r"\b(limited|ltd)\b|[^a-z0-9]", "", str(s).lower())
def load_grants():
    crn, nm = {}, {}
    for p in glob.glob(f"{ROOT}/iuk_*.xlsx"):
        try:
            x = pd.read_excel(p); cols = {c.lower(): c for c in x.columns}
            c_crn = next((cols[c] for c in cols if "registration" in c or c in ("crn", "company number")), None)
            c_nm = next((cols[c] for c in cols if "participant name" in c), None)
            c_st = next((cols[c] for c in cols if "start" in c and "date" in c), None)
            c_amt = next((cols[c] for c in cols if "grant" in c and "offer" in c), None)
            if c_st is None: continue
            for _, r in x.iterrows():
                d = pd.to_datetime(r[c_st], errors="coerce")
                if pd.isna(d): continue
                v = (d.date(), float(pd.to_numeric(r[c_amt], errors="coerce") or 0) if c_amt else 0.0)
                k = str(r[c_crn]).split(".")[0].strip() if c_crn is not None and pd.notna(r[c_crn]) else ""
                if k: crn.setdefault(k.zfill(8) if k.isdigit() else k.upper(), []).append(v)
                elif c_nm is not None and pd.notna(r[c_nm]): nm.setdefault(_norm(r[c_nm]), []).append(v)
        except Exception as e: log(f"grant file unreadable: {os.path.basename(p)} {type(e).__name__}")
    return crn, nm

def add_v3_features(d, PEOPLE, OTHER, GR):
    crn, nm = GR; rows = []
    for _, r in d.iterrows():
        num, filed, made_up = r["company_number"], D(r["filed"]), D(r["made_up"]); o = {}
        sh = [D(x) for x in (r.get("sh01_dates") or []) if D(x) and D(x) <= filed]; created = D(r.get("created"))
        o["raised_ta"] = r["raised"] / r["TA"] if pd.notna(r.get("raised")) and r["TA"] > 0 else np.nan
        o["never_raised"] = int(not sh)
        o["months_since_raise"] = months_between(sh[-1], filed) if sh else (months_between(created, filed) if created else np.nan)
        if pd.isna(r["cash"]) or pd.isna(r["cash_prior"]): o["cash_left_m"] = np.nan
        else:
            burn = (r["cash_prior"] - r["cash"]) / 12
            o["cash_left_m"] = 60.0 if burn <= 0 else float(np.clip(r["cash"] / burn - months_between(made_up, filed), -24, 60))
        o["bank_rate"] = bank_rate(filed); o["bank_rate_chg"] = bank_rate(filed) - bank_rate(filed - dt.timedelta(days=365))
        p = PEOPLE.get(num)
        for k in BACK + PEOP: o[k] = np.nan
        if p:
            o["vd_lender"] = int(any(D(c.get("created_on")) and charge_public(D(c["created_on"])) <= filed and any(v in str(n).lower() for n in c.get("entitled") or [] for v in VD_NAMES) for c in p.get("charges") or []))
            serving = [x for x in p.get("officers") or [] if D(x.get("on")) and D(x["on"]) <= filed and (not D(x.get("off")) or D(x["off"]) > filed)]
            if serving:
                conc, prior, fail = [], [], 0
                for x in serving:
                    apps = [a for a in x.get("apps") or [] if a.get("company_number") and a["company_number"] != num]
                    conc.append(sum(1 for a in apps if D(a.get("on")) and D(a["on"]) <= filed and (not D(a.get("off")) or D(a["off"]) > filed)))
                    before = {a["company_number"] for a in apps if D(a.get("on")) and D(a["on"]) < filed}
                    prior.append(len(before)); fail |= int(any(OTHER.get(c) and OTHER[c] < filed for c in before))
                o.update({"n_directors": len(serving), "investor_director": int(max(conc) >= 5), "max_prior_cos": max(prior), "prior_failure": fail})
        g = [v for v in crn.get(str(num).zfill(8), []) + nm.get(_norm(r.get("name", "")), []) if v[0] <= filed]
        o["iuk_grant"] = int(bool(g)) if (crn or nm) else np.nan; o["iuk_total"] = math.log1p(sum(a for _, a in g)) if (crn or nm) else np.nan
        rows.append(o)
    return pd.concat([d.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

ALL = RATIOS + SIGNALS + FUND + BACK + PEOP + GRNT + ECON
INTER = ["X2", "X3", "X10", "days_late"]
def fit_rules(X):
    Xc = X.replace([np.inf, -np.inf], np.nan)
    return {"median": Xc.median(), "lo": Xc.quantile(.01), "hi": Xc.quantile(.99)}
def clean(X, r):
    X = X.copy()
    for c in X.columns: X[c] = X[c].replace(np.inf, r["hi"][c]).replace(-np.inf, r["lo"][c]).fillna(r["median"][c]).clip(r["lo"][c], r["hi"][c])
    return X.fillna(0)
def with_inter(X):
    X = X.copy()
    for s in SECT:
        for c in INTER: X[f"{c}*{s}"] = X[c] * X[s]
    return X
CANDS = {"LR-base": ("lr", RATIOS + SIGNALS + SECT), "LR-all": ("lr", ALL + SECT), "LR-int": ("lri", ALL + SECT),
         "HGB": ("hgb", ALL + SECT), "LGBM": ("lgbm", ALL + SECT), "XGB": ("xgb", ALL + SECT)}
SIMPLE = ["LR-base", "LR-all", "LR-int", "HGB", "LGBM", "XGB"]   # order of simplicity for the 0.005 tie rule
def fit(kind, cols, df):
    cols = [c for c in cols if df[c].replace([np.inf, -np.inf], np.nan).notna().any()]   # skip inputs with no data at all
    y = df["label"].values; rules = fit_rules(df[cols]); X = clean(df[cols], rules)
    if kind in ("lr", "lri"):
        X = with_inter(X) if kind == "lri" else X
        m = Pipeline([("s", StandardScaler()), ("m", LogisticRegression(class_weight="balanced", max_iter=5000))]).fit(X, y)
        tf = (lambda Z: with_inter(clean(Z[cols], rules))) if kind == "lri" else (lambda Z: clean(Z[cols], rules))
        return (lambda Z: m.predict_proba(tf(Z))[:, 1]), m, (rules, cols)
    if kind == "hgb":
        m = HistGradientBoostingClassifier(max_depth=3, max_iter=300, learning_rate=0.05, min_samples_leaf=50, class_weight="balanced", random_state=SEED).fit(X, y)
        return (lambda Z: m.predict_proba(clean(Z[cols], rules))[:, 1]), m, (rules, cols)
    def rawX(Z): return Z[cols].replace(np.inf, 1e12).replace(-np.inf, -1e12)
    if kind == "lgbm":
        import lightgbm as lgb
        m = lgb.LGBMClassifier(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=50, subsample=0.8, subsample_freq=1,
                               colsample_bytree=0.8, reg_lambda=1.0, class_weight="balanced", random_state=SEED, verbose=-1).fit(rawX(df), y)
        return (lambda Z: m.predict_proba(rawX(Z))[:, 1]), m, (rules, cols)
    import xgboost as xgb
    m = xgb.XGBClassifier(max_depth=4, n_estimators=400, learning_rate=0.03, min_child_weight=5, subsample=0.8, colsample_bytree=0.8,
                          scale_pos_weight=float((y == 0).sum() / max((y == 1).sum(), 1)), random_state=SEED, eval_metric="auc").fit(rawX(df), y)
    return (lambda Z: m.predict_proba(rawX(Z))[:, 1]), m, (rules, cols)

def boot(y, s, n=2000):
    y, s = np.asarray(y), np.asarray(s, float); r = np.random.default_rng(SEED)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    if len(pos) < 2 or len(neg) < 2: return [np.nan] * 3
    v = [roc_auc_score(y[i], s[i]) for i in (np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))] for _ in range(n))]
    return [round(roc_auc_score(y, s), 4), round(np.percentile(v, 2.5), 4), round(np.percentile(v, 97.5), 4)]
def pdiff(y, a, b, n=2000):
    y, a, b = map(np.asarray, (y, a, b)); r = np.random.default_rng(SEED); pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]; d = []
    if len(pos) < 2 or len(neg) < 2: return [np.nan] * 3
    for _ in range(n):
        i = np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))]; d.append(roc_auc_score(y[i], a[i]) - roc_auc_score(y[i], b[i]))
    return [round(roc_auc_score(y, a) - roc_auc_score(y, b), 4), round(np.percentile(d, 2.5), 4), round(np.percentile(d, 97.5), 4)]
def split(df, r): return df[(df["filed_d"] >= r[0]) & (df["filed_d"] <= r[1])]

def v21_scores(df):
    """The published v2.1 tech model, unchanged (model/model.json), applied to these companies."""
    m = requests.get("https://raw.githubusercontent.com/LourencoWang/runway/main/model/model.json", timeout=60).json()
    R = m["rules"]; z = np.full(len(df), m["intercept"], float)
    for k, f in enumerate(m["features"]):
        v = pd.to_numeric(df[f], errors="coerce").replace(np.inf, R["hi"][f]).replace(-np.inf, R["lo"][f]).fillna(R["median"][f]).clip(R["lo"][f], R["hi"][f])
        z += m["coef"][k] * (v.values - m["mean"][k]) / m["scale"][k]
    return 1 / (1 + np.exp(-z))

EXTRA_DIRS = globals().get("EXTRA_DIRS", [])   # other folders holding records_*.jsonl etc. (e.g. a Kaggle run's output)
def gather(prefix):
    out, seen = [], set()
    for d in [ROOT] + list(EXTRA_DIRS):
        for p in sorted(glob.glob(f"{d}/{prefix}_*.jsonl")):
            for r in reversed(jsonl(p)):   # newest line wins; error lines are ignored
                if r.get("error"): continue
                if r.get("company_number") not in seen: seen.add(r.get("company_number")); out.append(r)
    return out
def recall_at_fpr(y, s, fpr=0.10, n=1000):
    """Share of failures scored above the level that flags `fpr` of survivors, with a 95% bootstrap interval."""
    y, s = np.asarray(y), np.asarray(s)
    def one(yy, ss):
        if yy.sum() == 0 or (yy == 0).sum() == 0: return np.nan
        return float((ss[yy == 1] >= np.quantile(ss[yy == 0], 1 - fpr)).mean())
    rng = np.random.default_rng(42); b = [one(y[i], s[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(n))]
    return [round(one(y, s), 3), round(float(np.nanpercentile(b, 2.5)), 3), round(float(np.nanpercentile(b, 97.5)), 3), int(y.sum())]
def train():
    ALLREC = [r for r in gather("records") if r.get("sector") in SECTOR_ORDER]
    lat = refresh_lateness(ALLREC); log("filing lateness recomputed (amendments 3 and 4): " + json.dumps(lat))
    recs = pd.DataFrame(ALLREC)
    PEOPLE = {r["company_number"]: r for r in gather("people") if not r.get("error")}
    OTHER = {r["company_number"]: D(r.get("start")) for r in gather("other")}
    GR = load_grants()
    base = recs.drop(columns=[c for c in ["h24"] if c in recs])
    d12 = filters(build(base)); d12 = add_v3_features(d12, PEOPLE, OTHER, GR)
    h = [{**r["h24"], **{k: r[k] for k in ("company_number", "sector", "name", "created", "sh01_dates")}} for r in ALLREC if isinstance(r.get("h24"), dict)]
    d24 = add_v3_features(filters(build(pd.DataFrame(h))), PEOPLE, OTHER, GR) if h else pd.DataFrame()
    tr, va, te = split(d12, TRAIN), split(d12, VAL), split(d12, TEST)
    res = {"stage": STAGE, "lateness_recomputed": lat, "rows": {n: {"n": len(x), "failed": int(x["label"].sum()), "by_sector": x.groupby("sector")["label"].agg(["count", "sum"]).astype(int).to_dict("index")}
                                    for n, x in (("train", tr), ("validation", va), ("test", te))},
           "reader": {"balanced_as_read": round(float(d12["balanced_as_read"].mean()), 3), "plugged": round(float(d12["plugged"].notna().mean()), 3)},
           "coverage": {s: {"directors": round(float(g["n_directors"].notna().mean()), 3), "raised": round(float(g["raised_ta"].notna().mean()), 3),
                            "grant": round(float(g["iuk_grant"].fillna(0).mean()), 3), "vd_lender": round(float(g["vd_lender"].fillna(0).mean()), 3)}
                        for s, g in d12.groupby("sector")}}
    log("rows: " + json.dumps(res["rows"], default=str)[:600])
    if min(tr["label"].sum(), va["label"].sum(), te["label"].sum()) < 2:
        log("Too few failures to fit (expected in the smoke test)."); res["note"] = "too few failures"
    else:
        val = {k: boot(va["label"], fit(kind, cols, tr)[0](va)) for k, (kind, cols) in CANDS.items()}
        res["val"] = val; log("validation: " + json.dumps(val))
        best = max(val, key=lambda k: val[k][0])
        chosen = next(k for k in SIMPLE if val[k][0] >= val[best][0] - 0.005); res["chosen"] = chosen; log(f"chosen on validation: {chosen}")
        kind, cols = CANDS[chosen]; final = pd.concat([tr, va], ignore_index=True)
        s_new, model, (rules, used) = fit(kind, cols, final); s_base = fit(*CANDS["LR-base"], final)[0]
        newm = te["sector"] != "tech"; tn = te[newm]; y = tn["label"].values
        res["test_new_sectors"] = {"n": int(len(tn)), "failed": int(y.sum()), "auc": boot(y, s_new(tn)), "auc_lr_base": boot(y, s_base(tn)),
                                   "diff_vs_lr_base": pdiff(y, s_new(tn), s_base(tn)), "v21_tech_model_unchanged": boot(y, v21_scores(tn))}
        res["test_by_sector"] = {s: {"n": int(len(g)), "failed": int(g["label"].sum()), "auc": boot(g["label"].values, s_new(g)),
                                     "auc_lr_base": boot(g["label"].values, s_base(g))} for s, g in te.groupby("sector")}
        res["test_by_sector"].get("tech", {})["note"] = "reused test set (fourth look)"
        # Exploratory (amendment 4): insolvency reporting lag, and recall at a fixed false-alarm rate with intervals
        lagm = pd.to_datetime(tn["filed"]) <= pd.Timestamp("2025-09-30")
        res["exploratory_reporting_lag"] = {"note": "new-sector test restricted to accounts filed by 30 Sep 2025, so every outcome had 2+ extra months to be reported",
                                            "n": int(lagm.sum()), "failed": int(tn[lagm]["label"].sum()), "auc": boot(tn[lagm]["label"].values, s_new(tn[lagm]))}
        res["exploratory_recall_at_10pct_fpr"] = {sx: recall_at_fpr(g["label"].values, s_new(g)) for sx, g in te.groupby("sector")}
        log("TEST new sectors: " + json.dumps(res["test_new_sectors"])); log("TEST by sector: " + json.dumps(res["test_by_sector"]))
        abl = {}
        for gname, gc in (("funding", FUND), ("backers", BACK), ("directors", PEOP), ("grants", GRNT), ("economy", ECON), ("sector", SECT)):
            if set(gc) & set(cols): abl[gname] = pdiff(y, s_new(tn), fit(kind, [c for c in cols if c not in gc], final)[0](tn))
        res["ablation_test_exploratory"] = abl
        if len(d24):
            t24 = split(d24, (TEST[0], FOLLOW_END[24])); f24 = pd.concat([split(d24, TRAIN), split(d24, VAL)]); n24 = t24[t24["sector"] != "tech"]
            res["test_new_sectors_24m"] = {"auc": boot(n24["label"].values, fit(kind, cols, f24)[0](n24)), "auc_lr_base": boot(n24["label"].values, fit(*CANDS["LR-base"], f24)[0](n24))}
        res["ship_sectors"] = [s for s, v in res["test_by_sector"].items() if v["auc"][1] == v["auc"][1] and v["auc"][1] > 0.60]
        res["ship_model"] = bool(res["test_new_sectors"]["auc"][0] >= res["test_new_sectors"]["auc_lr_base"][0])
        # artefacts for the website: the refit model, its cleaning rules, and within-sector score cut-offs from training companies
        import pickle
        pickle.dump({"chosen": chosen, "kind": kind, "cols": used, "model": model, "rules": rules}, open(f"{ROOT}/model_v4.pkl", "wb"))
        sc = pd.Series(s_new(final), index=final.index)
        res["sector_cuts"] = {s: {"high": float(sc[g.index].quantile(.9)), "medium": float(sc[g.index].quantile(.7))} for s, g in final.groupby("sector")}
    d12.to_pickle(f"{ROOT}/features_12m.pkl")
    json.dump(res, open(f"{ROOT}/results_v4.json", "w"), default=str); sync(force=True)
    print("RUNWAY_V4_JSON:" + json.dumps(res, default=str, separators=(",", ":")))

# ======================================================================= run
if STAGE in ("smoke", "collect"):
    try: collect()
    except OutOfTime as e:
        _db.commit(); sync(force=True)
        print(f"RUNWAY_V4_PAUSED: {e}. Everything so far is saved; start the next run (with this run's output attached) to carry on.")
        STAGE = "paused"
if STAGE in ("smoke", "train"): train()
