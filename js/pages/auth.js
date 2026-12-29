/* Log in, Create account and Forgot password. Standalone pages (no app shell).
   Browsing BulkPool never requires an account: these pages open when someone tries to act
   (join a pool, post, message) or chooses to log in. After success the user returns to where they were. */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $ } = U, D = BP.data, sel = BP.sel, CFG = window.BP_CONFIG;
  let timer = null, mode = 'password';

  function art() {
    const cx = 220, cy = 220, sats = [[18, 172, 'l'], [70, 196, 'w'], [124, 158, 'o'], [186, 190, 'l'], [238, 150, 'w'], [292, 192, 'o'], [338, 160, 'l']];
    const col = { l: '#d4ef75', w: '#f4f6f1', o: '#f45b38' };
    const pts = sats.map(([a, r, c]) => ({ x: cx + r * Math.cos((a * Math.PI) / 180), y: cy + r * Math.sin((a * Math.PI) / 180), c: col[c] }));
    const C = 2 * Math.PI * 76;
    return `<svg class="auth-art-svg" viewBox="0 0 440 440" role="img" aria-label="Many small requests flowing into one pool that reaches its minimum order quantity"><defs><radialGradient id="aglow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#f45b38" stop-opacity=".32"/><stop offset="1" stop-color="#f45b38" stop-opacity="0"/></radialGradient></defs><circle cx="${cx}" cy="${cy}" r="214" fill="url(#aglow)" stroke="none"/><g fill="none" stroke="rgba(255,255,255,.16)"><circle cx="${cx}" cy="${cy}" r="204"/><circle cx="${cx}" cy="${cy}" r="152" stroke-dasharray="3 8"/><circle cx="${cx}" cy="${cy}" r="106"/></g><g stroke="rgba(212,239,117,.32)" stroke-width="1.5">${pts.map((p) => `<line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${cx}" y2="${cy}"/>`).join('')}</g><circle cx="${cx}" cy="${cy}" r="76" fill="none" stroke="rgba(255,255,255,.14)" stroke-width="10"/><circle cx="${cx}" cy="${cy}" r="76" fill="none" stroke="#d4ef75" stroke-width="10" stroke-linecap="round" stroke-dasharray="${(C * 0.72).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 ${cx} ${cy})"/><circle cx="${cx}" cy="${cy}" r="48" fill="#f45b38"/><path d="M${cx} ${cy - 16}v32M${cx - 16} ${cy}h32" stroke="#fff" stroke-width="5" stroke-linecap="round"/>${pts.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="9" fill="${p.c}"/>`).join('')}<g><rect x="262" y="338" width="150" height="40" rx="20" fill="#0f1818" stroke="rgba(255,255,255,.2)"/><text x="337" y="363" text-anchor="middle" fill="#fff" font-size="15" font-weight="700" font-family="Space Grotesk, sans-serif">72 / 100 units</text></g></svg>`;
  }
  const aside = () => `<aside class="auth-aside"><a class="brand" href="#home" aria-label="BulkPool, back to browsing"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span><span class="brand-name">bulk<span>pool</span><small>DEMAND, TOGETHER.</small></span></a><div class="auth-art" aria-hidden="false">${art()}</div><div class="auth-aside-copy"><h2>Bring your demand together.</h2><p>Small requests become real buying power when people pool them. See how close every group is to its minimum order.</p></div></aside>`;

  function context(params) {
    const reason = params.get('reason'), next = params.get('next') || ''; if (!reason && !D.canAct()) return '';
    let text = BP.reasonText(reason);
    if (reason === 'participate') { const m = /id=([^&]+)/.exec(next), p = m && sel.pool(decodeURIComponent(m[1])); if (p) text = `join ${p.name}`; }
    if (D.mode() === 'demo' && !text) return `<div class="auth-context">${icon('info')}<span>You are in the local demo. Logging in switches to your own account.</span></div>`;
    return text ? `<div class="auth-context" role="status">${icon('shield')}<span>Log in to ${esc(text)}. Your activity is saved to your account.</span></div>` : '';
  }
  const demoBlock = () => `<div class="auth-divider"><span>or take a look around</span></div><button class="btn btn-outline full" type="button" id="explore-demo">Explore the local demo</button><p class="auth-fine">No account needed. Sample data stays in this browser.</p>`;
  const noServer = () => (BP.hasServer() ? '' : `<p class="auth-hint">${icon('info')}<span>Accounts are not connected to a server yet, so signing in will not work for now. The local demo does.</span></p>`);
  const pw = (id, label, auto) => `<div class="field"><label for="${id}">${label} <abbr title="required">*</abbr></label><div class="pw-wrap"><input id="${id}" type="password" autocomplete="${auto}" required><button class="pw-toggle" type="button" aria-label="Show password" aria-pressed="false" data-toggle="${id}">${icon('eye')}</button></div></div>`;

  function body(kind, params) {
    const email = '<div class="field"><label for="a-email">Email address <abbr title="required">*</abbr></label><input id="a-email" type="email" autocomplete="email" required placeholder="you@example.com"></div>';
    if (kind === 'forgot') return `<h1>Reset your password.</h1><p class="auth-sub">Enter your email and we will send a link to choose a new one.</p><form id="auth-form" novalidate>${email}<div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Send reset link</button></form><p class="auth-switch"><a href="#login${next(params)}">Back to log in</a></p>${noServer()}${demoBlock()}`;
    if (kind === 'login' && mode === 'otp') return `<h1>Use a one-time code.</h1><p class="auth-sub">We will email you a code. No password needed.</p>${context(params)}<form id="auth-form" novalidate>${email}<button class="btn btn-outline full" type="button" id="send-otp">Send code</button><div class="field otp-field"><label for="a-code">One-time code <abbr title="required">*</abbr></label><input id="a-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 digits"></div><div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Log in</button></form><p class="auth-switch"><button class="link-btn" type="button" data-mode="password">Use a password instead</button></p>${noServer()}${demoBlock()}`;
    if (kind === 'login') return `<h1>Welcome back.</h1><p class="auth-sub">Log in to join pools, post requests and keep your activity saved.</p>${context(params)}<form id="auth-form" novalidate>${email}${pw('a-pass', 'Password', 'current-password')}<div class="auth-row"><a href="#forgot${next(params)}">Forgot password?</a><button class="link-btn" type="button" data-mode="otp">Email me a code instead</button></div><div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Log in</button></form><p class="auth-switch">New here? <a href="#signup${next(params)}">Create an account</a></p>${noServer()}${demoBlock()}`;
    return `<h1>Create your account.</h1><p class="auth-sub">Start bringing your product demand together.</p>${context(params)}<form id="auth-form" novalidate><div class="field"><label for="a-name">Your name <abbr title="required">*</abbr></label><input id="a-name" type="text" autocomplete="name" maxlength="80" required></div>${email}${pw('a-pass', 'Create a password', 'new-password')}<div class="pw-meter" id="pw-meter" aria-live="polite"><i></i><i></i><i></i><span>At least 8 characters</span></div><div class="field consent"><label class="check"><input id="a-terms" type="checkbox" required><span>I agree to the <a href="#about">community guidelines</a> and the <a href="#privacy">privacy policy</a>. <abbr title="required">*</abbr></span></label></div><div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Create account</button></form><p class="auth-switch">Already have an account? <a href="#login${next(params)}">Log in</a></p>${noServer()}${demoBlock()}`;
  }
  const next = (params) => (params.get('next') ? `?${new URLSearchParams({ next: params.get('next'), reason: params.get('reason') || '' }).toString()}` : '');

  const make = (kind) => ({
    render({ params }) { mode = 'password'; return `<div class="auth-page">${aside()}<main class="auth-main" id="auth-main"><div class="auth-card" id="auth-body">${body(kind, params)}</div></main></div>`; },
    mount(v, { params }) {
      const host = $('#auth-body', v), dest = () => BP.safeNext(params.get('next'));
      const wire = () => {
        const form = $('#auth-form', host); if (!form) return; const msg = $('#auth-msg', host);
        $('#explore-demo', host).onclick = () => { D.startDemo(); ui.toast('Welcome to the local demo.'); BP.go(dest()); };
        host.querySelectorAll('[data-mode]').forEach((b) => (b.onclick = () => { mode = b.dataset.mode; host.innerHTML = body(kind, params); wire(); const f = $('input', host); f && f.focus(); }));
        host.querySelectorAll('[data-toggle]').forEach((b) => (b.onclick = () => { const i = $('#' + b.dataset.toggle, host), show = i.type === 'password'; i.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show); b.setAttribute('aria-label', show ? 'Hide password' : 'Show password'); }));
        form.addEventListener('input', (e) => ui.clearError(e.target));
        const email = $('#a-email', form), name = $('#a-name', form), pass = $('#a-pass', form), code = $('#a-code', form), terms = $('#a-terms', form), meter = $('#pw-meter', form);
        if (meter && pass) pass.addEventListener('input', () => { const v = pass.value, score = (v.length >= 8) + (/[A-Z]/.test(v) && /[a-z]/.test(v)) + (/\d/.test(v) && /[^A-Za-z0-9]|[a-z]/i.test(v) && v.length >= 10); meter.dataset.level = v ? Math.max(1, score) : 0; meter.querySelector('span').textContent = !v ? 'At least 8 characters' : v.length < 8 ? 'Too short' : score >= 3 ? 'Strong' : score === 2 ? 'Good' : 'Fair'; });
        const fail = (er, what) => ui.formMessage(msg, 'error', ui.friendlyError(er) + (er.code === 'not_connected' ? ` ${what} You can still explore the local demo.` : ''));
        const sendOtp = $('#send-otp', form);
        if (sendOtp) sendOtp.onclick = async () => {
          ui.clearError(email); if (!U.validEmail(email.value)) { ui.setError(email, 'Enter a valid email address, like name@example.com.'); return email.focus(); }
          ui.busy(sendOtp, true, 'Sending…'); ui.formMessage(msg, '', '');
          try { await D.requestOtp(email.value.trim()); ui.busy(sendOtp, false); ui.formMessage(msg, 'success', `We sent a code to <strong>${esc(email.value.trim())}</strong>.`); let s = CFG.otpResendSeconds; sendOtp.disabled = true; clearInterval(timer); timer = setInterval(() => { s--; sendOtp.textContent = s > 0 ? `Resend in ${s}s` : 'Resend code'; if (s <= 0) { clearInterval(timer); sendOtp.disabled = false; } }, 1000); code.focus(); }
          catch (er) { ui.busy(sendOtp, false); fail(er, 'No code was sent.'); }
        };
        form.addEventListener('submit', async (e) => {
          e.preventDefault(); ui.clearErrors(form); ui.formMessage(msg, '', ''); let bad = false; const err = (el, m) => { ui.setError(el, m); bad = true; };
          if (name && name.value.trim().length < 2) err(name, 'Enter your name.');
          if (!U.validEmail(email.value)) err(email, 'Enter a valid email address, like name@example.com.');
          if (pass && (!pass.value || (kind === 'signup' && pass.value.length < 8))) err(pass, kind === 'signup' ? 'Use at least 8 characters.' : 'Enter your password.');
          if (code && !/^\d{4,6}$/.test(code.value.trim())) err(code, 'Enter the 4 to 6 digit code from your email.');
          if (terms && !terms.checked) err(terms, 'Please agree to continue.');
          if (bad) return ui.firstInvalid(form);
          const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, 'Please wait…');
          try {
            if (kind === 'forgot') { await D.requestReset(email.value.trim()); ui.busy(btn, false); ui.formMessage(msg, 'success', 'If that email has an account, a reset link is on its way.'); return; }
            if (mode === 'otp') await D.verifyOtp(email.value.trim(), code.value.trim()); else if (kind === 'login') await D.login(email.value.trim(), pass.value); else await D.signup(name.value.trim(), email.value.trim(), pass.value);
            ui.toast(kind === 'login' ? 'Welcome back.' : 'Your account is ready.'); BP.go(dest());
          } catch (er) { ui.busy(btn, false); fail(er, kind === 'login' ? 'You were not signed in.' : kind === 'signup' ? 'No account was created.' : 'No email was sent.'); }
        });
      };
      wire();
    },
    destroy() { clearInterval(timer); }
  });
  /* Opened from the emailed link: #reset-password?token=... */
  const reset = {
    render() {
      const field = (id, label) => pw(id, label, 'new-password');
      return `<div class="auth-page">${aside()}<main class="auth-main" id="auth-main"><div class="auth-card"><h1>Choose a new password.</h1><p class="auth-sub">Use at least 8 characters. You will be signed out everywhere.</p><form id="auth-form" novalidate>${field('a-pass', 'New password')}${field('a-again', 'Repeat the new password')}<div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Save new password</button></form><p class="auth-switch"><a href="#forgot">Ask for a new link</a> or <a href="#login">log in</a></p></div></main></div>`;
    },
    mount(v, { params }) {
      const form = $('#auth-form', v), msg = $('#auth-msg', v), pass = $('#a-pass', v), again = $('#a-again', v);
      v.querySelectorAll('[data-toggle]').forEach((b) => (b.onclick = () => { const i = $('#' + b.dataset.toggle, v), show = i.type === 'password'; i.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show); b.setAttribute('aria-label', show ? 'Hide password' : 'Show password'); }));
      form.addEventListener('input', (e) => ui.clearError(e.target));
      form.addEventListener('submit', async (e) => {
        e.preventDefault(); ui.clearErrors(form); ui.formMessage(msg, '', '');
        if (pass.value.length < 8) ui.setError(pass, 'Use at least 8 characters.');
        else if (again.value !== pass.value) ui.setError(again, 'The passwords do not match.');
        else {
          const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, 'Saving…');
          try { await D.confirmReset(params.get('token') || '', pass.value); ui.toast('Password updated. Log in with your new password.'); BP.go('#login'); }
          catch (er) { ui.busy(btn, false); ui.formMessage(msg, 'error', ui.friendlyError(er)); }
          return;
        }
        ui.firstInvalid(form);
      });
    }
  };
  BP.registerPage('reset', reset);
  BP.registerPage('login', make('login')); BP.registerPage('signup', make('signup')); BP.registerPage('forgot', make('forgot'));
})();
