/* Screens for server features. Each section is added to an existing page after it renders,
   and only for a signed-in user on the live server. */
(function () {
  const BP = window.BP, D = BP.data, U = BP.u, ui = BP.ui, S = BP.state, { esc, $ } = U;
  const api = (method, path, body) => BP.api.request(method, path, body);
  const money = (n) => (n == null ? '–' : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 }));
  const fail = (er) => ui.error(ui.friendlyError(er));
  const card = (id, title, html) => `<section class="card setting-card feature-card" id="${id}"><h2>${esc(title)}</h2>${html}</section>`;
  const field = (id, label, type = 'text', extra = '') => `<div class="field"><label for="${id}">${label}</label><input id="${id}" type="${type}" ${extra}></div>`;
  const button = (action, text, kind = 'outline', data = '') => `<button type="button" class="btn btn-${kind} btn-small" data-f="${action}" ${data}>${text}</button>`;
  const box = (v, className) => { const d = document.createElement('div'); d.className = className || 'feature-stack'; (v.querySelector('.page') || v).appendChild(d); return d; };
  /* one click handler per section, so re-renders never stack listeners */
  const onClick = (el, handlers) => el.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-f]'); if (!b || !handlers[b.dataset.f]) return;
    e.preventDefault(); e.stopPropagation(); b.disabled = true;
    try { await handlers[b.dataset.f](b); } catch (er) { fail(er); }
    b.disabled = false;
  });
  const copy = async (text) => { try { await navigator.clipboard.writeText(text); ui.success('Link copied.'); } catch { window.prompt('Copy this link', text); } };

  /* ---------- order page: quotes, sharing, repeat, report, timeline ---------- */
  async function order(v, params) {
    const id = params.get('id'), p = BP.sel.pool(id); if (!p) return;
    const own = BP.sel.isMine(p), member = !!BP.sel.membership(id), root = box(v);
    const path = `/pools/${encodeURIComponent(id)}`;
    const [quotes, timeline, dupes] = await Promise.all([
      api('GET', `${path}/quotes`), api('GET', `${path}/timeline`),
      own ? api('GET', `/matching/duplicates/${encodeURIComponent(id)}`).catch(() => ({ items: [] })) : { items: [] }]);
    if (!root.isConnected) return;
    const table = quotes.items.length ? `<div class="feature-scroll"><table class="feature-table"><thead><tr><th>Supplier</th><th>Final price per unit</th><th>Buying alone</th><th>You save</th><th>Next price level</th><th>Valid until</th></tr></thead><tbody>${quotes.items.map((q) => `<tr><td>${esc(q.supplierName)}<small>MOQ ${q.moq}</small></td><td>${money(q.currentUnitPrice)}<small>incl. shipping and tax</small></td><td>${money(q.individualUnitPrice)}</td><td>${money(q.savingsPerUnit)}</td><td>${q.unitsToNextTier ? `${q.unitsToNextTier} more units` : '–'}</td><td>${esc(q.expiresAt || '–')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="form-sub">No supplier quotes yet.</p>';
    const addQuote = own ? `<details><summary>Add a supplier quote</summary><form id="quote-form" class="feature-grid">${field('q-name', 'Supplier', 'text', 'required minlength="2"')}${field('q-moq', 'Supplier MOQ', 'number', 'required min="1"')}${field('q-price', 'Unit price', 'number', 'required min="0.01" step="0.01"')}${field('q-from', 'Price applies from quantity', 'number', 'required min="1" value="1"')}${field('q-ship', 'Shipping (total)', 'number', 'min="0" step="0.01" value="0"')}${field('q-tax', 'Tax %', 'number', 'min="0" max="100" step="0.01" value="0"')}${field('q-alone', 'Price if bought alone', 'number', 'min="0.01" step="0.01"')}${field('q-exp', 'Valid until', 'date')}<button class="btn btn-primary btn-small" type="submit">Save quote</button></form></details>` : '';
    root.innerHTML = card('f-quotes', 'Quotes and price comparison', table + addQuote)
      + (own || member ? card('f-share', 'Invite others', `<p class="form-sub">People who join through your link are counted as your invites.</p><div class="feature-row">${button('copy', 'Copy link', 'primary')}${button('whatsapp', 'Share on WhatsApp')}</div>`) : '')
      + (own ? card('f-repeat', 'Order again', `${field('r-date', 'New deadline', 'date', `min="${new Date(Date.now() + 86400000).toISOString().slice(0, 10)}"`)}<div class="feature-row">${button('repeat', 'Repeat this request', 'primary')}<select id="r-days" aria-label="Repeat every"><option value="7">Every week</option><option value="14" selected>Every 2 weeks</option><option value="30">Every month</option></select>${button('recurring', 'Repeat automatically')}</div>`) : '')
      + (dupes.items.length ? card('f-dupes', 'Very similar pools: consider joining forces', dupes.items.map((d) => `<p><a href="#order?id=${esc(d.poolId)}">${esc(d.name)}</a> · ${d.qty}/${d.goal} units · ${d.score}% match</p>`).join('')) : '')
      + (!own ? card('f-report', 'Report this pool', `<div class="feature-row"><select id="rep-reason" aria-label="Reason"><option value="spam">Spam</option><option value="scam">Scam</option><option value="offensive">Offensive</option><option value="prohibited">Prohibited item</option><option value="other">Other</option></select><input id="rep-text" maxlength="1000" placeholder="Details (optional)" aria-label="Details">${button('report', 'Send report')}</div>`) : '');
    const events = v.querySelector('.timeline-block');
    if (events && timeline.items.length) events.innerHTML = `<h3>Pool activity</h3><ul class="feature-list">${timeline.items.map((t) => `<li>${esc(t.text)}${t.quantity ? ` (${t.quantity} units)` : ''}<small>${new Date(/Z|\+/.test(t.at) ? t.at : t.at + 'Z').toLocaleString()}</small></li>`).join('')}</ul>`;
    let link;
    const share = async () => link || (link = (await api('POST', `${path}/share`)).url);
    onClick(root, {
      copy: async () => copy(await share()),
      whatsapp: async () => { window.open(`https://wa.me/?text=${encodeURIComponent(`Join my BulkPool request "${p.name}": ${await share()}`)}`, '_blank', 'noopener'); },
      repeat: async () => { const d = $('#r-date', root).value; if (!d) return ui.error('Choose the new deadline.'); const made = await api('POST', `${path}/repeat`, { deadlineDate: d }); await D.refresh(); BP.go(`#order?id=${made.id}`); },
      recurring: async () => { await api('POST', `${path}/recurring`, { intervalDays: Number($('#r-days', root).value) }); ui.success('This request will repeat automatically.'); },
      report: async () => { await api('POST', '/reports', { poolId: Number(id), reason: $('#rep-reason', root).value, details: $('#rep-text', root).value }); ui.success('Thank you. A moderator will review it.'); }
    });
    const form = $('#quote-form', root);
    if (form) form.addEventListener('submit', async (e) => {
      e.preventDefault(); if (!form.reportValidity()) return;
      const n = (i) => Number($(i, form).value);
      try {
        await api('POST', `${path}/quotes`, { supplierName: $('#q-name', form).value.trim(), moq: n('#q-moq'), shipping: n('#q-ship'), taxPercent: n('#q-tax'), expiresAt: $('#q-exp', form).value || null, individualUnitPrice: n('#q-alone') || null, tiers: [{ minQty: n('#q-from'), unitPrice: n('#q-price') }] });
        ui.success('Quote saved.'); BP.rerender();
      } catch (er) { fail(er); }
    });
  }

  /* ---------- profile: savings, referrals, repeats, data export, moderation ---------- */
  async function profile(v) {
    const root = box(v);
    const [savings, code, invites, recurring, reports] = await Promise.all([
      api('GET', '/me/savings'), api('GET', '/me/referral'), api('GET', '/me/referrals'), api('GET', '/me/recurring'),
      api('GET', '/admin/reports').catch(() => null)]);
    if (!root.isConnected) return;
    root.innerHTML = card('f-savings', 'Your savings', `<div class="feature-row"><p><strong>${money(savings.realized)}</strong><small>saved on pools that reached MOQ</small></p><p><strong>${money(savings.potential)}</strong><small>possible on pools still gathering</small></p></div>`)
      + card('f-ref', 'Invite friends', `<p class="form-sub">${invites.invited} invited · ${invites.joined} joined a pool</p><div class="feature-row">${button('ref', 'Copy my invite link', 'primary')}</div>`)
      + (recurring.items.length ? card('f-rec', 'Automatic repeats', `<ul class="feature-list">${recurring.items.map((r) => `<li><a href="#order?id=${esc(r.poolId || r.sourcePoolId)}">Every ${r.intervalDays} days</a><small>next: ${esc(r.nextRunDate)}</small>${button('stop', 'Stop', 'outline', `data-id="${r.id}"`)}</li>`).join('')}</ul>`) : '')
      + card('f-data', 'Your data', `<p class="form-sub">Download everything BulkPool holds about you.</p><div class="feature-row">${button('export', 'Download my data')}</div>`)
      + (reports ? card('f-mod', 'Moderation', reports.items.length ? `<ul class="feature-list">${reports.items.map((r) => `<li>${esc(r.pool || 'Pool')}: ${esc(r.reason)} ${esc(r.details)}<small>${esc(r.status)}</small>${r.status === 'open' ? ['dismiss', 'hide_pool', 'suspend_user'].map((a) => button('decide', a.replace('_', ' '), 'outline', `data-id="${r.id}" data-action-name="${a}"`)).join('') : ''}</li>`).join('')}</ul>` : '<p class="form-sub">No reports.</p>') : '');
    onClick(root, {
      ref: () => copy(code.url),
      stop: async (b) => { await api('DELETE', `/recurring/${b.dataset.id}`); BP.rerender(); },
      decide: async (b) => { await api('POST', `/admin/reports/${b.dataset.id}`, { action: b.dataset.actionName }); BP.rerender(); },
      export: async () => {
        const url = URL.createObjectURL(new Blob([JSON.stringify(await api('GET', '/me/export'), null, 2)], { type: 'application/json' }));
        const a = Object.assign(document.createElement('a'), { href: url, download: 'bulkpool-my-data.json' }); a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    });
  }

  /* ---------- settings: delivery channels, browser push, favourite areas ---------- */
  const keyBytes = (text) => Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((text.length + 3) % 4)), (c) => c.charCodeAt(0));
  async function subscribePush() {
    if (!('serviceWorker' in navigator && 'PushManager' in window)) throw new Error('This browser does not support push notifications.');
    const { publicKey } = await api('GET', '/push/key');
    if (!publicKey) throw new Error('Push is not set up on the server yet.');
    if ((await Notification.requestPermission()) !== 'granted') throw new Error('Notifications are blocked in your browser.');
    const reg = await navigator.serviceWorker.ready;
    const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) }));
    const j = sub.toJSON(); await api('POST', '/push/subscriptions', { endpoint: j.endpoint, keys: j.keys });
  }
  async function settings(v) {
    const root = box(v, 'feature-stack settings-form');
    const [ch, areas] = await Promise.all([api('GET', '/me/notification-channels'), api('GET', '/me/areas')]);
    if (!root.isConnected) return;
    const toggle = (id, label, on) => `<label class="check"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> <span>${label}</span></label>`;
    const list = areas.items || areas;
    root.innerHTML = card('f-channels', 'Where to notify you', `${toggle('c-inapp', 'In the app', ch.inApp)}${toggle('c-email', 'Daily email summary', ch.email)}${toggle('c-push', 'Browser push', ch.push)}${toggle('c-telegram', 'Telegram', ch.telegram)}${field('c-chat', `Telegram chat ID${ch.telegramLinked ? ' (saved; leave empty to keep)' : ''}`, 'text', 'inputmode="numeric" maxlength="20"')}<div class="feature-row">${button('channels', 'Save channels', 'primary')}</div>`)
      + card('f-areas', 'Favourite areas', list.length ? `<ul class="feature-list">${list.map((a) => `<li>${esc(a.name)}${button('area', 'Remove', 'outline', `data-id="${a.id}"`)}</li>`).join('')}</ul>` : '<p class="form-sub">Save an area from the Demand map.</p>');
    onClick(root, {
      channels: async () => {
        const c = (i) => $(i, root).checked;
        if (c('#c-push')) await subscribePush();
        await api('PUT', '/me/notification-channels', { inApp: c('#c-inapp'), email: c('#c-email'), telegram: c('#c-telegram'), push: c('#c-push'), telegramChatId: $('#c-chat', root).value.trim() || null });
        ui.success('Notification channels saved.');
      },
      area: async (b) => { await api('DELETE', `/me/areas/${b.dataset.id}`); BP.rerender(); }
    });
  }

  /* ---------- map: save the visible area ---------- */
  function map(v) {
    const root = box(v);
    root.innerHTML = card('f-area', 'Save this map area', `<div class="feature-row"><input id="area-name" maxlength="80" placeholder="Name, e.g. Near campus" aria-label="Area name">${button('save', 'Save area', 'primary')}</div>`);
    onClick(root, {
      save: async () => {
        const name = $('#area-name', root).value.trim(), live = BP.maps.current && BP.maps.current();
        if (name.length < 2) return ui.error('Give the area a name.');
        if (!live) return ui.error('The map is not ready yet.');
        const b = live.getBounds();
        await api('POST', '/me/areas', { name, west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() });
        ui.success('Area saved. Manage it in Settings.');
      }
    });
  }

  /* ---------- sign-in links ---------- */
  function login(v) {
    const row = v.querySelector('.auth-row'); if (!row) return;
    const b = Object.assign(document.createElement('button'), { type: 'button', className: 'link-btn magic-btn', textContent: 'Email me a sign-in link' });
    row.after(b);
    b.onclick = async () => {
      const email = $('#a-email', v), msg = $('#auth-msg', v);
      if (!email.value.trim() || !email.checkValidity()) return ui.formMessage(msg, 'error', 'Enter your email address first.');
      try { await D.magicLink(email.value.trim()); ui.formMessage(msg, 'success', 'If that email has an account, a sign-in link is on its way.'); }
      catch (er) { ui.formMessage(msg, 'error', ui.friendlyError(er)); }
    };
  }
  BP.registerPage('magic', {
    render: () => '<div class="auth-page"><main class="auth-main"><div class="auth-card"><h1>Signing you in…</h1><div class="form-message" id="auth-msg"></div><p class="auth-switch"><a href="#login">Back to log in</a></p></div></main></div>',
    mount(v, { params }) {
      D.magicVerify(params.get('token') || '').then(() => BP.go('#home')).catch((er) => ui.formMessage($('#auth-msg', v), 'error', ui.friendlyError(er)));
    }
  });

  /* ---------- post page: server-scored similar requests ---------- */
  function post(v) {
    const name = $('#p-name', v), desc = $('#p-desc', v), cat = $('#p-cat', v), out = $('#similar', v);
    if (!name || !out) return;
    const ask = U.debounce(async () => {
      const text = `${name.value} ${desc ? desc.value : ''}`.trim().slice(0, 500); if (text.length < 3) return;
      const q = new URLSearchParams({ text }); if (cat && cat.value) q.set('category', cat.value);
      const res = await api('GET', `/matching/similar?${q}`).catch(() => null);
      if (res && out.isConnected && res.items.length) out.innerHTML = res.items.map((m) => `<a class="similar-row" href="#order?id=${esc(m.poolId)}"><span><strong>${esc(m.name)}</strong><small>${m.qty}/${m.goal} units · ${m.score}% match</small></span></a>`).join('') + '<p class="muted-note">Join one of these instead of posting a duplicate.</p>';
    }, 700);
    [name, desc, cat].forEach((el) => el && el.addEventListener('input', ask));
  }

  /* ---------- live pool progress on the open order ---------- */
  let poolSocket = null, poolTimer = null;
  function closePool() { clearInterval(poolTimer); if (poolSocket) { poolSocket.onmessage = null; poolSocket.close(); poolSocket = null; } }
  function watchPool(id) {
    closePool();
    const p = BP.sel.pool(id); if (!p || !BP.state.session) return;
    let seen = p.qty;
    const update = async () => {
      if (document.hidden || /INPUT|TEXTAREA|SELECT/.test(document.activeElement && document.activeElement.tagName)) return;
      const fresh = await api('GET', `/pools/${encodeURIComponent(id)}`).catch(() => null);
      if (fresh && fresh.qty !== seen) { seen = fresh.qty; await D.refresh(); BP.rerender(); }
    };
    const base = window.BP_CONFIG.apiBase.replace(/\/$/, '').replace(/^http/, 'ws');
    try { poolSocket = new WebSocket(`${base}/ws/pools/${encodeURIComponent(id)}?token=${encodeURIComponent(BP.state.session.token)}`); poolSocket.onmessage = update; } catch { /* polling below covers it */ }
    poolTimer = setInterval(update, 10000);
  }
  window.addEventListener('hashchange', () => { if (!location.hash.startsWith('#order?')) closePool(); });

  const extras = { order: (v, params) => { watchPool(params.get('id')); return order(v, params); }, profile, settings, map, post, login };
  Object.entries(extras).forEach(([name, add]) => {
    const page = BP.pages[name]; if (!page) return;
    const mount = page.mount;
    page.mount = function (v, ctx) {
      const out = mount && mount.call(this, v, ctx);
      if (name === 'login' ? window.BP_CONFIG.apiBase : BP.isLive()) Promise.resolve(add(v, ctx.params)).catch(fail);
      return out;
    };
  });

  /* Remember who invited this visitor: pool links carry a share token, signup links a code. */
  function openShare() {
    const m = location.hash.match(/^#(order|signup)\?.*?[?&]?ref=([\w-]+)/);
    if (m) U.write('bp.invite', m[1] === 'order' ? { shareToken: m[2] } : { code: m[2] });
  }
  async function claim() {
    const invite = U.read('bp.invite', null); if (!invite || !BP.isLive()) return;
    U.write('bp.invite', null); try { await api('POST', '/referrals/claim', invite); } catch { /* an old or own link */ }
  }
  window.addEventListener('hashchange', openShare); openShare();
  BP.on('session', claim); claim();
})();
