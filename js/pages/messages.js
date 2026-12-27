(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $, $$ } = U, S = BP.state, sel = BP.sel, D = BP.data;
  const MS = { filter: 'all', q: '', active: null, open: false, archived: false, drafts: {} };
  let root = null;
  const meta = (id) => S.convMeta[id] || {};
  const direct = () => S.conversations.filter((c) => c.kind !== 'group' && !meta(c.id).deleted && (MS.archived ? true : !meta(c.id).archived));
  const groups = () => S.conversations.filter((c) => c.kind === 'group' && !meta(c.id).deleted && !meta(c.id).archived && sel.pool(c.poolId) && (sel.membership(c.poolId) || sel.isMine(sel.pool(c.poolId))));
  const listFiltered = () => {
    const q = MS.q.trim().toLowerCase();
    return direct().filter((c) => (MS.filter === 'all' || (MS.filter === 'buyers' && c.role === 'buyer') || (MS.filter === 'sellers' && c.role === 'seller')) && (!q || `${c.name} ${c.sub} ${(sel.lastMessage(c.id) || {}).text || ''}`.toLowerCase().includes(q)))
      .sort((a, b) => ((sel.lastMessage(b.id) || {}).at || 0) - ((sel.lastMessage(a.id) || {}).at || 0));
  };
  const byId = (id) => S.conversations.find((c) => c.id === id);
  const dayLabel = (ms) => { const d = U.isoDate(ms), t = U.isoDate(new Date()); return d === t ? 'Today' : d === U.isoDate(Date.now() - 86400000) ? 'Yesterday' : new Date(ms).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }); };

  function render({ params }) {
    S.memberships.forEach((m) => { const p = sel.pool(m.poolId); if (p && !byId('group:' + p.id)) D.ensureGroup(p); });
    const want = params.get('chat'); MS.open = !!want;
    if (want) { if (!byId(want) && want.startsWith('group:')) { const p = sel.pool(want.slice(6)); if (p) D.ensureGroup(p); } if (byId(want)) MS.active = want; }
    if (!MS.active || !byId(MS.active) || meta(MS.active).deleted) MS.active = (listFiltered()[0] || direct()[0] || {}).id || null;
    return `${ui.pageHead('YOUR INBOX', 'Messages', 'Buyer and seller conversations, plus a group for each product pool.', `<button class="btn btn-primary" type="button" id="new-msg">${icon('plus')} New message</button>`)}
<div class="filter-bar"><span>Filter conversations</span><div class="chip-set" role="group" aria-label="Conversation filter">${[['all', 'All'], ['buyers', 'Buyers'], ['sellers', 'Sellers']].map(([k, l]) => `<button type="button" class="filter-chip ${MS.filter === k ? 'active' : ''}" data-filter="${k}" aria-pressed="${MS.filter === k}">${l}</button>`).join('')}</div></div>
<div class="msg-shell card ${MS.open ? 'has-chat' : ''}" id="msg-shell"><aside class="msg-list-col" aria-label="Conversations"><div class="msg-col-head"><h2>Conversations <span id="conv-count"></span></h2><button class="icon-btn" type="button" id="new-msg-2" aria-label="New message">${icon('plus')}</button></div><label class="search-box small">${icon('search')}<input id="msg-search" type="search" placeholder="Search messages" aria-label="Search messages" value="${esc(MS.q)}"></label><div id="conv-list" class="conv-list"></div><div class="group-head"><h3>Product groups</h3><span>Participants</span></div><div id="group-list" class="conv-list"></div><button type="button" class="link-btn" id="toggle-archived"></button></aside><section class="msg-chat" id="msg-chat" aria-label="Conversation"></section></div>`;
  }

  function convRow(c) {
    const last = sel.lastMessage(c.id), un = sel.unread(c.id), m = meta(c.id);
    return `<button type="button" class="conv-row ${c.id === MS.active ? 'active' : ''} ${un ? 'unread' : ''}" data-conv="${esc(c.id)}" ${c.id === MS.active ? 'aria-current="true"' : ''}>${ui.avatar(c.name, '', 'sm')}<span class="conv-main"><span class="conv-top"><strong>${esc(c.name)}</strong><time>${last ? esc(U.fmtTime(last.at)) : ''}</time></span><span class="conv-preview">${esc(last ? (last.mine ? 'You: ' : '') + last.text : c.preview || 'No messages yet')}</span><span class="conv-tags"><em class="role-tag">${c.role === 'seller' ? 'Seller' : c.role === 'support' ? 'Support' : 'Buyer'}</em>${m.muted ? `<em class="role-tag quiet">Muted</em>` : ''}${m.archived ? `<em class="role-tag quiet">Archived</em>` : ''}</span></span>${un ? `<i class="unread-dot" role="img" aria-label="${un} unread"></i>` : ''}</button>`;
  }
  function paintLists() {
    if (!root || !$('#conv-list', root)) return;
    const list = listFiltered(), g = groups();
    $('#conv-count', root).textContent = `(${list.length})`;
    $('#conv-list', root).innerHTML = list.length ? list.map(convRow).join('') : `<p class="muted-note pad">${MS.q || MS.filter !== 'all' ? 'No conversations match.' : 'No conversations yet. Start one with New message.'}</p>`;
    $('#group-list', root).innerHTML = g.length ? g.map((c) => { const p = sel.pool(c.poolId); return `<button type="button" class="group-row ${c.id === MS.active ? 'active' : ''}" data-conv="${esc(c.id)}"><span class="result-thumb ${p.art}">${esc(p.symbol)}</span><span><strong>${esc(p.name)}</strong><small>${p.qty} pooled units · group chat</small></span>${sel.unread(c.id) ? '<i class="unread-dot" role="img" aria-label="unread"></i>' : ''}</button>`; }).join('') : `<p class="muted-note pad">Join a pool to get its group chat.</p>`;
    const n = S.conversations.filter((c) => c.kind !== 'group' && meta(c.id).archived && !meta(c.id).deleted).length, b = $('#toggle-archived', root);
    b.hidden = !n && !MS.archived; b.textContent = MS.archived ? 'Hide archived conversations' : `Show archived (${n})`;
  }
  function bubbles(c) {
    const msgs = sel.messages(c.id); let lastDay = '';
    const body = msgs.map((m) => { const dl = dayLabel(m.at), head = dl !== lastDay ? `<div class="day-chip"><span>${esc(dl)}</span></div>` : ''; lastDay = dl;
      const st = m.mine ? (m.state === 'local' ? '<span class="msg-state warn">Saved on this device, not delivered</span>' : m.state === 'sending' ? '<span class="msg-state">Sending…</span>' : m.state === 'failed' ? `<span class="msg-state bad">Not sent <button type="button" class="link-btn" data-retry="${esc(m.id)}">Retry</button></span>` : '') : '';
      return `${head}<div class="bubble-row ${m.mine ? 'mine' : ''} ${m.system ? 'system' : ''}">${m.mine || m.system ? '' : ui.avatar(c.name, '', 'xs')}<div class="bubble"><p>${esc(m.text)}</p><time>${esc(new Date(m.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }))}</time>${st}</div></div>`; }).join('');
    return body || ui.emptyBlock({ icon: 'chat', title: 'No messages yet', text: 'Say hello to start the conversation.' });
  }
  /* New messages redraw the log only, so typing, focus and scroll position survive. */
  function paintLog() {
    const c = byId(MS.active), log = root && $('#chat-log', root); if (!c || !log) return;
    const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 60, top = log.scrollTop;
    log.innerHTML = bubbles(c); log.scrollTop = atEnd ? log.scrollHeight : top;
  }
  const watch = () => { if (BP.live) BP.live.watch(MS.active); };
  function paintChat(scroll = true) {
    if (!root || !$('#msg-chat', root)) return;
    const c = byId(MS.active), box = $('#msg-chat', root);
    if (!c) { box.innerHTML = ui.emptyBlock({ icon: 'chat', title: 'No conversation selected', text: 'Pick a conversation from the list or start a new one.', actions: '<button class="btn btn-primary btn-small" type="button" data-new>New message</button>' }); return; }
    const p = c.poolId && sel.pool(c.poolId), body = bubbles(c);
    box.innerHTML = `<header class="chat-head"><button class="icon-btn back-btn" type="button" id="chat-back" aria-label="Back to conversations">${icon('back')}</button>${ui.avatar(c.name, '', '')}<div><h2>${esc(c.name)}</h2><p>${esc(c.sub)}</p></div><button class="icon-btn" type="button" id="chat-options" aria-label="Conversation options" aria-haspopup="dialog">${icon('more')}</button></header>
${p ? `<div class="context-bar"><span>${c.kind === 'group' ? 'Product group' : 'Pool'}: <strong>${esc(p.name)}</strong></span><a href="#order?id=${encodeURIComponent(p.id)}">View pool ${icon('trend')}</a></div>` : ''}
<div class="chat-log" id="chat-log" role="log" aria-live="polite" aria-label="Messages with ${esc(c.name)}" tabindex="0">${body}</div>
<form class="composer" id="composer" novalidate><label class="sr-only" for="msg-input">Message ${esc(c.name)}</label><textarea id="msg-input" rows="1" maxlength="2000" placeholder="${c.kind === 'group' ? 'Message the group…' : `Message ${esc(c.name)}…`}">${esc(MS.drafts[c.id] || '')}</textarea><button class="btn btn-primary" type="submit" id="send-btn">${icon('send')} Send</button></form>${BP.isLive() ? '' : '<p class="composer-note">Sample data: messages are saved in this browser only and are not delivered to anyone.</p>'}`;
    if (scroll) { const l = $('#chat-log', root); l.scrollTop = l.scrollHeight; }
  }
  async function openConv(id) {
    MS.active = id; MS.open = true; $('#msg-shell', root).classList.add('has-chat');
    if (sel.unread(id)) await D.setConvMeta(id, { unread: 0 });
    paintLists(); paintChat(); BP.updateChrome(); watch();
    if (BP.isLive()) { try { await D.loadMessages(id); if (MS.active === id) paintChat(); } catch (e) { ui.error(ui.friendlyError(e)); } }
    const hash = '#messages?chat=' + encodeURIComponent(id); if (location.hash !== hash) history.replaceState(null, '', hash);
  }
  function newMessageModal() {
    const orgs = S.memberships.map((m) => sel.pool(m.poolId)).filter((p) => p && !sel.isMine(p) && !byId('org:' + p.id));
    const opts = direct().filter((c) => !meta(c.id).archived).map((c) => `<option value="c:${esc(c.id)}">${esc(c.name)} · ${esc(c.sub)}</option>`).join('') + orgs.map((p) => `<option value="o:${esc(p.id)}">Organizer of ${esc(p.name)} (${esc(p.owner)})</option>`).join('');
    ui.openModal({ title: 'Start a conversation', body: opts ? `<p class="modal-lead">Choose who to message.</p><div class="field"><label for="nm-sel">Conversation</label><select id="nm-sel">${opts}</select></div>` : ui.emptyBlock({ icon: 'chat', title: 'No one to message yet', text: 'Join a pool to message its organizer.' }), actions: `<button class="btn btn-outline" type="button" data-modal-close>Cancel</button>${opts ? '<button class="btn btn-primary" type="button" id="nm-go">Open conversation</button>' : ''}`,
      onOpen: (d) => { const go = $('#nm-go', d); if (go) go.onclick = () => { const v = $('#nm-sel', d).value; let id; if (v.startsWith('o:')) id = D.organizerConversation(sel.pool(v.slice(2))); else id = v.slice(2); ui.closeModal(); paintLists(); openConv(id); }; } });
  }
  function optionsModal() {
    const c = byId(MS.active); if (!c) return; const m = meta(c.id), p = c.poolId && sel.pool(c.poolId);
    ui.openModal({ title: 'Conversation options', body: `<p class="modal-lead">${esc(c.name)} · ${esc(c.sub)}</p><div class="option-list">${p ? `<a class="option" href="#order?id=${encodeURIComponent(p.id)}" data-modal-close>${icon('eye')} View pool</a>` : ''}${sel.unread(c.id) ? `<button class="option" type="button" data-o="read">${icon('check')} Mark as read</button>` : ''}<button class="option" type="button" data-o="mute">${icon('mute')} ${m.muted ? 'Unmute notifications' : 'Mute notifications'}</button><button class="option" type="button" data-o="archive">${icon('archive')} ${m.archived ? 'Unarchive' : 'Archive'} conversation</button><button class="option danger" type="button" data-o="delete">${icon('trash')} Delete conversation</button></div>${BP.isLive() ? '' : '<p class="field-help">Sample data: these changes apply to this browser only.</p>'}`,
      onOpen: (d) => d.addEventListener('click', async (e) => {
        const b = e.target.closest('[data-o]'); if (!b) return; const o = b.dataset.o;
        if (o === 'read') { await D.setConvMeta(c.id, { unread: 0 }); ui.closeModal(); }
        else if (o === 'mute') { await D.setConvMeta(c.id, { muted: !m.muted }); ui.closeModal(); ui.toast(m.muted ? 'Notifications unmuted.' : 'Conversation muted.'); }
        else if (o === 'archive') { await D.setConvMeta(c.id, { archived: !m.archived }); ui.closeModal(); ui.toast(m.archived ? 'Conversation restored.' : 'Conversation archived.'); }
        else if (o === 'delete') { ui.closeModal(); const ok = await ui.confirm({ title: 'Delete this conversation?', danger: true, confirmLabel: 'Delete', body: `<p>The conversation with <strong>${esc(c.name)}</strong> will be removed from your inbox.</p>` }); if (!ok) return; D.deleteConversation(c.id); MS.active = null; ui.toast('Conversation deleted.'); BP.go('#messages'); return; }
        MS.active = c.id; paintLists(); paintChat(false);
      }) });
  }
  function mount(v) {
    root = v;
    paintLists(); paintChat(); watch(); if (MS.active && sel.unread(MS.active)) D.setConvMeta(MS.active, { unread: 0 }).then(() => { paintLists(); BP.updateChrome(); });
    if (BP.isLive() && MS.active) D.loadMessages(MS.active).then(() => paintChat()).catch(() => {});
    const upd = U.debounce(paintLists, 120);
    v.oninput = (e) => { if (e.target.id === 'msg-search') { MS.q = e.target.value; upd(); } else if (e.target.id === 'msg-input') { MS.drafts[MS.active] = e.target.value; e.target.style.height = 'auto'; e.target.style.height = Math.min(e.target.scrollHeight, 140) + 'px'; } };
    v.onkeydown = (e) => { if (e.target.id === 'msg-input' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#composer', v).requestSubmit(); } };
    v.onsubmit = async (e) => {
      if (e.target.id !== 'composer') return; e.preventDefault(); const input = $('#msg-input', v), text = input.value.trim(), id = MS.active; if (!text) return input.focus();
      const btn = $('#send-btn', v); btn.disabled = true; MS.drafts[id] = '';
      try { await D.sendMessage(id, text); } catch (er) { if (er.code === 'validation') ui.error(esc(er.message)); else ui.error(ui.friendlyError(er)); }
      paintLists(); paintChat(); const i = $('#msg-input', v); if (i) i.focus();
    };
    v.onclick = async (e) => {
      const t = e.target;
      const conv = t.closest('[data-conv]'); if (conv) return openConv(conv.dataset.conv);
      const f = t.closest('[data-filter]'); if (f) { MS.filter = f.dataset.filter; $$('[data-filter]', v).forEach((b) => { b.classList.toggle('active', b === f); b.setAttribute('aria-pressed', b === f); }); return paintLists(); }
      if (t.closest('#new-msg,#new-msg-2,[data-new]')) return newMessageModal();
      if (t.closest('#chat-options')) return optionsModal();
      if (t.closest('#chat-back')) { MS.open = false; $('#msg-shell', v).classList.remove('has-chat'); history.replaceState(null, '', '#messages'); return; }
      if (t.closest('#toggle-archived')) { MS.archived = !MS.archived; return paintLists(); }
      const r = t.closest('[data-retry]'); if (r) { try { await D.retryMessage(MS.active, r.dataset.retry); } catch (er) { ui.error(ui.friendlyError(er)); } paintChat(false); }
    };
  }
  BP.registerPage('messages', { render, mount, destroy() { root = null; if (BP.live) BP.live.stop(); } });
  BP.on('chat', (id) => {
    if (!root || !root.isConnected || id !== MS.active) return;
    paintLog(); if (!document.hidden && sel.unread(id)) D.setConvMeta(id, { unread: 0 }).then(() => BP.updateChrome());
  });
  BP.on('change', () => { if (root && root.isConnected && BP.parseRoute().name === 'messages') { paintLists(); } });
})();
