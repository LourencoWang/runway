import csv,io,json,re,zipfile,urllib.request,collections
UA={"User-Agent":"RunwayCheck research (https://runwaycheck.co.uk)"};CH="https://download.companieshouse.gov.uk/";get=lambda u:urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=300).read()
t=lambda s:re.sub(r"\s+"," ",re.sub(r"[^a-z0-9 ]","",s.lower().replace("&"," and ").replace("-","" if False else ""))).strip()
B=[b.strip() for l in open("top1000/brands.txt") for b in l.split("|") if b.strip()];B=list(dict.fromkeys(B))
name=re.search(r"BasicCompanyDataAsOneFile-\d{4}-\d{2}-\d{2}\.zip",get(CH+"en_output.html").decode())[0];open("now.zip","wb").write(get(CH+name));M=collections.defaultdict(list)
idx=collections.defaultdict(list)
for b in B: idx[b.split(" ")[0]].append(b)
with zipfile.ZipFile("now.zip") as z:
    rd=csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]),encoding="utf-8",errors="replace"));h=[c.strip() for c in next(rd)]
    for r in rd:
        if len(r)!=len(h):continue
        n=t(r[0]);
        n=re.sub(r"^the (?=.)","",n) if not any(b.startswith("the ") and n.startswith(b) for b in idx.get("the",())) else n
        bs=[b for b in idx.get(n.split(" ")[0],()) if n==b or n.startswith(b+" ")]
        if not bs:continue
        d=dict(zip(h,r));cat=d["Accounts.AccountCategory"].strip()
        if cat not in("GROUP","FULL","AUDIT EXEMPTION SUBSIDIARY"):continue
        row={"company":d["CompanyNumber"].strip().zfill(8),"name":d["CompanyName"],"status":d["CompanyStatus"].strip(),"cat":cat,"type":d["CompanyCategory"].strip(),"made":d["Accounts.LastMadeUpDate"],"inc":d["IncorporationDate"],"sics":[d[k].split(" ")[0] for k in h if k.startswith("SICCode") and d[k].strip()],"charges":int(d.get("Mortgages.NumMortCharges") or 0)}
        M[max(bs,key=len)].append(row)
json.dump({b:M.get(b,[]) for b in B},open("brands.json","w"));print(len(B),"brands",sum(1 for b in B if M.get(b)),"matched",sum(map(len,M.values())),"companies")
