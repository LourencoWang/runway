# A visitor's view of famous companies on the live site, slowly
import time
from playwright.sync_api import sync_playwright
N="00445790 00214436 00502851 00604574 06035106 02366661 00617987 04412362 00464777 01624297 04190816 00102498 01467092 03959649 00203555 04366849 02582534 01777777".split()
with sync_playwright() as p:
    b=p.chromium.launch()
    for n in N:
        g=b.new_page();e=[];g.on("pageerror",lambda x:e.append(str(x)[:100]));t=time.time();g.goto("https://runwaycheck.co.uk/check.html?company="+n,wait_until="load")
        try:g.wait_for_function("!document.body.classList.contains('busy') && document.querySelector('#band').innerText && document.querySelector('#cnMsg').innerText && !/Looking up/.test(document.querySelector('#cnMsg').innerText)",timeout=60000);t1=time.time();g.wait_for_timeout(1000)
        except Exception as x:e.append("slow");t1=time.time()
        T=lambda s:(g.query_selector(s).inner_text() if g.query_selector(s) else "").replace("\n"," ")
        print("LIVE",n,"|",T("#src")[:70],"|",T("#band"),T("#bigScore"),"|",round(t1-t,1),"s |",T("#cnMsg")[:80],e,flush=True);g.close();time.sleep(12)
