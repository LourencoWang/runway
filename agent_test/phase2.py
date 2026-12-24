import json,time,sys
from playwright.sync_api import sync_playwright
SITE="https://runwaycheck.co.uk"; G=open("agent_test/test.py").read().split('GRAB="""')[1].split('"""')[0].replace("\\\\s","\\s"); L=json.load(open("agent_test/p2.json")); out=open("agent_out/phase2.jsonl","w")
def w(o): out.write(json.dumps(o)+"\n"); out.flush(); print(str(o)[:300],flush=True)
def look(pg,q):
    pg.fill("#cn",q); pg.click("#cnGo"); pg.wait_for_timeout(800); pg.wait_for_function("!document.body.classList.contains('busy')",timeout=200000); pg.wait_for_timeout(600)
    return pg.evaluate(G)
with sync_playwright() as p:
    b=p.chromium.launch()
    # invalid input
    pg=b.new_page(); 
    for q in L["invalid"]:
        errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)[:150]))
        try:
            pg.goto(SITE+"/check.html",wait_until="load"); pg.wait_for_timeout(400); r=look(pg,q); r.pop("scan",None); w({"t":"invalid","q":q,"msg":r["msg"][:500],"band":r["band"],"big":r["big"],"body":r["body"],"name":r["name"],"errs":errs})
        except Exception as e: w({"t":"invalid","q":q,"fail":str(e)[:300]})
        time.sleep(5)
    pg.close()
    # change boxes round the 7.5m edge
    for n,edits in L["edits"]:
        pg=b.new_page()
        try:
            pg.goto(SITE+"/check.html",wait_until="load"); pg.wait_for_timeout(400); r=look(pg,n); w({"t":"edit","n":n,"edit":None,"big":r["big"],"band":r["band"],"strip":r["strip"],"f":r["f"]})
            for ed in edits:
                for k,v in ed.items(): pg.evaluate("([k,v])=>{const e=document.getElementById(k);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}",[k,v])
                pg.wait_for_timeout(500); r=pg.evaluate(G); w({"t":"edit","n":n,"edit":ed,"big":r["big"],"band":r["band"],"strip":r["strip"],"score":r["score"][:400]})
        except Exception as e: w({"t":"edit","n":n,"fail":str(e)[:300]})
        pg.close(); time.sleep(5)
    # job page
    for n in L["job"]:
        pg=b.new_page()
        try:
            pg.goto(SITE+"/job.html",wait_until="load"); pg.fill("#q",n); pg.click("#go"); pg.wait_for_selector("#result:not([hidden])",timeout=170000); pg.wait_for_timeout(1500)
            w({"t":"job","n":n,"text":pg.evaluate("()=>document.getElementById('result').innerText.replace(/\\s+/g,' ').slice(0,2500)")})
        except Exception as e: w({"t":"job","n":n,"fail":str(e)[:200],"msg":pg.evaluate("()=>document.getElementById('msg').innerText")})
        pg.close(); time.sleep(6)
    # portfolio check
    for lst in L["portfolio"]:
        pg=b.new_page(); cx=[]
        try:
            pg.goto(SITE+"/check.html",wait_until="load"); pg.wait_for_timeout(400); pg.fill("#batchIn","\n".join(lst)); pg.click("#batchGo"); pg.wait_for_function("document.getElementById('batchMsg').textContent.startsWith('Done')",timeout=1500000)
            w({"t":"portfolio","msg":pg.inner_text("#batchMsg"),"rows":pg.evaluate("()=>[...document.querySelectorAll('#batchTbl tbody tr')].map(t=>[...t.cells].map(c=>c.innerText.replace(/\\s+/g,' ')))")})
        except Exception as e: w({"t":"portfolio","fail":str(e)[:300],"msg":pg.inner_text("#batchMsg")})
        pg.close()
    # what each page says
    for f in ("faq.html","accuracy.html","terms.html","check.html","index.html"):
        pg=b.new_page(); pg.goto(f"{SITE}/{f}",wait_until="load"); w({"t":"page","p":f,"text":pg.evaluate("()=>document.body.innerText.replace(/\\s+/g,' ')")}); pg.close()
    b.close()
