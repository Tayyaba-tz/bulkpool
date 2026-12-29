"""Browser test of the real frontend against the real API.
Start both first: backend on :8000 (fresh database, EMAIL_PROVIDER=local) and `python -m http.server 5500` in the project root."""
import json, os, pathlib, re, sys, time
from playwright.sync_api import sync_playwright

BASE = 'http://localhost:5500/index.html'
RUN = str(int(time.time()))
NOMINATIM = json.dumps([{"display_name": "Gulberg, Lahore, Pakistan", "lat": "31.52", "lon": "74.35"}])
bad, errors, server_errors = [], [], []
OUTBOX = os.environ.get('LOCAL_OUTBOX_DIR', 'backend/.local_outbox')

def ok(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f' | {extra}'))
    if not cond:
        bad.append(name)

def route(r):
    u = r.request.url
    if u.startswith(('http://localhost:5500', 'http://127.0.0.1:8000')):
        return r.continue_()
    if 'nominatim' in u:
        return r.fulfill(status=200, content_type='application/json', body=NOMINATIM)
    return r.abort()

def new_user(browser, name, email):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, service_workers='block', timezone_id='Asia/Karachi')
    pg = ctx.new_page()
    pg.route('**/*', route)
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('response', lambda r: r.status >= 500 and not (r.status == 503 and '/map/' in r.url) and server_errors.append(r.url))  # 503: map provider unreachable
    pg.goto(BASE + '#signup')
    pg.fill('#a-name', name); pg.fill('#a-email', email); pg.fill('#a-pass', 'StrongPass123!')
    pg.check('#a-terms'); pg.click('#auth-form [type=submit]')
    pg.wait_for_url('**#home'); pg.wait_for_selector('.dashboard-hero')
    return pg

