/* Post a request / Edit post. */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $, $$ } = U, S = BP.state, sel = BP.sel, D = BP.data, CFG = window.BP_CONFIG;
  const MOQ = [['ask', 'Not confirmed / ask seller'], ['1-9', '1 – 9 units'], ['10-49', '10 – 49 units'], ['50-99', '50 – 99 units'], ['100-249', '100 – 249 units'], ['250-499', '250 – 499 units'], ['500+', '500+ units']];
  const CATS = ['Electronics', 'Home & Living', 'Office', 'Packaging', 'Other'];
  const TRACK = ['Community updates', 'Supplier-provided updates', 'Organizer updates', 'Not decided yet'];
  const moqGoal = (r) => (r === 'ask' ? 100 : parseInt(r, 10));
  let st = null;
  const opts = (arr, val) => arr.map((o) => { const [v, l] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${v === val ? 'selected' : ''}>${esc(l)}</option>`; }).join('');
  const tierRow = (t = {}) => `<div class="tier-row"><div class="field"><label class="sr-only">Minimum quantity</label><input type="number" inputmode="numeric" min="1" step="1" class="tier-qty" placeholder="Units, e.g. 50" value="${t.minQty ?? ''}"></div><div class="field"><label class="sr-only">Unit price in dollars</label><div class="prefixed"><span aria-hidden="true">$</span><input type="number" inputmode="decimal" min="0" step="0.01" class="tier-price" placeholder="Unit price" value="${t.unitPrice ?? ''}"></div></div><button type="button" class="icon-btn" data-remove-tier aria-label="Remove price break">${icon('trash')}</button></div>`;

  function render({ params }) {
    const editId = params.get('edit'), p = editId ? sel.pool(editId) : null;
    if (editId && (!p || !sel.isMine(p))) return `${ui.pageHead('EDIT YOUR LISTING', 'Edit your request', '')}${ui.errorBlock({ title: 'You cannot edit this request', text: p ? 'Only the person who posted a request can edit it.' : 'That request was not found.', retry: false })}<p><a class="btn btn-outline" href="#home">Back to Overview</a></p>`;
    const listed = p ? (p.participants || []).reduce((n, x) => n + x.qty, 0) : 0;
    const myQty = p ? (sel.membership(p.id) || {}).qty ?? Math.max(1, p.qty - listed) : 10; // your units, not the pool total
    const v = p || { name: '', description: '', link: '', cat: 'Electronics', qty: 10, moqRange: 'ask', tiers: [], tracking: 'Community updates', deadlineDate: U.isoDate(U.addDays(14)) };
    const tiers = v.tiers && v.tiers.length ? v.tiers : [{}];
    return `${ui.pageHead(p ? 'EDIT YOUR LISTING' : 'ADD TO THE COLLECTIVE', p ? 'Edit your request' : 'Post a request', 'Tell the community what you need. Similar requests can build a bigger pool.', `<a class="text-link" href="#about">How pooling works</a>`)}
<div class="post-layout"><form class="card post-form" id="post-form" novalidate><h2>What are you looking for?</h2><p class="form-sub">Clear specifications help buyers and sellers align on a shared order. Fields marked <abbr title="required">*</abbr> are required.</p>
<div class="field"><label for="p-name">Product name <abbr title="required">*</abbr></label><input id="p-name" type="text" maxlength="100" required placeholder="e.g. Mechanical keyboard, model K8 Pro" value="${esc(v.name)}"></div>
<div class="field"><label for="p-desc">Description <abbr title="required">*</abbr></label><textarea id="p-desc" rows="4" maxlength="1000" required placeholder="Size, colour, material, certifications, delivery needs…">${esc(v.description)}</textarea><span class="field-help"><span id="desc-count">0</span> / 1000</span></div>
<div class="field-grid"><div class="field"><label for="p-link">Website / product link <span class="optional">(optional)</span></label><input id="p-link" type="url" placeholder="https://supplier.com/product" value="${esc(v.link)}"></div><div class="field"><label for="p-cat">Category</label><select id="p-cat">${opts(CATS, v.cat)}</select></div></div>
<div class="field-grid"><div class="field"><label for="p-qty">Quantity you need <abbr title="required">*</abbr></label><input id="p-qty" type="number" inputmode="numeric" min="1" max="100000" step="1" required value="${myQty}"></div><div class="field"><label for="p-moq">Supplier MOQ range</label><select id="p-moq" aria-describedby="moq-help">${opts(MOQ, v.moqRange)}</select><span class="field-help" id="moq-help">The pool’s MOQ target is the lower end of the range. If not confirmed, 100 units is used as a planning target.</span></div></div>
<fieldset class="field tiers"><legend>Supplier quantity-price breaks <span class="optional">(optional)</span></legend><div id="tier-rows">${tiers.map(tierRow).join('')}</div><button class="btn btn-outline btn-small" type="button" id="add-tier">${icon('plus')} Add price break</button><span class="field-help">Show how the unit price drops as quantity grows. Prices are in US dollars and are estimates.</span></fieldset>
<div class="field-grid"><div class="field geo-field"><label for="p-loc">Delivery location <abbr title="required">*</abbr></label><div class="geo-input">${icon('search')}<input id="p-loc" type="search" required placeholder="Search an area or address" value="${esc(p ? p.locationLabel || '' : '')}" aria-describedby="loc-help">${BP.geo.mode() === 'submit' ? '<button class="btn btn-small btn-outline geo-go" type="button" id="loc-go">Search</button>' : ''}</div><ul class="geo-list" id="p-loc-list" role="listbox" hidden></ul><span class="field-help" id="loc-help">Choose a suggestion or click the map to drop a pin.</span><span class="sr-only" id="p-loc-status" aria-live="polite"></span></div><div class="field"><label for="p-date">Target date <abbr title="required">*</abbr></label><input id="p-date" type="date" required min="${U.isoDate(new Date())}" max="${U.isoDate(U.addDays(365))}" value="${esc(v.deadlineDate)}"></div></div>
<div class="field location-picker"><div class="picker-map" id="picker" aria-label="Map to choose the delivery location"></div><p class="picker-summary" id="picker-summary" aria-live="polite"></p></div>
<div class="field"><label for="p-track">Tracking method</label><select id="p-track">${opts(TRACK, v.tracking)}</select></div>
<div class="field"><span class="label" id="files-label">Reference files <span class="optional">(optional)</span></span><div class="upload-zone" id="dropzone" tabindex="0" role="button" aria-labelledby="files-label" aria-describedby="files-help"><i>${icon('upload')}</i><div><strong>Choose images, video or documents</strong><small id="files-help">JPG, PNG, MP4, PDF, DOCX · up to ${CFG.maxUploadMB} MB each · max 8 files</small></div><span class="btn btn-small btn-outline" aria-hidden="true">Browse</span></div><input id="files" type="file" multiple hidden accept="${CFG.allowedUploadExt.map((e) => '.' + e).join(',')}"><ul class="file-list" id="file-list"></ul><p class="field-help" id="storage-usage" hidden></p>${p && p.attachments && p.attachments.length ? `<p class="field-help">Previously attached: ${p.attachments.map((a) => esc(a.name)).join(', ')}. Adding new files here replaces them.</p>` : ''}${BP.isLive() ? '' : '<p class="field-help">Files stay on this device. Uploading them needs the server connection.</p>'}</div>
<div class="form-message" id="post-msg"></div>
<div class="form-footer"><p>Community listing only. No purchase is made by posting.</p><div class="form-actions"><button class="btn btn-outline" type="button" id="cancel-post">Cancel</button><button class="btn btn-primary" type="submit">${p ? `${icon('check')} Save changes` : `Post request ${icon('plus')}`}</button></div></div></form>
<aside class="post-side"><section class="card side-card"><div class="side-title">Similar requests</div><div id="similar"><p class="muted-note">Start typing a product name to see similar requests you could join instead.</p></div></section><section class="card tip-card"><span>01</span><h3>Make the specs clear</h3><p>Model, size, finish and delivery timing help others recognise the same need.</p></section><section class="card tip-card"><span>02</span><h3>MOQ is a range</h3><p>Suppliers change MOQ. Use a band and add price breaks if you have them.</p></section><section class="card tip-card dark"><h3>Your request, your choice</h3><p>You can edit or step back before any order. Nothing is bought automatically.</p></section></aside></div>`;
  }

  function mount(v, { params }) {
    const editId = params.get('edit'), p = editId ? sel.pool(editId) : null; if (editId && (!p || !sel.isMine(p))) return;
    const form = $('#post-form', v); if (!form) return;
    st = { files: [], urls: [], dirty: false, loc: p && p.lat != null ? { label: p.locationLabel, lat: p.lat, lng: p.lng } : null, map: null };
    const f = { name: $('#p-name', v), desc: $('#p-desc', v), link: $('#p-link', v), cat: $('#p-cat', v), qty: $('#p-qty', v), moq: $('#p-moq', v), loc: $('#p-loc', v), date: $('#p-date', v), track: $('#p-track', v) };
    const msg = $('#post-msg', v), summary = $('#picker-summary', v);
    const markDirty = () => { st.dirty = true; window.onbeforeunload = () => ''; };
    const paintSummary = () => { summary.innerHTML = st.loc ? `${icon('pin')} <strong>${esc(st.loc.label)}</strong><small>${st.loc.lat.toFixed(4)}, ${st.loc.lng.toFixed(4)}</small>` : 'No location chosen yet. Search above or click the map.'; };
    paintSummary();
    BP.maps.picker($('#picker', v), { center: S.location, point: st.loc, onPick: async (pt) => {
      markDirty(); ui.clearError(f.loc); st.loc = { label: `Pinned location (${pt.lat.toFixed(4)}, ${pt.lng.toFixed(4)})`, lat: pt.lat, lng: pt.lng }; paintSummary(); f.loc.value = st.loc.label;
      const label = await BP.geo.reverse(pt.lat, pt.lng); if (label && st.loc && st.loc.lat === pt.lat) { st.loc.label = label; f.loc.value = label; paintSummary(); }
    } }).then((m) => { st.map = m; }).catch(() => { st.map = null; });
    const g = BP.geo.attach({ input: f.loc, list: $('#p-loc-list', v), status: $('#p-loc-status', v), onSelect: (it) => { markDirty(); ui.clearError(f.loc); st.loc = { label: it.label, lat: it.lat, lng: it.lng }; paintSummary(); if (st.map) st.map.setPoint(it.lat, it.lng, 14); } });
    const go = $('#loc-go', v); if (go) go.onclick = () => g.run();
    f.loc.addEventListener('input', () => { if (st.loc && f.loc.value !== st.loc.label) { st.loc = null; paintSummary(); } });

    const count = () => { $('#desc-count', v).textContent = f.desc.value.length; }; count();
    const showSimilar = U.debounce(() => {
      const box = $('#similar', v); if (!box || !f.name.isConnected) return; const list = sel.similar({ name: f.name.value, description: f.desc.value, cat: f.cat.value }, editId);
      if (!f.name.value.trim() && !f.desc.value.trim()) { box.innerHTML = '<p class="muted-note">Start typing a product name to see similar requests you could join instead.</p>'; return; }
      box.innerHTML = list.length ? list.map((q) => `<a class="similar-row" href="#order?id=${encodeURIComponent(q.id)}">${ui.thumb(q)}<span><strong>${esc(q.name)}</strong><small>${q.qty}/${q.goal} units · ${esc(q.locationLabel || q.city)}</small></span></a>`).join('') + '<p class="muted-note">Joining an existing pool can reach MOQ sooner.</p>' : '<p class="muted-note">No similar requests yet. Yours could start the pool.</p>';
    }, 250);
    form.addEventListener('input', (e) => { markDirty(); if (e.target.matches('[aria-invalid]')) ui.clearError(e.target); if (e.target === f.desc) count(); if (e.target === f.name || e.target === f.desc) showSimilar(); });
    f.cat.addEventListener('change', showSimilar); showSimilar();

    /* price breaks */
    $('#add-tier', v).onclick = () => { const rows = $$('.tier-row', v); if (rows.length >= 6) return ui.toast('You can add up to 6 price breaks.'); $('#tier-rows', v).insertAdjacentHTML('beforeend', tierRow()); markDirty(); $$('.tier-qty', v).pop().focus(); };
    $('#tier-rows', v).addEventListener('click', (e) => { const b = e.target.closest('[data-remove-tier]'); if (!b) return; const rows = $$('.tier-row', v); if (rows.length === 1) { rows[0].querySelectorAll('input').forEach((i) => { i.value = ''; ui.clearError(i); }); } else b.closest('.tier-row').remove(); markDirty(); });

    /* files */
    D.storageUsage().then((u) => { const el = $('#storage-usage', v); if (u && el) { el.textContent = `Storage used: ${U.fmtBytes(u.used)} of ${U.fmtBytes(u.limit)}`; el.hidden = false; } }).catch(() => {});
    const list = $('#file-list', v), input = $('#files', v), zone = $('#dropzone', v);
    const paintFiles = () => {
      st.urls.forEach((u) => URL.revokeObjectURL(u)); st.urls = [];
      list.innerHTML = st.files.map((file, i) => { const img = file.type.startsWith('image/'); let thumb = icon(file.type.startsWith('video/') ? 'video' : 'file'); if (img) { const u = URL.createObjectURL(file); st.urls.push(u); thumb = `<img src="${u}" alt="">`; } return `<li><span class="file-thumb">${thumb}</span><span class="file-meta"><strong>${esc(file.name)}</strong><small>${U.fmtBytes(file.size)}</small></span><button type="button" class="icon-btn" data-remove-file="${i}" aria-label="Remove ${esc(file.name)}">${icon('x')}</button></li>`; }).join('');
    };
    const addFiles = (fl) => {
      const errs = [];
      [...fl].forEach((file) => {
        const ext = U.fileExt(file.name);
        if (!CFG.allowedUploadExt.includes(ext)) errs.push(`${file.name}: this file type is not supported.`);
        else if (file.size > CFG.maxUploadMB * 1048576) errs.push(`${file.name}: larger than ${CFG.maxUploadMB} MB.`);
        else if (st.files.length >= 8) errs.push('You can attach up to 8 files.');
        else if (!st.files.some((x) => x.name === file.name && x.size === file.size)) st.files.push(file);
      });
      paintFiles(); markDirty(); input.value = '';
      ui.formMessage(msg, errs.length ? 'error' : '', errs.map(esc).join('<br>'));
    };
    zone.onclick = () => input.click(); zone.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } };
    input.onchange = () => addFiles(input.files);
    ['dragenter', 'dragover'].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add('drag'); })); ['dragleave', 'drop'].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove('drag'); }));
    zone.addEventListener('drop', (e) => addFiles(e.dataTransfer.files));
    list.onclick = (e) => { const b = e.target.closest('[data-remove-file]'); if (b) { st.files.splice(Number(b.dataset.removeFile), 1); paintFiles(); markDirty(); } };

    $('#cancel-post', v).onclick = async () => { if (st.dirty && !(await ui.confirm({ title: 'Discard your changes?', body: '<p>What you entered on this form will be lost.</p>', confirmLabel: 'Discard', danger: true, cancelLabel: 'Keep editing' }))) return; st.dirty = false; window.onbeforeunload = null; BP.go(p ? '#order?id=' + encodeURIComponent(p.id) : '#home'); };

    form.addEventListener('submit', async (e) => {
      e.preventDefault(); ui.clearErrors(form); ui.formMessage(msg, '', '');
      let bad = false; const err = (el, m) => { ui.setError(el, m); bad = true; };
      const name = f.name.value.trim(), desc = f.desc.value.trim(), qty = Number(f.qty.value);
      if (name.length < 3) err(f.name, 'Enter a product name of at least 3 characters.');
      else if (!/[\p{L}\p{N}]/u.test(name)) err(f.name, 'The product name needs letters or numbers.');
      if (desc.length < 10) err(f.desc, 'Add a short description of at least 10 characters.');
      if (f.link.value.trim().length > 500) err(f.link, 'The link must be 500 characters or fewer.');
      else if (f.link.value.trim()) { try { const u = new URL(f.link.value.trim()); if (!['http:', 'https:'].includes(u.protocol)) throw 0; } catch { err(f.link, 'Enter a full link that starts with http:// or https://'); } }
      if (!f.qty.value || !Number.isInteger(qty) || qty < 1) err(f.qty, 'Enter a whole number of units, 1 or more.'); else if (qty > 100000) err(f.qty, 'Enter 100,000 units or fewer.');
      if (!st.loc) err(f.loc, 'Choose a delivery location from the suggestions or drop a pin on the map.');
      if (!f.date.value) err(f.date, 'Choose a target date.'); else if (f.date.value < U.isoDate(new Date())) err(f.date, 'The target date cannot be in the past.'); else if (f.date.value > U.isoDate(U.addDays(365))) err(f.date, 'Choose a date within the next year.');
      const tiers = []; const rows = $$('.tier-row', v);
      rows.forEach((r) => { const q = r.querySelector('.tier-qty'), pr = r.querySelector('.tier-price'); if (!q.value && !pr.value) return; const qn = Number(q.value), pn = Number(pr.value); let ok = true;
        if (!q.value || !Number.isInteger(qn) || qn < 1 || qn > 100000) { err(q, 'Whole units, 1 to 100,000.'); ok = false; } if (!pr.value || !(pn > 0) || pn > 1000000) { err(pr, 'Enter a price above 0, up to 1,000,000.'); ok = false; } if (ok) tiers.push({ minQty: qn, unitPrice: pn }); });
      tiers.sort((a, b) => a.minQty - b.minQty);
      for (let i = 1; i < tiers.length; i++) { if (tiers[i].minQty === tiers[i - 1].minQty) { err($$('.tier-qty', v)[0], 'Each price break needs a different quantity.'); break; } if (tiers[i].unitPrice > tiers[i - 1].unitPrice) { err($$('.tier-price', v)[0], 'Unit price should not rise as quantity grows.'); break; } }
      if (bad) { ui.formMessage(msg, 'error', 'Please fix the highlighted fields.'); return ui.firstInvalid(form); }
      const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, p ? 'Saving…' : 'Posting…');
      try {
        let thumb = ''; const img = st.files.find((x) => x.type.startsWith('image/')); if (img) thumb = await makeThumb(img);
        const saved = await D.savePool({ name, description: desc, link: f.link.value.trim(), cat: f.cat.value, qty, moqRange: f.moq.value, goal: moqGoal(f.moq.value), tiers, locationLabel: st.loc.label, city: BP.geo.cityOf(st.loc.label) || (p && p.locationLabel === st.loc.label && p.city) || String(st.loc.label).split(',')[0].trim(), lat: st.loc.lat, lng: st.loc.lng, deadlineDate: f.date.value, tracking: f.track.value, files: st.files, thumb }, editId);
        st.dirty = false; window.onbeforeunload = null; ui.success(p ? 'Your changes were saved.' : `Your request was posted${BP.isLive() ? '' : ' (sample data saved in this browser)'}.`);
        BP.go(saved ? '#order?id=' + encodeURIComponent(saved.id) : '#home');
      } catch (er) { ui.busy(btn, false); ui.formMessage(msg, 'error', ui.friendlyError(er)); }
    });
  }
  function makeThumb(file) {
    return new Promise((res) => { const u = URL.createObjectURL(file), im = new Image(); im.onload = () => { const s = 112, c = document.createElement('canvas'); c.width = c.height = s; const x = c.getContext('2d'), k = Math.max(s / im.width, s / im.height), w = im.width * k, h = im.height * k; x.drawImage(im, (s - w) / 2, (s - h) / 2, w, h); URL.revokeObjectURL(u); res(c.toDataURL('image/jpeg', 0.7)); }; im.onerror = () => { URL.revokeObjectURL(u); res(''); }; im.src = u; });
  }
  BP.registerPage('post', { render, mount, destroy() { if (st) { st.urls.forEach((u) => URL.revokeObjectURL(u)); if (st.map) st.map.remove(); } window.onbeforeunload = null; st = null; } });
})();
