/* My profile, Verification and Settings. */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $, $$ } = U, S = BP.state, sel = BP.sel, D = BP.data;

  /* ================= My profile ================= */
  function profileRender() {
    const me = sel.me(), imp = sel.impact(), orders = sel.orders(), mine = S.pools.filter(sel.isMine);
    const act = [...orders.map((o) => ({ href: `#order?id=${encodeURIComponent(o.poolId)}`, pool: o.pool, line: `${o.ref} · ${o.qty} units requested`, pill: [o.state, o.cls], at: o.joinedAt })), ...mine.map((p) => ({ href: `#order?id=${encodeURIComponent(p.id)}`, pool: p, line: `Your post · ${p.qty} of ${p.goal} units`, pill: [sel.status(p).label, sel.status(p).cls], at: p.createdAt }))].sort((a, b) => b.at - a.at).slice(0, 5);
    return `${ui.pageHead('YOUR ACCOUNT', 'My profile', 'Manage your details and the pools you’re part of.', `<a class="btn btn-outline" href="#settings">${icon('settings')} Settings</a><button class="btn btn-primary" type="submit" form="profile-form" id="save-profile" disabled>Save changes</button>`)}
<div class="profile-layout"><aside class="card profile-card"><div class="profile-photo" id="photo-box">${ui.avatar(me.name, me.avatar, 'xl')}</div><div class="photo-actions"><button class="btn btn-outline btn-small" type="button" id="change-photo">${icon('camera')} ${me.avatar ? 'Change photo' : 'Add photo'}</button>${me.avatar ? '<button class="btn btn-ghost-dark btn-small" type="button" id="remove-photo">Remove</button>' : ''}</div><input type="file" id="photo-file" accept="image/*" hidden><h2>${esc(me.name)}</h2><p class="profile-loc">${esc(me.location || '')}</p><div class="tag-stack">${ui.pill(me.emailVerified ? 'Email verified' : 'Email not verified', me.emailVerified ? 'green' : 'yellow')}${ui.pill(me.phoneVerified ? 'Phone verified' : 'Phone not verified', me.phoneVerified ? 'green' : 'yellow')}<span class="pill"><i class="dot"></i>Member since ${esc(me.memberSince || '2025')}</span></div><div class="mini-stats"><div><strong>${String(imp.joined).padStart(2, '0')}</strong><span>Pools joined</span></div><div><strong>${imp.yourUnits}</strong><span>Units grouped</span></div></div>${me.phoneVerified ? '' : `<a class="btn btn-outline full" href="#verify">${icon('shield')} Complete verification</a>`}<div class="account-actions"><button class="btn btn-outline full" type="button" id="logout-btn">${icon('logout')} ${D.mode() === 'demo' ? 'Exit demo' : 'Log out'}</button><button class="btn btn-danger-outline full" type="button" id="delete-account">${icon('trash')} Delete account</button><p class="field-help">Deleting your account removes your profile, posts and orders.</p></div></aside>
<div class="profile-main"><form class="card info-card" id="profile-form" novalidate><h2>Personal information</h2><p class="form-sub">Your details are visible only where you choose to share them.</p><div class="field-grid"><div class="field"><label for="f-name">Full name <abbr title="required">*</abbr></label><input id="f-name" type="text" autocomplete="name" maxlength="80" required value="${esc(me.name)}"></div><div class="field"><label for="f-email">Email address <abbr title="required">*</abbr></label><input id="f-email" type="email" autocomplete="email" required value="${esc(me.email)}"></div><div class="field"><label for="f-phone">Phone number</label><input id="f-phone" type="tel" autocomplete="tel" placeholder="+92 300 1234567" value="${esc(me.phone || '')}"></div><div class="field"><label for="f-loc">Location</label><input id="f-loc" type="text" autocomplete="address-level2" maxlength="80" value="${esc(me.location || '')}"></div></div><div class="field"><label for="f-bio">About you</label><textarea id="f-bio" rows="3" maxlength="200">${esc(me.bio || '')}</textarea><span class="field-help"><span id="bio-count">0</span> / 200</span></div><div class="form-message" id="profile-msg"></div></form>
<section class="card activity-card"><div class="widget-head"><div><h2>Your recent activity</h2><p class="form-sub">Participation in collective demand</p></div><a class="text-link" href="#orders">All orders</a></div>${act.length ? act.map((a) => `<a class="activity-row" href="${a.href}">${ui.thumb(a.pool)}<span><strong>${esc(a.pool.name)}</strong><small>${esc(a.line)}</small></span>${ui.pill(a.pill[0], a.pill[1])}</a>`).join('') : ui.emptyBlock({ icon: 'box', title: 'No activity yet', text: 'Join or post a pool and it will show here.', actions: '<a class="btn btn-primary btn-small" href="#home">Find a pool</a>' })}</section></div></div>`;
  }
  function profileMount(v) {
    const me = sel.me(), form = $('#profile-form', v), save = $('#save-profile', v), msg = $('#profile-msg', v);
    const F = { name: $('#f-name', v), email: $('#f-email', v), phone: $('#f-phone', v), loc: $('#f-loc', v), bio: $('#f-bio', v) };
    const snapshot = () => JSON.stringify([F.name.value.trim(), F.email.value.trim(), F.phone.value.trim(), F.loc.value.trim(), F.bio.value.trim()]), base = snapshot();
    const cnt = () => { $('#bio-count', v).textContent = F.bio.value.length; }; cnt();
    form.addEventListener('input', (e) => { ui.clearError(e.target); cnt(); const d = snapshot() !== base; save.disabled = !d; ui.formMessage(msg, d ? 'info' : '', d ? 'You have unsaved changes.' : ''); });
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); ui.clearErrors(form); let bad = false; const err = (el, m) => { ui.setError(el, m); bad = true; };
      if (F.name.value.trim().length < 2) err(F.name, 'Enter your full name.'); if (!U.validEmail(F.email.value)) err(F.email, 'Enter a valid email address, like name@example.com.');
      if (F.phone.value.trim() && !U.validPhone(F.phone.value)) err(F.phone, 'Enter a valid phone number with digits, spaces or a leading +.');
      if (bad) return ui.firstInvalid(form);
      ui.busy(save, true, 'Saving…');
      try { const emailChanged = F.email.value.trim() !== me.email, phoneChanged = F.phone.value.trim() !== (me.phone || ''); await D.saveProfile({ name: F.name.value.trim(), email: F.email.value.trim(), phone: F.phone.value.trim(), location: F.loc.value.trim(), bio: F.bio.value.trim(), ...(emailChanged ? { emailVerified: false } : {}), ...(phoneChanged ? { phoneVerified: false } : {}) }); ui.success(`Profile saved${BP.isLive() ? '' : ' in this browser'}.`); BP.rerender(); }
      catch (er) { ui.busy(save, false); save.disabled = false; ui.formMessage(msg, 'error', ui.friendlyError(er)); }
    });
    const file = $('#photo-file', v);
    $('#change-photo', v).onclick = () => file.click();
    const rm = $('#remove-photo', v); if (rm) rm.onclick = async () => { try { await D.saveProfile({ avatar: '' }); ui.toast('Photo removed.'); BP.rerender(); } catch (er) { ui.error(ui.friendlyError(er)); } };
    file.onchange = () => {
      const f = file.files[0]; if (!f) return; if (!f.type.startsWith('image/')) return ui.error('Choose an image file (JPG, PNG or WebP).'); if (f.size > 5 * 1048576) return ui.error('Choose a photo smaller than 5 MB.');
      const u = URL.createObjectURL(f), im = new Image();
      im.onload = async () => { const s = 192, c = document.createElement('canvas'); c.width = c.height = s; const x = c.getContext('2d'), k = Math.max(s / im.width, s / im.height); x.drawImage(im, (s - im.width * k) / 2, (s - im.height * k) / 2, im.width * k, im.height * k); URL.revokeObjectURL(u); try { await D.saveProfile({ avatar: c.toDataURL('image/jpeg', 0.8) }); ui.success(`Photo updated${BP.isLive() ? '' : ' on this device'}.`); BP.rerender(); } catch (er) { ui.error(ui.friendlyError(er)); } };
      im.onerror = () => { URL.revokeObjectURL(u); ui.error('That image could not be read. Try another one.'); }; im.src = u;
    };
    $('#logout-btn', v).onclick = async (e) => { ui.busy(e.currentTarget, true, 'Logging out…'); const was = D.mode(); await D.logout(); ui.toast(was === 'demo' ? 'You left the local demo.' : 'You have been logged out.'); BP.go('#home'); };
    $('#delete-account', v).onclick = () => {
      ui.openModal({ title: 'Delete your account?', size: 'narrow', body: `<p>This permanently removes your profile, your posted requests, your orders and your messages. It cannot be undone.</p><div class="field"><label for="del-confirm">Type <strong>DELETE</strong> to confirm</label><input id="del-confirm" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false"></div><div class="form-message" id="del-msg"></div>`, actions: `<button class="btn btn-outline" type="button" data-modal-close>Keep my account</button><button class="btn btn-danger" type="button" id="del-go" disabled>${icon('trash')} Delete account</button>`,
        onOpen: (d) => { const inp = $('#del-confirm', d), go = $('#del-go', d), m = $('#del-msg', d); inp.addEventListener('input', () => { go.disabled = inp.value.trim() !== 'DELETE'; });
          go.onclick = async () => { ui.busy(go, true, 'Deleting…'); try { await D.deleteAccount(); ui.closeModal(); ui.toast('Your account was deleted.'); BP.go('#login'); } catch (er) { ui.busy(go, false); go.disabled = false; ui.formMessage(m, 'error', ui.friendlyError(er) + (er.code === 'not_connected' ? ' Nothing was deleted.' : '')); } }; } });
    };
  }
  BP.registerPage('profile', { render: profileRender, mount: profileMount });

  /* ================= Verification ================= */
  let stream = null;
  const stopCam = () => { if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; } };
  function verifyRender() {
    const me = sel.me();
    return `${ui.pageHead('ACCOUNT SECURITY', 'Verification', 'Confirm your phone number and prepare an ID check.', `<a class="btn btn-outline" href="#profile">${icon('back')} Back to profile</a>`)}
${BP.isLive() ? '' : ui.notice('info', '<strong>Verification needs the server.</strong> Codes are sent by the BulkPool backend, which is not connected yet, so nothing can be sent or confirmed here.')}
<div class="verify-card card"><div class="verify-left"><p class="eyebrow">MEMBER CHECK</p><h2>Build a little more trust.</h2><p class="form-sub">Verified members are easier to pool with. Confirm a contact number now, and prepare an ID check for when review is available.</p>
<ul class="verify-status"><li class="${me.emailVerified ? 'ok' : ''}">${icon(me.emailVerified ? 'check' : 'clock')} Email ${me.emailVerified ? 'verified' : 'not verified'}</li><li class="${me.phoneVerified ? 'ok' : ''}">${icon(me.phoneVerified ? 'check' : 'clock')} Phone ${me.phoneVerified ? 'verified' : 'not verified'}</li><li>${icon('clock')} ID check not available yet</li></ul>
<form id="phone-form" novalidate><div class="field"><label for="v-phone">Phone number</label><input id="v-phone" type="tel" autocomplete="tel" inputmode="tel" placeholder="+92 300 1234567" value="${esc(me.phone || '')}" aria-describedby="v-phone-help"><span class="field-help" id="v-phone-help">Use a number you can receive messages on.</span></div><button class="btn btn-outline" type="submit" id="send-code">Send verification code</button></form>
<form id="code-form" novalidate><div class="field"><label for="v-code">One-time code</label><input id="v-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{4,6}" placeholder="4–6 digits"></div><button class="btn btn-primary" type="submit" id="confirm-code">Confirm number</button></form><div class="form-message" id="verify-msg"></div></div>
<div class="scan-panel"><div class="scan-frame" id="scan-frame"><video id="scan-video" playsinline muted hidden></video><canvas id="scan-canvas" hidden></canvas><div class="scan-idle" id="scan-idle">${icon('camera')}<span>Camera preview</span></div><i class="scan-line" id="scan-line" hidden></i></div><h3>ID card scan preview</h3><p id="scan-text">Start the camera and hold your ID card inside the frame. The preview stays on this device.</p><div class="scan-actions"><button class="btn btn-primary" type="button" id="scan-start">${icon('camera')} Start camera</button><button class="btn btn-outline" type="button" id="scan-capture" hidden>Capture preview</button><button class="btn btn-ghost" type="button" id="scan-stop" hidden>Stop</button></div><p class="scan-note">${icon('info')} Nothing is uploaded or reviewed yet. ID review will be available once the verification service is connected.</p></div></div>`;
  }
  function verifyMount(v) {
    const me = sel.me(), msg = $('#verify-msg', v), phone = $('#v-phone', v), code = $('#v-code', v);
    let cool = 0, timer = null; const sendBtn = $('#send-code', v);
    $('#phone-form', v).onsubmit = async (e) => {
      e.preventDefault(); ui.clearError(phone); if (!U.validPhone(phone.value)) { ui.setError(phone, 'Enter a valid phone number with digits, spaces or a leading +.'); return phone.focus(); }
      ui.busy(sendBtn, true, 'Sending…'); ui.formMessage(msg, '', '');
      try { await D.sendPhoneCode(phone.value.trim()); ui.formMessage(msg, 'success', `We sent a code to <strong>${esc(phone.value.trim())}</strong>. Enter it below.`); ui.busy(sendBtn, false); cool = 30; sendBtn.disabled = true; timer = setInterval(() => { cool--; sendBtn.textContent = cool > 0 ? `Resend in ${cool}s` : 'Resend code'; if (cool <= 0) { clearInterval(timer); sendBtn.disabled = false; } }, 1000); code.focus(); }
      catch (er) { ui.busy(sendBtn, false); ui.formMessage(msg, 'error', ui.friendlyError(er) + (er.code === 'not_connected' ? ' No code was sent.' : '')); }
    };
    $('#code-form', v).onsubmit = async (e) => {
      e.preventDefault(); ui.clearError(code); if (!/^\d{4,6}$/.test(code.value.trim())) { ui.setError(code, 'Enter the 4 to 6 digit code from your message.'); return code.focus(); }
      const b = $('#confirm-code', v); ui.busy(b, true, 'Checking…');
      try { await D.confirmPhone(code.value.trim()); ui.success('Phone number verified.'); BP.rerender(); }
      catch (er) { ui.busy(b, false); ui.formMessage(msg, 'error', ui.friendlyError(er) + (er.code === 'not_connected' ? ' Your number was not verified.' : '')); }
    };
    const video = $('#scan-video', v), canvas = $('#scan-canvas', v), idle = $('#scan-idle', v), line = $('#scan-line', v), text = $('#scan-text', v);
    const start = $('#scan-start', v), cap = $('#scan-capture', v), stop = $('#scan-stop', v);
    const reset = () => { stopCam(); video.hidden = true; canvas.hidden = true; idle.hidden = false; line.hidden = true; start.hidden = false; start.lastChild.textContent = ' Start camera'; cap.hidden = true; stop.hidden = true; };
    start.onclick = async () => {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return ui.error('This browser or connection cannot open the camera. Camera access needs HTTPS or localhost.');
      ui.busy(start, true, 'Opening camera…');
      try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false }); video.srcObject = stream; await video.play(); video.hidden = false; canvas.hidden = true; idle.hidden = true; line.hidden = false; ui.busy(start, false); start.hidden = true; cap.hidden = false; stop.hidden = false; text.textContent = 'Hold your ID card inside the frame, then capture a preview.'; }
      catch (er) { ui.busy(start, false); stopCam(); ui.error(er && er.name === 'NotAllowedError' ? 'Camera access was blocked. Allow it in your browser settings to try the preview.' : 'No camera could be opened on this device.'); }
    };
    cap.onclick = () => { canvas.width = video.videoWidth || 640; canvas.height = video.videoHeight || 400; canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height); canvas.hidden = false; video.hidden = true; line.hidden = true; stopCam(); cap.hidden = true; stop.hidden = true; start.hidden = false; start.lastChild.textContent = ' Scan again'; text.textContent = 'Preview captured on this device. It has not been uploaded or checked.'; };
    stop.onclick = () => { reset(); text.textContent = 'Camera stopped.'; };
    BP.registerPage.__verifyCleanup = () => { clearInterval(timer); stopCam(); };
    void me;
  }
  BP.registerPage('verify', { render: verifyRender, mount: verifyMount, destroy() { stopCam(); if (BP.registerPage.__verifyCleanup) BP.registerPage.__verifyCleanup(); } });

  /* ================= Settings ================= */
  function alertsCard() {
    const cats = ['Electronics', 'Home & Living', 'Office', 'Packaging', 'Other'];
    return `<form id="alert-form" class="settings-form password-form" novalidate><section class="card setting-card"><h2>Saved alerts</h2><p class="form-sub">Get notified when someone posts a matching pool. Fill in at least one field.</p><div class="field"><label for="al-key">Keyword</label><input id="al-key" maxlength="80" placeholder="e.g. lamp"></div><div class="field"><label for="al-cat">Category</label><select id="al-cat"><option value="">Any category</option>${cats.map((c) => `<option>${esc(c)}</option>`).join('')}</select></div><div class="field"><label for="al-city">City</label><input id="al-city" maxlength="100" placeholder="Any city"></div><div class="form-message" id="al-msg"></div><button class="btn btn-primary" type="submit">Save alert</button><ul class="file-list" id="alert-list" aria-label="Your saved alerts"></ul></section></form>`;
  }
  function alertsMount(v) {
    const form = $('#alert-form', v); if (!form) return;
    const list = $('#alert-list', form), msg = $('#al-msg', form);
    const fail = (er) => ui.formMessage(msg, 'error', ui.friendlyError(er));
    const paint = async () => {
      const rows = await D.alerts();
      list.innerHTML = rows.map((a) => { const text = [a.keyword && `“${a.keyword}”`, a.category, a.city].filter(Boolean).join(' · '); return `<li><span class="file-meta"><strong>${esc(text)}</strong></span><button type="button" class="icon-btn" data-alert="${a.id}" aria-label="Delete alert ${esc(text)}">${icon('trash')}</button></li>`; }).join('');
    };
    list.addEventListener('click', async (e) => { const b = e.target.closest('[data-alert]'); if (!b) return; try { await D.removeAlert(b.dataset.alert); await paint(); } catch (er) { fail(er); } });
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); ui.formMessage(msg, '', '');
      const alert = { keyword: $('#al-key', form).value.trim(), category: $('#al-cat', form).value, city: $('#al-city', form).value.trim() };
      if (!alert.keyword && !alert.category && !alert.city) return ui.formMessage(msg, 'error', 'Enter a keyword, category or city.');
      try { await D.addAlert(alert); form.reset(); await paint(); ui.formMessage(msg, 'success', 'Alert saved.'); } catch (er) { fail(er); }
    });
    paint().catch(fail);
  }
  function passwordCard() {
    const field = (id, label, auto) => `<div class="field"><label for="${id}">${label} <abbr title="required">*</abbr></label><input id="${id}" type="password" autocomplete="${auto}" maxlength="128" required></div>`;
    return `<form id="password-form" class="settings-form password-form" novalidate><section class="card setting-card"><h2>Password</h2><p class="form-sub">Changing it signs you out on your other devices.</p>${field('pw-current', 'Current password', 'current-password')}${field('pw-new', 'New password (at least 8 characters)', 'new-password')}${field('pw-again', 'Repeat the new password', 'new-password')}<div class="form-message" id="pw-msg"></div><button class="btn btn-primary" type="submit">Change password</button></section></form>`;
  }
  function passwordMount(v) {
    const form = $('#password-form', v); if (!form) return;
    const current = $('#pw-current', form), next = $('#pw-new', form), again = $('#pw-again', form), msg = $('#pw-msg', form);
    form.addEventListener('input', (e) => ui.clearError(e.target));
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); ui.clearErrors(form); ui.formMessage(msg, '', '');
      if (!current.value) ui.setError(current, 'Enter your current password.');
      else if (next.value.length < 8) ui.setError(next, 'Use at least 8 characters.');
      else if (again.value !== next.value) ui.setError(again, 'The passwords do not match.');
      else {
        const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, 'Saving…');
        try { await D.changePassword(current.value, next.value); form.reset(); ui.formMessage(msg, 'success', 'Your password was changed.'); }
        catch (er) { ui.formMessage(msg, 'error', ui.friendlyError(er)); }
        ui.busy(btn, false); return;
      }
      ui.firstInvalid(form);
    });
  }
  function settingsRender() {
    const s = S.settings;
    return `${ui.pageHead('PREFERENCES', 'Settings', 'Choose how your workspace behaves.')}
<form id="settings-form" class="settings-form" novalidate><section class="card setting-card"><h2>Notifications</h2><p class="form-sub">Choose which activity updates appear in your workspace.</p>${ui.switch('s-milestones', s.milestones, 'Pool milestone updates', 'When a shared pool gets close to its MOQ, reaches it, or nears its deadline.')}${ui.switch('s-buyers', s.buyerMessages, 'Messages from buyers', 'New buyer conversations and group activity.')}${ui.switch('s-sellers', s.sellerMessages, 'Messages from sellers', 'Supplier replies and seller updates.')}${BP.isLive() ? ui.switch('s-summaries', s.emailSummaries, 'Daily email summary', 'Unread pool updates and alert matches, sent to your verified email.') : ''}</section>
<section class="card setting-card"><h2>Post visibility</h2><p class="form-sub">Manage how your requests are shown to the community.</p>${ui.switch('s-public', s.publicPosts, 'Show my posts in community pools', 'Your listing is labelled as your own and can be edited by you.')}${BP.isLive() ? '' : '<div class="notice notice-info inline"><span class="notice-icon">' + icon('info') + '</span><div>Sample data: settings are stored in this browser only.</div></div>'}</section>
<section class="card setting-card" id="install-card" ${BP.canInstall() ? '' : 'hidden'}><h2>Install the app</h2><p class="form-sub">Add BulkPool to your home screen or desktop for quicker access.</p><button class="btn btn-outline" type="button" data-action="install">${icon('download')} Install BulkPool</button></section>
${BP.isLive() ? '' : `<section class="card setting-card"><h2>Sample data</h2><p class="form-sub">Reset pools, orders, messages and settings back to the original sample data.</p><button class="btn btn-danger-outline" type="button" id="reset-demo">Reset sample data</button></section>`}
<div class="settings-actions"><span class="dirty-flag" id="dirty-flag" hidden>${icon('info')} Unsaved changes</span><button class="btn btn-primary" type="submit" id="save-settings" disabled>${icon('check')} Save settings</button></div></form>${BP.isLive() ? alertsCard() + passwordCard() : ''}`;
  }
  function settingsMount(v) {
    passwordMount(v);
    alertsMount(v);
    const form = $('#settings-form', v), save = $('#save-settings', v), flag = $('#dirty-flag', v);
    const read = () => ({ milestones: $('#s-milestones', v).checked, buyerMessages: $('#s-buyers', v).checked, sellerMessages: $('#s-sellers', v).checked, publicPosts: $('#s-public', v).checked, ...($('#s-summaries', v) ? { emailSummaries: $('#s-summaries', v).checked } : {}) });
    const base = JSON.stringify(read());
    form.addEventListener('change', () => { const d = JSON.stringify(read()) !== base; save.disabled = !d; flag.hidden = !d; });
    form.addEventListener('submit', async (e) => { e.preventDefault(); ui.busy(save, true, 'Saving…'); try { await D.saveSettings(read()); ui.success(`Settings saved${BP.isLive() ? '' : ' in this browser'}.`); BP.rerender(); } catch (er) { ui.busy(save, false); ui.error(ui.friendlyError(er)); } });
    const r = $('#reset-demo', v); if (r) r.onclick = async () => { if (await ui.confirm({ title: 'Reset sample data?', danger: true, confirmLabel: 'Reset', body: '<p>Posts, orders, messages and settings you changed in this browser will be replaced by the original sample data.</p>' })) { D.resetDemo(); ui.toast('Sample data was reset.'); BP.rerender(); } };
    BP.on('installable', () => { const c = $('#install-card', v); if (c) c.hidden = false; });
  }
  BP.registerPage('settings', { render: settingsRender, mount: settingsMount });
})();
