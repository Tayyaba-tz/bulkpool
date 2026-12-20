/* Standalone Log in / Create account pages (rendered without the app shell). */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $ } = U, D = BP.data, CFG = window.BP_CONFIG;
  let timer = null, mode = 'password';

  function aside() { return `<aside class="auth-aside"><a class="brand" href="#login" aria-label="BulkPool"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span><span class="brand-name">bulk<span>pool</span><small>DEMAND, TOGETHER.</small></span></a><div class="auth-aside-copy"><p class="eyebrow">A BETTER WAY TO BUY</p><h2>More of what you need. Better, together.</h2><p>Join local demand pools, track MOQ progress, and stay in control of every next step.</p></div><div class="auth-art" aria-hidden="true"><div class="hero-ring"></div><div class="hero-orb">+</div><i class="hero-node"></i><i class="hero-node n2"></i></div></aside>`; }
  const pw = (id, label, extra = '') => `<div class="field"><label for="${id}">${label} <abbr title="required">*</abbr></label><div class="pw-wrap"><input id="${id}" type="password" autocomplete="${extra}" minlength="8" required><button class="pw-toggle" type="button" aria-label="Show password" aria-pressed="false" data-toggle="${id}">${icon('eye')}</button></div></div>`;
  function formHtml(login) {
    const demo = BP.isLive() ? '' : `<div class="auth-demo">${ui.notice('info', '<strong>Sign-in is not connected yet.</strong> There is no server to check an account, so signing in or creating one will not work here. You can explore the app with sample data instead.')}<button class="btn btn-outline full" type="button" id="explore-demo">Explore with sample data</button></div>`;
    if (login && mode === 'reset') return `<h1>Reset your password</h1><p class="auth-sub">Enter your email and we will send a link to choose a new password.</p>${demo}<form id="auth-form" novalidate><div class="field"><label for="a-email">Email address <abbr title="required">*</abbr></label><input id="a-email" type="email" autocomplete="email" required></div><div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Send reset link</button></form><p class="auth-switch"><button class="link-btn" type="button" data-mode="password">Back to log in</button></p>`;
    if (login && mode === 'otp') return `<h1>Use a one-time code</h1><p class="auth-sub">We will email you a code. No password needed.</p>${demo}<form id="auth-form" novalidate><div class="field"><label for="a-email">Email address <abbr title="required">*</abbr></label><input id="a-email" type="email" autocomplete="email" required></div><button class="btn btn-outline full" type="button" id="send-otp">Send code</button><div class="field otp-field"><label for="a-code">One-time code <abbr title="required">*</abbr></label><input id="a-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 digits"></div><div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">Log in</button></form><p class="auth-switch"><button class="link-btn" type="button" data-mode="password">Use a password instead</button></p>`;
    return `<h1>${login ? 'Good to see you.' : 'Create your account.'}</h1><p class="auth-sub">${login ? 'Pick up where your collective orders left off.' : 'Start bringing your product demand together.'}</p>${demo}<form id="auth-form" novalidate>${login ? '' : '<div class="field"><label for="a-name">Your name <abbr title="required">*</abbr></label><input id="a-name" type="text" autocomplete="name" maxlength="80" required></div>'}<div class="field"><label for="a-email">Email address <abbr title="required">*</abbr></label><input id="a-email" type="email" autocomplete="email" required></div>${pw('a-pass', login ? 'Password' : 'Create a password', login ? 'current-password' : 'new-password')}${login ? '' : '<span class="field-help pw-help">At least 8 characters.</span>'}${login ? '<div class="auth-row"><button class="link-btn" type="button" data-mode="reset">Forgot password?</button><button class="link-btn" type="button" data-mode="otp">Use a one-time code</button></div>' : ''}<div class="form-message" id="auth-msg"></div><button class="btn btn-primary full" type="submit">${login ? 'Log in' : 'Create account'} ${icon('check')}</button></form><p class="auth-switch">${login ? 'New to BulkPool? <a href="#signup">Create an account</a>' : 'Already have an account? <a href="#login">Log in</a>'}</p><p class="auth-legal">By continuing you agree to the <a href="#about">community guidelines</a>.</p>`;
  }
  const make = (login) => ({
    render() { mode = 'password'; return `<div class="auth-page">${aside()}<main class="auth-main" id="auth-main"><div class="auth-card"><div class="auth-tabs" role="tablist" aria-label="Account"><a role="tab" href="#login" aria-selected="${login}" class="${login ? 'active' : ''}">Log in</a><a role="tab" href="#signup" aria-selected="${!login}" class="${!login ? 'active' : ''}">Create account</a></div><div id="auth-body">${formHtml(login)}</div></div></main></div>`; },
    mount(v) {
      const body = $('#auth-body', v);
      const wire = () => {
        const msg = $('#auth-msg', body), form = $('#auth-form', body); if (!form) return;
        const demo = $('#explore-demo', body); if (demo) demo.onclick = () => { D.startDemo(); BP.go('#home'); };
        body.querySelectorAll('[data-mode]').forEach((b) => (b.onclick = () => { mode = b.dataset.mode; body.innerHTML = formHtml(login); wire(); const f = $('input', body); f && f.focus(); }));
        body.querySelectorAll('[data-toggle]').forEach((b) => (b.onclick = () => { const i = $('#' + b.dataset.toggle, body), show = i.type === 'password'; i.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show); b.setAttribute('aria-label', show ? 'Hide password' : 'Show password'); }));
        form.addEventListener('input', (e) => ui.clearError(e.target));
        const email = $('#a-email', form), name = $('#a-name', form), pass = $('#a-pass', form), code = $('#a-code', form);
        const fail = (er, what) => ui.formMessage(msg, 'error', ui.friendlyError(er) + (er.code === 'not_connected' ? ` ${what}` : ''));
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
          if (pass && (!pass.value || pass.value.length < 8)) err(pass, 'Use at least 8 characters.');
          if (code && !/^\d{4,6}$/.test(code.value.trim())) err(code, 'Enter the 4 to 6 digit code from your email.');
          if (bad) return ui.firstInvalid(form);
          const btn = form.querySelector('[type=submit]'); ui.busy(btn, true, 'Please wait…');
          try {
            if (mode === 'reset') { await D.requestReset(email.value.trim()); ui.busy(btn, false); ui.formMessage(msg, 'success', 'If that email has an account, a reset link is on its way.'); return; }
            if (mode === 'otp') await D.verifyOtp(email.value.trim(), code.value.trim()); else if (login) await D.login(email.value.trim(), pass.value); else await D.signup(name.value.trim(), email.value.trim(), pass.value);
            ui.toast(login ? 'Welcome back.' : 'Your account is ready.'); BP.go('#home');
          } catch (er) { ui.busy(btn, false); fail(er, login ? 'You were not signed in.' : 'No account was created.'); }
        });
      };
      wire();
    },
    destroy() { clearInterval(timer); }
  });
  BP.registerPage('login', make(true)); BP.registerPage('signup', make(false));
})();
