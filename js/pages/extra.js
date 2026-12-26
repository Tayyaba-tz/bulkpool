/* Password-reset confirmation and supplier quotes. */
(function () {
  const BP = window.BP;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const field = (id, label, attrs) => `<div class="field"><label for="${id}">${label}</label><input id="${id}" ${attrs}></div>`;
  const page = (inner) => `<div class="card info-card" style="max-width:640px;margin:24px auto">${inner}<p id="x-msg" role="alert"></p></div>`;

  BP.registerPage('reset-password', {
    render: () => page(`<h2>Set a new password</h2><form id="x-form">${field('x-pass', 'New password (8+ characters)', 'type="password" minlength="8" maxlength="128" required autocomplete="new-password"')}<button class="btn btn-primary">Save password</button></form>`),
    mount(v, { params }) {
      v.querySelector('#x-form').onsubmit = async (e) => {
        e.preventDefault();
        const msg = v.querySelector('#x-msg');
        try {
          await BP.api.request('POST', '/auth/password/reset/confirm', { token: params.get('token'), newPassword: v.querySelector('#x-pass').value }, { noAuthRedirect: true });
          msg.textContent = 'Password changed. You can now log in.';
          setTimeout(() => BP.go('#login'), 1200);
        } catch (er) { msg.textContent = er.message; }
      };
    }
  });

  BP.registerPage('quotes', {
    render({ params }) {
      const p = BP.sel.pool(params.get('id'));
      const form = BP.sel.isMine(p) ? `<h3>Add a quote</h3><form id="x-form">${field('q-name', 'Supplier', 'required minlength="2"')}${field('q-moq', 'Supplier minimum order', 'type="number" min="1" required')}${field('q-price', 'Unit price', 'type="number" min="0.01" step="0.01" required')}${field('q-ship', 'Shipping (total)', 'type="number" min="0" step="0.01" value="0"')}${field('q-tax', 'Tax %', 'type="number" min="0" max="100" step="0.01" value="0"')}<button class="btn btn-primary">Add quote</button></form>` : '';
      return page(`<h2>Supplier quotes${p ? ': ' + esc(p.name) : ''}</h2><div id="x-list">Loading…</div>${form}`);
    },
    async mount(v, { params }) {
      const path = `/pools/${encodeURIComponent(params.get('id'))}/quotes`;
      const list = v.querySelector('#x-list'), msg = v.querySelector('#x-msg'), form = v.querySelector('#x-form');
      const load = async () => {
        if (!BP.isLive()) { list.textContent = 'Log in to a connected account to see quotes.'; return; }
        try {
          const { items } = await BP.api.request('GET', path);
          list.innerHTML = items.map((q) => `<p><strong>${esc(q.supplierName)}</strong><br>Minimum ${esc(q.moq)} · ${(q.tiers || []).map((t) => `${esc(t.minQty)}+ at ${esc(t.unitPrice)}`).join(', ')} · shipping ${esc(q.shipping)} · tax ${esc(q.taxPercent)}%</p>`).join('') || 'No quotes yet.';
        } catch (er) { list.textContent = er.message; }
      };
      if (form) form.onsubmit = async (e) => {
        e.preventDefault();
        const n = (id) => Number(v.querySelector(id).value);
        try {
          await BP.api.request('POST', path, { supplierName: v.querySelector('#q-name').value, moq: n('#q-moq'), shipping: n('#q-ship'), taxPercent: n('#q-tax'), tiers: [{ minQty: n('#q-moq'), unitPrice: n('#q-price') }] });
          form.reset(); msg.textContent = ''; await load();
        } catch (er) { msg.textContent = er.message; }
      };
      await load();
    }
  });
})();
