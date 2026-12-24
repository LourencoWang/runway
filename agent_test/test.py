# Drives the live check page like a visitor, one company at a time. Usage: test.py LIST OUT.jsonl GAP_SECONDS
import json, re, subprocess, sys, time
from playwright.sync_api import sync_playwright
todo=json.load(open(sys.argv[1])); OUT=sys.argv[2]; GAP=float(sys.argv[3]); SITE="https://runwaycheck.co.uk"
GRAB="""() => { const t=id=>{const e=document.getElementById(id);return e&&!e.hidden?e.innerText.replace(/\\s+/g,' ').trim():null}, f={};
 for(const id of ["fixed","current","stocks","debtors","cash","credShort","credLong","provisions","equity","reserve","cashPrior","madeUp","filed","incorporated","sector","kind","prevDaysLate","tm01","mr01","gaz1","aud","confLate"]) f[id]=document.getElementById(id).value;
 return {name:t("coName"),band:t("band"),big:t("bigScore"),strip:t("stripMeta"),score:(document.getElementById("score").textContent||'').replace(/\\s+/g,' '),cards:t("cards"),msg:(document.getElementById("cnMsg").textContent||'').replace(/\\s+/g,' '),src:t("src"),alerts:t("alerts"),cells:t("coCells"),hzn:t("hzn"),health:t("health"),evid:t("evid"),ratios:t("ratios"),win:t("win"),trend:t("trend"),kpis:t("kpis"),bs:t("bsCheck"),mini:t("miniBand"),body:document.body.className,f,url:location.href,
 scan:(()=>{try{return JSON.parse(localStorage.getItem("runway-scans-v13")||"null")}catch(e){return null}})()} }"""
def slim(d):
    c=dict(d.get("company") or {}); c.pop("office",None); p=d.get("people") or {}
    return {"company":c,"filing":d.get("filing"),"balanceSheet":d.get("balanceSheet"),"notes":d.get("notes"),"history":[{"filing":{k:h["filing"].get(k) for k in("madeUp","filed","kindLabel")},"balanceSheet":h["balanceSheet"]} for h in d.get("history") or []],"directors":p.get("directors"),"charges":len(p.get("charges") or []),"error":d.get("error"),"partial":d.get("partial")}
out=open(OUT,"a"); bad=0
with sync_playwright() as p:
    b=p.chromium.launch(); last=time.time()
    for i,t in enumerate(todo):
        t0=time.time(); rec={**t}; cap={}
        try:
            cx=b.new_context(viewport={"width":1300,"height":900}); pg=cx.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)[:200]))
            def on(r):
                if "/lookup?" in r.url:
                    try: cap["status"]=r.status; cap["d"]=slim(r.json())
                    except Exception as e: cap["err"]=str(e)[:100]
                if "/accounts-pdf" in r.url: cap["pdf"]=[r.status,r.headers.get("x-made-up"),r.headers.get("content-length")]
            pg.on("response",on); pg.goto(SITE+"/check.html",wait_until="load"); pg.wait_for_timeout(500)
            pg.fill("#cn",t["n"]); t1=time.time(); pg.click("#cnGo"); pg.wait_for_timeout(700)
            pg.wait_for_function("!document.body.classList.contains('busy')",timeout=200000); pg.wait_for_timeout(600)
            rec["secs"]=round(time.time()-t1,1); rec["page"]=pg.evaluate(GRAB); rec["errs"]=errs
            if t.get("job"):
                pg.goto(SITE+"/job.html",wait_until="load"); pg.fill("#q",t["n"]); pg.click("#go")
                try: pg.wait_for_selector("#result:not([hidden])",timeout=170000); pg.wait_for_timeout(1000)
                except Exception: pass
                rec["jobtext"]=pg.evaluate("()=>document.getElementById('main').innerText.replace(/\\s+/g,' ').slice(0,3500)")
            if t.get("edit"):   # change boxes after the lookup, as a visitor would
                for k,v in t["edit"].items(): pg.evaluate("([k,v])=>{const e=document.getElementById(k);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}",[k,v])
                pg.wait_for_timeout(500); rec["edited"]=pg.evaluate(GRAB)
            if t.get("shot"): pg.screenshot(path=f"agent_out/shot-{t['n']}.png",full_page=False)
        except Exception as e: rec["fail"]=str(e)[:300]
        finally:
            try: cx.close()
            except Exception: pass
        rec["api"]=cap; out.write(json.dumps(rec)+"\n"); out.flush()
        busy=cap.get("status") in (429,503); bad=bad+1 if busy else 0
        if bad>=4: print("service busy, stopping"); break
        print(i+1,len(todo),t["n"],(rec.get("page") or {}).get("band"),(rec.get("page") or {}).get("big"),rec.get("secs"),rec.get("fail"),flush=True)
        if i%25==24: subprocess.run(["bash","agent_test/save.sh","part"])
        time.sleep(max(60 if busy else GAP, 0))
