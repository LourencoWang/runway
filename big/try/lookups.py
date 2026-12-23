import json, time, urllib.request
out = open("/tmp/lookups.jsonl", "w")
for n in json.load(open("big/try/list2.json")):
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.runwaycheck.co.uk/lookup?company={n}&history=0&v=7", headers={"Origin": "https://runwaycheck.co.uk", "User-Agent": "Mozilla/5.0"}), timeout=60))
        r = {"n": n, "sics": d["company"]["sics"], "filing": d["filing"], "bs": d["balanceSheet"]}
    except Exception as e: r = {"n": n, "err": str(e)[:200]}
    out.write(json.dumps(r) + "\n"); time.sleep(4)
