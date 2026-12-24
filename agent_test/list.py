# Builds a varied candidate list for a site test from Companies House's free register file, the accounts archive and Gazette data.
import collections, csv, glob, gzip, hashlib, io, json, os, re, urllib.request, zipfile
h=lambda n:hashlib.sha256(("agent-site|"+n).encode()).hexdigest()
def nn(s):
    s=s.lower().replace("&"," and "); s=re.sub(r"\b(limited|ltd|plc|public limited company|p\.l\.c\.?|p l c)(?=\W|$)"," ",s); return re.sub(r"[^a-z0-9]","",s)
NAMES={nn(x):x for x in open("agent_test/names.txt").read().strip().split("|") if x.strip()}
A={}
for p in sorted(glob.glob("work/archive/*.jsonl.gz")):
    for line in gzip.open(p,"rt",encoding="utf-8"):
        r=json.loads(line); f=((r.get("doc") or {}).get("facts") or {}).get(r.get("made_up")) or {}
        fx=f.get("FixedAssets",0) or 0; cu=f.get("CurrentAssets"); 
        if cu is not None and r["company"]: A[r["company"]]=(fx+cu,f.get("NetAssetsLiabilities",f.get("Equity")),r["made_up"])
G={}
for f in glob.glob("assets/data/gazette/c*.json"):
    for k,v in json.load(open(f)).items():
        if isinstance(v,list) and v and isinstance(v[0],list): G[k]=[(x[0],x[1]) for x in v]
H={"User-Agent":"Mozilla/5.0"}
page=urllib.request.urlopen(urllib.request.Request("https://download.companieshouse.gov.uk/en_output.html",headers=H),timeout=120).read().decode()
name=re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip",page).group(0); urllib.request.urlretrieve("https://download.companieshouse.gov.uk/"+name,"r.zip")
M=json.load(open("model/model.json")); SEC={s:set(M["sector_sics"][s]) for s in M["sector_order"]}
P=collections.defaultdict(list); named=[]; FAIL={"2410","2421","2441","2452"}
with zipfile.ZipFile("r.zip") as z:
    rd=csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]),encoding="utf-8",errors="replace")); hd=[c.strip() for c in next(rd)]
    ix={k:hd.index(k) for k in ("CompanyNumber","CompanyName","CompanyStatus","CompanyCategory","IncorporationDate","Accounts.AccountCategory","Accounts.LastMadeUpDate")}; sic=[k for k,c in enumerate(hd) if c.startswith("SICCode.SicText")]; pv=[k for k,c in enumerate(hd) if c.startswith("PreviousName") and c.endswith("CompanyName")]
    for r in rd:
        if len(r)<len(hd): continue
        num=r[ix["CompanyNumber"]].strip().upper(); num=num.zfill(8) if num.isdigit() else num
        s=[r[k].split(" ")[0] for k in sic if r[k].strip()]; s0=s[0] if s else ""
        inc="-".join(reversed(r[ix["IncorporationDate"]].split("/"))); mu="-".join(reversed(r[ix["Accounts.LastMadeUpDate"]].split("/"))); cat=r[ix["Accounts.AccountCategory"]].strip(); st=r[ix["CompanyStatus"]].strip()
        o={"n":num,"name":r[ix["CompanyName"]].strip(),"status":st,"cat":cat,"made":mu,"inc":inc,"sic":s,"sec":next((x for x in M["sector_order"] if SEC[x]&set(s)),None),"arch":A.get(num),"gaz":G.get(num)}
        k=nn(o["name"])
        if k in NAMES: named.append({**o,"set":"named"})
        elif any(r[c].strip() and nn(r[c]) in NAMES for c in pv): named.append({**o,"set":"named-prev"})
        suit=bool(s0) and s0[:2] not in ("64","65","66","68","84","94") and s0 not in ("74990","98000","99999")
        act=st=="Active"; t=None; bigc=cat in ("FULL","GROUP","AUDIT EXEMPTION SUBSIDIARY"); f=[x[1] for x in (o["gaz"] or []) if x[0] in FAIL]
        def add(t): P[t].append(o)
        if act and not o["gaz"]:
            if bigc and suit and mu>="2024-06-30": add("rand-"+cat)
            if cat=="MEDIUM" and suit: add("rand-MEDIUM")
            if o["arch"] and bigc and suit and 6.0e6<=o["arch"][0]<=9e6: add("edge")
            if o["arch"] and cat in("TOTAL EXEMPTION FULL","SMALL","MEDIUM","MICRO ENTITY") and o["sec"] and o["arch"][0]>=7.5e6: add("small-kind-but-big")
            if o["sec"] and cat in ("TOTAL EXEMPTION FULL","SMALL","MICRO ENTITY","UNAUDITED ABRIDGED") and mu>="2024-09-30": add("small-"+o["sec"])
            if cat=="DORMANT": add("dormant")
            if inc>="2026-08-01": add("very-new")
            if inc<"1910-01-01" and cat not in("DORMANT","") and len(inc)==10: add("very-old")
            if num[:2] in("SC","NI") and cat not in("DORMANT","NO ACCOUNTS FILED") and o["sec"]: add("sc-ni")
            if num[:2] in("OC","SO") and cat in("FULL","GROUP"): add("llp")
            if not s: add("no-sic")
            if s0[:2] in("68","64","84","86","56") and cat!="DORMANT" and cat!="NO ACCOUNTS FILED": add("excl-"+s0[:2])
            if r[ix["CompanyCategory"]].startswith("Community Interest"): add("cic")
        if act and any(x[0]=="2450" and x[1]>="2026-06-01" for x in (o["gaz"] or [])) and o["sec"]: add("petition")
        if f and min(f)>="2025-10-01":
            if bigc and suit: add("failed-big")
            elif o["sec"] and cat not in("DORMANT","NO ACCOUNTS FILED",""): add("failed-small")
W=collections.Counter({"rand-FULL":60,"rand-GROUP":50,"rand-AUDIT EXEMPTION SUBSIDIARY":40,"edge":60,"failed-big":60,"failed-small":60}); out={"file":name,"named":named}
out["pools"]={k:len(v) for k,v in P.items()}
for k,v in P.items(): out[k]=sorted(v,key=lambda o:h(o["n"]))[:W.get(k,20)]
json.dump(out,open("candidates.json","w"),indent=0); print(out["pools"],len(named))