with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-gl=swiftshader', '--enable-unsafe-swiftshader'])
    owner = new_user(b, 'Olivia Owner', f'owner{RUN}@example.com')
    ok('signup', True)
    owner.goto(BASE + '#post'); owner.wait_for_selector('#post-form')
    owner.fill('#p-name', f'Desk Lamps {RUN}'); owner.fill('#p-desc', 'Warm LED desk lamps for students.')
    owner.fill('#p-qty', '4'); owner.select_option('#p-moq', '10-49')
    owner.fill('#p-loc', 'Gulberg'); owner.click('#loc-go'); owner.click('#p-loc-list [role=option]')
    owner.set_input_files('#files', files=[{'name': 'spec.txt', 'mimeType': 'text/plain', 'buffer': b'spec'}])
    owner.click('#post-form [type=submit]'); owner.wait_for_selector('.order-main')
    pid = owner.url.split('id=')[1]
    ok('post a pool with a file', '4 units' in owner.inner_text('.stat-row'), owner.inner_text('.stat-row'))
    owner.reload(); owner.wait_for_selector('.order-main')
    ok('owner sees the file', 'spec.txt' in owner.inner_text('.attach-block'))
    with owner.expect_download() as dl:
        owner.click('[data-download]')
    ok('signed link downloads the file', open(dl.value.path(), 'rb').read() == b'spec' and dl.value.suggested_filename == 'spec.txt')
    owner.goto(BASE + f'#post?edit={pid}'); owner.wait_for_selector('.post-layout, .state-block')
    ok('owner is recognised and can edit', owner.locator('#post-form').count() == 1)

    buyer = new_user(b, 'Bilal Buyer', f'buyer{RUN}@example.com')
    buyer.goto(BASE + f'#participate?id={pid}'); buyer.wait_for_selector('#part-form')
    buyer.fill('#qty', '6'); buyer.check('#consent'); buyer.click('#part-form [type=submit]')
    buyer.wait_for_selector('.order-main')
    ok('second user joins, MOQ reached', '10 units' in buyer.inner_text('.stat-row'), buyer.inner_text('.stat-row'))
    buyer.reload(); buyer.wait_for_selector('.order-main')
    ok('member can download but not remove', buyer.locator('[data-download]').count() == 1 and buyer.locator('[data-remove-attachment]').count() == 0)
    joined = buyer.evaluate("BP.state.memberships[0].joinedAt")
    ok('order has a real join date', isinstance(joined, (int, float)) and joined > 1e12, joined)

    buyer.goto(BASE + f'#messages?chat=group%3A{pid}'); buyer.wait_for_selector('#msg-input')
    buyer.fill('#msg-input', 'Hello group'); buyer.click('#send-btn'); buyer.wait_for_timeout(1000)
    owner.goto(BASE + f'#messages?chat=group%3A{pid}'); owner.reload(); owner.wait_for_selector('#msg-input')
    owner.wait_for_timeout(1000)
    ok('message reaches the other user', 'Hello group' in owner.inner_text('#msg-shell'))

    owner.goto(BASE + f'#order?id={pid}'); owner.wait_for_selector('[data-remove-attachment]')
    owner.click('[data-remove-attachment]'); owner.get_by_role('button', name='Remove', exact=True).click()
    owner.wait_for_selector('.attach-block', state='detached')
    ok('owner removes the file and storage is freed', owner.evaluate("BP.data.storageUsage().then(u => u.used)") == 0)
    # live chat: both sides stay on the page, nobody reloads
    for pg in (owner, buyer):
        pg.goto(BASE + f'#messages?chat=group%3A{pid}'); pg.wait_for_selector('#msg-input')
        pg.wait_for_function('BP.live.connected()')
    owner.fill('#msg-input', 'half-typed reply')
    buyer.fill('#msg-input', 'Are you there?'); buyer.click('#send-btn')
    owner.wait_for_selector('#chat-log >> text=Are you there?', timeout=3000)
    ok('message appears without reload', True)
    ok('typing is not lost when a message arrives', owner.input_value('#msg-input') == 'half-typed reply')
    buyer.wait_for_timeout(800)
    ok('sender sees it exactly once', buyer.inner_text('#chat-log').count('Are you there?') == 1)
    shown = owner.evaluate("Date.now() - BP.sel.lastMessage(BP.live.active()).at")
    ok('message time is right', abs(shown) < 60000, shown)
    owner.goto(BASE + '#home'); owner.wait_for_selector('.dashboard-hero')
    buyer.fill('#msg-input', 'Ping while you are away'); buyer.click('#send-btn')
    owner.wait_for_function('BP.sel.unreadTotal() > 0', timeout=12000)
    ok('unread badge updates on another page', True)
    # fallback when sockets are unavailable
    owner.evaluate('() => { window.WebSocket = class { close() {} }; }')
    owner.goto(BASE + f'#messages?chat=group%3A{pid}'); owner.wait_for_selector('#msg-input')
    buyer.fill('#msg-input', 'Sent without a socket'); buyer.click('#send-btn')
    owner.wait_for_selector('#chat-log >> text=Sent without a socket', timeout=12000)
    ok('polling delivers when the socket is down', True)
    # change password from Settings
    buyer.goto(BASE + '#settings'); buyer.wait_for_selector('#password-form')
    buyer.fill('#pw-current', 'wrong-password'); buyer.fill('#pw-new', 'ChangedPass789!'); buyer.fill('#pw-again', 'ChangedPass789!')
    buyer.click('#password-form [type=submit]'); buyer.wait_for_selector('#pw-msg >> text=incorrect')
    ok('wrong current password is refused', True)
    buyer.fill('#pw-current', 'StrongPass123!'); buyer.click('#password-form [type=submit]')
    buyer.wait_for_selector('#pw-msg >> text=was changed')
    ok('password changed and still signed in', buyer.evaluate('BP.data.mode()') == 'member')
    status = buyer.evaluate(f"BP.api.request('POST','/auth/login',{{email:'buyer{RUN}@example.com',password:'ChangedPass789!'}},{{noAuthRedirect:true}}).then(r => !!r.token)")
    ok('new password works', status)
    buyer.evaluate("BP.data.changePassword('ChangedPass789!','StrongPass123!')")
    saved = buyer.evaluate("BP.data.saveProfile({location: 'Lahore', bio: 'Student'}).then(p => p.location)")
    ok('profile saves', saved == 'Lahore', saved)
    buyer.evaluate("BP.data.saveSettings({milestones:false,buyerMessages:true,sellerMessages:true,publicPosts:true})")
    buyer.reload(); buyer.wait_for_function("window.BP && BP.state.ready")
    ok('settings persist', buyer.evaluate("BP.state.settings.milestones") is False)
    status = buyer.evaluate(f"BP.data.submitDispute({{poolId:'{pid}',type:'Other problem',description:'This is a long enough test report.'}}).then(t => t.status)")
    ok('dispute submits', status == 'Submitted', status)
    # saved alert, then another user posts a matching pool; jobs run inside the API
    buyer.goto(BASE + '#settings'); buyer.wait_for_selector('#alert-form')
    buyer.fill('#al-key', f'kettle{RUN}'); buyer.click('#alert-form [type=submit]'); buyer.wait_for_selector('#alert-list li')
    ok('alert is saved', f'kettle{RUN}' in buyer.inner_text('#alert-list'))
    owner.evaluate(f"""(() => {{ const fd = new FormData(); fd.append('data', JSON.stringify({{name:'Kettle{RUN} bulk order', subtitle:'', description:'Electric kettles', cat:'Home & Living', goal:20, qty:1, deadlineDate:'2099-12-31', locationLabel:'Gulberg', city:'Lahore', tiers:[]}})); return BP.api.request('POST','/pools',fd); }})()""")
    buyer.wait_for_function(f"BP.sel.notifications().some(n => n.title.includes('Kettle{RUN}'))", timeout=45000)
    ok('matching pool raises a notification', True)
    buyer.click('.notification-button'); buyer.wait_for_selector('.notification-list'); buyer.click('#mark-read'); buyer.wait_for_timeout(800)
    read = buyer.evaluate("BP.api.request('GET','/notifications').then(r => r.items.every(n => n.read))")
    ok('read state is kept on the server', read)
    buyer.goto(BASE + '#settings'); buyer.wait_for_selector('#alert-list li'); buyer.click('[data-alert]'); buyer.wait_for_selector('#alert-list li', state='detached')
    ok('alert is deleted', True)
    buyer.goto(BASE + '#settings'); buyer.wait_for_selector('#f-channels')
    buyer.uncheck('#c-email'); buyer.click('[data-f=channels]'); buyer.wait_for_timeout(800); buyer.reload(); buyer.wait_for_selector('#f-channels')
    ok('notification channels persist', not buyer.is_checked('#c-email'))
    # quotes, sharing, report, savings, export, map area, magic link
    owner.goto(BASE + f'#order?id={pid}'); owner.wait_for_selector('#f-quotes summary'); owner.click('#f-quotes summary')
    for field, value in {'#q-name': 'Acme Supply', '#q-moq': '5', '#q-price': '8', '#q-alone': '12'}.items():
        owner.fill(field, value)
    owner.click('#quote-form [type=submit]'); owner.wait_for_selector('#f-quotes table')
    ok('supplier quote is compared', 'Acme Supply' in owner.inner_text('#f-quotes table'))
    link = owner.evaluate(f"BP.api.request('POST','/pools/{pid}/share').then(r => r.url)")
    ok('share link and buttons', f'id={pid}&ref=' in link and owner.locator('[data-f=whatsapp]').count() == 1)
    buyer.goto(BASE + f'#order?id={pid}'); buyer.wait_for_selector('#f-report'); buyer.click('[data-f=report]'); buyer.wait_for_timeout(700)
    ok('report is sent without errors', 'moderator' in buyer.inner_text('body'))
    buyer.goto(BASE + '#profile'); buyer.wait_for_selector('#f-savings')
    ok('savings show on profile', '24' in buyer.inner_text('#f-savings'), buyer.inner_text('#f-savings'))
    with buyer.expect_download() as data:
        buyer.click('[data-f=export]')
    ok('data export downloads', 'profile' in json.loads(open(data.value.path()).read()))
    buyer.goto(BASE + '#map'); buyer.wait_for_selector('#f-area'); buyer.wait_for_timeout(1500)
    buyer.fill('#area-name', 'Near campus'); buyer.click('[data-f=save]'); buyer.wait_for_timeout(800)
    ok('map area saved', buyer.evaluate("BP.api.request('GET','/me/areas').then(r => (r.items || r).length)") == 1)
    magic = b.new_context(service_workers='block').new_page(); magic.route('**/*', route); magic.on('pageerror', lambda e: errors.append(str(e)))
    magic.goto(BASE + '#login'); magic.fill('#a-email', f'buyer{RUN}@example.com'); magic.click('.magic-btn'); magic.wait_for_timeout(1500)
    token = next((m.group(1) for p in pathlib.Path(OUTBOX).rglob('*') if p.is_file() for m in [re.search(r'#magic\?token=([\w\-%]+)', p.read_text())] if m), None)
    magic.goto(BASE + f'#magic?token={token}'); magic.wait_for_selector('.dashboard-hero')
    ok('magic link signs in', magic.evaluate("BP.data.mode()") == 'member')
    # password reset through the emailed link (local development outbox)
    mail = f'buyer{RUN}@example.com'
    reset = b.new_context(service_workers='block').new_page(); reset.route('**/*', route)
    reset.goto(BASE + '#forgot'); reset.fill('#a-email', mail); reset.click('#auth-form [type=submit]'); reset.wait_for_timeout(1500)
    sent = [p.read_text() for p in pathlib.Path(OUTBOX).rglob('*') if p.is_file()]
    token = next((m.group(1) for text in sent if mail in text for m in [re.search(r'#reset-password\?token=([\w\-%]+)', text)] if m), None)
    ok('reset email written to the outbox', token)
    reset.goto(BASE + f'#reset-password?token={token}'); reset.wait_for_selector('#a-again')
    reset.fill('#a-pass', 'BrandNewPass456!'); reset.fill('#a-again', 'BrandNewPass456!'); reset.click('#auth-form [type=submit]')
    reset.wait_for_url('**#login')
    reset.fill('#a-email', mail); reset.fill('#a-pass', 'BrandNewPass456!'); reset.click('#auth-form [type=submit]')
    reset.wait_for_url('**#home'); reset.wait_for_selector('.dashboard-hero')
    ok('log in with the new password', reset.evaluate("BP.data.mode()") == 'member')
    buyer.reload(); buyer.wait_for_function("window.BP && BP.state.ready")
    ok('old session is signed out after the reset', buyer.evaluate("BP.data.mode()") == 'guest')
    buyer.goto(BASE + '#login'); buyer.fill('#a-email', mail); buyer.fill('#a-pass', 'BrandNewPass456!'); buyer.click('#auth-form [type=submit]')
    buyer.wait_for_url('**#home'); buyer.wait_for_selector('.dashboard-hero')
    buyer.evaluate("BP.data.logout()"); buyer.wait_for_function("BP.data.mode() === 'guest'")
    ok('logout returns to guest, pools still public', buyer.evaluate("BP.state.pools.length") >= 1)
    ok('no page errors', not errors, errors)
    ok('no server errors', not server_errors, server_errors)
    b.close()
sys.exit(1 if bad else 0)
