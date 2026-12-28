# Finds the balance sheet in reports where the quick search missed it: reads every page in full, scores it, keeps the best few and their neighbours.
import json,os,re,subprocess,sys,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
import fitz
part=int(sys.argv[1]);os.makedirs("out/pics",exist_ok=True);todo=json.load(open("top1000/retry2.json"))[part::3];rows=[]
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
        n=len(d);keep=[k for k in json.load(open("top1000/pages.json"))[c] if k<=n];L=[];best=[];T={k:"" for k in keep}
        for k in keep:
            p=d[k-1];t=subprocess.run(["true"]);p.get_pixmap(dpi=220 if c=="01312454" else 150,colorspace=fitz.csGRAY).pil_save(f"out/pics/{c}_{k}.jpg",quality=60)
        rows.append({"company":c,"madeUp":made,"pages":len(d),"best":best,"pl":L,"keep":keep,"mu":[k for k in T if False][:20],"head":{k:T[k][:300] for k in keep}})
    except Exception as e:rows.append({"company":c,"err":str(e)[:200]})
    json.dump(rows,open(f"out/retry-{part}.json","w"));print(c,rows[-1].get("best"),rows[-1].get("err"),round(time.time()-t0),flush=True);time.sleep(max(0,25-(time.time()-t0)))
