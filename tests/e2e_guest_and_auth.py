"""Guest-first behaviour, login/signup/forgot pages and demo isolation.
Run the app first: cd ui && python3 -m http.server 8765"""
import re
from playwright.sync_api import sync_playwright
BASE='http://localhost:8765/index.html'
R=[]
def ok(name, cond, extra=''):
    R.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ')+name+(' | '+str(extra) if (extra and not cond) else ''))
with sync_playwright() as p:
    b=p.chromium.launch(args=['--use-gl=swiftshader','--enable-unsafe-swiftshader'])
    ctx=b.new_context(viewport={'width':1440,'height':900}, service_workers='block'); pg=ctx.new_page(); errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://localhost:8765') else r.abort())
    # ---- first visit is open: no login wall
    pg.goto(BASE); pg.wait_for_selector('.pool-card')
    ok('opens straight to Overview (no login first)', pg.url.endswith('#home') and pg.locator('.pool-card').count()==6, pg.url)
    ok('mode is guest', pg.evaluate("document.body.dataset.mode")=='guest')
    ok('guest sees Log in + Sign up in top bar', pg.is_visible('.auth-buttons') and 'Sign up' in pg.inner_text('.auth-buttons'))
    ok('guest sidebar shows join card, not profile', pg.is_visible('.guest-card') and not pg.is_visible('.profile-mini'))
    ok('bell hidden for guests', not pg.is_visible('.notification-button'))
    ok('locks on protected sidebar links', pg.locator('.sidebar .nav-lock:visible').count()>=6, pg.locator('.sidebar .nav-lock:visible').count())
    ok('guest has no personal data on screen', 'Ayesha' not in pg.inner_text('body') and 'Your post' not in pg.inner_text('body') and pg.locator('a:has-text("Edit post")').count()==0)
    ok('overview shows take-part card, no pool effect', 'Take part in a pool' in pg.inner_text('.side-column') and 'Your pool effect' not in pg.inner_text('.side-column'))
    ok('sample-pools banner for guests', 'browsing sample pools' in pg.inner_text('#mode-banner').lower())
    ok('guest wrote nothing to demo storage', pg.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('bp:demo:')).length")==0)
    # ---- public pages work without login
    pg.goto(BASE+'#map'); pg.wait_for_selector('.bp-marker, .bp-cluster'); ok('map is public', pg.locator('.bp-marker, .bp-cluster').count()>=2)
    pg.goto(BASE+'#order?id=bp-2408'); pg.wait_for_selector('.order-main'); ok('pool details are public', 'Mechanical Keyboards' in pg.inner_text('h1'))
    ok('order page offers Join (gated), no group chat', pg.locator('a:has-text("Join this pool")').count()==1 and 'unlock the group chat' in pg.inner_text('.order-side'))
    pg.click('[data-message-organizer]'); pg.wait_for_selector('.auth-page'); ok('message organizer asks for login and remembers the pool', 'reason=message' in pg.url and 'next=' in pg.url, pg.url)
    pg.goto(BASE+'#about'); pg.wait_for_selector('.about-hero'); ok('about is public', True)
    pg.goto(BASE+'#help'); pg.wait_for_selector('#faq'); ok('help FAQ public, report asks for login', pg.locator('#dispute-form').count()==0 and 'Log in to report' in pg.inner_text('.dispute-card'))
    # ---- actions are gated and remember where you were
    pg.goto(BASE+'#home'); pg.wait_for_selector('.pool-card'); pg.locator('.pool-card a:has-text("Participate")').first.click(); pg.wait_for_selector('.auth-page')
    ok('Participate sends guest to login', 'login' in pg.url and 'participate' in pg.url, pg.url)
    ok('login explains why, with the pool name', re.search(r'Log in to join .+', pg.inner_text('.auth-context')) is not None, pg.inner_text('.auth-context') if pg.locator('.auth-context').count() else 'no banner')
    for r in ['orders','post','messages','profile','settings','verify']:
        pg.goto(BASE+'#'+r); pg.wait_for_selector('.auth-page'); ok(f'#{r} is gated', 'login' in pg.url and f'reason={r}' in pg.url, pg.url)
    # ---- login page design and behaviour
    pg.goto(BASE+'#login'); pg.wait_for_selector('.auth-page')
    ok('login is a standalone page (no app shell)', not pg.is_visible('.sidebar') and not pg.is_visible('.topbar') and not pg.is_visible('.footer'))
    t=pg.inner_text('.auth-main')
    ok('login content (welcome, forgot, signup, demo, guest)', all(x in t for x in ['Welcome back.','Forgot password?','Create an account','or take a look around','Explore the local demo','No account needed','Continue browsing as a guest']))
    ok('illustration present', pg.locator('.auth-art-svg').count()==1)
    pg.click('#auth-form [type=submit]'); ok('empty login shows errors', pg.locator('.field-error').count()==2)
    pg.fill('#a-email','a@b.co'); pg.fill('#a-pass','whatever1'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('#auth-msg.is-error'); ok('login without server does not fake success', 'not connected' in pg.inner_text('#auth-msg') and 'login' in pg.url and pg.evaluate("document.body.dataset.mode")=='guest')
    pg.click('[data-toggle=a-pass]'); ok('password toggle', pg.get_attribute('#a-pass','type')=='text')
    pg.click('[data-mode=otp]'); pg.wait_for_selector('#send-otp'); pg.fill('#a-email','a@b.co'); pg.click('#send-otp'); pg.wait_for_selector('#auth-msg.is-error'); ok('one-time code does not fake sending', 'No code was sent' in pg.inner_text('#auth-msg'))
    pg.click('[data-mode=password]'); pg.click('text=Forgot password?'); pg.wait_for_selector('h1:has-text("Reset your password")'); pg.fill('#a-email','a@b.co'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('#auth-msg.is-error'); ok('forgot password honest', 'No email was sent' in pg.inner_text('#auth-msg'))
    pg.click('.auth-switch a'); pg.wait_for_selector('h1:has-text("Welcome back")'); ok('back to log in', True)
    pg.click('.auth-switch a'); pg.wait_for_selector('#a-name'); ok('signup reached from login', 'Create your account' in pg.inner_text('h1'))
    pg.click('#auth-form [type=submit]'); ok('signup validation (name, email, password, terms)', pg.locator('.field-error').count()==4, pg.locator('.field-error').count())
    pg.fill('#a-pass','abc'); ok('weak password meter', pg.get_attribute('#pw-meter','data-level')=='1' and 'Too short' in pg.inner_text('#pw-meter'))
    pg.fill('#a-pass','Abcdef12!x'); ok('strong password meter', pg.get_attribute('#pw-meter','data-level')=='3', pg.get_attribute('#pw-meter','data-level'))
    pg.fill('#a-name','Test User'); pg.fill('#a-email','t@u.co'); pg.check('#a-terms'); pg.click('#auth-form [type=submit]'); pg.wait_for_selector('#auth-msg.is-error'); ok('signup without server does not fake success', 'No account was created' in pg.inner_text('#auth-msg'))
    pg.click('.auth-guest a'); pg.wait_for_selector('.pool-card'); ok('guest link returns to browsing', pg.url.endswith('#home'))
    # ---- demo: separate sandbox
    pg.goto(BASE+'#participate?id=bp-2406'); pg.wait_for_selector('#explore-demo'); pg.click('#explore-demo'); pg.wait_for_selector('#part-form')
    ok('demo drops user back on the page they wanted', pg.evaluate("document.body.dataset.mode")=='demo' and 'participate' in pg.url, pg.url)
    ok('demo banner with Exit demo', 'Local demo' in pg.inner_text('#mode-banner') and pg.is_visible('[data-action=exit-demo]'))
    ok('demo shows member shell (profile, no login buttons)', pg.is_visible('.profile-mini') and not pg.is_visible('.auth-buttons'))
    pg.fill('#qty','5'); pg.check('#consent'); pg.click('#part-form [type=submit]'); pg.wait_for_selector('.order-main'); ok('demo can act (join works locally)', '39 units' in pg.inner_text('.stat-row'))
    pg.click('[data-action=exit-demo]'); pg.wait_for_selector('.pool-card'); ok('exit demo -> guest', pg.evaluate("document.body.dataset.mode")=='guest')
    pg.goto(BASE+'#order?id=bp-2406'); pg.wait_for_selector('.order-main'); ok('demo changes do not leak into guest view (still 34)', '34 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    pg.goto(BASE+'#demo'); pg.wait_for_selector('.pool-card'); pg.goto(BASE+'#order?id=bp-2406'); pg.wait_for_selector('.order-main'); ok('#demo link re-enters the sandbox, data kept (39)', '39 units' in pg.inner_text('.stat-row'), pg.inner_text('.stat-row'))
    pg.goto(BASE+'#login'); pg.wait_for_selector('.auth-context'); ok('login in demo explains switching', 'local demo' in pg.inner_text('.auth-context').lower())
    # ---- mobile
    m=b.new_context(viewport={'width':390,'height':844}, service_workers='block'); mp=m.new_page(); mp.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://localhost:8765') else r.abort())
    mp.goto(BASE); mp.wait_for_selector('.pool-card'); ok('mobile guest: Log in tab replaces Profile', 'Log in' in mp.inner_text('.mobile-nav') and 'Profile' not in mp.inner_text('.mobile-nav'))
    mp.click('.mobile-menu'); mp.wait_for_selector('.sidebar.open'); ok('mobile drawer shows join card', mp.is_visible('.sidebar.open .guest-card'))
    mp.goto(BASE+'#login'); mp.wait_for_selector('.auth-page'); ok('mobile login: no horizontal scroll', mp.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), mp.evaluate("document.documentElement.scrollWidth"))
    ok('no uncaught JS errors', not errs, errs)
    b.close()
bad=[n for n,c in R if not c]; print('\nTOTAL',len(R),'FAILED',len(bad)); print(bad)
