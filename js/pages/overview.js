(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $ } = U, S = BP.state, sel = BP.sel, D = BP.data;
  const F = { q: '', cat: 'All pools', status: 'all', dist: 'all', sort: 'nearest', panel: false };
  const CATS = ['Electronics', 'Home & Living', 'Office', 'Packaging'];
  let mini = null, miniIdle = null;

  function filtered() {
    const q = F.q.trim().toLowerCase();
    let list = S.pools.filter((p) => {
      if (q && !`${p.name} ${p.subtitle} ${p.locationLabel || ''} ${p.city || ''} ${p.owner} ${p.cat}`.toLowerCase().includes(q)) return false;
      if (F.cat !== 'All pools' && p.cat !== F.cat) return false;
      if (F.status !== 'all' && sel.status(p).key !== F.status) return false;
      if (F.dist !== 'all') { const d = sel.distance(p); if (d == null || d > Number(F.dist)) return false; }
      return true;
    });
    const by = { nearest: (a, b) => (sel.distance(a) ?? 1e9) - (sel.distance(b) ?? 1e9), progress: (a, b) => sel.pct(b) - sel.pct(a), ending: (a, b) => (U.daysLeft(a.deadlineDate) ?? 1e9) - (U.daysLeft(b.deadlineDate) ?? 1e9), newest: (a, b) => b.createdAt - a.createdAt };
    return list.sort(by[F.sort] || by.nearest);
  }
  function card(p) {
    const own = sel.isMine(p), st = sel.status(p), d = sel.distance(p), hidden = own && !S.settings.publicPosts;
    return `<article class="pool-card card ${own ? 'own-post-card' : 'community-post-card'}" data-pool-id="${esc(p.id)}">${ui.thumb(p)}<div class="pool-info"><div class="pool-title-row"><a class="pool-title" href="#order?id=${encodeURIComponent(p.id)}">${esc(p.name)}</a>${ui.pill(st.label, st.cls)}${own ? '<span class="owner-badge">Your post</span>' : ''}${hidden ? '<span class="owner-badge quiet">Hidden from others</span>' : ''}</div><div class="pool-meta"><span>${icon('users')}${p.qty} requested</span><span>${icon('pin')}${esc(p.locationLabel || p.city || '')}${d != null ? ' · ' + U.fmtKm(d) : ''}</span><span>${icon('clock')}${esc(U.daysLeftLabel(p.deadlineDate))}</span></div><small class="seller-line">Seller / organizer: ${esc(p.owner || 'Community member')}</small></div><div class="pool-card-actions">${ui.progress(p)}${own ? `<a class="btn btn-outline btn-small" href="#post?edit=${encodeURIComponent(p.id)}">${icon('edit')} Edit post</a>` : `<a class="btn btn-primary btn-small" href="#participate?id=${encodeURIComponent(p.id)}">Participate</a>`}</div></article>`;
  }
  function listHtml() {
    const list = filtered();
    if (!S.pools.length) return ui.emptyBlock({ icon: 'box', title: 'No pools yet', text: 'Be the first to post what you need and others nearby can join.', actions: '<a class="btn btn-primary btn-small" href="#post">Post a request</a>' });
    if (!list.length) return ui.emptyBlock({ icon: 'search', title: 'No pools match those filters', text: 'Try a different search, or clear the filters to see every pool.', actions: '<button class="btn btn-outline btn-small" type="button" data-action="reset-filters">Clear filters</button><a class="btn btn-primary btn-small" href="#post">Post a request</a>' });
    return list.map(card).join('');
  }
  const pad = (n) => String(n).padStart(2, '0');

  function render() {
    const st = sel.stats(), imp = sel.impact(), me = sel.me(), orders = sel.orders(), first = (me.name || '').split(' ')[0] || 'there', guest = D.mode() === 'guest';
    const metric = (t, ic, v, note) => `<article class="metric card"><div class="metric-top"><span>${t}</span><i class="metric-icon">${icon(ic)}</i></div><div class="metric-value">${v}</div><div class="metric-note">${note}</div></article>`;
    return `<section class="dashboard-hero"><div class="hero-copy"><div class="hero-label"><i></i> ${guest ? 'Collective buying, made simple' : `Welcome back, ${esc(first)}`}</div><h1>Better buying<br>starts together.</h1><p>Your demand has more power when it moves as one.</p><div class="hero-buttons"><a class="btn btn-primary" href="#post">${icon('plus')} Post what you need</a><a class="btn btn-ghost" href="#map">Explore the map ${icon('map')}</a></div></div><div class="hero-art" aria-hidden="true"><div class="hero-ring"></div><div class="hero-orb">+</div><i class="hero-node"></i><i class="hero-node n2"></i><i class="hero-node n3"></i><div class="hero-chip"><b>${S.pools.length} groups</b> · building momentum</div></div></section>
<div class="metrics-row">${metric('Active demand pools', 'users', pad(st.active), `<span class="up">+${st.newThisWeek}</span> new this week`)}${metric('Units grouped', 'box', st.units.toLocaleString(), `Across ${st.cities || 0} ${st.cities === 1 ? 'city' : 'cities'}`)}${metric('Pools near MOQ', 'trend', pad(st.nearMoq), st.nearMoq ? 'One more join can unlock bulk pricing' : 'None close to MOQ right now')}${guest ? metric('Members pooling', 'users', S.pools.reduce((n, p) => n + (p.members || 0), 0), 'Across all open pools') : metric('Your active orders', 'clock', pad(st.orders), st.attention ? `${st.attention} need${st.attention === 1 ? 's' : ''} your attention` : 'Nothing needs action')}</div>
<div class="dashboard-grid"><section aria-labelledby="find-h"><div class="section-heading"><div><h2 id="find-h">Find your next pool</h2><p>Shared requests, ready to grow.</p></div><div class="searchbar-row"><label class="search-box">${icon('search')}<input id="pool-search" type="search" placeholder="Search products or city…" aria-label="Search pools" value="${esc(F.q)}"></label></div></div>
<div class="filter-row" role="group" aria-label="Category filters"><button type="button" class="filter-chip ${F.cat === 'All pools' ? 'active' : ''}" data-filter="All pools" aria-pressed="${F.cat === 'All pools'}">All pools <span>${pad(S.pools.length)}</span></button>${CATS.map((c) => `<button type="button" class="filter-chip ${F.cat === c ? 'active' : ''}" data-filter="${esc(c)}" aria-pressed="${F.cat === c}">${esc(c)}</button>`).join('')}<button type="button" class="filter-chip" data-action="toggle-filters" aria-expanded="${F.panel}" aria-controls="filter-panel">${icon('settings')} Filters</button></div>
<div class="filter-panel ${F.panel ? 'show' : ''}" id="filter-panel"><label>MOQ status <select id="status-filter"><option value="all">Any status</option><option value="open" ${F.status === 'open' ? 'selected' : ''}>Gathering</option><option value="near" ${F.status === 'near' ? 'selected' : ''}>Almost there</option><option value="met" ${F.status === 'met' ? 'selected' : ''}>MOQ reached</option></select></label><label>Nearest <select id="distance-filter"><option value="all">Any distance</option><option value="5" ${F.dist === '5' ? 'selected' : ''}>Within 5 km</option><option value="10" ${F.dist === '10' ? 'selected' : ''}>Within 10 km</option></select></label><label>Sort by <select id="sort-filter"><option value="nearest" ${F.sort === 'nearest' ? 'selected' : ''}>Nearest first</option><option value="progress" ${F.sort === 'progress' ? 'selected' : ''}>Most progress</option><option value="ending" ${F.sort === 'ending' ? 'selected' : ''}>Ending soon</option><option value="newest" ${F.sort === 'newest' ? 'selected' : ''}>Newest</option></select></label><button class="btn btn-small btn-outline" type="button" data-action="reset-filters">Reset</button></div>
<p class="result-count" id="result-count" aria-live="polite"></p><div class="pool-list" id="pool-list">${listHtml()}</div></section>
<aside class="side-column">${guest ? `<section class="join-card card"><h3>Take part in a pool</h3><p>Browse freely. When you are ready to join a pool or post a request, log in so your activity is saved to your account.</p><a class="btn btn-primary full" href="#login">Log in</a><a class="btn btn-outline full" href="#signup">Create account</a><a class="join-demo" href="#demo">Explore the local demo</a></section>` : `<section class="impact-card card"><div class="impact-title">Your pool effect <span>${imp.joined ? 'FROM YOUR ORDERS' : ''}</span></div>${imp.joined ? `<div class="impact-main"><strong>${imp.multiple.toFixed(1)}×</strong><p>more units in your pools than you asked for alone</p></div><div class="impact-stats"><div class="impact-stat"><span>Pools joined</span><strong>${pad(imp.joined)}</strong></div><div class="impact-stat"><span>Members alongside you</span><strong>${imp.members}</strong></div></div>` : `<div class="impact-main"><p>Join a pool to see how your demand adds up with others.</p></div>`}</section>
<section class="order-widget card"><div class="widget-head"><h3>Your current orders</h3><a href="#orders">See all ${icon('trend')}</a></div>${orders.length ? orders.slice(0, 2).map((o) => `<a class="order-mini" href="#order?id=${encodeURIComponent(o.poolId)}"><span class="order-symbol">${esc(o.pool.symbol)}</span><span><strong>${esc(o.pool.name)}</strong><small>${esc(o.ref)} · ${o.qty} units</small></span>${ui.pill(o.state, o.cls)}</a>`).join('') : `<p class="muted-note">You have not joined a pool yet.</p>`}</section>`}<section class="impact-card card"><div class="section-heading"><div><h2 class="mini-h">Nearby activity</h2><p>People pooling around you</p></div><a class="text-link" href="#map">Open map</a></div><div class="quick-map live" id="mini-map" aria-label="Map of nearby pools"></div><p class="mini-map-label">${esc(S.location.short)} · ${S.pools.length} pool${S.pools.length === 1 ? '' : 's'}</p></section></aside></div>`;
  }
  function refreshList(v) {
    if (!$('#pool-list', v)) return;
    const list = filtered(); $('#pool-list', v).innerHTML = listHtml();
    $('#result-count', v).textContent = `${list.length} of ${S.pools.length} pools shown`;
  }
  function mount(v) {
    refreshList(v);
    const el = $('#mini-map', v);
    if (el) {
      if (BP.maps.supported()) {
        /* Lazy-init the mini map: creating it on load blocks the main thread (Lighthouse TBT/long tasks).
           It now starts when it scrolls into view, or after the page goes idle — whichever comes first. */
        let started = false;
        const startMini = () => {
          if (started || !el.isConnected) return; started = true;
          if (miniObs) miniObs.disconnect();
          try { mini = BP.maps.mini(el, S.pools, S.location); el.addEventListener('click', () => BP.go('#map')); el.style.cursor = 'pointer'; } catch (e) { console.error(e); }
        };
        const miniObs = ('IntersectionObserver' in window) ? new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) startMini(); }, { rootMargin: '240px' }) : null;
        if (miniObs) miniObs.observe(el); else startMini();
        const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 1200));
        idle(startMini, { timeout: 2500 });
        miniIdle = idle;
      }
      else el.innerHTML = `<div class="map-fallback">${S.pools.slice(0, 3).map((p) => `<a href="#order?id=${esc(p.id)}">${esc(p.name)}</a>`).join('')}</div>`;
    }
    const upd = U.debounce(() => refreshList(v), 120);
    v.oninput = (e) => { if (e.target.id === 'pool-search') { F.q = e.target.value; upd(); } };
    v.onchange = (e) => { const id = e.target.id; if (id === 'status-filter') F.status = e.target.value; else if (id === 'distance-filter') F.dist = e.target.value; else if (id === 'sort-filter') F.sort = e.target.value; else return; refreshList(v); };
    v.onclick = (e) => {
      const chip = e.target.closest('[data-filter]');
      if (chip) { F.cat = chip.dataset.filter; v.querySelectorAll('[data-filter]').forEach((c) => { const on = c.dataset.filter === F.cat; c.classList.toggle('active', on); c.setAttribute('aria-pressed', on); }); refreshList(v); return; }
      const a = e.target.closest('[data-action]'); if (!a) return;
      if (a.dataset.action === 'toggle-filters') { F.panel = !F.panel; $('#filter-panel', v).classList.toggle('show', F.panel); a.setAttribute('aria-expanded', F.panel); }
      if (a.dataset.action === 'reset-filters') { Object.assign(F, { q: '', cat: 'All pools', status: 'all', dist: 'all', sort: 'nearest' }); BP.rerender(); }
    };
  }
  BP.registerPage('home', { render, mount, destroy() { if (mini) { mini.remove(); mini = null; } if (window.cancelIdleCallback && miniIdle) window.cancelIdleCallback(miniIdle); } });
})();
