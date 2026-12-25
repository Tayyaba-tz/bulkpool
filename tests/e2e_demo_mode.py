"""End-to-end tests for demo mode. Run the app first: cd ui && python3 -m http.server 8765
Then: pip install playwright && playwright install chromium && python3 tests/e2e_demo_mode.py"""
import json, re
from playwright.sync_api import sync_playwright
BASE='http://localhost:8765/index.html'
R=[]
def ok(name, cond, extra=''):
    R.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ')+name+(' | '+str(extra) if (extra and not cond) else ''))
NOM=[{"display_name":"Clifton, Karachi, Sindh, Pakistan","lat":"24.8138","lon":"67.0300"},{"display_name":"Clifton Block 5, Karachi","lat":"24.8200","lon":"67.0310"}]
with sync_playwright() as p:
    b=p.chromium.launch(args=['--use-gl=swiftshader','--enable-unsafe-swiftshader'])
    ctx=b.new_context(viewport={'width':1440,'height':900}, geolocation={'latitude':24.9,'longitude':67.1}, permissions=['geolocation'])
    pg=ctx.new_page(); errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)+' | '+str(getattr(e,'stack','')) [:600]))
    def route(r):
        u=r.request.url
        if u.startswith('http://localhost:8765'): return r.continue_()
        if 'nominatim.openstreetmap.org/search' in u: return r.fulfill(status=200, content_type='application/json', body=json.dumps(NOM))
        if 'nominatim.openstreetmap.org/reverse' in u: return r.fulfill(status=200, content_type='application/json', body=json.dumps({"display_name":"Pinned Road, Karachi"}))
        return r.abort()
    pg.route('**/*', route)
    pg.goto(BASE+'#demo'); pg.wait_for_selector('.pool-card')
    # ---- overview filters
    n0=pg.locator('.pool-card').count(); ok('overview shows 6 pools', n0==6, n0)
    pg.fill('#pool-search','keyboard'); pg.wait_for_timeout(300); ok('search filters to 1', pg.locator('.pool-card').count()==1)
    pg.fill('#pool-search','zzzz'); pg.wait_for_timeout(300); ok('empty state on no match', pg.locator('.state-block.empty').count()==1)
    pg.click('.state-block [data-action="reset-filters"]'); pg.wait_for_selector('.pool-card'); ok('reset restores all', pg.locator('.pool-card').count()==6)
    pg.click('[data-filter="Office"]'); ok('category chip filters', pg.locator('.pool-card').count()==2)
    pg.click('[data-filter="All pools"]'); pg.click('[data-action="toggle-filters"]'); pg.select_option('#status-filter','met'); ok('status filter real (MOQ reached)', pg.locator('.pool-card').count()==1)
    pg.select_option('#status-filter','all'); pg.select_option('#distance-filter','5'); c=pg.locator('.pool-card').count(); ok('distance filter hides far pools', 0<c<6, c)
    pg.select_option('#distance-filter','all'); pg.select_option('#sort-filter','progress'); first=pg.locator('.pool-title').first.inner_text(); ok('sort by progress', 'A4' in first, first)
    # ---- participate
    pg.goto(BASE+'#participate?id=bp-2406'); pg.wait_for_selector('#part-form')
    pg.fill('#qty','0'); pg.click('#part-form [type=submit]'); ok('qty 0 rejected', pg.locator('.field-error').count()>=1)
    pg.fill('#qty','5'); pg.click('#part-form [type=submit]'); ok('consent required', pg.locator('#consent[aria-invalid=true]').count()==1)
    pg.check('#consent'); pg.click('#part-form [type=submit]'); pg.wait_for_url(re.compile(r'#order\?id=bp-2406')); 
    pg.wait_for_selector('.order-main'); ok('join -> demand 39 units', '39 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    ok('orders badge 4', pg.inner_text('[data-count=orders]').strip()=='4')
    pg.goto(BASE+'#participate?id=bp-2406'); pg.wait_for_selector('#part-form'); ok('update mode prefilled 5', pg.input_value('#qty')=='5')
    pg.fill('#qty','8'); pg.check('#consent'); pg.click('#part-form [type=submit]'); pg.wait_for_selector('.order-main'); ok('update replaces (not adds) -> 42', '42 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    pg.goto(BASE+'#participate?id=mine-demo'); pg.wait_for_selector('.notice'); ok('cannot join own post', 'your own request' in pg.inner_text('#view').lower())
    # ---- orders delete
    pg.goto(BASE+'#orders'); pg.wait_for_selector('.ot'); rows=pg.locator('.ot tbody tr').count(); dels=pg.locator('[data-delete]').count(); ok('orders table 4 rows', rows==4, rows); ok('delete hidden for MOQ reached (3 of 4)', dels==3, dels)
    pg.click('[data-tab="MOQ reached"]'); ok('tab filter MOQ reached', pg.locator('.ot tbody tr').count()==1 and pg.locator('[data-delete]').count()==0)
    pg.click('[data-tab="all"]'); pg.fill('#order-search','chairs'); ok('order search', pg.locator('.ot tbody tr').count()==1)
    pg.click('[data-delete="bp-2406"]'); pg.wait_for_selector('.modal'); ok('confirm modal shown', 'Delete this order' in pg.inner_text('.modal'))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200); ok('Esc closes modal', pg.locator('.modal').count()==0 and pg.locator('[data-delete="bp-2406"]').count()==1)
    pg.click('[data-delete="bp-2406"]'); pg.click('[data-confirm]'); pg.wait_for_timeout(500); pg.fill('#order-search',''); ok('order deleted', pg.locator('[data-delete="bp-2406"]').count()==0 and pg.inner_text('[data-count=orders]').strip()=='3')
    pg.goto(BASE+'#order?id=bp-2406'); pg.wait_for_selector('.order-main'); ok('pool total restored after delete (34)', '34 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    # ---- post
    pg.goto(BASE+'#post'); pg.wait_for_selector('#post-form'); pg.click('#post-form [type=submit]'); ok('post validation errors', pg.locator('.field-error').count()>=3, pg.locator('.field-error').count())
    pg.fill('#p-name','Standing Desks'); pg.fill('#p-desc','Electric height adjustable standing desks, 140cm, walnut.'); pg.fill('#p-qty','12')
    pg.fill('#p-loc','Clifton'); pg.press('#p-loc','Enter'); pg.wait_for_selector('.geo-list li[data-i]'); pg.click('.geo-list li[data-i="0"]'); ok('location selected from geocoder', 'Clifton' in pg.inner_text('#picker-summary'))
    pg.click('#add-tier'); rows=pg.locator('.tier-row'); rows.nth(0).locator('.tier-qty').fill('10'); rows.nth(0).locator('.tier-price').fill('200'); rows.nth(1).locator('.tier-qty').fill('20'); rows.nth(1).locator('.tier-price').fill('250')
    pg.click('#post-form [type=submit]'); ok('price break rising price rejected', pg.locator('.tier-price[aria-invalid=true]').count()>=1)
    rows.nth(1).locator('.tier-price').fill('180')
    pg.fill('#p-date','2020-01-01'); pg.click('#post-form [type=submit]'); ok('past date rejected', pg.locator('#p-date[aria-invalid=true]').count()==1)
    import datetime; d=(datetime.date.today()+datetime.timedelta(days=20)).isoformat(); pg.fill('#p-date',d)
    pg.set_input_files('#files', files=[{'name':'bad.exe','mimeType':'application/octet-stream','buffer':b'x'}]); ok('bad file type rejected', 'not supported' in pg.inner_text('#post-msg'))
    pg.set_input_files('#files', files=[{'name':'note.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4'}]); ok('file chip added', pg.locator('#file-list li').count()==1); pg.click('[data-remove-file]'); ok('file removed', pg.locator('#file-list li').count()==0)
    pg.fill('#p-name','Standing Desks Pro'); pg.wait_for_timeout(400)
    pg.click('#post-form [type=submit]'); pg.wait_for_url(re.compile(r'#order\?id=mine-')); pg.wait_for_selector('.order-main'); ok('post created, opens its page', 'Standing Desks Pro' in pg.inner_text('h1'))
    ok('own post shows Edit post (no join)', pg.locator('a:has-text("Edit post")').count()>=1 and pg.locator('a:has-text("Join this pool")').count()==0)
    pg.goto(BASE+'#post?edit=mine-demo'); pg.wait_for_selector('#post-form'); ok('edit prefilled', pg.input_value('#p-name')=='Reusable Canvas Shopper Totes'); pg.fill('#p-name','Canvas Totes v2'); pg.click('#post-form [type=submit]'); pg.wait_for_selector('.order-main'); ok('edit saved', 'Canvas Totes v2' in pg.inner_text('h1'))
    pg.goto(BASE+'#post?edit=bp-2408'); pg.wait_for_selector('.state-block.error'); ok('cannot edit others posts', True)
    # ---- map
    pg.goto(BASE+'#map'); pg.wait_for_selector('.bp-marker, .bp-cluster'); pg.wait_for_timeout(800)
    ok('map has markers', pg.locator('.bp-marker, .bp-cluster').count()>=2, pg.locator('.bp-marker, .bp-cluster').count())
    pg.locator('#area-list .result-row').first.click(); pg.wait_for_selector('#pool-panel:not([hidden])'); ok('list click opens details panel', 'Participate' in pg.inner_text('#pool-panel') or 'Edit post' in pg.inner_text('#pool-panel'))
    pg.click('[data-close-panel]'); ok('panel closes', pg.locator('#pool-panel[hidden]').count()==1)
    pg.select_option('#radius','5'); pg.wait_for_timeout(800); ok('radius filter reduces list', pg.locator('#area-list .result-row').count()<7)
    pg.select_option('#radius','0'); pg.check('#heat-toggle'); ok('heatmap toggle', pg.evaluate("document.querySelector('#heat-toggle').checked"))
    pg.click('#near-me'); pg.wait_for_timeout(1200); ok('near me updates location', 'Near me' in pg.inner_text('#location-label'), pg.inner_text('#location-label'))
    pg.fill('#map-search','Clifton'); pg.click('#map-go'); pg.wait_for_selector('#map-list li[data-i]'); pg.click('#map-list li[data-i="0"]'); pg.wait_for_timeout(800); ok('address search moves location', 'Clifton' in pg.inner_text('#location-label'))
    # ---- location modal & notifications
    pg.click('.location-pill'); pg.wait_for_selector('.modal'); ok('location modal', 'Choose your area' in pg.inner_text('.modal')); pg.keyboard.press('Escape'); ok('focus returns to opener', pg.evaluate("document.activeElement.classList.contains('location-pill')"))
    pg.click('.notification-button'); pg.wait_for_selector('.notification-list'); ok('notifications list', pg.locator('.notification-item').count()>=2); pg.click('#mark-read'); pg.wait_for_timeout(300); ok('mark all read clears badge', pg.locator('.bell-count[hidden]').count()==1)
    # ---- messages
    pg.goto(BASE+'#messages'); pg.wait_for_selector('.conv-row'); ok('messages list', pg.locator('.conv-row').count()==3)
    pg.click('.conv-row[data-conv=member]'); pg.wait_for_selector('#msg-input'); pg.wait_for_timeout(200); ok('opening clears unread', pg.locator('[data-count=unread][hidden]').count()==1)
    pg.fill('#msg-input','Hello there'); pg.press('#msg-input','Enter'); pg.wait_for_timeout(300); ok('message sent, honest local state', 'not delivered' in pg.inner_text('#chat-log'))
    pg.click('[data-filter="sellers"]'); ok('seller filter', pg.locator('.conv-row').count()==1)
    pg.click('[data-filter="all"]'); pg.click('#chat-options'); pg.wait_for_selector('.option-list'); pg.click('[data-o=mute]'); pg.wait_for_timeout(300); ok('mute works', 'Muted' in pg.inner_text('.conv-list'))
    pg.click('#new-msg'); pg.wait_for_selector('#nm-sel'); pg.keyboard.press('Escape')
    pg.goto(BASE+'#messages?chat=group:bp-2408'); pg.wait_for_selector('#msg-input'); ok('group chat opens', 'participants' in pg.inner_text('.chat-head'))
    # ---- profile
    pg.goto(BASE+'#profile'); pg.wait_for_selector('#profile-form'); ok('save disabled until dirty', pg.is_disabled('#save-profile'))
    pg.fill('#f-email','bad'); pg.click('#save-profile'); ok('invalid email blocked', pg.locator('#f-email[aria-invalid=true]').count()==1)
    pg.fill('#f-email','ayesha@example.com'); pg.fill('#f-name','Ayesha M. Malik'); pg.click('#save-profile'); pg.wait_for_timeout(400); ok('profile saved to sidebar', 'Ayesha M. Malik' in pg.inner_text('[data-mini-name]'))
    pg.click('#delete-account'); pg.wait_for_selector('#del-confirm'); ok('delete disabled initially', pg.is_disabled('#del-go')); pg.fill('#del-confirm','DELETE'); pg.click('#del-go'); pg.wait_for_timeout(400)
    ok('delete account honest in demo (not deleted)', 'Nothing was deleted' in pg.inner_text('#del-msg') and pg.locator('.modal').count()==1); pg.keyboard.press('Escape')
    ok('profile button says Exit demo', 'Exit demo' in pg.inner_text('#logout-btn'))
    pg.click('#logout-btn'); pg.wait_for_url(re.compile('#home')); pg.wait_for_selector('.pool-card'); ok('exit demo -> guest home (no login wall)', pg.evaluate("document.body.dataset.mode")=='guest')
    pg.goto(BASE+'#home'); pg.wait_for_timeout(300)
    pg.goto(BASE+'#orders'); pg.wait_for_selector('.auth-page'); ok('guest hitting orders is sent to login with next', 'next=' in pg.url and 'login' in pg.url, pg.url)
    pg.click('#explore-demo'); pg.wait_for_selector('.ot'); ok('explore demo returns to the page they wanted', pg.evaluate("document.body.dataset.mode")=='demo' and 'orders' in pg.url, pg.url)
    # ---- verify
    pg.goto(BASE+'#verify'); pg.wait_for_selector('#phone-form'); pg.click('#send-code'); pg.wait_for_selector('#verify-msg.is-error'); ok('verify does NOT fake code sent', 'No code was sent' in pg.inner_text('#verify-msg'))
    pg.fill('#v-code','12'); pg.click('#confirm-code'); ok('code validation', pg.locator('#v-code[aria-invalid=true]').count()==1)
    # ---- settings & help
    pg.goto(BASE+'#settings'); pg.wait_for_selector('#settings-form'); ok('save disabled until change', pg.is_disabled('#save-settings')); pg.uncheck('#s-milestones'); ok('dirty flag shows', pg.is_visible('#dirty-flag')); pg.click('#save-settings'); pg.wait_for_timeout(400); ok('settings persisted', pg.evaluate("JSON.parse(localStorage.getItem('bp:demo:settings')).milestones===false"))
    pg.goto(BASE+'#help'); pg.wait_for_selector('#faq'); pg.click('.faq-item:nth-child(2) summary'); pg.wait_for_timeout(200); ok('faq exclusive accordion', pg.locator('.faq-item[open]').count()==1)
    pg.click('#dispute-form [type=submit]'); ok('dispute validation', pg.locator('.field-error').count()==2); pg.select_option('#d-type', index=1); pg.fill('#d-desc','The supplier has not responded to any of my messages for a week.'); pg.click('#dispute-form [type=submit]'); pg.wait_for_selector('.dispute-row'); ok('dispute saved locally and says so', 'not sent' in pg.inner_text('#dispute-msg').lower() or 'saved' in pg.inner_text('#dispute-msg').lower())
    pg.goto(BASE+'#nonexistent'); pg.wait_for_selector('.state-block'); ok('404 page', 'could not find' in pg.inner_text('#view').lower())
    ok('no uncaught JS errors', not errs, errs)
    b.close()
bad=[n for n,c in R if not c]; print('\nTOTAL',len(R),'FAILED',len(bad)); print(bad)
