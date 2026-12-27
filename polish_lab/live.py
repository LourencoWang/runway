import json
from playwright.sync_api import sync_playwright
out=[]
with sync_playwright() as p:
    b=p.chromium.launch()
    for w in(1360,390):
        for q in('','accuracy.html','faq.html','status.html','job.html','account.html','warning-signs.html','privacy.html','terms.html','companies.html','check.html?company=06759752'):
            g=b.new_page(viewport={'width':w,'height':850});e=[];g.on('pageerror',lambda x:e.append(str(x)[:120]));g.goto('https://runwaycheck.co.uk/'+q);g.wait_for_timeout(3500 if 'check' not in q else 12000)
            out.append([w,q or 'home',g.evaluate("[document.querySelector('h1')?.innerText, document.documentElement.scrollWidth-innerWidth, document.querySelectorAll('details.more').length]"),e]);n=(q or 'home').split('.')[0]
            if q in('','accuracy.html'):g.screenshot(path=f'live-{n}-{w}.png',full_page=True)
            g.close()
json.dump(out,open('live.json','w'))
