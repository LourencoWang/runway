# Side-branch test: does the reader cope with big companies' long reports? Runs this branch's reader on the live lookup service.
import json,re,sys,time
from playwright.sync_api import sync_playwright
part=sys.argv[1]; todo=json.load(open(f"polish_lab/{part}.json")); out=open(f"out-{part}.jsonl","w"); end=time.time()+60*float(sys.argv[2])
JS="""async n=>{const api='https://api.runwaycheck.co.uk';let d,r;try{d=await(await fetch(api+'/lookup?company='+n+'&v=7')).json();if(!d.company)return{err:d.error||'none'};r=await fetch(api+'/accounts-pdf?company='+n);}catch(e){return{err:'network'}}
const base={name:d.company.name,kind:d.filing&&d.filing.kindLabel,madeUp:d.filing&&d.filing.madeUp,sics:d.company.sics,elec:!!d.balanceSheet};
if(!r.ok)return{...base,err:(await r.json()).error,status:r.status};const b=new Uint8Array(await r.arrayBuffer());
const x=await Promise.race([RunwayPdf.readPdf(b,{madeUp:d.filing.madeUp,details:true,group:d.filing.kindLabel==='Group',full:['Full','Group','Subsidiary, audit exempt'].includes(d.filing.kindLabel),bigFrom:4e6,keep:true}),new Promise((_,q)=>setTimeout(()=>q(new Error('too slow')),400000))]).catch(e=>({err2:String(e&&e.message)}));
return{...base,mb:b.length,ok:!!x.ok,why:x.why,page:x.page,pages:x.pages,basis:x.basis,scanned:x.scanned,ms:x.ms,searchMs:x.searchMs,unit:x.unit,bs:x.balanceSheet,pl:x.details&&x.details.pl,prior:x.details&&x.details.prior,tried:x.tried,words:x.words,tops:x.tops,err2:x.err2}}"""
def tidy(pages):
    for p in pages or []:
        ys=[w[2] for w in p["words"] if re.match(r"(approved|authorised|behalf|signed|director|directors)\W*$",w[0],re.I)]; big=[w[2] for w in p["words"] if re.search(r"\d,\d{3}|\d{3}",w[0])]
        cut=min([y for y in ys if big and y>sorted(big)[len(big)//2]],default=None)
        if cut:p["words"]=[w for w in p["words"] if w[2]<cut-5]
    return pages
src=open("assets/pdf-reader.js").read(); pg=None
with sync_playwright() as p:
    b=p.chromium.launch()
    for i,t in enumerate(todo):
        if time.time()>end-420:break
        t0=time.time()
        if pg is None or i%8==0:
            if pg:pg.close()
            pg=b.new_page();pg.goto("https://runwaycheck.co.uk/faq.html",wait_until="load");pg.add_script_tag(content=src);pg.set_default_timeout(430000)
        try:r=pg.evaluate(JS,t["company"])
        except Exception as e:r={"err":"page "+str(e)[:150]};pg=None
        r["words"]=tidy(r.get("words"));out.write(json.dumps({**t,"r":r})+"\n");out.flush();print(i,t["company"],r.get("name"),r.get("ok"),r.get("page"),r.get("pages"),r.get("why") or r.get("err"),round(time.time()-t0),flush=True)
        time.sleep(max(0,15-(time.time()-t0)))
