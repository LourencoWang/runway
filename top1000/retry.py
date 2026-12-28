# Finds the balance sheet in reports where the quick search missed it: reads every page in full, scores it, keeps the best few and their neighbours.
import json,os,re,subprocess,sys,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
import fitz
part=int(sys.argv[1]);os.makedirs("out/pics",exist_ok=True);todo=json.load(open("top1000/retry.json"))[part::3];rows=[]
K=[r"non.?current assets|fixed assets",r"(?<!non-)(?<!non )current assets",r"total assets|total assets less",r"current liabilities|within one year",r"non.?current liabilities|after (more than )?one year",r"net (assets|liabilities)|total equity|shareholders.{0,3} funds",r"share capital",r"retained earnings|profit and loss account",r"inventories|stocks|receivables|debtors",r"balance sheet|financial position"]
P=[r"revenue|turnover",r"operating (profit|loss)",r"(profit|loss|\(loss\)).{0,20}before.{0,8}tax",r"cost of sales|administrative",r"income statement|profit and loss|comprehensive income",r"earnings per share|for the (financial )?(year|period)"]
def ocr(a):
    f,k=a;t=subprocess.run(["tesseract",f,"-","--psm","6"],capture_output=True,text=True,env={**os.environ,"OMP_THREAD_LIMIT":"1"}).stdout;os.remove(f);return k,t
for c in todo:
    t0=time.time()
    try:
        q=urllib.request.Request(f"https://api.runwaycheck.co.uk/accounts-pdf?company={c}",headers={"User-Agent":"Mozilla/5.0 RunwayCheck study","Origin":"https://runwaycheck.co.uk"})
        for i in range(3):
            try:r=urllib.request.urlopen(q,timeout=180);b=r.read();made=r.headers.get("X-Made-Up");break
            except Exception as e:
                if i==2:raise
                time.sleep(60)
        d=fitz.open(stream=b,filetype="pdf");J=[]
        for k in range(len(d)):f=f"/tmp/{c}_{k+1}.png";d[k].get_pixmap(dpi=120,colorspace=fitz.csGRAY).save(f);J.append((f,k+1))
        with ThreadPoolExecutor(4) as ex:T=dict(ex.map(ocr,J))
        num=lambda t:len(re.findall(r"\d[\d,.]{2,}",t));sc=lambda R,t:sum(bool(re.search(x,t.lower())) for x in R)
        S=sorted(T,key=lambda k:-(sc(K,T[k])+(1.5 if re.search("consolidated|group",T[k][:400],re.I) else 0)-(3 if num(T[k])<25 else 0)-(2 if len(T[k])>5000 else 0)));best=S[:4]
        L=sorted(T,key=lambda k:-(sc(P,T[k])+(1.5 if re.search("consolidated|group",T[k][:400],re.I) else 0)-(3 if num(T[k])<20 else 0)-(2 if len(T[k])>5000 else 0)-abs(k-best[0])/60))[:2]
        keep=sorted({n for k in best[:3] for n in(k-1,k,k+1) if 1<=n<=len(d)}|set(best)|set(L))
        for k in keep:d[k-1].get_pixmap(dpi=110,colorspace=fitz.csGRAY).pil_save(f"out/pics/{c}_{k}.jpg",quality=50)
        rows.append({"company":c,"madeUp":made,"pages":len(d),"best":best,"pl":L,"keep":keep,"mu":[k for k in T if re.search("material uncertaint",T[k],re.I)][:20],"head":{k:T[k][:300] for k in keep}})
    except Exception as e:rows.append({"company":c,"err":str(e)[:200]})
    json.dump(rows,open(f"out/retry-{part}.json","w"));print(c,rows[-1].get("best"),rows[-1].get("err"),round(time.time()-t0),flush=True);time.sleep(max(0,25-(time.time()-t0)))
