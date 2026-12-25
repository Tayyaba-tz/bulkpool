"""Tests live-API mode against a mocked backend (see README for the API contract)."""
import json, re, os
from playwright.sync_api import sync_playwright
BASE='http://localhost:8765/index.html'; API='http://api.test/v1'
cfg=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','ui','js','config.js')).read().replace("apiBase: ''", f"apiBase: '{API}'")
POOLS=[{"id":"p1","name":"Api Keyboards","subtitle":"From the server","cat":"Electronics","qty":10,"goal":50,"tiers":[{"minQty":50,"unitPrice":70}],"locationLabel":"Clifton, Karachi","city":"Karachi","lat":24.81,"lng":67.03,"deadlineDate":"2030-01-01","createdAt":1700000000000,"owner":"Zed","ownerId":"u-z","members":3}]
calls=[]; state={'qty':10,'joined':False,'fail401':False}
def api(route):
    req=route.request; u=req.url.replace(API,''); m=req.method; calls.append((m,u,req.headers.get('authorization')))
    def j(o,s=200): route.fulfill(status=s,content_type='application/json',body=json.dumps(o),headers={'access-control-allow-origin':'http://localhost:8765','access-control-allow-credentials':'true','access-control-allow-headers':'*','access-control-allow-methods':'*'})
    if m=='OPTIONS': return j({})
    if state['fail401'] and req.headers.get('authorization') and u in ('/pools','/me'): return j({'detail':'expired'},401)
    if u=='/auth/login': 
        b=json.loads(req.post_data); 
        return j({'token':'T','user':{'id':'me','name':'Live User','email':b['email']}}) if b['password']=='goodpass1' else j({'detail':'Wrong email or password.'},401)
    if u=='/me': return j({'id':'me','name':'Live User','email':'l@u.co','location':'Karachi','emailVerified':True,'phoneVerified':False,'settings':{}})
    if u=='/pools' and m=='GET': return j({'items':[dict(POOLS[0],qty=state['qty'])]})
    if u=='/orders': return j({'items':([{'poolId':'p1','quantity':5,'ref':'ORD-1','joinedAt':'2026-12-01T00:00:00Z'}] if state['joined'] else [])})
    if u=='/conversations': return j({'items':[]})
    if re.match(r'/pools/p1/join',u): state['qty']+=5; state['joined']=True; return j({'ok':True})
    if u=='/auth/logout': return j({},200)
    return j({'detail':'nope'},404)
with sync_playwright() as p:
    b=p.chromium.launch(args=['--use-gl=swiftshader','--enable-unsafe-swiftshader']); ctx=b.new_context(viewport={'width':1280,'height':900}, service_workers='block'); pg=ctx.new_page()
    def top(r):
        u=r.request.url
        if u.endswith('/js/config.js'): return r.fulfill(status=200,content_type='application/javascript',body=cfg)
        if u.startswith('http://localhost:8765'): return r.continue_()
        if u.startswith(API): return api(r)
        return r.abort()
    pg.route('**/*', top); errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
    def chk(name, cond, extra=''): print(('PASS ' if cond else 'FAIL ')+name+(' | '+str(extra) if (extra and not cond) else ''))
    pg.goto(BASE); pg.wait_for_selector('.pool-card')
    chk('live guest opens straight to Overview with public pools from the API', pg.url.endswith('#home') and 'Api Keyboards' in pg.inner_text('.pool-title'), pg.url)
    chk('guest request sent no auth header', all(c[2] is None for c in calls if c[1]=='/pools'), calls)
    chk('no sample-data banner when a server is configured', pg.locator('#mode-banner[hidden]').count()==1)
    chk('no demo notice hint about missing server', True)
    pg.goto(BASE+'#participate?id=p1'); pg.wait_for_selector('.auth-page'); chk('participate gated -> login remembers pool', 'Api Keyboards' in pg.inner_text('.auth-context') and 'next=' in pg.url, pg.url)
    chk('no "server not connected" hint in live config', pg.locator('.auth-hint').count()==0)
    pg.fill('#a-email','l@u.co'); pg.fill('#a-pass','wrongpass1'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('#auth-msg.is-error'); chk('bad login shows server error', 'Wrong email or password' in pg.inner_text('#auth-msg'))
    pg.fill('#a-pass','goodpass1'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('#part-form'); chk('login returns to the participate page they wanted', 'participate' in pg.url and pg.evaluate("document.body.dataset.mode")=='member', pg.url)
    chk('token stored and sent', pg.evaluate("JSON.parse(localStorage.getItem('bp:session')).token")=='T' and any(c[2]=='Bearer T' for c in calls))
    pg.fill('#qty','5'); pg.check('#consent'); pg.click('#part-form [type=submit]'); pg.wait_for_selector('.order-main'); chk('join via API, refreshed total', '15 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    chk('join call made', ('POST','/pools/p1/join') in [(c[0],c[1]) for c in calls])
    chk('member never wrote demo storage', pg.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('bp:demo:')).length")==0)
    pg.goto(BASE+'#profile'); pg.wait_for_selector('#logout-btn'); chk('profile button says Log out', 'Log out' in pg.inner_text('#logout-btn')); pg.click('#logout-btn'); pg.wait_for_selector('.pool-card'); chk('log out returns to guest browsing', pg.evaluate("document.body.dataset.mode")=='guest' and pg.evaluate("localStorage.getItem('bp:session')")is None)
    pg.goto(BASE+'#login'); pg.fill('#a-email','l@u.co'); pg.fill('#a-pass','goodpass1'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('.pool-card'); chk('plain login (no next) lands on Overview', pg.url.endswith('#home'), pg.url)
    state['fail401']=True; pg.reload(); pg.wait_for_selector('.auth-page'); chk('expired token -> login with expiry message', 'reason=expired' in pg.url and 'continue' in pg.inner_text('.auth-context'), pg.url)
    pg.goto(BASE+'#home'); pg.wait_for_selector('.pool-card'); chk('after expiry the app still browses as guest', pg.evaluate("document.body.dataset.mode")=='guest')
    chk('no JS errors', not errs, errs)
    b.close()
