/* Data layer: application state, derived values, and two adapters.
   - demo adapter (default): sample data persisted in localStorage. Anything that needs a server
     (auth, one-time codes, verification, account deletion) rejects with NotConnectedError.
   - live adapter: used when BP_CONFIG.apiBase is set; talks to the REST API described in README.md. */
(function () {
  const BP = (window.BP = window.BP || {});
  const U = BP.u, CFG = window.BP_CONFIG;
  const K = (n) => 'bp:' + n;

  /* ---------- tiny event bus ---------- */
  const handlers = {};
  BP.on = (ev, fn) => { (handlers[ev] = handlers[ev] || []).push(fn); };
  BP.emit = (ev, d) => (handlers[ev] || []).forEach((fn) => { try { fn(d); } catch (e) { console.error(e); } });

  class NotConnectedError extends Error {
    constructor(what) { super(`${what} needs the BulkPool server, which is not connected yet.`); this.name = 'NotConnectedError'; this.code = 'not_connected'; }
  }
  class ApiError extends Error {
    constructor(msg, status, code) { super(msg); this.name = 'ApiError'; this.status = status; this.code = code || 'api'; }
  }
  BP.NotConnectedError = NotConnectedError; BP.ApiError = ApiError;
  /* Three modes: 'guest' (browsing without an account), 'demo' (local sandbox with sample data) and
     'member' (signed in, everything goes through the server). */
  const server = () => !!CFG.apiBase;
  const live = () => server() && S.mode === 'member';
  BP.isLive = live; BP.hasServer = server;

  /* ---------- REST client (live mode) ---------- */
  const api = (BP.api = {
    async request(method, path, body, opts = {}) {
      if (!server()) throw new NotConnectedError('This action');
      const headers = { Accept: 'application/json' };
      const tok = S.session && S.session.token;
      if (tok) headers.Authorization = 'Bearer ' + tok;
      let payload;
      if (body instanceof FormData) payload = body; else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
      let res;
      try { res = await fetch(CFG.apiBase.replace(/\/$/, '') + path, { method, headers, body: payload, credentials: 'include', signal: opts.signal }); }
      catch (e) { if (e.name === 'AbortError') throw e; throw new ApiError('Could not reach the server. Check your connection and try again.', 0, 'network'); }
      let data = null; try { data = res.status === 204 ? null : await res.json(); } catch { /* empty body */ }
      if (!res.ok) {
        if (res.status === 401 && S.session && S.session.token && !opts.noAuthRedirect) { S.session = null; U.remove(K('session')); syncMode(); BP.emit('session'); location.hash = '#login?reason=expired'; }
        throw new ApiError((data && (data.detail && (typeof data.detail === 'string' ? data.detail : data.detail[0]?.msg) || data.message)) || `Request failed (${res.status}).`, res.status, data && data.code);
      }
      return data;
    }
  });

  /* ---------- seed data ---------- */
  const ART = { Electronics: 'art-keyboard', 'Home & Living': 'art-bottle', Office: 'art-chair', Packaging: 'art-paper', Other: 'art-paper' };
  const NOW = () => Date.now();
  const ago = (days, hours = 0) => NOW() - days * 86400000 - hours * 3600000;
  const todayAt = (h, m) => { const d = new Date(); d.setHours(h, m, 0, 0); return d.getTime(); };
  function seedPools() {
    return [
      { id: 'bp-2408', name: 'Mechanical Keyboards', subtitle: 'Keychron K8 Pro · Black / RGB', description: 'Hot-swappable 75% wireless mechanical keyboards. Gateron brown switches, RGB backlight, Mac and Windows keycaps included.', cat: 'Electronics', art: 'art-keyboard', symbol: 'K8', qty: 72, goal: 100, moqRange: '100-249', tiers: [{ minQty: 50, unitPrice: 72 }, { minQty: 100, unitPrice: 64 }], locationLabel: 'Gulshan-e-Iqbal, Karachi', city: 'Karachi', lat: 24.9215, lng: 67.0932, seedDays: 6, createdAt: ago(9), owner: 'Hamza R.', ownerId: 'u-hamza', members: 14, link: 'https://example.com/keychron-k8-pro', tracking: 'Community updates', participants: [{ name: 'Sara K.', qty: 12 }, { name: 'Mina A.', qty: 10 }, { name: 'Bilal A.', qty: 8 }], log: [] },
      { id: 'bp-2407', name: 'Insulated Water Bottles', subtitle: '750ml · Stainless steel · 4 colors', description: 'Double-wall vacuum insulated 750ml bottles in matte black, white, green and navy. Keeps drinks cold for 24 hours.', cat: 'Home & Living', art: 'art-bottle', symbol: '750', qty: 188, goal: 200, moqRange: '100-249', tiers: [{ minQty: 100, unitPrice: 9.6 }, { minQty: 200, unitPrice: 8.4 }], locationLabel: 'Saddar, Karachi', city: 'Karachi', lat: 24.8546, lng: 67.0207, seedDays: 2, createdAt: ago(12), owner: 'Sara K.', ownerId: 'u-sara', members: 22, link: '', tracking: 'Supplier-provided updates', participants: [{ name: 'Imran S.', qty: 40 }, { name: 'Noor H.', qty: 30 }, { name: 'Zainab M.', qty: 25 }], log: [] },
      { id: 'bp-2406', name: 'Ergonomic Task Chairs', subtitle: 'Mesh back · Adjustable · Charcoal', description: 'Mesh back task chairs with adjustable lumbar support, armrests and a 5-year frame warranty.', cat: 'Office', art: 'art-chair', symbol: 'OC', qty: 34, goal: 60, moqRange: '50-99', tiers: [{ minQty: 30, unitPrice: 129 }, { minQty: 60, unitPrice: 119 }], locationLabel: 'DHA Phase 5, Karachi', city: 'Karachi', lat: 24.8100, lng: 67.0560, seedDays: 12, createdAt: ago(5), owner: 'Bilal A.', ownerId: 'u-bilal', members: 9, link: '', tracking: 'Organizer updates', participants: [{ name: 'Hira D.', qty: 8 }, { name: 'Usman T.', qty: 6 }], log: [] },
      { id: 'bp-2405', name: 'A4 Recycled Paper', subtitle: '80gsm · 5 reams / pack', description: '80gsm recycled A4 copy paper, 5 reams per pack, suitable for laser and inkjet printers.', cat: 'Office', art: 'art-paper', symbol: 'A4', qty: 50, goal: 50, moqRange: '50-99', tiers: [{ minQty: 25, unitPrice: 20 }, { minQty: 50, unitPrice: 18 }], locationLabel: 'PECHS, Karachi', city: 'Karachi', lat: 24.8700, lng: 67.0600, seedDays: 1, createdAt: ago(14), metAt: ago(1), owner: 'Mina F.', ownerId: 'u-mina', members: 11, link: '', tracking: 'Community updates', participants: [{ name: 'Adeel R.', qty: 15 }, { name: 'Sana Q.', qty: 10 }], log: [] },
      { id: 'bp-2404', name: 'Coffee Packaging Pouches', subtitle: 'Stand-up pouch · 250g · Matte finish', description: 'Matte stand-up pouches with zip seal and degassing valve, 250g size, for small-batch roasters.', cat: 'Packaging', art: 'art-paper', symbol: 'CP', qty: 53, goal: 80, moqRange: '50-99', tiers: [{ minQty: 50, unitPrice: 25 }, { minQty: 80, unitPrice: 22 }], locationLabel: 'Clifton, Karachi', city: 'Karachi', lat: 24.8138, lng: 67.0300, seedDays: 9, createdAt: ago(3), owner: 'Mina F.', ownerId: 'u-mina', members: 7, link: '', tracking: 'Community updates', participants: [{ name: 'Farah L.', qty: 20 }, { name: 'Omar B.', qty: 15 }], log: [] },
      { id: 'mine-demo', name: 'Reusable Canvas Shopper Totes', subtitle: 'Natural cotton canvas · 38 cm · 2-color print', description: 'Natural cotton canvas tote bags, 38 cm, with a two-colour print. Reusable alternative to plastic bags for local shops.', cat: 'Packaging', art: 'art-paper', symbol: 'TOTE', qty: 42, goal: 100, moqRange: '100-249', tiers: [{ minQty: 100, unitPrice: 2.4 }, { minQty: 250, unitPrice: 1.85 }], locationLabel: 'DHA Phase 6, Karachi', city: 'Karachi', lat: 24.7990, lng: 67.0700, seedDays: 8, createdAt: ago(0, 3), owner: 'You', ownerId: 'me', members: 1, link: '', tracking: 'Community updates', participants: [], log: [] }
    ];
  }
  const seedMemberships = () => [
    { poolId: 'bp-2407', qty: 12, ref: 'ORD-0248', note: '', joinedAt: ago(6) },
    { poolId: 'bp-2405', qty: 8, ref: 'ORD-0246', note: '', joinedAt: ago(10) },
    { poolId: 'bp-2408', qty: 2, ref: 'ORD-0242', note: '', joinedAt: ago(4) }
  ];
  const seedConversations = () => [
    { id: 'supplier', name: 'Farhan Khan', sub: 'BulkHub Suppliers', initials: 'FK', role: 'seller', poolId: 'bp-2408', kind: 'direct' },
    { id: 'member', name: 'Sara Khan', sub: 'Water bottle pool', initials: 'SK', role: 'buyer', poolId: 'bp-2407', kind: 'direct' },
    { id: 'support', name: 'Support team', sub: 'Help with orders and pools', initials: 'ST', role: 'support', kind: 'direct' }
  ];
  const seedChats = () => ({
    supplier: [
      { id: 'm1', text: 'Hi Ayesha, we have confirmed the bulk price for the keyboard pool.', mine: false, at: todayAt(10, 14), state: 'sent' },
      { id: 'm2', text: 'Great! Does that include the delivery to Karachi?', mine: true, at: todayAt(10, 17), state: 'sent' },
      { id: 'm3', text: 'Yes, the estimate in the pool includes local delivery.', mine: false, at: todayAt(10, 21), state: 'sent' }
    ],
    member: [{ id: 'm4', text: 'Are we close to the 200 unit MOQ yet?', mine: false, at: todayAt(9, 34), state: 'sent' }],
    support: [{ id: 'm5', text: 'Welcome to BulkPool support. How can we help with your order?', mine: false, at: ago(1), state: 'sent' }]
  });
  const defaultProfile = () => ({ id: 'me', name: 'Ayesha Malik', email: 'ayesha.malik@example.com', phone: '+92 300 123 4567', location: 'Karachi, Pakistan', bio: 'Small business owner. Bringing local makers together.', avatar: '', emailVerified: true, phoneVerified: false, memberSince: '2025' });
  const defaultSettings = () => ({ milestones: true, buyerMessages: true, sellerMessages: true, publicPosts: true });

  /* ---------- state ---------- */
  const S = (BP.state = { mode: 'guest', session: null, profile: null, settings: null, pools: [], memberships: [], conversations: [], chats: {}, convMeta: {}, notifRead: [], location: null, disputes: [], ready: false, loadError: null });
  const persistKeys = ['profile', 'settings', 'pools', 'memberships', 'conversations', 'chats', 'convMeta', 'notifRead', 'disputes'];
  const DK = (n) => 'bp:demo:' + n;   /* demo sandbox data lives under its own prefix, apart from any account */
  function syncMode() { S.mode = S.session && S.session.demo ? 'demo' : S.session && S.session.token ? 'member' : 'guest'; document.body && (document.body.dataset.mode = S.mode); }
  function persist(keys = persistKeys) {
    U.write(K('location'), S.location);
    if (S.mode === 'demo') keys.forEach((k) => { if (k !== 'location') U.write(DK(k), S[k]); });
    else if (S.mode === 'member') U.write(K('notifRead'), S.notifRead);
  }

  function applySeedDeadlines() { S.pools.forEach((p) => { if (p.seedDays != null) p.deadlineDate = U.isoDate(U.addDays(p.seedDays)); }); }
  function loadDemo() {
    const has = U.read(DK('pools'));
    S.pools = has || seedPools(); S.memberships = U.read(DK('memberships')) || seedMemberships();
    S.conversations = U.read(DK('conversations')) || seedConversations(); S.chats = U.read(DK('chats')) || seedChats();
    S.convMeta = U.read(DK('convMeta')) || { member: { unread: 1 } };
    S.profile = U.read(DK('profile')) || defaultProfile(); S.settings = U.read(DK('settings')) || defaultSettings();
    S.disputes = U.read(DK('disputes')) || []; S.notifRead = U.read(DK('notifRead')) || []; applySeedDeadlines(); S.loadError = null;
    if (!has) persist();
  }
  /* Guests browse public pools: from the server when one is configured, otherwise the bundled sample pools (read-only, never saved). */
  async function loadGuest() {
    S.profile = null; S.settings = defaultSettings(); S.memberships = []; S.conversations = []; S.chats = {}; S.convMeta = {}; S.disputes = []; S.notifRead = []; S.loadError = null;
    if (server()) {
      try { const r = await api.request('GET', '/pools', undefined, { noAuthRedirect: true }); S.pools = (r.items || r).map(normalizePool); }
      catch (e) { S.pools = []; S.loadError = e; }
    } else {
      S.pools = seedPools().map((p) => (p.ownerId === 'me' ? { ...p, owner: 'Noor H.', ownerId: 'u-noor', members: 6 } : p)); applySeedDeadlines();
    }
  }
  /* Instant first paint (LCP): show cached pools — or the bundled samples for guests — right away,
     then replace them with fresh server data in the background and re-render the current page. */
  const POOL_CACHE_KEY = 'bp:poolCache';
  function guestSeedPools() { return seedPools().map((p) => (p.ownerId === 'me' ? { ...p, owner: 'Noor H.', ownerId: 'u-noor', members: 6 } : p)); }
  function primeInstantPools() {
    const cached = U.read(POOL_CACHE_KEY);
    if (Array.isArray(cached) && cached.length) { S.pools = cached; applySeedDeadlines(); return; }
    S.pools = guestSeedPools(); applySeedDeadlines();
  }
  async function refreshGuestPools() {
    if (!server() || S.mode !== 'guest') return;
    try {
      const r = await api.request('GET', '/pools', undefined, { noAuthRedirect: true });
      const fresh = (r.items || r).map(normalizePool);
      S.pools = fresh; U.write(POOL_CACHE_KEY, fresh); S.loadError = null;
      BP.emit('change');
    } catch (e) { S.loadError = e; }
  }
  BP.data = {};
  const D = BP.data;

  D.mode = () => S.mode;
  D.canAct = () => S.mode !== 'guest';
  /* True once real (non-sample) data is available; protected pages wait for this in the router. */
  D.ready = () => !!S.ready;
  D.init = async function () {
    S.location = U.read(K('location')) || { ...CFG.defaultLocation };
    S.session = U.read(K('session')); U.remove(K('loggedOut'));
    if (S.session && S.session.token && !server()) S.session = null;       /* a saved token is useless without a server */
    syncMode();
    if (S.mode === 'demo') { loadDemo(); S.ready = true; }
    else if (S.mode === 'member') {
      S.notifRead = U.read(K('notifRead')) || [];
      primeInstantPools();
      S.ready = true;
      D.refresh().catch((e) => { S.loadError = e; if (!S.session) { syncMode(); S.ready = false; loadGuest().then(() => { S.ready = true; BP.emit('change'); }); } });
    } else {
      S.profile = null; S.settings = defaultSettings(); S.memberships = []; S.conversations = []; S.chats = {}; S.convMeta = {}; S.disputes = []; S.notifRead = []; S.loadError = null;
      primeInstantPools();
      S.ready = true;
      if (server()) refreshGuestPools();
    }
    S.ready = true;
  };

  D.refresh = async function () {
    if (!live()) return;
    const [me, pools, orders, convs, notes] = await Promise.all([api.request('GET', '/me'), api.request('GET', '/pools'), api.request('GET', '/orders'), api.request('GET', '/conversations'), api.request('GET', '/notifications').catch(() => ({ items: [] }))]);
    setServerNotes(notes.items || []);
    S.profile = { ...defaultProfile(), ...me, id: String(me.id), avatar: me.avatar || '' }; S.settings = { ...defaultSettings(), ...(me.settings || {}) };
    S.pools = (pools.items || pools).map(normalizePool); S.memberships = (orders.items || orders).map((o) => ({ poolId: o.poolId, qty: o.quantity ?? o.qty, ref: o.ref, note: o.note || '', joinedAt: typeof o.joinedAt === 'number' ? o.joinedAt : o.joinedAt ? Date.parse(o.joinedAt) : NOW() }));
    S.conversations = (convs.items || convs).map(toConversation);
    S.convMeta = {}; (convs.items || convs).forEach((c) => { S.convMeta[String(c.id)] = { unread: c.unread || 0, muted: !!c.muted, archived: !!c.archived }; });
    U.write(POOL_CACHE_KEY, S.pools);
    BP.emit('change');
  };
  function setServerNotes(items) {
    S.serverNotes = items; // ones read on another device count as read here
    S.notifRead = [...new Set([...S.notifRead, ...items.filter((n) => n.read).map((n) => `srv:${n.id}`)])];
  }
  function toConversation(c) { return { id: String(c.id), name: c.name, sub: c.subtitle || '', initials: c.initials || U.initials(c.name), role: c.role || 'buyer', poolId: c.poolId, kind: c.kind || 'direct', preview: c.lastMessage || '' }; }
  function normalizePool(p) { return { members: 0, participants: [], log: [], tiers: [], art: ART[p.cat] || 'art-paper', symbol: (p.name || '').slice(0, 3).toUpperCase(), ...p, qty: p.qty ?? p.demand ?? 0, goal: p.goal ?? p.moq ?? 0 }; }

  /* ---------- selectors ---------- */
  const sel = (BP.sel = {});
  sel.me = () => S.profile || { id: 'guest', name: 'Guest', email: '', phone: '', location: '', bio: '', avatar: '', emailVerified: false, phoneVerified: false, memberSince: '' };
  sel.pool = (id) => S.pools.find((p) => p.id === id);
  sel.isMine = (p) => !!p && S.mode !== 'guest' && !!S.profile && (p.ownerId === 'me' || p.ownerId === S.profile.id);
  sel.remaining = (p) => Math.max(0, p.goal - p.qty);
  sel.pct = (p) => U.pct(p.qty, p.goal);
  sel.status = (p) => {
    const pc = (p.qty / (p.goal || 1)) * 100;
    if (p.qty >= p.goal) return { key: 'met', label: 'MOQ reached', cls: 'blue' };
    if (pc >= 80) return { key: 'near', label: 'Almost there', cls: 'green' };
    return { key: 'open', label: 'Gathering', cls: 'orange' };
  };
  sel.estPrice = (p) => {
    if (!p.tiers || !p.tiers.length) return null;
    const t = [...p.tiers].sort((a, b) => a.minQty - b.minQty); let best = t[0];
    t.forEach((x) => { if (x.minQty <= p.goal) best = x; }); return best.unitPrice;
  };
  sel.distance = (p) => (p.lat == null ? null : U.km(S.location, p));
  sel.visiblePools = () => S.pools.filter((p) => !(sel.isMine(p) && false));
  sel.membership = (poolId) => S.memberships.find((m) => m.poolId === poolId);
  sel.orders = () => S.memberships.map((m) => {
    const p = sel.pool(m.poolId); if (!p) return null;
    const left = U.daysLeft(p.deadlineDate); const pc = sel.pct(p);
    let state = 'Gathering', cls = 'orange';
    if (p.qty >= p.goal) { state = 'MOQ reached'; cls = 'green'; } else if (pc >= 90 && left != null && left <= 3) { state = 'Action needed'; cls = 'yellow'; }
    return { ref: m.ref, poolId: p.id, pool: p, qty: m.qty, joinedAt: m.joinedAt, state, cls, canDelete: p.qty < p.goal };
  }).filter(Boolean);
  sel.activity = (p) => {
    const out = [{ title: 'Pool opened to members', detail: `${p.owner} started this request`, at: p.createdAt, done: true }];
    if (p.tiers && p.tiers.length) out.push({ title: 'Supplier price breaks added', detail: 'Indicative unit pricing by quantity, estimate only', at: p.createdAt + 3600000, done: true });
    if (p.members > 1 || p.qty > 0) out.push({ title: 'Participants joined', detail: `${p.members} member${p.members === 1 ? '' : 's'} · ${p.qty} units pooled`, at: null, done: true });
    (p.log || []).forEach((e) => out.push({ title: e.title, detail: e.detail || '', at: e.at, done: true }));
    const met = p.qty >= p.goal;
    out.push({ title: met ? 'MOQ reached' : 'MOQ target', detail: met ? `${p.goal} unit threshold met` : `${p.goal} units needed · ${sel.remaining(p)} to go`, at: met ? p.metAt || null : null, done: met });
    out.push({ title: 'Members review the next step', detail: 'Only after the group reaches MOQ. No order is placed automatically.', at: null, done: false });
    return out.sort((a, b) => (a.at && b.at ? a.at - b.at : 0));
  };
  sel.convs = () => S.conversations;
  sel.messages = (id) => S.chats[id] || [];
  sel.lastMessage = (id) => { const m = sel.messages(id); return m[m.length - 1] || null; };
  sel.unread = (id) => (S.convMeta[id] && S.convMeta[id].unread) || 0;
  sel.unreadTotal = () => S.conversations.filter((c) => !(S.convMeta[c.id] || {}).deleted && !(S.convMeta[c.id] || {}).muted).reduce((n, c) => n + (sel.unread(c.id) ? 1 : 0), 0);
  sel.counts = () => ({ orders: S.memberships.length, unread: sel.unreadTotal(), notifications: sel.notifications().filter((n) => !S.notifRead.includes(n.id)).length });
  sel.notifications = () => {
    const out = [], st = S.settings || defaultSettings();
    /* Signed in, MOQ-reached and deadline notices come from the server, so they are not repeated here. */
    if (live()) (S.serverNotes || []).forEach((n) => out.push({ id: `srv:${n.id}`, icon: n.kind === 'alert' ? 'trend' : n.kind === 'met' ? 'box' : 'clock', title: n.title, detail: n.body, href: n.poolId ? `#order?id=${n.poolId}` : '#home' }));
    sel.orders().forEach((o) => {
      const p = o.pool, left = U.daysLeft(p.deadlineDate);
      if (st.milestones) {
        if (p.qty >= p.goal && !live()) out.push({ id: `met:${p.id}`, icon: 'box', title: `${p.name} reached its MOQ`, detail: 'Review the next step with your pool', href: `#order?id=${p.id}` });
        else if (p.qty < p.goal && sel.pct(p) >= 80) out.push({ id: `near:${p.id}:${p.qty}`, icon: 'trend', title: `${p.name} is close to MOQ`, detail: `${sel.remaining(p)} units left`, href: `#order?id=${p.id}` });
        if (!live() && p.qty < p.goal && left != null && left >= 0 && left <= 2) out.push({ id: `due:${p.id}:${p.deadlineDate}`, icon: 'clock', title: `${p.name} ends ${left === 0 ? 'today' : `in ${left} day${left === 1 ? '' : 's'}`}`, detail: `${sel.remaining(p)} units still needed`, href: `#order?id=${p.id}` });
      }
    });
    S.conversations.forEach((c) => {
      const meta = S.convMeta[c.id] || {}; if (!sel.unread(c.id) || meta.muted || meta.deleted) return;
      if ((c.role === 'seller' && !st.sellerMessages) || (c.role === 'buyer' && !st.buyerMessages)) return;
      const last = sel.lastMessage(c.id);
      out.push({ id: `msg:${c.id}:${last ? last.id : ''}`, icon: 'chat', title: `${c.name} sent a message`, detail: last ? `“${last.text.slice(0, 60)}” · ${U.timeAgo(last.at)}` : '', href: `#messages?chat=${encodeURIComponent(c.id)}` });
    });
    return out;
  };
  sel.stats = () => {
    const pools = S.pools, orders = sel.orders();
    const weekAgo = NOW() - 7 * 86400000;
    return {
      active: pools.filter((p) => p.qty < p.goal).length, total: pools.length, newThisWeek: pools.filter((p) => p.createdAt >= weekAgo).length,
      units: pools.reduce((n, p) => n + p.qty, 0), cities: new Set(pools.map((p) => String(p.city || '').trim().toLowerCase()).filter(Boolean)).size,
      nearMoq: pools.filter((p) => sel.status(p).key === 'near').length,
      orders: orders.length, attention: orders.filter((o) => o.state === 'Action needed' || o.state === 'MOQ reached').length
    };
  };
  sel.impact = () => {
    const orders = sel.orders(), mine = orders.reduce((n, o) => n + o.qty, 0), pooled = orders.reduce((n, o) => n + o.pool.qty, 0);
    return { joined: orders.length, yourUnits: mine, pooledUnits: pooled, members: orders.reduce((n, o) => n + (o.pool.members || 0), 0), multiple: mine ? pooled / mine : 0, posts: S.pools.filter(sel.isMine).length };
  };
  sel.similar = (draft, excludeId) => {
    const dw = new Set(U.words(`${draft.name || ''} ${draft.description || ''}`)); if (!dw.size && !draft.cat) return [];
    return S.pools.filter((p) => p.id !== excludeId).map((p) => {
      const pw = U.words(`${p.name} ${p.subtitle}`); let hits = 0; pw.forEach((w) => { if (dw.has(w)) hits++; });
      const score = hits * 2 + (draft.cat && draft.cat === p.cat ? 1 : 0) ; return { p, score: hits ? score : 0 };
    }).filter((x) => x.score > 0).sort((a, b) => b.score - a.score).slice(0, 3).map((x) => x.p);
  };

  /* ---------- mutations ---------- */
  const changed = (keys) => { persist(keys); BP.emit('change'); };
  function authRequired(what) { const e = new Error(`Log in to ${what || 'continue'}.`); e.code = 'auth_required'; return e; }
  function validationError(msg) { const e = new Error(msg); e.code = 'validation'; return e; }
  const nextRef = () => 'ORD-' + String(Math.floor(Math.random() * 9000) + 1000);
  function ensureGroup(p) {
    const id = `group:${p.id}`;
    if (!S.conversations.find((c) => c.id === id)) S.conversations.push({ id, name: `${p.name} participants`, sub: `${p.members} buyers · product group`, initials: p.symbol.slice(0, 2), role: 'group', poolId: p.id, kind: 'group' });
    if (!S.chats[id]) S.chats[id] = [{ id: U.uid('m'), text: `Welcome to the ${p.name} participant group. Keep product questions and pool updates here.`, mine: false, at: NOW(), state: 'sent', system: true }];
  }
  D.ensureGroup = (p) => { ensureGroup(p); changed(['conversations', 'chats']); };
  function logEvent(p, title, detail) { p.log = p.log || []; p.log.push({ title, detail, at: NOW() }); if (p.qty >= p.goal && !p.metAt) { p.metAt = NOW(); } }

  D.joinPool = async function (poolId, qty, note = '') {
    if (S.mode === 'guest') throw authRequired('join a pool');
    const n = Number(qty);
    if (!Number.isInteger(n) || n < 1 || n > 100000) throw validationError('Enter a whole number of units between 1 and 100,000.');
    const p = sel.pool(poolId); if (!p) throw validationError('This pool could not be found.');
    if (sel.isMine(p)) throw validationError('This is your own request. Edit it from the Overview page.');
    if (live()) { const had = !!sel.membership(poolId); await api.request('POST', `/pools/${encodeURIComponent(poolId)}/join`, { quantity: n, note }); await D.refresh(); return { pool: sel.pool(poolId), updated: had }; }
    let m = sel.membership(poolId), updated = !!m;
    if (m) { p.qty += n - m.qty; logEvent(p, 'Demand updated', `A member changed their request to ${n} units`); m.qty = n; m.note = note; }
    else { m = { poolId, qty: n, ref: nextRef(), note, joinedAt: NOW() }; S.memberships.push(m); p.qty += n; p.members = (p.members || 0) + 1; logEvent(p, 'A member joined', `${n} units added to the pool`); }
    if (p.qty >= p.goal) logEvent(p, 'MOQ reached', `The pool passed ${p.goal} units`);
    ensureGroup(p); changed();
    return { pool: p, membership: m, updated };
  };
  D.deletePool = async function (poolId) {
    if (S.mode === 'guest') throw authRequired('manage your posts');
    const p = sel.pool(poolId); if (!p || !sel.isMine(p)) throw validationError('You can only delete your own posts.');
    if (live()) { await api.request('DELETE', `/pools/${encodeURIComponent(poolId)}`); await D.refresh(); return; }
    S.pools = S.pools.filter((x) => x.id !== poolId); S.memberships = S.memberships.filter((x) => x.poolId !== poolId); changed();
  };
  D.leavePool = async function (poolId) {
    if (S.mode === 'guest') throw authRequired('manage your orders');
    const p = sel.pool(poolId), m = sel.membership(poolId); if (!p || !m) throw validationError('This order could not be found.');
    if (p.qty >= p.goal) throw validationError('This pool has reached its MOQ, so the order can no longer be deleted here.');
    if (live()) { await api.request('DELETE', `/pools/${encodeURIComponent(poolId)}/membership`); await D.refresh(); return; }
    p.qty = Math.max(0, p.qty - m.qty); p.members = Math.max(0, (p.members || 1) - 1); logEvent(p, 'Demand updated', 'A member left the pool');
    S.memberships = S.memberships.filter((x) => x.poolId !== poolId); changed();
  };
  /* Files go straight to storage through short-lived signed links, then the pool refers to them by id. */
  async function uploadFiles(files, ids) {
    for (const original of files) {
      const f = await compressImage(original);
      const t = await api.request('POST', '/uploads', { filename: f.name, size: f.size });
      ids.push(t.id);
      let res;
      try { res = await fetch(t.uploadUrl, { method: t.method, headers: t.headers, body: f }); }
      catch { throw validationError(`${f.name}: the upload failed. Check your connection and try again.`); }
      if (!res.ok) throw validationError(`${f.name}: the upload was refused. Try again.`);
      await api.request('POST', `/uploads/${t.id}/complete`);
    }
  }
  D.storageUsage = () => (live() ? api.request('GET', '/me/storage') : Promise.resolve(null));
  D.attachmentLink = (poolId, id) => api.request('GET', `/pools/${encodeURIComponent(poolId)}/attachments/${encodeURIComponent(id)}/link`);
  D.removeAttachment = async (poolId, id) => { await api.request('DELETE', `/pools/${encodeURIComponent(poolId)}/attachments/${encodeURIComponent(id)}`); await D.refresh(); };
  D.savePool = async function (payload, editId) {
    if (S.mode === 'guest') throw authRequired('post a request');
    const base = { name: payload.name.trim(), description: payload.description.trim(), subtitle: payload.description.trim().split(/(?<=[.!?])\s/)[0].slice(0, 90), link: payload.link || '', cat: payload.cat, qty: payload.qty, moqRange: payload.moqRange, goal: payload.goal, tiers: payload.tiers, locationLabel: payload.locationLabel, city: payload.city || payload.locationLabel.split(',')[0].trim(), lat: payload.lat, lng: payload.lng, deadlineDate: payload.deadlineDate, tracking: payload.tracking };
    if (live()) {
      const uploadIds = []; let res;
      try {
        await uploadFiles(payload.files || [], uploadIds);
        const fd = new FormData(); fd.append('data', JSON.stringify({ ...base, uploadIds }));
        res = await api.request(editId ? 'PATCH' : 'POST', editId ? `/pools/${encodeURIComponent(editId)}` : '/pools', fd);
      } catch (e) {
        await Promise.allSettled(uploadIds.map((id) => api.request('DELETE', `/uploads/${id}`)));
        throw e;
      }
      await D.refresh(); return sel.pool(res && res.id) || null;
    }
    const attachments = (payload.files || []).map((f) => ({ name: f.name, size: f.size, type: f.type }));
    if (editId) {
      const p = sel.pool(editId); if (!p || !sel.isMine(p)) throw validationError('You can only edit your own requests.');
      const m = sel.membership(p.id), mine = m ? m.qty : Math.max(0, p.qty - (p.participants || []).reduce((n, x) => n + x.qty, 0));
      if (m) m.qty = payload.qty;
      Object.assign(p, base, { qty: p.qty - mine + payload.qty }, { symbol: p.symbol, art: ART[base.cat] || p.art, attachments: attachments.length ? attachments : p.attachments, thumb: payload.thumb || p.thumb }); logEvent(p, 'Request edited', 'The organizer updated the request details'); changed(); return p;
    }
    const p = normalizePool({ ...base, id: U.uid('mine'), art: ART[base.cat] || 'art-paper', symbol: base.name.slice(0, 3).toUpperCase(), owner: 'You', ownerId: 'me', members: 1, participants: [], log: [], createdAt: NOW(), attachments, thumb: payload.thumb || '' });
    S.pools.unshift(p); changed(); return p;
  };
  D.ensureConversation = (c) => {
    if (!S.conversations.find((x) => x.id === c.id)) { S.conversations.push(c); S.chats[c.id] = S.chats[c.id] || []; changed(['conversations', 'chats']); }
    return c.id;
  };
  D.organizerConversation = (p) => D.ensureConversation({ id: `org:${p.id}`, name: p.owner, sub: `Organizer · ${p.name}`, initials: U.initials(p.owner), role: 'seller', poolId: p.id, kind: 'direct' });
  const apiTime = (v) => Date.parse(/(Z|[+-]\d\d:?\d\d)$/.test(v || '') ? v : `${v}Z`) || NOW();
  const fromApi = (m) => ({ id: String(m.id), text: m.text, mine: !!m.mine, at: apiTime(m.createdAt || m.at), state: 'sent' });
  const chatChanged = (id) => { BP.emit('chat', id); BP.emit('change'); };
  D.receiveMessage = (convId, data) => {
    const list = (S.chats[convId] = S.chats[convId] || []), m = fromApi(data);
    if (list.some((x) => x.id === m.id)) return;
    const pending = m.mine && list.find((x) => x.state === 'sending' && x.text === m.text);
    if (pending) Object.assign(pending, m); else list.push(m);
    chatChanged(convId);
  };
  D.syncMessages = async (id) => {
    if (!live()) return;
    const res = await api.request('GET', `/conversations/${encodeURIComponent(id)}/messages`);
    const before = S.chats[id] || [], server = (res.items || res).map(fromApi);
    // Keep messages still on their way or failed: the server does not have them.
    const next = server.concat(before.filter((m) => m.state !== 'sent' && !server.some((x) => x.id === m.id)));
    const sig = (l) => l.map((m) => `${m.id}:${m.state}`).join();
    const same = before.__loaded && sig(before) === sig(next);
    next.__loaded = true; S.chats[id] = next;
    if (!same) chatChanged(id);
  };
  D.syncConversations = async () => {
    if (!live()) return;
    const res = await api.request('GET', '/conversations');
    if (!live()) return;
    const items = res.items || res, before = JSON.stringify([S.conversations, S.convMeta]), stale = [];
    const open = BP.live && BP.live.active();
    const list = items.map((c) => {
      const id = String(c.id), meta = S.convMeta[id] || {}, unread = c.unread || 0;
      S.convMeta[id] = { ...meta, unread, deleted: meta.deleted && !unread };
      const chat = S.chats[id], last = chat && chat.__loaded && chat.filter((m) => m.state === 'sent').pop();
      if (chat && chat.__loaded && (c.lastMessage || '') !== ((last && last.text) || '')) stale.push(id);
      return toConversation(c);
    });
    // Chats opened here that the server has not created yet stay in the list.
    S.conversations = list.concat(S.conversations.filter((c) => !list.some((x) => x.id === c.id)));
    if (open && sel.unread(open)) await D.setConvMeta(open, { unread: 0 });
    if (before !== JSON.stringify([S.conversations, S.convMeta])) BP.emit('change');
    for (const id of stale) await D.syncMessages(id);
  };
  /* Reminders and alert matches are produced by the server's background jobs. */
  D.syncNotifications = async () => {
    if (!live()) return;
    const res = await api.request('GET', '/notifications');
    if (!live()) return;
    const items = res.items || [];
    if (JSON.stringify(items) !== JSON.stringify(S.serverNotes)) { setServerNotes(items); BP.emit('change'); }
  };
  /* "Saved alerts" are the server's saved searches. */
  D.alerts = async () => { const r = await api.request('GET', '/saved-searches'); return (r.items || r).map((a) => ({ id: a.id, keyword: a.keywords, category: a.category, city: a.city })); };
  D.addAlert = (a) => api.request('POST', '/saved-searches', { name: (a.keyword || a.category || a.city).slice(0, 100).padEnd(2, ' '), keywords: a.keyword, category: a.category || null, city: a.city || null, minScore: 30 });
  D.removeAlert = (id) => api.request('DELETE', `/saved-searches/${encodeURIComponent(id)}`);
  D.magicLink = async (email) => { if (!server()) throw new NotConnectedError('Sending a sign-in link'); return api.request('POST', '/auth/magic-link', { email }, { noAuthRedirect: true }); };
  D.magicVerify = async (token) => { if (!server()) throw new NotConnectedError('Signing in'); await setSession(await api.request('POST', '/auth/magic-link/verify', { token }, { noAuthRedirect: true })); };
  /* Swap the session token shortly before it expires. */
  D.refreshSession = async () => {
    if (!live() || !S.session) return;
    let exp; try { exp = JSON.parse(atob(S.session.token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).exp * 1000; } catch { return; }
    if (exp - Date.now() > 10 * 60 * 1000) return;
    const stored = U.read(K('session'), null); // another tab may have refreshed already
    if (stored && stored.token !== S.session.token) { S.session = stored; return; }
    const res = await api.request('POST', '/auth/refresh');
    S.session = { ...S.session, token: res.token }; U.write(K('session'), S.session);
  };
  /* Shrink big photos in the browser to save data; the server checks them again. */
  async function compressImage(file) {
    if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < 600 * 1024 || !window.createImageBitmap) return file;
    try {
      const img = await createImageBitmap(file, { imageOrientation: 'from-image' }), k = Math.min(1, 2048 / Math.max(img.width, img.height));
      const c = Object.assign(document.createElement('canvas'), { width: Math.round(img.width * k), height: Math.round(img.height * k) });
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      const type = file.type === 'image/png' ? 'image/webp' : file.type;
      const blob = await new Promise((done) => c.toBlob(done, type, 0.85));
      if (!blob || blob.type !== type || blob.size >= file.size) return file;
      return new File([blob], file.type === 'image/png' ? file.name.replace(/\.png$/i, '.webp') : file.name, { type });
    } catch { return file; }
  }
  D.changePassword = async (currentPassword, newPassword) => {
    if (!live()) throw new NotConnectedError('Changing your password');
    await api.request('POST', '/me/password', { currentPassword, newPassword });
  };
  D.loadMessages = async (id) => {
    if (!live() || (S.chats[id] && S.chats[id].__loaded)) return;
    const res = await api.request('GET', `/conversations/${encodeURIComponent(id)}/messages`);
    S.chats[id] = (res.items || res).map(fromApi); S.chats[id].__loaded = true; BP.emit('change');
  };
  D.sendMessage = async (convId, text) => {
    if (S.mode === 'guest') throw authRequired('send messages');
    const t = String(text || '').trim(); if (!t) throw validationError('Write a message first.'); if (t.length > 2000) throw validationError('Messages can be up to 2,000 characters.');
    const msg = { id: U.uid('m'), text: t, mine: true, at: NOW(), state: live() ? 'sending' : 'local' };
    S.chats[convId] = S.chats[convId] || []; S.chats[convId].push(msg); BP.emit('change');
    if (live()) {
      try { const res = await api.request('POST', `/conversations/${encodeURIComponent(convId)}/messages`, { text: t }); msg.state = 'sent'; if (res && res.id) { msg.id = String(res.id); const loaded = S.chats[convId].__loaded; S.chats[convId] = S.chats[convId].filter((x) => x === msg || x.id !== msg.id); S.chats[convId].__loaded = loaded; } }
      catch (e) { msg.state = 'failed'; BP.emit('change'); throw e; }
    }
    changed(['chats']); return msg;
  };
  D.retryMessage = async (convId, msgId) => {
    const m = (S.chats[convId] || []).find((x) => x.id === msgId); if (!m) return; m.state = 'sending'; BP.emit('change');
    try { await api.request('POST', `/conversations/${encodeURIComponent(convId)}/messages`, { text: m.text }); m.state = 'sent'; } catch (e) { m.state = 'failed'; BP.emit('change'); throw e; }
    BP.emit('change');
  };
  D.setConvMeta = async (id, patch) => {
    S.convMeta[id] = { ...(S.convMeta[id] || {}), ...patch };
    if (live() && 'unread' in patch && patch.unread === 0) { try { await api.request('POST', `/conversations/${encodeURIComponent(id)}/read`); } catch { /* non-critical */ } }
    changed(['convMeta']);
  };
  D.deleteConversation = (id) => { D.setConvMeta(id, { deleted: true, unread: 0 }); };
  D.markNotifRead = (ids) => {
    if (live() && ids.some((id) => id.startsWith('srv:') && !S.notifRead.includes(id))) api.request('POST', '/notifications/read').catch(() => {});
    S.notifRead = [...new Set([...S.notifRead, ...ids])]; persist(['notifRead']); BP.emit('change'); };
  D.setLocation = (loc) => { S.location = { label: loc.label, short: loc.short || String(loc.label).split(',')[0], lat: loc.lat, lng: loc.lng }; persist(['location']); BP.emit('location'); BP.emit('change'); };

  D.saveProfile = async (patch) => {
    if (S.mode === 'guest') throw authRequired('edit your profile');
    if (live()) { const me = await api.request('PATCH', '/me', patch); S.profile = { ...S.profile, ...me, id: String(me.id) }; BP.emit('change'); return S.profile; }
    S.profile = { ...S.profile, ...patch }; changed(['profile']); return S.profile;
  };
  D.saveSettings = async (settings) => {
    if (S.mode === 'guest') throw authRequired('change settings');
    if (live()) { await api.request('PUT', '/me/settings', settings); S.settings = { ...settings }; BP.emit('change'); return; }
    S.settings = { ...settings }; changed(['settings']);
  };
  D.submitDispute = async (d) => {
    if (S.mode === 'guest') throw authRequired('send a report');
    const ticket = { id: U.uid('case'), ...d, createdAt: NOW(), status: live() ? 'Submitted' : 'Saved on this device only' };
    if (live()) { const r = await api.request('POST', '/support/disputes', d); ticket.id = String((r && r.id) || ticket.id); }
    S.disputes.unshift(ticket); changed(['disputes']); return ticket;
  };

  /* ---------- auth and verification (server required) ---------- */
  const setSession = async (res) => {
    S.session = { token: res.token, user: res.user }; U.write(K('session'), S.session); syncMode();
    if (res.user) S.profile = { ...defaultProfile(), ...res.user, id: String(res.user.id) };
    S.notifRead = U.read(K('notifRead')) || []; BP.emit('session');
    await D.refresh();
  };
  D.login = async (email, password) => { if (!server()) throw new NotConnectedError('Signing in'); await setSession(await api.request('POST', '/auth/login', { email, password }, { noAuthRedirect: true })); };
  D.signup = async (name, email, password) => { if (!server()) throw new NotConnectedError('Creating an account'); await setSession(await api.request('POST', '/auth/signup', { name, email, password }, { noAuthRedirect: true })); };
  D.requestOtp = async (email) => { if (!server()) throw new NotConnectedError('Sending a one-time code'); return api.request('POST', '/auth/otp/request', { email }, { noAuthRedirect: true }); };
  D.verifyOtp = async (email, code) => { if (!server()) throw new NotConnectedError('Checking a one-time code'); await setSession(await api.request('POST', '/auth/otp/verify', { email, code }, { noAuthRedirect: true })); };
  D.requestReset = async (email) => { if (!server()) throw new NotConnectedError('Password reset'); return api.request('POST', '/auth/password/reset', { email }, { noAuthRedirect: true }); };
  /* The server revokes every session on success, so a signed-in browser is signed out too. */
  D.confirmReset = async (token, newPassword) => {
    if (!server()) throw new NotConnectedError('Password reset');
    await api.request('POST', '/auth/password/reset/confirm', { token, newPassword }, { noAuthRedirect: true });
    if (S.mode === 'member') await D.logout();
  };
  /* The local demo: a self-contained sandbox with sample data. It never talks to the server. */
  D.startDemo = () => { S.session = { demo: true }; U.write(K('session'), S.session); syncMode(); loadDemo(); BP.emit('session'); BP.emit('change'); };
  const toGuest = async () => { S.session = null; U.remove(K('session')); syncMode(); await loadGuest(); BP.emit('session'); BP.emit('change'); };
  D.logout = async () => {
    if (S.mode === 'member') { try { await api.request('POST', '/auth/logout', undefined, { noAuthRedirect: true }); } catch { /* clear locally anyway */ } }
    await toGuest();
  };
  D.deleteAccount = async () => {
    if (!live()) throw new NotConnectedError('Deleting your account');
    await api.request('DELETE', '/me'); U.remove(K('notifRead')); await toGuest();
  };
  D.sendPhoneCode = async (phone) => { if (!live()) throw new NotConnectedError('Phone verification'); return api.request('POST', '/me/verification/phone', { phone }); };
  D.confirmPhone = async (code) => { if (!live()) throw new NotConnectedError('Phone verification'); const r = await api.request('POST', '/me/verification/phone/confirm', { code }); S.profile.phoneVerified = true; if (r && r.phone) S.profile.phone = r.phone; BP.emit('change'); return r; };
  D.resetDemo = () => { Object.keys(localStorage).filter((k) => k.startsWith('bp:demo:')).forEach((k) => localStorage.removeItem(k)); S.location = { ...CFG.defaultLocation }; loadDemo(); BP.emit('location'); BP.emit('change'); };
  D.isLoggedIn = D.canAct;
})();
