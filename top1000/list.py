# The UK companies people are most likely to look up: FTSE 350, and companies Wikidata knows by Companies House number, ranked by staff, revenue and fame.
import collections, csv, io, json, re, sys, time, urllib.parse, urllib.request, zipfile
UA={"User-Agent":"RunwayCheck research (https://runwaycheck.co.uk)","Accept":"application/sparql-results+json, application/json, */*"}
def get(u,data=None,n=5):
    for k in range(n):
        try: return urllib.request.urlopen(urllib.request.Request(u,data=data,headers=UA),timeout=180).read()
        except Exception as e: print("again",u[:80],repr(e)[:120],flush=True); time.sleep(20*(k+1))
    return None
def sparql(q):
    b=get("https://query.wikidata.org/sparql",urllib.parse.urlencode({"query":q,"format":"json"}).encode()); return json.loads(b)["results"]["bindings"] if b else []
num=lambda s:(s.strip().upper().zfill(8) if s.strip().isdigit() else s.strip().upper())
C={}
def add(rows,src):
    for r in rows:
        n=num(r["ch"]["value"]); c=C.setdefault(n,{"company":n,"wd":set(),"src":set(),"sl":0,"emp":0,"rev":0,"label":""}); c["src"].add(src)
        if "item" in r: c["wd"].add(r["item"]["value"].split("/")[-1])
        for k in("sl","emp","rev"):
            if k in r:
                try:c[k]=max(c[k],float(r[k]["value"]))
                except ValueError:pass
        if "itemLabel" in r and not c["label"]: c["label"]=r["itemLabel"]["value"]
L='SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }'
for lo,hi in((3,5),(5,8),(8,15),(15,999)): add(sparql(f'SELECT ?item ?ch ?sl ?itemLabel WHERE {{ ?item wdt:P2622 ?ch; wikibase:sitelinks ?sl. FILTER(?sl>={lo} && ?sl<{hi}) {L} }}'),"wikidata fame"); print("fame",lo,len(C),flush=True)
add(sparql(f'SELECT ?item ?ch ?sl ?emp ?itemLabel WHERE {{ ?item wdt:P2622 ?ch; wdt:P1128 ?emp; wikibase:sitelinks ?sl. FILTER(?emp>=500) {L} }}'),"wikidata staff"); print("staff",len(C),flush=True)
add(sparql(f'SELECT ?item ?ch ?sl ?rev ?itemLabel WHERE {{ ?item wdt:P2622 ?ch; wdt:P2139 ?rev; wikibase:sitelinks ?sl. FILTER(?rev>=50000000) {L} }}'),"wikidata revenue"); print("revenue",len(C),flush=True)
# index members, by their Wikipedia articles
W="https://en.wikipedia.org/w/api.php?format=json&"; noch=[]
for page,src in(("FTSE 100 Index","FTSE 100"),("FTSE 250 Index","FTSE 250")):
    b=get(W+"action=parse&prop=wikitext&redirects=1&page="+urllib.parse.quote(page)); t=json.loads(b)["parse"]["wikitext"]["*"]; k=t.lower().find("constituents"); names=[]
    for line in re.findall(r"\n\|[^\n]*",t[k:]):
        m=re.search(r"\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]",line)
        if m and not m[1].startswith(("File:","Category:")): names.append(m[1])
    names=list(dict.fromkeys(names)); print(src,len(names),flush=True)
    for i in range(0,len(names),40):
        q=json.loads(get(W+"action=query&prop=pageprops&ppprop=wikibase_item&redirects=1&titles="+urllib.parse.quote("|".join(names[i:i+40]))))["query"]["pages"]; ids={p["pageprops"]["wikibase_item"]:p["title"] for p in q.values() if "pageprops" in p and "wikibase_item" in p["pageprops"]}
        if not ids: continue
        got=sparql("SELECT ?item ?ch ?sl WHERE { VALUES ?item {"+" ".join("wd:"+x for x in ids)+"} ?item wdt:P2622 ?ch; wikibase:sitelinks ?sl }"); add(got,src); have={r["item"]["value"].split("/")[-1] for r in got}; noch+=[(src,v) for k,v in ids.items() if k not in have]; time.sleep(1)
print("index members without a number",len(noch),flush=True)
# what the register says about them, plus every active company with group accounts whose name matches an index member without a number
CH="https://download.companieshouse.gov.uk/"; name=re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip",get(CH+"en_output.html").decode())[0]; open("now.zip","wb").write(get(CH+name))
nn=lambda s:re.sub(r"[^a-z0-9]","",re.sub(r"\b(limited|ltd|plc|public limited company|p\.l\.c\.?|group|holdings|company|the)\b"," ",re.sub(r"\(.*?\)"," ",s.lower()).replace("&"," and ")))
want=collections.defaultdict(list)
for s,v in noch: want[nn(v)].append((s,v))
R={}
with zipfile.ZipFile("now.zip") as z:
    rd=csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]),encoding="utf-8",errors="replace")); h=[c.strip() for c in next(rd)]
    for r in rd:
        if len(r)!=len(h):continue
        d=dict(zip(h,r)); n=num(d["CompanyNumber"]); key=nn(d["CompanyName"]) if want else ""
        hit=want.get(key) if d["CompanyCategory"].strip() in("Public Limited Company","Private Limited Company") and d["Accounts.AccountCategory"].strip()=="GROUP" else None
        if n in C or hit:
            R[n]={"name":d["CompanyName"],"status":d["CompanyStatus"].strip(),"cat":d["Accounts.AccountCategory"].strip(),"type":d["CompanyCategory"].strip(),"made":d["Accounts.LastMadeUpDate"],"sics":[d[k].split(" ")[0] for k in h if k.startswith("SICCode") and d[k].strip()]}
            if hit:
                c=C.setdefault(n,{"company":n,"wd":set(),"src":set(),"sl":0,"emp":0,"rev":0,"label":hit[0][1]}); c["src"].add(hit[0][0]+" by name")
out=[{**c,"wd":sorted(c["wd"]),"src":sorted(c["src"]),**R.get(n,{"status":"not on register"})} for n,c in C.items()]
json.dump({"companies":out,"without_number":noch},open("list.json","w")); print(len(out),collections.Counter(x["status"] for x in out).most_common(5),collections.Counter(x.get("cat") for x in out).most_common(8))
