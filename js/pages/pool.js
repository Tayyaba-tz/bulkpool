/* Orders, Order info and Participate pages. */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $, $$ } = U, S = BP.state, sel = BP.sel, D = BP.data;

  /* ================= Current orders ================= */
  const OF = { q: '', tab: 'all' };
  const TABS = [['all', 'All'], ['Gathering', 'Gathering'], ['MOQ reached', 'MOQ reached'], ['Action needed', 'Action needed']];
  const pad = (n) => String(n).padStart(2, '0');
  function ordersFiltered() {
    const q = OF.q.trim().toLowerCase();
    return sel.orders().filter((o) => (OF.tab === 'all' || o.state === OF.tab) && (!q || `${o.pool.name} ${o.ref} ${o.state} ${o.pool.owner}`.toLowerCase().includes(q)));
  }
  function ordersBody() {
    const all = sel.orders(), list = ordersFiltered();
    if (!all.length) return ui.emptyBlock({ icon: 'box', title: 'No orders yet', text: 'When you join a pool it appears here so you can follow it to MOQ.', actions: '<a class="btn btn-primary btn-small" href="#home">Find a pool</a><a class="btn btn-outline btn-small" href="#post">Post a request</a>' });
    if (!list.length) return ui.emptyBlock({ icon: 'search', title: 'No orders match', text: 'Try another search or switch tabs.', actions: '<button class="btn btn-outline btn-small" type="button" data-reset-orders>Clear search and filters</button>' });
    return `<div class="table-scroll"><table class="ot"><thead><tr><th scope="col">Product request</th><th scope="col">MOQ progress</th><th scope="col">Deadline</th><th scope="col">Status</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead><tbody>${list.map((o) => { const p = o.pool; return `<tr><td data-label="Product request"><a class="ot-product" href="#order?id=${encodeURIComponent(p.id)}">${ui.thumb(p)}<span><strong>${esc(p.name)}</strong><small>${esc(o.ref)} · You requested ${o.qty} unit${o.qty === 1 ? '' : 's'}</small></span></a></td><td data-label="MOQ progress">${ui.progress(p, `${U.pct(p.qty, p.goal)}%`)}</td><td data-label="Deadline">${esc(U.fmtDate(p.deadlineDate))}<small class="sub-line">${esc(U.daysLeftLabel(p.deadlineDate))}</small></td><td data-label="Status">${ui.pill(o.state, o.cls)}</td><td class="ot-actions"><a class="btn btn-outline btn-small" href="#order?id=${encodeURIComponent(p.id)}">Details</a>${o.canDelete ? `<button class="btn btn-danger-outline btn-small" type="button" data-delete="${esc(p.id)}">${icon('trash')} Delete order</button>` : ''}</td></tr>`; }).join('')}</tbody></table></div>${all.some((o) => o.canDelete) ? '<p class="table-note">You can delete an order while its pool has not reached MOQ. Once MOQ is reached the order is locked.</p>' : ''}`;
  }
  function ordersRender() {
    const o = sel.orders(), c = (s) => o.filter((x) => x.state === s).length;
    return `${ui.pageHead('PURCHASING TOGETHER', 'Current orders', 'Track your joined pools and the next step in each order.', `<a class="btn btn-primary" href="#map">${icon('map')} Explore demand</a>`)}
<div class="stat-trio"><article class="stat-card card"><i>${icon('box')}</i><div><strong>${pad(o.length)}</strong><span>Joined pools</span></div></article><article class="stat-card card"><i>${icon('trend')}</i><div><strong>${pad(c('MOQ reached'))}</strong><span>MOQ reached</span></div></article><article class="stat-card card"><i>${icon('clock')}</i><div><strong>${pad(c('Gathering') + c('Action needed'))}</strong><span>Gathering demand</span></div></article></div>
<section class="card orders-card"><div class="orders-toolbar"><div><h2>Order overview</h2><p>Updated just now</p></div><label class="search-box">${icon('search')}<input id="order-search" type="search" placeholder="Search orders…" aria-label="Search orders" value="${esc(OF.q)}"></label><div class="segmented" role="tablist" aria-label="Order status">${TABS.map(([k, l]) => `<button type="button" role="tab" class="${OF.tab === k ? 'active' : ''}" aria-selected="${OF.tab === k}" data-tab="${esc(k)}">${esc(l)}${k !== 'all' ? ` <span>${c(k)}</span>` : ''}</button>`).join('')}</div></div><div id="orders-body">${ordersBody()}</div></section>`;
  }
  function ordersMount(v) {
    const upd = () => { $('#orders-body', v).innerHTML = ordersBody(); };
    v.oninput = (e) => { if (e.target.id === 'order-search') { OF.q = e.target.value; upd(); } };
    v.onclick = async (e) => {
      const t = e.target.closest('[data-tab]'); if (t) { OF.tab = t.dataset.tab; $$('[data-tab]', v).forEach((b) => { const on = b === t; b.classList.toggle('active', on); b.setAttribute('aria-selected', on); }); upd(); return; }
      if (e.target.closest('[data-reset-orders]')) { OF.q = ''; OF.tab = 'all'; BP.rerender(); return; }
      const d = e.target.closest('[data-delete]'); if (!d) return;
      const p = sel.pool(d.dataset.delete), m = sel.membership(p.id); if (!p || !m) return;
      const ok = await ui.confirm({ title: 'Delete this order?', danger: true, confirmLabel: 'Delete order', body: `<p>This removes your <strong>${m.qty} unit${m.qty === 1 ? '' : 's'}</strong> from <strong>${esc(p.name)}</strong> and lowers the group total to <strong>${Math.max(0, p.qty - m.qty)} / ${p.goal}</strong>.</p><p>It is only possible because the pool has not reached its MOQ.</p>` });
      if (!ok) return;
      ui.busy(d, true, 'Deleting…');
      try { await D.leavePool(p.id); ui.success(`Order for <strong>${esc(p.name)}</strong> was deleted${BP.isLive() ? '' : ' from this browser’s sample data'}.`); BP.rerender(); }
      catch (er) { ui.busy(d, false); ui.error(ui.friendlyError(er)); }
    };
  }
  BP.registerPage('orders', { render: ordersRender, mount: ordersMount });

  /* ================= Order info ================= */
  function noPool(text) { return `${ui.pageHead('ORDER DETAILS', 'Pool not found', '')}${ui.errorBlock({ title: 'We could not find that pool', text, retry: false })}<p><a class="btn btn-outline" href="#home">Back to Overview</a></p>`; }
  function orderRender({ params }) {
    const id = params.get('id'), p = id && sel.pool(id); if (!p) return noPool(id ? 'It may have been removed.' : 'Open a pool from Overview, Orders or the map.');
    const s = sel.status(p), own = sel.isMine(p), m = sel.membership(p.id), price = sel.estPrice(p), pc = sel.pct(p), left = sel.remaining(p);
    const tiers = [...(p.tiers || [])].sort((a, b) => a.minQty - b.minQty), act = (tiers.filter((t) => t.minQty <= p.qty).pop()) || null;
    const listed = (p.participants || []).reduce((n, x) => n + x.qty, 0), mine = m ? m.qty : own ? Math.max(0, p.qty - listed) : 0, others = Math.max(0, p.qty - listed - mine), otherCount = Math.max(0, (p.members || 0) - (p.participants || []).length - (m || own ? 1 : 0));
    const joinBtn = own ? `<a class="btn btn-primary" href="#post?edit=${encodeURIComponent(p.id)}">${icon('edit')} Edit post</a><button class="btn btn-outline" type="button" data-delete-post="${esc(p.id)}">${icon('trash')} Delete post</button>` : `<a class="btn btn-primary" href="#participate?id=${encodeURIComponent(p.id)}">${m ? 'Update participation' : `${icon('plus')} Join this pool`}</a>`;
    return `${ui.pageHead('ORDER DETAILS', p.name, `Pool ${p.id.toUpperCase()} · Supplier MOQ ${p.goal} units`, `<a class="btn btn-outline" href="#orders">${icon('back')} Back to orders</a>${joinBtn}`)}
<div class="order-layout"><section class="card order-main"><div class="order-hero">${ui.thumb(p)}<div><h2>${esc(p.name)}</h2><p>${esc(p.subtitle || '')}</p><div class="order-tags">${ui.pill(s.label, s.cls)}<span class="loc-tag">${icon('pin')} ${esc(p.locationLabel || p.city)}</span>${p.link ? `<a class="loc-tag link" href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">${icon('globe')} Product link</a>` : ''}</div></div></div>${p.description ? `<p class="order-desc">${esc(p.description)}</p>` : ''}
<div class="stat-row"><div><span>Collective demand</span><strong>${p.qty} units</strong></div><div><span>Supplier MOQ</span><strong>${p.goal} units</strong></div><div><span>Bulk price est.</span><strong>${price != null ? U.money(price) + ' / unit' : 'Not provided'}</strong></div></div>
${tiers.length ? `<div class="tier-table"><h3>Price breaks</h3><table><thead><tr><th scope="col">From quantity</th><th scope="col">Unit price</th></tr></thead><tbody>${tiers.map((t) => `<tr class="${act && act.minQty === t.minQty ? 'active' : ''}"><td>${t.minQty}+ units</td><td>${U.money(t.unitPrice)}${act && act.minQty === t.minQty ? ' <em>current tier</em>' : ''}</td></tr>`).join('')}</tbody></table><small>Estimates entered by the organizer. Final prices come from the supplier.</small></div>` : ''}
<div class="progress-panel"><div class="progress-top"><span>Current pool progress</span><strong>${pc}% · ${left} unit${left === 1 ? '' : 's'} to MOQ</strong></div><div class="progress-track big" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pc}" aria-label="Pool progress"><div class="progress-fill ${pc >= 90 ? 'green-fill' : ''}" style="width:${pc}%"></div></div><div class="progress-foot">${left ? `${left} more unit${left === 1 ? '' : 's'} unlock the supplier quote` : 'MOQ reached. Members can review the next step.'} · ${esc(U.daysLeftLabel(p.deadlineDate))}</div></div>
${BP.isLive() && (m || own) && (p.attachments || []).length ? `<div class="attach-block"><h3>Reference files</h3><ul class="file-list">${p.attachments.map((a) => `<li><span class="file-thumb">${icon('file')}</span><span class="file-meta"><strong>${esc(a.name)}</strong><small>${U.fmtBytes(a.size)}</small></span><button type="button" class="btn btn-outline btn-small" data-download="${esc(String(a.id))}">Download</button>${own ? `<button type="button" class="icon-btn" data-remove-attachment="${esc(String(a.id))}" aria-label="Remove ${esc(a.name)}">${icon('trash')}</button>` : ''}</li>`).join('')}</ul></div>` : ''}
<div class="timeline-block"><h3>Pool activity</h3><p class="sub">What happens next</p><ol class="timeline">${sel.activity(p).map((a) => `<li class="${a.done ? 'done' : ''}"><i></i><div><strong>${esc(a.title)}</strong><small>${esc(a.detail)}${a.at ? ' · ' + esc(U.fmtDate(new Date(a.at).toISOString())) : ''}</small></div></li>`).join('')}</ol></div></section>
<aside class="order-side"><section class="card side-card"><div class="side-title">Pool organizer</div><div class="person-row">${ui.avatar(p.owner, '')}<div><strong>${esc(own ? 'You' : p.owner)}</strong><small>Community organizer</small></div>${own ? '<span class="owner-badge">Organizer</span>' : ''}</div>${own ? '' : `<button class="btn btn-outline full" type="button" data-message-organizer="${esc(p.id)}">${icon('chat')} Message organizer</button>`}</section>
<section class="card side-card"><div class="side-title">Participants <span>${p.members || 0} member${p.members === 1 ? '' : 's'} · ${p.qty} units</span></div>${(p.participants || []).map((x) => `<div class="person-row compact">${ui.avatar(x.name, '')}<div><strong>${esc(x.name)}</strong><small>${x.qty} units requested</small></div></div>`).join('')}${m || own ? `<div class="person-row compact">${ui.avatar(sel.me().name, sel.me().avatar)}<div><strong>You</strong><small>${own ? 'Seller · ' : ''}${mine} units requested</small></div></div>` : ''}${otherCount > 0 ? `<div class="person-row compact">${ui.avatar('+' + otherCount, '')}<div><strong>+${otherCount} more member${otherCount === 1 ? '' : 's'}</strong><small>${others} units requested</small></div></div>` : ''}${m || own ? `<a class="btn btn-outline btn-small full" href="#messages?chat=${encodeURIComponent('group:' + p.id)}" data-group="${esc(p.id)}">${icon('chat')} Open group chat</a>` : `<p class="muted-note">Join this pool to unlock the group chat.</p>`}</section>
<section class="card side-card note-card"><div class="side-title">What joining means</div><p>Joining adds your demand to the group total. It is not a payment and it does not buy anything. Members review the supplier quote together after MOQ.</p></section></aside></div>`;
  }
  function orderMount(v) {
    v.onclick = async (e) => {
      const poolId = new URLSearchParams(location.hash.split('?')[1] || '').get('id');
      const dl = e.target.closest('[data-download]');
      if (dl) {
        try { const link = await D.attachmentLink(poolId, dl.dataset.download); location.assign(link.url); }
        catch (er) { ui.error(ui.friendlyError(er)); }
        return;
      }
      const del = e.target.closest('[data-delete-post]');
      if (del) {
        const p = sel.pool(del.dataset.deletePost); if (!p) return;
        if (!(await ui.confirm({ title: 'Delete this post?', danger: true, confirmLabel: 'Delete post', body: `<p><strong>${esc(p.name)}</strong> will be removed for everyone, including orders from anyone who joined. This cannot be undone.</p>` }))) return;
        ui.busy(del, true, 'Deleting…');
        try { await D.deletePool(p.id); ui.success('Your post was deleted.'); BP.go('#home'); }
        catch (er) { ui.busy(del, false); ui.error(ui.friendlyError(er)); }
        return;
      }
      const rm = e.target.closest('[data-remove-attachment]');
      if (rm) {
        if (!(await ui.confirm({ title: 'Remove this file?', body: '<p>Pool members will no longer be able to download it.</p>', confirmLabel: 'Remove', danger: true }))) return;
        try { await D.removeAttachment(poolId, rm.dataset.removeAttachment); ui.success('The file was removed.'); BP.rerender(); }
        catch (er) { ui.error(ui.friendlyError(er)); }
        return;
      }
      const m = e.target.closest('[data-message-organizer]');
      if (m && D.mode() === 'guest') { BP.requireLogin('message', location.hash); return; }
      if (m) { const p = sel.pool(m.dataset.messageOrganizer); const id = D.organizerConversation(p); BP.go('#messages?chat=' + encodeURIComponent(id)); return; }
      const g = e.target.closest('[data-group]'); if (g) { const p = sel.pool(g.dataset.group); D.ensureGroup(p); }
    };
  }
  BP.registerPage('order', { render: orderRender, mount: orderMount });

  /* ================= Participate ================= */
  function partRender({ params }) {
    const id = params.get('id'), p = id && sel.pool(id); if (!p) return noPool('Choose a pool from Overview or the map first.');
    if (sel.isMine(p)) return `${ui.pageHead('JOIN A PRODUCT POOL', 'This is your own request', '')}${ui.notice('info', 'You posted this request, so you cannot join it as a participant. You can edit it or review its progress.')}<p class="inline-actions"><a class="btn btn-primary" href="#post?edit=${encodeURIComponent(p.id)}">Edit post</a><a class="btn btn-outline" href="#order?id=${encodeURIComponent(p.id)}">View pool</a></p>`;
    const m = sel.membership(p.id), s = sel.status(p);
    return `${ui.pageHead('JOIN A PRODUCT POOL', 'Participate with the seller', `Add your planned quantity to ${p.name}. The seller or organizer can coordinate with interested buyers.`, `<a class="btn btn-outline" href="#home">${icon('back')} Back to posts</a>`)}
