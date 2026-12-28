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
        n=len(d);keep=[];L=[];best=[];T={};J=[]
        def turn(ks,deg):
            J=[]
            for k in ks:
                f=f"/tmp/{c}_{k}.png";d[k-1].get_pixmap(matrix=fitz.Matrix(100/72,100/72).prerotate(deg),colorspace=fitz.csGRAY).save(f);J.append((f,k))
            with ThreadPoolExecutor(4) as ex:return dict(ex.map(ocr,J))
        word=lambda t:len(re.findall(r"\b(the|and|of|to|in)\b",t))
        T=turn(range(1,n+1),0)
        for deg in (90,270):
            for k,t in turn([k for k in T if word(T[k])<8],deg).items():
                if word(t)>word(T[k]):T[k]=t
        gc=[(k,m.group(0)[:500]) for k in T for m in re.finditer(r"(?im)^\W*material uncertaint(y|ies) (related|relating|in relation) to (the )?going concern[\s\S]{0,450}",T[k])]
        rows.append({"company":c,"gc":gc,"madeUp":made,"pages":len(d),"best":best,"pl":L,"keep":keep,"mu":[k for k in T if False][:20],"head":{k:T[k][:300] for k in keep}})
    except Exception as e:rows.append({"company":c,"err":str(e)[:200]})
    json.dump(rows,open(f"out/retry-{part}.json","w"));print(c,rows[-1].get("gc"),rows[-1].get("err"),round(time.time()-t0),flush=True);time.sleep(max(0,25-(time.time()-t0)))
