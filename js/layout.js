/* App layout: hash router, sidebar/topbar chrome, drawer, shared modals (location, notifications). */
(function () {
  const BP = (window.BP = window.BP || {});
  const U = BP.u, ui = BP.ui, { $, $$, esc, icon } = U, S = BP.state, sel = BP.sel, D = BP.data;
  const pages = (BP.pages = {});
  BP.actions = BP.actions || {};
  BP.registerPage = (name, def) => { pages[name] = def; };

  const ALIAS = { home: 'home', overview: 'home', messages: 'messages', orders: 'orders', order: 'order', participate: 'participate', map: 'map', about: 'about', privacy: 'privacy', profile: 'profile', post: 'post', login: 'login', signup: 'signup', register: 'signup', forgot: 'forgot', 'forgot-password': 'forgot', 'reset-password': 'reset', magic: 'magic', share: 'home', demo: 'demo', help: 'help', dispute: 'help', verify: 'verify', settings: 'settings' };
  const CRUMB = { home: 'Overview', messages: 'Messages', orders: 'Current orders', order: 'Order info', participate: 'Participate', map: 'Demand map', about: 'About us', privacy: 'Privacy policy', profile: 'My profile', post: 'Post a request', login: 'Log in', signup: 'Create account', forgot: 'Reset password', reset: 'Choose a new password', magic: 'Signing in', demo: 'Local demo', help: 'Get Help / Dispute', verify: 'Verification', settings: 'Settings', notfound: 'Page not found' };
  /* Browsing is open to everyone. These screens save or reveal personal data, so they need an account (or the local demo). */
  const PROTECTED = ['participate', 'post', 'messages', 'orders', 'profile', 'verify', 'settings'];
  const AUTH_PAGES = ['login', 'signup', 'forgot']; const GUEST_PAGES = [...AUTH_PAGES, 'reset', 'magic', 'about', 'privacy'];
  const REASONS = { participate: 'join a pool', post: 'post a request', messages: 'read and send messages', orders: 'see your orders', profile: 'manage your profile', verify: 'verify your account', settings: 'change your settings', message: 'message the organizer', report: 'send a report', expired: 'continue' };
  BP.reasonText = (r) => REASONS[r] || '';
  BP.safeNext = (n) => { if (typeof n === 'string' && /^#[a-z-]+(\?[\w=&%.:\-]*)?$/i.test(n)) { const k = n.slice(1).split('?')[0].toLowerCase(); if (ALIAS[k] && !AUTH_PAGES.includes(ALIAS[k]) && ALIAS[k] !== 'demo') return n; } return '#home'; };
  BP.loginHref = (hash = location.hash, reason) => { const k = (hash.slice(1).split('?')[0] || '').toLowerCase(); const q = new URLSearchParams({ next: hash, reason: reason || ALIAS[k] || '' }); return '#login?' + q.toString(); };
  BP.requireLogin = (reason, next = location.hash) => { location.hash = BP.loginHref(next, reason); };
  BP.parseRoute = () => {
    const raw = location.hash.slice(1); const [path, qs] = raw.split('?'); const key = (path || 'home').toLowerCase();
    const name = ALIAS[key] || 'notfound';
    return { name, key, params: new URLSearchParams(qs || '') };
  };
  BP.go = (hash) => { const h = hash.startsWith('#') ? hash : '#' + hash; if (location.hash === h) BP.render(); else location.hash = h; };
  BP.href = (name, params) => '#' + name + (params ? '?' + new URLSearchParams(params).toString() : '');

  /* ---------- router ---------- */
  let current = null, renderToken = 0;
  BP.render = async function (opts = {}) {
    const route = BP.parseRoute(), view = $('#view'); const my = ++renderToken;
    if (route.name === 'demo') { D.startDemo(); location.replace(BP.safeNext(route.params.get('next'))); return; }
    const mode = D.mode();
    if (mode === 'guest' && !GUEST_PAGES.includes(route.name)) { location.replace(route.key === 'home' ? '#login' : BP.loginHref(location.hash)); return; }
    if (mode === 'member' && AUTH_PAGES.includes(route.name)) { location.replace(BP.safeNext(route.params.get('next'))); return; }
    /* Public pages (home/map/static) render instantly from cached data while fresh data loads in the
       background. Protected/member pages must wait for real data so they never flash sample content. */
    if (PROTECTED.includes(route.name) && D.ready && !D.ready()) {
      const waitStart = Date.now();
      while (!D.ready() && Date.now() - waitStart < 8000 && my === renderToken) await new Promise((r) => setTimeout(r, 60));
      if (my !== renderToken) return;
    }
    const page = pages[route.name]; const auth = AUTH_PAGES.includes(route.name) || route.name === 'reset' || route.name === 'magic'; // signed-in users may open a reset link too
    document.body.classList.toggle('auth-mode', auth); closeDrawer(true);
    if (current && current.page.destroy) { try { current.page.destroy(); } catch (e) { console.error(e); } }
    current = { page, route };
    view.onclick = view.oninput = view.onchange = view.onsubmit = view.onkeydown = null;
    if (!view.dataset.booted) { view.dataset.booted = '1'; view.innerHTML = ui.loadingBlock('Loading…'); }
    let html;
    try { html = await page.render({ route, params: route.params }); }
    catch (e) { console.error(e); if (my !== renderToken) return; view.innerHTML = ui.errorBlock({ title: 'This page could not load', text: e.message }); const ftr = $('#app-footer'); if (ftr) ftr.hidden = false; updateChrome(route); return; }
    if (my !== renderToken) return;
    view.innerHTML = html;
    try { page.mount && page.mount(view, { route, params: route.params }); } catch (e) { console.error(e); }
    const ftr = $('#app-footer'); if (ftr) ftr.hidden = false;
    updateChrome(route);
    if (!opts.keepScroll) { window.scrollTo(0, 0); }
    const h = view.querySelector('h1'); if (h && !opts.silent) { view.setAttribute('aria-label', h.textContent); }
    if (!opts.silent) view.focus({ preventScroll: true });
  };
  BP.rerender = () => BP.render({ keepScroll: true, silent: true });
  /* When fresh data arrives in the background, refresh the visible public page in place (no scroll/focus jump). */
  let lastChangeAt = 0;
  BP.on('change', () => {
    const now = Date.now(); if (now - lastChangeAt < 800) return; lastChangeAt = now;
    const route = BP.parseRoute();
    if (PROTECTED.includes(route.name) || !current) return;
    const active = document.activeElement;
    if (active && /INPUT|TEXTAREA|SELECT/.test(active.tagName)) return;
    BP.render({ keepScroll: true, silent: true });
  });
  window.addEventListener('hashchange', () => { ui.modalOpen() && ui.closeModal(); BP.render(); });

  /* ---------- chrome ---------- */
  function updateChrome(route = BP.parseRoute()) {
    const counts = sel.counts(), me = sel.me();
    $$('[data-nav]').forEach((a) => { const on = a.dataset.nav === route.name || (route.name === 'order' && a.dataset.nav === 'orders') || (route.name === 'participate' && a.dataset.nav === 'home'); a.classList.toggle('active', on); if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    const crumb = $('#current-crumb'); if (crumb) crumb.textContent = CRUMB[route.name] || 'Overview';
    document.title = `${CRUMB[route.name] || 'BulkPool'} · BulkPool`;
    const setCount = (sel_, n) => $$(sel_).forEach((el) => { el.textContent = n > 99 ? '99+' : n; el.hidden = n === 0; });
    setCount('[data-count="orders"]', counts.orders); setCount('[data-count="unread"]', counts.unread);
    const bell = $('.notification-button'); if (bell) { const b = bell.querySelector('.bell-count'); b.textContent = counts.notifications > 9 ? '9+' : counts.notifications; b.hidden = counts.notifications === 0; bell.setAttribute('aria-label', counts.notifications ? `Notifications, ${counts.notifications} unread` : 'Notifications'); }
    const loc = $('#location-label'); if (loc) loc.textContent = S.location.short;
    $$('[data-mini-name]').forEach((n) => (n.textContent = me.name)); $$('[data-mini-sub]').forEach((n) => (n.textContent = `Member · ${String(me.location || '').split(',')[0] || S.location.short}`));
    $$('[data-mini-avatar]').forEach((n) => { n.innerHTML = me.avatar ? '' : esc(U.initials(me.name)); n.style.backgroundImage = me.avatar ? `url('${me.avatar}')` : ''; n.style.backgroundSize = 'cover'; });
    const m = D.mode(); document.body.dataset.mode = m;
    $$('[data-guest-only]').forEach((n) => (n.hidden = m !== 'guest')); $$('[data-member-only]').forEach((n) => (n.hidden = m === 'guest'));
    const bar = $('#mode-banner');
    if (bar) {
      const authPage = document.body.classList.contains('auth-mode'); let html = '';
      if (m === 'guest' && !BP.hasServer() && !U.read('bp:guestBannerHidden')) html = `<span data-icon="info"></span><span><strong>You are browsing sample pools.</strong> Log in or create an account to join a pool, post a request and keep your activity saved.</span><span class="banner-actions"><button class="icon-btn" type="button" data-action="hide-guest-banner" aria-label="Dismiss notice"><span data-icon="x"></span></button></span>`;
      else if (m === 'demo') html = `<span data-icon="info"></span><span><strong>Demo mode.</strong> Wanna exit? <a class="banner-link" href="#login">Login</a></span>`;
      if (bar.dataset.html !== html) { bar.dataset.html = html; bar.innerHTML = html; bar.querySelectorAll('[data-icon]').forEach((n) => (n.innerHTML = U.icon(n.dataset.icon))); }
      bar.hidden = !html || authPage; bar.dataset.kind = m;
    }
  }
  BP.updateChrome = updateChrome;
  BP.on('change', () => updateChrome()); BP.on('location', () => updateChrome()); BP.on('session', () => updateChrome());

  /* ---------- drawer (mobile navigation) ---------- */
  function openDrawer() { $('#sidebar').classList.add('open'); $('#drawer-backdrop').classList.add('show'); const b = $('.mobile-menu'); b && b.setAttribute('aria-expanded', 'true'); document.body.classList.add('drawer-open'); const first = $('#sidebar a'); first && first.focus(); }
  function closeDrawer(silent) { const sb = $('#sidebar'); if (!sb) return; const was = sb.classList.contains('open'); sb.classList.remove('open'); $('#drawer-backdrop').classList.remove('show'); const b = $('.mobile-menu'); b && b.setAttribute('aria-expanded', 'false'); document.body.classList.remove('drawer-open'); if (was && !silent && b) b.focus(); }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !ui.modalOpen() && $('#sidebar').classList.contains('open')) closeDrawer(); });

  /* ---------- geolocation helper ---------- */
  BP.locate = () => new Promise((resolve, reject) => {
    if (!('geolocation' in navigator)) return reject({ code: 'unsupported', message: 'This browser cannot share your location. Search for an address instead.' });
    navigator.geolocation.getCurrentPosition((p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy }), (e) => {
      const msg = { 1: 'Location access is blocked. Allow it in your browser settings, or search for an address instead.', 2: 'Your location is unavailable right now. Check your device settings or search for an address instead.', 3: 'Finding your location took too long. Try again or search for an address instead.' }[e.code] || 'Your location could not be found. Search for an address instead.';
      reject({ code: e.code === 1 ? 'denied' : e.code === 3 ? 'timeout' : 'unavailable', message: msg });
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
  });

  /* ---------- shared modals ---------- */
  BP.openLocationModal = () => {
    let pending = null;
    ui.openModal({
      title: 'Choose your area',
      body: `<p class="modal-lead">Browse demand pools around the place you choose. Current area: <strong>${esc(S.location.label)}</strong>.</p>
        <div class="field geo-field"><label for="loc-input">Search for a city, area or address</label><div class="geo-input">${icon('search')}<input id="loc-input" type="search" placeholder="e.g. Clifton, Karachi" aria-describedby="loc-hint"><button class="btn btn-outline btn-small geo-go" type="button" id="loc-go">Search</button></div><ul class="geo-list" id="loc-list" role="listbox" hidden></ul><span class="field-help" id="loc-hint">${BP.geo.mode() === 'typeahead' ? 'Suggestions appear as you type.' : 'Press Search or Enter to see matching places.'}</span><span class="sr-only" id="loc-status" aria-live="polite"></span></div>
        <button class="btn btn-ghost-dark btn-small" type="button" id="loc-me">${icon('locate')} Use my current location</button><div class="form-message" id="loc-msg"></div>`,
      actions: `<button class="btn btn-outline" type="button" data-modal-close>Cancel</button><button class="btn btn-primary" type="button" id="loc-save" disabled>Update location</button>`,
      onOpen: (d) => {
        const msg = $('#loc-msg', d), save = $('#loc-save', d);
        const choose = (it) => { pending = it; save.disabled = false; ui.formMessage(msg, 'success', `Ready to switch to <strong>${esc(it.short || it.label)}</strong>.`); };
        const g = BP.geo.attach({ input: $('#loc-input', d), list: $('#loc-list', d), status: $('#loc-status', d), onSelect: choose });
        $('#loc-go', d).addEventListener('click', () => g.run());
        $('#loc-me', d).addEventListener('click', async (e) => {
          const b = e.currentTarget; ui.busy(b, true, 'Finding you…'); ui.formMessage(msg, '', '');
          try { const p = await BP.locate(); choose({ label: 'Current location', short: 'Near me', lat: p.lat, lng: p.lng }); } catch (er) { ui.formMessage(msg, 'error', esc(er.message)); } finally { ui.busy(b, false); }
        });
        save.addEventListener('click', () => { if (!pending) return; D.setLocation(pending); ui.closeModal(); ui.success(`Location set to <strong>${esc(pending.short || pending.label)}</strong>.`); if (['home', 'map'].includes(BP.parseRoute().name)) BP.rerender(); });
      }
    });
  };
  BP.openNotifications = () => {
    const list = sel.notifications(), unread = list.filter((n) => !S.notifRead.includes(n.id));
    ui.openModal({
      title: 'Notifications',
      body: list.length ? `<ul class="notification-list">${list.map((n) => `<li><a class="notification-item ${S.notifRead.includes(n.id) ? '' : 'unread'}" href="${n.href}" data-modal-close><i class="notification-icon">${icon(n.icon)}</i><span><strong>${esc(n.title)}</strong><small>${esc(n.detail)}</small></span></a></li>`).join('')}</ul>` : ui.emptyBlock({ icon: 'bell', title: 'You are all caught up', text: 'Pool milestones, deadlines and messages show up here. You can choose what appears in Settings.' }),
      actions: list.length ? `<button class="btn btn-outline btn-small" type="button" data-modal-close>Close</button><button class="btn btn-primary btn-small" type="button" id="mark-read" ${unread.length ? '' : 'disabled'}>Mark all as read</button>` : `<a class="btn btn-outline btn-small" href="#settings" data-modal-close>Notification settings</a>`,
      onOpen: (d) => { const b = $('#mark-read', d); b && b.addEventListener('click', () => { D.markNotifRead(list.map((n) => n.id)); ui.closeModal(); }); d.querySelectorAll('a.notification-item').forEach((a) => a.addEventListener('click', () => D.markNotifRead([...S.notifRead, ...[]]) )); }
    });
  };

  /* ---------- install prompt ---------- */
  let deferredInstall = null;
  window.addEventListener('beforeinstallprompt', (e) => { deferredInstall = e; $$('[data-install]').forEach((b) => (b.hidden = false)); BP.emit('installable'); });
  window.addEventListener('appinstalled', () => { deferredInstall = null; $$('[data-install]').forEach((b) => (b.hidden = true)); ui.success('BulkPool was added to your device.'); });
  BP.canInstall = () => !!deferredInstall;
  BP.install = async () => { if (!deferredInstall) return; deferredInstall.prompt(); await deferredInstall.userChoice; deferredInstall = null; $$('[data-install]').forEach((b) => (b.hidden = true)); };

  /* ---------- global actions and events ---------- */
  Object.assign(BP.actions, {
    menu: () => (document.getElementById('sidebar').classList.contains('open') ? closeDrawer() : openDrawer()),
    'close-drawer': () => closeDrawer(),
    'collapse-sidebar': () => { const on = document.body.classList.toggle('sidebar-collapsed'); U.write('bp:sidebarCollapsed', on); const b = $('[data-action="collapse-sidebar"]'); b && b.setAttribute('aria-pressed', on); b && b.setAttribute('aria-label', on ? 'Expand sidebar' : 'Collapse sidebar'); },
    location: () => BP.openLocationModal(),
    notifications: () => BP.openNotifications(),
    install: () => BP.install(),
    retry: () => BP.render({ keepScroll: true }),
    'hide-guest-banner': () => { U.write('bp:guestBannerHidden', true); updateChrome(); }
  });
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-action]'); if (!t) return;
    const fn = BP.actions[t.dataset.action]; if (fn) { if (t.tagName === 'A' && !t.getAttribute('href')) e.preventDefault(); fn(t, e); }
    const r = e.target.closest('button[data-route]'); void r;
  });
  document.addEventListener('click', (e) => { const b = e.target.closest('button[data-route]'); if (b) BP.go(b.dataset.route); const a = e.target.closest('#sidebar a, #drawer-backdrop'); if (a && document.body.classList.contains('drawer-open')) closeDrawer(true); });
  const setOnline = () => { const off = !navigator.onLine; const b = $('#offline-banner'); if (b) b.hidden = !off; document.body.classList.toggle('is-offline', off); };
  window.addEventListener('online', () => { setOnline(); ui.success('You are back online.'); }); window.addEventListener('offline', setOnline);
  BP.initChrome = () => {
    $$('[data-icon]').forEach((n) => (n.innerHTML = U.icon(n.dataset.icon)));
    $$('#sidebar [data-nav], .mobile-nav [data-nav]').forEach((a) => { const label = (a.dataset.label || a.textContent.replace(/\d+\s*$/, '')).trim(); a.dataset.label = label; a.title = label; });
    if (U.read('bp:sidebarCollapsed')) document.body.classList.add('sidebar-collapsed');
    const cb = $('[data-action="collapse-sidebar"]'); if (cb) { const on = document.body.classList.contains('sidebar-collapsed'); cb.setAttribute('aria-pressed', on); cb.setAttribute('aria-label', on ? 'Expand sidebar' : 'Collapse sidebar'); }
    $$('[data-protected]').forEach((a) => { if (!a.querySelector('.nav-lock')) a.insertAdjacentHTML('beforeend', '<i class="nav-lock" data-guest-only aria-hidden="true"></i><span class="sr-only" data-guest-only> (log in required)</span>'); });
    setOnline();
  };
})();
