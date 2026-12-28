# Reads the latest accounts of the largest UK companies exactly as the website does, once, on the live lookup service, slowly.
import base64,io,json,os,re,sys,time
import fitz
from playwright.sync_api import sync_playwright
part=sys.argv[1];gap=float(sys.argv[2]);end=time.time()+60*float(sys.argv[3]);todo=json.load(open("top1000/verify.json"))[int(part)::3];os.makedirs("img",exist_ok=True);out=open(f"out-{part}.jsonl","w")
JS="""async n=>{const api='https://api.runwaycheck.co.uk';let d;for(let k=0;k<3;k++){const r=await fetch(api+'/lookup?company='+n+'&v=7');d=await r.json();if(d.company)break;await new Promise(f=>setTimeout(f,60000));}
if(!d.company)return{err:d.error||'none'};const kind=d.filing&&d.filing.kindLabel,o={name:d.company.name,status:d.company.status,sics:d.company.sics,kind,madeUp:d.filing&&d.filing.madeUp,filed:d.filing&&d.filing.filed,elec:!!d.balanceSheet,is:RunwayScan.is(d)||(!d.balanceSheet&&!!d.filing&&!d.filing.dormant),group:kind==='Group'||!!(d.balanceSheet&&d.balanceSheet.group),notes:d.notes};
const site=()=>{try{const s=RunwayScore.fromLookup(d,{});return{state:s.state,score:s.score,band:s.band,model:s.model,why:s.why_not_rated}}catch(e){return{err:String(e).slice(0,200)}}};
if(!RunwayScan.is(d)){o.site=site();return o}
if(!window.RunwayPdf)await new Promise((y,q)=>{const t=document.createElement('script');t.src='/assets/pdf-reader.js?v=17';t.onload=y;t.onerror=q;document.head.appendChild(t)});
if(!window.__w){window.__w=RunwayPdf.readPdf;RunwayPdf.readPdf=async(b,p)=>{window.__b=b.slice();const x=await window.__w(b,{...p,keep:true});window.__x=x;return x}}
window.__x=window.__b=null;const t0=performance.now();localStorage.removeItem('runway-scans-v15');const r=await RunwayScan.read(d,{api});o.s=Math.round((performance.now()-t0)/1000);o.read=!!(r&&r.ok);o.res=r;
const x=window.__x;if(o.read){o.v=Object.values(JSON.parse(localStorage.getItem('runway-scans-v15')||'{}'))[0]||null;if(o.v)delete o.v.at}
if(x){o.page=x.page;o.pages=x.pages;o.basis=x.basis;o.why=x.why;o.tried=x.tried;o.unit=x.unit;o.words=x.words;o.tops=x.tops}
o.site=site();if(window.__b){let s='';const u=window.__b;for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));o.pdf=btoa(s)}window.__b=null;return o}"""
def tidy(pages):
    for p in pages or []:
        ys=[w[2] for w in p["words"] if re.match(r"(approved|authorised|behalf|signed|director|directors)\W*$",w[0],re.I)];big=[w[2] for w in p["words"] if re.search(r"\d,\d{3}|\d{3}",w[0])];cut=min([y for y in ys if big and y>sorted(big)[len(big)//2]],default=None)
        if cut:p["words"]=[w for w in p["words"] if w[2]<cut-5]
    return pages
def shots(c,r):
    doc=fitz.open(stream=base64.b64decode(r.pop("pdf")),filetype="pdf");T={int(k):v for k,v in (r.get("tops") or {}).items()};G=r.get("group");S=r"(balance sheets?|statements? of (consolidated )?financial position)";P=r"(income statement|profit (and|&) loss|comprehensive income|statement of income)"
    t=lambda k:T.get(k,"");no=lambda s:re.search(r"notes? to|continued|policies|contents|report of|auditor",s[:220],re.I)
    a=[k for k in T if re.search(S,t(k)[:260],re.I) and not no(t(k))];b=[k for k in T if re.search(P,t(k)[:260],re.I) and not no(t(k))]
    if G: a.sort(key=lambda k:(not re.search("consolidated|group",t(k)[:260],re.I),k));b.sort(key=lambda k:(not re.search("consolidated|group",t(k)[:260],re.I),k))
    tried=[q[0] for q in r.get("tried") or []];bs=list(dict.fromkeys(a[:3]+tried))[:4];pl=b[:2];r["shots"]={"bs":bs,"pl":pl}
    if r.get("read") and r.get("page"):bs=[r["page"]];r["shots"]["bs"]=bs;pl=pl[:1]
    for k in dict.fromkeys(bs+pl):
        if 1<=k<=len(doc):doc[k-1].get_pixmap(dpi=110,colorspace=fitz.csGRAY).pil_save(f"img/{c}_{k}.jpg",quality=50)
    if not bs:   # nothing found: small pictures of every page, so a person can point to the right one
        r["sheet"]=True
        from PIL import Image
        n=min(len(doc),120);ims=[]
        for k in range(n):
            q=doc[k].get_pixmap(dpi=34);ims.append(Image.frombytes("RGB",(q.width,q.height),q.samples))
        w=max(i.width for i in ims);h=max(i.height for i in ims);cols=10;o=Image.new("RGB",(cols*w,((n+cols-1)//cols)*h),"white")
        for k,i in enumerate(ims):o.paste(i,((k%cols)*w,(k//cols)*h))
        o.save(f"img/{c}_all.jpg",quality=70);r["n"]=len(doc);None
pg=None
with sync_playwright() as p:
    b=p.chromium.launch()
    for i,t in enumerate(todo):
        if time.time()>end-420:break
        t0=time.time()
        if pg is None or i%10==0:
            if pg:pg.close()
            pg=b.new_page();pg.route("**/pdf-reader.js*",lambda q:q.fulfill(path="top1000/pdf-reader.js",content_type="text/javascript"));pg.goto("https://runwaycheck.co.uk/check.html",wait_until="load");pg.set_default_timeout(420000)
        try:r=pg.evaluate(JS,t["company"])
        except Exception as e:r={"err":"page "+str(e)[:200]};pg=None
        if r.get("pdf"):
            try:shots(t["company"],r)
            except Exception as e:r["shot_err"]=str(e)[:200];r.pop("pdf",None)
        r["words"]=tidy(r.get("words"));out.write(json.dumps({**t,**r})+"\n");out.flush();print(i,t.get("rank"),t["company"],r.get("name"),"elec" if r.get("elec") else "read" if r.get("read") else "NOT READ",(r.get("site") or {}).get("score"),r.get("err") or "",round(time.time()-t0),flush=True)
        time.sleep(max(0,gap-(time.time()-t0)))
print("done",i+1,"of",len(todo))
