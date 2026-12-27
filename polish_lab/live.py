# opens the live site as a visitor and checks a few companies end to end
import time,json
from playwright.sync_api import sync_playwright
out=[]
with sync_playwright() as p:
    b=p.chromium.launch()
    for i,c in enumerate(['04190816','04412362','04006623','00741598','07476617','06759752','02099533','05202036']):
        g=b.new_page(viewport={'width':1360,'height':900});errs=[];g.on('pageerror',lambda e:errs.append(str(e)[:150]));t=time.time();g.goto('https://runwaycheck.co.uk/check.html?company='+c)
        try:g.wait_for_function("!document.body.classList.contains('busy') && document.getElementById('cn').value && !document.getElementById('scanStep')",timeout=320000)
        except Exception as e:errs.append('timeout')
        g.wait_for_timeout(2500);x=g.evaluate("document.querySelector('main').innerText.replace(/\\s+/g,' ')");k=x.find('Failure risk ');out.append({'c':c,'s':round(time.time()-t),'errs':errs,'head':x[:420],'risk':x[k:k+520]});g.screenshot(path=f'live-{c}.png');g.close();time.sleep(15)
    g=b.new_page(viewport={'width':1360,'height':900});g.goto('https://runwaycheck.co.uk/');g.wait_for_timeout(1500);g.screenshot(path='live-home.png',full_page=True)
json.dump(out,open('live.json','w'),indent=1)
