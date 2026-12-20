/* Shared UI components: toasts, modals, confirmation dialogs, state blocks, form helpers. */
(function () {
  const BP = (window.BP = window.BP || {});
  const U = BP.u, { $, esc, icon } = U;
  const ui = (BP.ui = {});

  /* ---------- toasts ---------- */
  ui.toast = (html, opts = {}) => {
    const root = $('#toast-root'); if (!root) return;
    const type = opts.type || 'info', el = document.createElement('div');
    el.className = `toast toast-${type}`; el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.innerHTML = `<span class="toast-icon">${icon(type === 'error' ? 'warning' : type === 'success' ? 'check' : 'info')}</span><span class="toast-body">${html}</span><button class="toast-close" type="button" aria-label="Dismiss notification">${icon('x')}</button>`;
    const kill = () => { el.classList.add('leaving'); setTimeout(() => el.remove(), 180); };
    el.querySelector('.toast-close').addEventListener('click', kill);
    root.append(el); while (root.children.length > 4) root.firstChild.remove();
    setTimeout(kill, opts.duration || (type === 'error' ? 7000 : 4200));
  };
  ui.success = (h) => ui.toast(h, { type: 'success' });
  ui.error = (h) => ui.toast(h, { type: 'error' });

  /* ---------- modals ---------- */
  let current = null;
  const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
  ui.closeModal = (result) => {
    if (!current) return; const c = current; current = null;
    $('#modal-root').innerHTML = ''; document.body.classList.remove('modal-open');
    if (c.opener && c.opener.isConnected && !c.silent) c.opener.focus();
    if (c.onClose) c.onClose(result);
  };
  ui.openModal = ({ title, body, actions = '', size = '', onClose, onOpen, dismissible = true }) => {
    if (current) { current.silent = true; const prev = current; ui.closeModal(); current = null; var opener = prev.opener; }
    const root = $('#modal-root'), id = 'modal-title-' + Date.now();
    root.innerHTML = `<div class="modal-backdrop" data-backdrop><section class="modal ${size}" role="dialog" aria-modal="true" aria-labelledby="${id}"><div class="modal-head"><h2 id="${id}">${title}</h2>${dismissible ? `<button class="modal-close" type="button" data-modal-close aria-label="Close dialog">${icon('x')}</button>` : ''}</div><div class="modal-body">${body}</div>${actions ? `<div class="modal-actions">${actions}</div>` : ''}</section></div>`;
    const backdrop = root.firstElementChild, dialog = backdrop.firstElementChild;
    current = { opener: opener || document.activeElement, onClose, dismissible, dialog };
    document.body.classList.add('modal-open');
    backdrop.addEventListener('mousedown', (e) => { if (e.target === backdrop && dismissible) ui.closeModal(); });
    dialog.addEventListener('click', (e) => { if (e.target.closest('[data-modal-close]')) ui.closeModal(); });
    const first = dialog.querySelector('[autofocus]') || dialog.querySelector('input,select,textarea') || dialog.querySelector('.modal-actions .btn-primary,.modal-actions .btn-danger') || dialog.querySelector(FOCUSABLE);
    setTimeout(() => first && first.focus(), 20);
    if (onOpen) onOpen(dialog);
    return { el: dialog, close: ui.closeModal };
  };
  ui.modalOpen = () => !!current;
  document.addEventListener('keydown', (e) => {
    if (!current) return;
    if (e.key === 'Escape' && current.dismissible) { e.preventDefault(); ui.closeModal(); return; }
    if (e.key === 'Tab') {
      const f = [...current.dialog.querySelectorAll(FOCUSABLE)].filter((n) => n.offsetParent !== null); if (!f.length) return;
      const a = f[0], z = f[f.length - 1];
      if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
    }
  });

  ui.confirm = ({ title, body, confirmLabel = 'Confirm', cancelLabel = 'Cancel', danger = false, extra = '' }) => new Promise((resolve) => {
    let result = false;
    ui.openModal({
      title, body: body + extra,
      actions: `<button class="btn btn-outline" type="button" data-modal-close>${esc(cancelLabel)}</button><button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" type="button" data-confirm>${esc(confirmLabel)}</button>`,
      onClose: () => resolve(result),
      onOpen: (d) => d.querySelector('[data-confirm]').addEventListener('click', () => { result = true; ui.closeModal(); })
    });
  });

  /* ---------- state blocks ---------- */
  ui.loadingBlock = (text = 'Loading…') => `<div class="state-block" role="status" aria-live="polite"><span class="spinner" aria-hidden="true"></span><p>${esc(text)}</p></div>`;
  ui.emptyBlock = ({ icon: ic = 'box', title, text = '', actions = '' }) => `<div class="state-block empty"><span class="state-icon">${icon(ic)}</span><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ''}${actions ? `<div class="state-actions">${actions}</div>` : ''}</div>`;
  ui.errorBlock = ({ title = 'Something went wrong', text = '', retry = true }) => `<div class="state-block error" role="alert"><span class="state-icon">${icon('warning')}</span><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ''}${retry ? `<div class="state-actions"><button class="btn btn-outline btn-small" type="button" data-action="retry">Try again</button></div>` : ''}</div>`;
  ui.notice = (kind, html) => `<div class="notice notice-${kind}" role="${kind === 'error' ? 'alert' : 'status'}"><span class="notice-icon">${icon(kind === 'error' ? 'warning' : 'info')}</span><div>${html}</div></div>`;

  /* ---------- forms ---------- */
  let n = 0;
  ui.setError = (input, msg) => {
    const field = input.closest('.field') || input.parentElement; ui.clearError(input);
    const id = `err-${++n}`; const s = document.createElement('span'); s.className = 'field-error'; s.id = id; s.textContent = msg;
    field.append(s); field.classList.add('has-error'); input.setAttribute('aria-invalid', 'true');
    input.setAttribute('aria-describedby', [input.getAttribute('aria-describedby'), id].filter(Boolean).join(' '));
  };
  ui.clearError = (input) => {
    const field = input.closest('.field') || input.parentElement; if (!field) return;
    field.querySelectorAll('.field-error').forEach((e) => { const ids = (input.getAttribute('aria-describedby') || '').split(' ').filter((x) => x && x !== e.id); if (ids.length) input.setAttribute('aria-describedby', ids.join(' ')); else input.removeAttribute('aria-describedby'); e.remove(); });
    field.classList.remove('has-error'); input.removeAttribute('aria-invalid');
  };
  ui.clearErrors = (root) => root.querySelectorAll('[aria-invalid]').forEach(ui.clearError);
  ui.firstInvalid = (root) => { const el = root.querySelector('[aria-invalid="true"]'); if (el) { el.focus(); el.scrollIntoView({ block: 'center', behavior: 'smooth' }); } };
  ui.busy = (btn, on, label) => {
    if (!btn) return;
    if (on) { btn.dataset.html = btn.innerHTML; btn.disabled = true; btn.setAttribute('aria-busy', 'true'); btn.innerHTML = `<span class="spinner small" aria-hidden="true"></span>${esc(label || 'Working…')}`; }
    else { btn.disabled = false; btn.removeAttribute('aria-busy'); if (btn.dataset.html) btn.innerHTML = btn.dataset.html; }
  };
  ui.formMessage = (el, kind, html) => { if (!el) return; el.className = `form-message ${kind ? 'is-' + kind : ''}`; el.innerHTML = html ? `${kind === 'error' ? icon('warning') : kind === 'success' ? icon('check') : icon('info')}<span>${html}</span>` : ''; el.setAttribute('role', kind === 'error' ? 'alert' : 'status'); };
  ui.friendlyError = (e) => {
    if (!e) return 'Something went wrong. Please try again.';
    if (e.code === 'not_connected') return esc(e.message);
    return esc(e.message || 'Something went wrong. Please try again.');
  };
  ui.switch = (id, checked, label, help) => `<label class="setting-row" for="${id}"><span><strong>${esc(label)}</strong><small>${esc(help)}</small></span><span class="switch"><input id="${id}" type="checkbox" role="switch" ${checked ? 'checked' : ''}><i aria-hidden="true"></i></span></label>`;
  ui.avatar = (name, avatar, cls = '') => avatar ? `<span class="avatar avatar-photo ${cls}" style="background-image:url('${avatar}');background-size:cover" role="img" aria-label="${esc(name)}"></span>` : `<span class="avatar ${cls}" aria-hidden="true">${esc(U.initials(name))}</span>`;
  ui.pill = (text, cls = '') => `<span class="pill ${cls}"><i class="dot"></i>${esc(text)}</span>`;
  ui.thumb = (p) => p.thumb ? `<div class="product-thumb has-image" style="background-image:url('${p.thumb}')" role="img" aria-label="${esc(p.name)}"></div>` : `<div class="product-thumb ${p.art || 'art-paper'}" role="img" aria-label="${esc(p.name)}"><span>${esc(p.symbol || '')}</span></div>`;
  ui.progress = (p, label = 'Collective MOQ') => {
    const pc = U.pct(p.qty, p.goal), left = Math.max(0, p.goal - p.qty);
    return `<div class="pool-progress-side"><div class="progress-label"><span>${esc(label)}</span><strong>${p.qty} / ${p.goal}</strong></div><div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pc}" aria-label="${esc(p.name)} progress toward MOQ"><div class="progress-fill ${pc >= 90 ? 'green-fill' : ''}" style="width:${pc}%"></div></div><div class="progress-foot">${left ? `${left} more unit${left === 1 ? '' : 's'} to unlock bulk price` : 'MOQ reached'}</div></div>`;
  };
  ui.pageHead = (kicker, title, subtitle, action = '') => `<div class="page-head"><div><p class="eyebrow">${esc(kicker)}</p><h1>${esc(title)}</h1>${subtitle ? `<p class="subhead">${esc(subtitle)}</p>` : ''}</div>${action ? `<div class="head-actions">${action}</div>` : ''}</div>`;
})();
