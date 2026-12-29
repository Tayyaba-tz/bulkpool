/* About, Get Help / Dispute and Page not found. */
(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $, $$ } = U, S = BP.state, sel = BP.sel, D = BP.data, CFG = window.BP_CONFIG;

  BP.registerPage('about', { render() {
    return `<section class="about-hero"><p class="eyebrow">BUYING POWER, SHARED</p><h1>A better way to buy starts with a bigger ask.</h1><p>BulkPool brings people with similar product needs together, so small requests can reach supplier minimum order quantities and unlock better pricing.</p></section>
<section class="about-process" aria-labelledby="proc-h"><div class="section-heading"><div><p class="eyebrow">OUR PROCESS</p><h2 id="proc-h">Three steps. One stronger order.</h2><p>Transparent by design, member-led at every stage.</p></div><a class="text-link" href="#post">Start a pool</a></div><div class="step-grid"><article class="step-card card"><span>01 / POST</span><h3>Say what you need</h3><p>Share a product, quantity, location and deadline. Add links and reference files so others recognise the same need.</p></article><article class="step-card card"><span>02 / POOL</span><h3>Demand comes together</h3><p>Related requests are grouped nearby. Everyone sees how far the pool is from the supplier’s MOQ.</p></article><article class="step-card card"><span>03 / DECIDE</span><h3>Choose the next step</h3><p>When the threshold is reached, members review the supplier quote together. A pool never orders by itself.</p></article></div></section>
<div class="about-bottom"><section class="threshold-card"><h2>One clear threshold.</h2><p>MOQs stay visible as a pool grows, so you always know how close the group is.</p></section><section class="card trust-card"><h2>Built around trust, not automation.</h2><p>BulkPool is a coordination space. It does not process payments, run shipping or buy goods on your behalf. Members stay in control of every decision.</p></section></div>`;
  } });

  /* ---------- Help ---------- */
  const FAQ = [
    ['What happens when I join a pool?', 'Your requested quantity is added to the pool’s total and a group chat opens for its participants. Joining is not a payment and does not buy anything.'],
    ['What does MOQ mean?', 'MOQ is the supplier’s minimum order quantity. A pool shows how many units are requested against that threshold so everyone can see how close the group is.'],
    ['Will an order be placed automatically?', 'No. When a pool reaches its MOQ, members review the supplier quote together. Nothing is purchased unless members decide to go ahead.'],
    ['Can I change or delete my request?', 'You can edit your own posts from Overview or the pool page. Change your quantity from the Participate page, and delete an order from Current orders while its pool has not reached MOQ.'],
    ['How is my location used?', 'Your delivery location places your request on the map and helps others find pools near them. Choose a neighbourhood or landmark if you prefer not to use your home address.'],
    ['How does verification work?', 'Phone verification confirms a number you control. ID checks are not available yet, so the ID preview in Verification stays on your device.'],
    ['How do I report a problem?', 'Use the report form on this page, or message the support team. Include the pool or order involved and what went wrong.']
  ];
  const ISSUES = ['The product was not as described', 'The supplier is not responding', 'A quantity or price looks wrong', 'A participant is behaving badly', 'I have a problem with my account', 'Something else'];
  function helpRender() {
    const opts = [...sel.orders().map((o) => [o.poolId, `${o.pool.name} (order ${o.ref})`]), ...S.pools.filter(sel.isMine).map((p) => [p.id, `${p.name} (your post)`])];
    return `${ui.pageHead('SUPPORT', 'Get help', 'Answers and a real person when you need one.', `<a class="btn btn-outline" href="#messages?chat=support">${icon('chat')} Message support</a>`)}
<div class="help-layout"><div class="help-main"><section class="card faq-card" aria-labelledby="faq-h"><h2 id="faq-h">Frequently asked questions</h2><p class="form-sub">A little clarity goes a long way.</p><div class="faq" id="faq">${FAQ.map(([q, a], i) => `<details class="faq-item" ${i === 0 ? 'open' : ''}><summary>${esc(q)}<i aria-hidden="true">${icon('plus')}</i></summary><p>${esc(a)}</p></details>`).join('')}</div></section>
${D.mode() === 'guest' ? `<section class="card dispute-card" aria-labelledby="dis-h"><h2 id="dis-h">Report a problem or dispute</h2><p class="form-sub">Reports are tied to your account so we can follow up with you.</p>${ui.notice('info', 'Log in to send a report about a pool or order.')}<div class="form-actions"><a class="btn btn-primary" href="#login?reason=report&next=%23help">Log in to report</a><a class="btn btn-outline" href="#signup?reason=report&next=%23help">Create account</a></div></section>` : `<section class="card dispute-card" aria-labelledby="dis-h"><h2 id="dis-h">Report a problem or dispute</h2><p class="form-sub">Tell us what happened and which pool it relates to.</p><form id="dispute-form" novalidate><div class="field-grid"><div class="field"><label for="d-pool">Related pool or order</label><select id="d-pool"><option value="">Not about a specific pool</option>${opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join('')}</select></div><div class="field"><label for="d-type">What is the problem? <abbr title="required">*</abbr></label><select id="d-type"><option value="">Choose one…</option>${ISSUES.map((i) => `<option>${esc(i)}</option>`).join('')}</select></div></div><div class="field"><label for="d-desc">What happened? <abbr title="required">*</abbr></label><textarea id="d-desc" rows="5" maxlength="1500" placeholder="Describe the problem, what you expected, and anything you already tried."></textarea><span class="field-help"><span id="d-count">0</span> / 1500 · at least 20 characters</span></div><div class="form-message" id="dispute-msg"></div><div class="form-actions"><button class="btn btn-primary" type="submit">${icon('send')} Submit report</button></div></form>${BP.isLive() ? '' : ui.notice('info', 'Sample data: reports are saved in this browser only and are not sent to a support team.')}<div id="dispute-list"></div></section>`}</div>
<aside class="card side-card help-side"><div class="side-title">Still need a hand?</div><p class="muted-note">Message our support team and include the pool or order you need help with.</p><a class="contact-option" href="mailto:${esc(CFG.supportEmail)}"><i>${icon('mail')}</i><span><strong>Email support</strong><small>${esc(CFG.supportEmail)}</small></span></a><a class="contact-option" href="#messages?chat=support"><i>${icon('chat')}</i><span><strong>Support chat</strong><small>Open a conversation</small></span></a><a class="btn btn-primary full" href="#messages?chat=support">${icon('send')} Open a conversation</a></aside></div>`;
  }
  function helpMount(v) {
    const faq = $('#faq', v); faq.addEventListener('toggle', (e) => { if (e.target.open) $$('details', faq).forEach((d) => { if (d !== e.target) d.open = false; }); }, true);
    if (!$('#dispute-form', v)) return;
    const desc = $('#d-desc', v), type = $('#d-type', v), msg = $('#dispute-msg', v), list = $('#dispute-list', v);
    const paint = () => { list.innerHTML = S.disputes.length ? `<h3 class="list-h">Your reports</h3>${S.disputes.map((d) => `<div class="dispute-row"><div><strong>${esc(d.type)}</strong><small>${esc(U.fmtDate(new Date(d.createdAt).toISOString()))}${d.poolName ? ' · ' + esc(d.poolName) : ''}</small></div><span class="pill ${BP.isLive() ? 'green' : 'yellow'}"><i class="dot"></i>${esc(d.status)}</span></div>`).join('')}` : ''; };
    paint(); desc.addEventListener('input', () => { $('#d-count', v).textContent = desc.value.length; ui.clearError(desc); }); type.addEventListener('change', () => ui.clearError(type)); $('#d-count', v).textContent = '0';
    $('#dispute-form', v).onsubmit = async (e) => {
      e.preventDefault(); ui.clearErrors(e.target); ui.formMessage(msg, '', ''); let bad = false;
      if (!type.value) { ui.setError(type, 'Choose what the problem is about.'); bad = true; } if (desc.value.trim().length < 20) { ui.setError(desc, 'Please write at least 20 characters so we can understand the problem.'); bad = true; }
      if (bad) return ui.firstInvalid(e.target);
      const btn = e.target.querySelector('[type=submit]'); ui.busy(btn, true, 'Submitting…'); const pid = $('#d-pool', v).value, p = pid && sel.pool(pid);
      try { await D.submitDispute({ poolId: pid, poolName: p ? p.name : '', type: type.value, description: desc.value.trim() }); ui.busy(btn, false); e.target.reset(); $('#d-count', v).textContent = '0'; ui.formMessage(msg, 'success', BP.isLive() ? 'Your report was submitted. We will reply in Messages.' : 'Your report was saved in this browser. It was not sent to anyone.'); paint(); }
      catch (er) { ui.busy(btn, false); ui.formMessage(msg, 'error', ui.friendlyError(er)); }
    };
  }
  BP.registerPage('help', { render: helpRender, mount: helpMount });

  BP.registerPage('privacy', { render() {
    return `${ui.pageHead('PRIVACY', 'Privacy policy', 'How BulkPool handles your information.')}
<section class="card" style="padding:24px;line-height:1.7">
<p><strong>Last updated:</strong> December 2026</p>
<h2>What we collect</h2><p>Your name, email address and password (stored hashed), optional phone number, profile details you choose to share, pool requests you post, quantities you join with, messages you send, files you attach, and the delivery location you provide for a pool. Exact locations are shown only to a pool's owner and its members; other visitors see an approximate area.</p>
<h2>How we use it</h2><p>To operate accounts, pools, messaging, notifications and verification; to prevent spam and abuse; and to run scheduled alerts you opt into. BulkPool does not process payments.</p>
<h2>Sharing</h2><p>Your display name, pool posts and messages are visible to the people in those pools. We do not sell personal data. Service providers that host the database, store files, send email or SMS/WhatsApp codes, and provide maps/geocoding process only what is needed to provide their service.</p>
<h2>Your choices</h2><p>You can edit your profile, change notification settings, leave a pool before it reaches its minimum, and delete your account from Settings. Deleting your account removes your sign-in and personal details; pools others joined and messages already sent remain under a neutral name so other members' records stay intact.</p>
<h2>Contact</h2><p>Questions about privacy: <a href="mailto:${esc(CFG.supportEmail)}">${esc(CFG.supportEmail)}</a>.</p>
</section>`;
  } });

  BP.registerPage('notfound', { render() { return `${ui.pageHead('404', 'Page not found', '')}${ui.emptyBlock({ icon: 'search', title: 'We could not find that page', text: 'The link may be old or mistyped.', actions: '<a class="btn btn-primary btn-small" href="#home">Go to Overview</a><a class="btn btn-outline btn-small" href="#map">Open the map</a>' })}`; } });
})();