<div class="participate-layout"><section class="card participate-card"><div class="participate-product">${ui.thumb(p)}<div><small class="eyebrow">SELLER / ORGANIZER · ${esc(p.owner)}</small><h2>${esc(p.name)}</h2><p>${esc(p.subtitle || '')}</p><div class="order-tags">${ui.pill(s.label, s.cls)}<span class="loc-tag">${icon('pin')} ${esc(p.locationLabel || p.city)}</span></div></div></div>
<div class="progress-panel compact" id="part-progress"></div>
<form id="part-form" novalidate><div class="field"><label for="qty">Your requested quantity <abbr title="required">*</abbr></label><input id="qty" name="qty" type="number" inputmode="numeric" min="1" max="100000" step="1" value="${m ? m.qty : Math.min(10, Math.max(1, p.goal - p.qty))}" required aria-describedby="qty-help"><span class="field-help" id="qty-help">${m ? 'You already joined with ' + m.qty + ' units. Changing this replaces your earlier quantity.' : 'Your demand is added to the group total. It is not a payment commitment.'}</span></div>
<div class="field"><label for="note">Note to seller / group <span class="optional">(optional)</span></label><textarea id="note" name="note" rows="4" maxlength="500" placeholder="Preferred colour, timeline, or a question">${esc(m ? m.note : '')}</textarea><span class="field-help"><span id="note-count">0</span> / 500</span></div>
<div class="field consent"><label class="check"><input id="consent" type="checkbox" required><span>I want to participate in this product pool and understand the organizer will see my request. <abbr title="required">*</abbr></span></label></div>
<div class="form-message" id="part-msg"></div><div class="form-actions"><button class="btn btn-primary" type="submit">${icon('users')} ${m ? 'Update participation' : 'Participate with seller'}</button></div></form></section>
<aside class="card side-card next-steps"><div class="side-title">What happens next?</div><ol><li><strong>Your quantity is added.</strong><span>The group total updates for everyone in the pool.</span></li><li><strong>A group chat opens.</strong><span>Find it under Product groups in Messages.</span></li><li><strong>Members review the quote.</strong><span>Only after MOQ is reached. Nothing is bought automatically.</span></li></ol><a class="text-link" href="#messages">Open product groups</a></aside></div>`;
  }
  function partMount(v, { params }) {
    const p = sel.pool(params.get('id')); if (!p || sel.isMine(p)) return;
    const form = $('#part-form', v); if (!form) return; const m = sel.membership(p.id);
    const q = $('#qty', v), note = $('#note', v), cons = $('#consent', v), msg = $('#part-msg', v);
    const paint = () => {
      const n = parseInt(q.value, 10), valid = Number.isInteger(n) && n > 0; const base = p.qty - (m ? m.qty : 0), total = base + (valid ? n : 0);
      const pc = U.pct(total, p.goal), left = Math.max(0, p.goal - total);
      $('#part-progress', v).innerHTML = `<div class="progress-top"><span>Current group demand</span><strong>${p.qty} / ${p.goal}</strong></div><div class="progress-track big" aria-hidden="true"><div class="progress-fill" style="width:${U.pct(p.qty, p.goal)}%"></div></div><div class="progress-foot">${valid ? `With your request: <strong>${total} / ${p.goal}</strong> (${pc}%) · ${left ? left + ' more units to MOQ' : 'MOQ reached'}` : `${sel.remaining(p)} more units to unlock bulk price`}</div>`;
      $('#note-count', v).textContent = note.value.length;
    };
    paint(); q.addEventListener('input', () => { ui.clearError(q); paint(); }); note.addEventListener('input', paint); cons.addEventListener('change', () => ui.clearError(cons));
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); ui.clearErrors(form); ui.formMessage(msg, '', '');
      const n = Number(q.value); let bad = false;
      if (!q.value.trim() || !Number.isInteger(n) || n < 1) { ui.setError(q, 'Enter a whole number of units, 1 or more.'); bad = true; } else if (n > 100000) { ui.setError(q, 'That quantity is too large. Enter 100,000 or fewer.'); bad = true; }
      if (!cons.checked) { ui.setError(cons, 'Please confirm to continue.'); bad = true; }
      if (bad) return ui.firstInvalid(form);
      const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, m ? 'Updating…' : 'Joining…');
      try { const r = await D.joinPool(p.id, n, note.value.trim()); ui.success(r.updated ? `Your request for <strong>${esc(p.name)}</strong> is now ${n} units.` : `You joined <strong>${esc(p.name)}</strong> with ${n} unit${n === 1 ? '' : 's'}${BP.isLive() ? '' : ' (sample data saved in this browser)'}.`); BP.go('#order?id=' + encodeURIComponent(p.id)); }
      catch (er) { ui.busy(btn, false); ui.formMessage(msg, 'error', ui.friendlyError(er)); }
    });
  }
  BP.registerPage('participate', { render: partRender, mount: partMount });
})();
