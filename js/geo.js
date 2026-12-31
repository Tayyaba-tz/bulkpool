/* Address search (geocoding) and MapLibre helpers. */
(function () {
  const BP = (window.BP = window.BP || {});
  const U = BP.u, CFG = window.BP_CONFIG, { esc, icon } = U;
  const G = (BP.geo = {}), M = (BP.maps = {});

  /* ---------- geocoding ---------- */
  const cache = new Map(); let lastNominatim = 0;
  const cities = new Map(); // address label -> city, as reported by the address service
  const keepCity = (label, a) => { const c = a && (a.city || a.town || a.village); if (label && c) cities.set(label, c); };
  G.cityOf = (label) => cities.get(label) || '';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  G.mode = () => (CFG.geocoder && CFG.geocoder.apiKey ? 'typeahead' : 'submit');
  async function getJson(url, signal) {
    let res; try { res = await fetch(url, { signal, headers: { Accept: 'application/json' } }); } catch (e) { if (e.name === 'AbortError') throw e; throw new Error('Address search is unavailable right now. Check your connection and try again.'); }
    if (res.status === 429) throw new Error('Address search is busy. Wait a moment and try again.');
    if (!res.ok) throw new Error('Address search failed. Try again in a moment.');
    return res.json();
  }
  /* Signed in, lookups go through the server, which caches them, limits them and has a backup provider.
     Returns undefined when the server can't answer, so the browser lookup takes over. */
  async function viaServer(path) {
    if (G.mode() === 'typeahead' || !(BP.isLive && BP.isLive())) return undefined;
    try { return (await BP.api.request('GET', path)).result; } catch { return undefined; }
  }
  G.search = async (q, signal) => {
    q = String(q || '').trim(); if (q.length < 3) return [];
    const key = G.mode() + ':' + q.toLowerCase(); if (cache.has(key)) return cache.get(key);
    let out;
    const found = await viaServer(`/map/geocode?q=${encodeURIComponent(q)}`);
    if (found !== undefined) {
      out = found ? [{ label: found.label, lat: found.lat, lng: found.lng, short: String(found.label).split(',')[0] }] : [];
    } else if (G.mode() === 'typeahead') {
      const j = await getJson(`https://api.geoapify.com/v1/geocode/autocomplete?text=${encodeURIComponent(q)}&limit=5&format=json&apiKey=${encodeURIComponent(CFG.geocoder.apiKey)}`, signal);
      out = (j.results || []).map((r) => (keepCity(r.formatted, r), { label: r.formatted, lat: r.lat, lng: r.lon, short: r.city || r.suburb || r.name || String(r.formatted).split(',')[0] }));
    } else {
      const wait = Math.max(0, 1100 - (Date.now() - lastNominatim)); if (wait) await sleep(wait); lastNominatim = Date.now();
      const j = await getJson(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&q=${encodeURIComponent(q)}`, signal);
      out = (j || []).map((r) => ({ label: r.display_name, lat: parseFloat(r.lat), lng: parseFloat(r.lon), short: String(r.display_name).split(',')[0] }));
    }
    cache.set(key, out); return out;
  };
  G.reverse = async (lat, lng) => {
    const key = `rev:${lat.toFixed(4)},${lng.toFixed(4)}`; if (cache.has(key)) return cache.get(key);
    let label = null;
    const found = await viaServer(`/map/reverse?lat=${lat}&lng=${lng}`);
    if (found) label = found.label;
    else try {
      if (G.mode() === 'typeahead') { const j = await getJson(`https://api.geoapify.com/v1/geocode/reverse?lat=${lat}&lon=${lng}&format=json&apiKey=${encodeURIComponent(CFG.geocoder.apiKey)}`); label = j.results && j.results[0] && j.results[0].formatted; keepCity(label, j.results && j.results[0]); }
      else { const wait = Math.max(0, 1100 - (Date.now() - lastNominatim)); if (wait) await sleep(wait); lastNominatim = Date.now(); const j = await getJson(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}`); label = j && j.display_name; keepCity(label, j && j.address); }
    } catch { label = null; }
    if (label) cache.set(key, label); return label;
  };

  /* Attach address suggestions to an input. */
  G.attach = ({ input, list, status, onSelect, minChars = 3 }) => {
    let items = [], active = -1, ctl = null, token = 0;
    const open = (html) => { list.innerHTML = html; list.hidden = !html; input.setAttribute('aria-expanded', html ? 'true' : 'false'); };
    const render = () => {
      if (!items.length) return open('');
      open(items.map((it, i) => `<li role="option" id="${list.id}-o${i}" aria-selected="${i === active}" class="${i === active ? 'active' : ''}" data-i="${i}"><span class="opt-icon">${icon('pin')}</span><span>${esc(it.label)}</span></li>`).join(''));
    };
    const say = (t) => { if (status) status.textContent = t; };
    const pick = (i) => { const it = items[i]; if (!it) return; items = []; active = -1; open(''); input.value = it.label; say(`Selected ${it.label}`); onSelect(it); };
    async function run() {
      const q = input.value.trim(); if (q.length < minChars) { items = []; open(''); say(''); return; }
      if (ctl) ctl.abort(); ctl = new AbortController(); const my = ++token;
      open(`<li class="opt-note" role="presentation">Searching…</li>`); say('Searching');
      try {
        const r = await G.search(q, ctl.signal); if (my !== token) return; items = r; active = -1;
        if (!r.length) { open(`<li class="opt-note" role="presentation">No places found. Try a different spelling or a larger area.</li>`); say('No places found'); } else { render(); say(`${r.length} suggestions. Use the arrow keys to choose.`); }
      } catch (e) { if (e.name === 'AbortError') return; items = []; open(`<li class="opt-note error" role="presentation">${esc(e.message)}</li>`); say(e.message); }
    }
    const typed = U.debounce(run, 350);
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-autocomplete', 'list'); input.setAttribute('aria-controls', list.id); input.setAttribute('aria-expanded', 'false'); input.setAttribute('autocomplete', 'off');
    input.addEventListener('input', () => { if (G.mode() === 'typeahead') typed(); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' && items.length) { e.preventDefault(); active = (active + 1) % items.length; render(); input.setAttribute('aria-activedescendant', `${list.id}-o${active}`); }
      else if (e.key === 'ArrowUp' && items.length) { e.preventDefault(); active = (active - 1 + items.length) % items.length; render(); input.setAttribute('aria-activedescendant', `${list.id}-o${active}`); }
      else if (e.key === 'Enter') { e.preventDefault(); if (active >= 0) pick(active); else run(); }
      else if (e.key === 'Escape' && !list.hidden) { e.stopPropagation(); items = []; open(''); }
    });
    list.addEventListener('mousedown', (e) => { const li = e.target.closest('[data-i]'); if (li) { e.preventDefault(); pick(Number(li.dataset.i)); } });
    const scope = input.closest('.geo-field') || list.parentElement;
    document.addEventListener('click', (e) => { if (!scope.contains(e.target)) open(''); });
    return { run, clear() { items = []; open(''); input.value = ''; } };
  };

  /* ---------- maps ---------- */
  /* MapLibre loads lazily (see index.html loader); ensure() fetches it on first map use. */
  M.ensure = async () => { if (window.BP_loadMaplibre) await window.BP_loadMaplibre(); return !!window.maplibregl; };
  M.supported = () => { try { const c = document.createElement('canvas'); return !!window.maplibregl && !!(c.getContext('webgl2') || c.getContext('webgl')); } catch { return false; } };
  M.fallbackStyle = () => ({ version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e4eae5' } }] });
  M.stateOf = (p) => (p.qty >= p.goal ? 'met' : p.qty / (p.goal || 1) >= 0.8 ? 'near' : 'open');
  M.COLORS = { open: '#f45b38', near: '#d99a1f', met: '#27846c' };
  M.toGeoJSON = (pools) => ({ type: 'FeatureCollection', features: pools.filter((p) => p.lat != null && p.lng != null).map((p) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [p.lng, p.lat] }, properties: { id: p.id, name: p.name, qty: p.qty, goal: p.goal, state: M.stateOf(p) } })) });
  M.circleGeoJSON = (c, km) => {
    const pts = [], R = 6371, d = km / R, lat = (c.lat * Math.PI) / 180, lng = (c.lng * Math.PI) / 180;
    for (let i = 0; i <= 64; i++) { const b = (i / 64) * 2 * Math.PI; const la = Math.asin(Math.sin(lat) * Math.cos(d) + Math.cos(lat) * Math.sin(d) * Math.cos(b)); const lo = lng + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(lat), Math.cos(d) - Math.sin(lat) * Math.sin(la)); pts.push([(lo * 180) / Math.PI, (la * 180) / Math.PI]); }
    return { type: 'Feature', geometry: { type: 'Polygon', coordinates: [pts] }, properties: {} };
  };
  /* Create a map with the configured vector style and automatic fallback when the basemap cannot load. */
  M.create = (el, o = {}) => {
    const map = new maplibregl.Map({ container: el, style: CFG.mapStyle, center: [o.center.lng, o.center.lat], zoom: o.zoom || 11, interactive: o.interactive !== false, attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false, touchPitch: false });
    map.touchZoomRotate && map.touchZoomRotate.disableRotation();
    let fellBack = false;
    const fall = () => { if (fellBack) return; fellBack = true; try { map.setStyle(M.fallbackStyle()); } catch { /* ignore */ } if (o.onBasemapError) o.onBasemapError(); };
    map.on('error', (e) => { const err = e && e.error; if (!map.isStyleLoaded() && !fellBack && !map.__styleOk) fall(); else if (e && e.sourceId && !fellBack && o.onTileError) o.onTileError(); void err; });
    map.on('style.load', () => { if (!fellBack) map.__styleOk = true; });
    map.__fellBack = () => fellBack;
    /* run fn now and after every style swap */
    map.onStyle = (fn) => { map.on('style.load', fn); if (map.isStyleLoaded()) fn(); };
    return map;
  };
  M.markerEl = (f, selected) => {
    const p = f.properties, b = document.createElement('button'); b.type = 'button';
    if (p.cluster) { b.className = 'bp-cluster'; b.innerHTML = `${p.point_count}<small>${Number(p.sumQty || 0)} units</small>`; b.setAttribute('aria-label', `${p.point_count} pools, ${Number(p.sumQty || 0)} units. Zoom in`); b.dataset.cluster = p.cluster_id; }
    else { b.className = `bp-marker is-${p.state}${selected === p.id ? ' selected' : ''}`; b.dataset.pool = p.id; b.innerHTML = `<i></i><span>+${p.qty} demand</span>`; b.setAttribute('aria-label', `${p.name}, ${p.qty} of ${p.goal} units`); }
    return b;
  };
  /* Small non-interactive map used on Overview. */
  M.mini = async (el, pools, center) => {
    try { await M.ensure(); } catch { /* fall through to fallback */ }
    if (!el.isConnected) return null;
    if (!M.supported()) { el.innerHTML = `<div class="map-fallback">Map preview unavailable in this browser.</div>`; return null; }
    const map = M.create(el, { center, zoom: 9, interactive: false });
    map.onStyle(() => {
      if (map.getSource('pools')) return;
      map.addSource('pools', { type: 'geojson', data: M.toGeoJSON(pools) });
      map.addLayer({ id: 'pools-dot', type: 'circle', source: 'pools', paint: { 'circle-radius': 7, 'circle-color': ['match', ['get', 'state'], 'met', M.COLORS.met, 'near', M.COLORS.near, M.COLORS.open], 'circle-stroke-width': 2, 'circle-stroke-color': '#fff' } });
    });
    const feats = M.toGeoJSON(pools).features;
    if (feats.length > 1) { const b = new maplibregl.LngLatBounds(); feats.forEach((f) => b.extend(f.geometry.coordinates)); map.fitBounds(b, { padding: 18, maxZoom: 12, duration: 0 }); }
    return map;
  };
  /* Click-to-place location picker used on Post a request. */
  M.picker = async (el, { center, point, onPick }) => {
    try { await M.ensure(); } catch { /* fall through to fallback */ }
    if (!el.isConnected) return null;
    if (!M.supported()) { el.innerHTML = `<div class="map-fallback">The map is unavailable in this browser. Use the address search above to choose a location.</div>`; return null; }
    const map = M.create(el, { center: point || center, zoom: point ? 14 : 11 });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    let marker = null;
    const place = (lng, lat) => { if (!marker) { const d = document.createElement('div'); d.className = 'pick-pin'; d.innerHTML = icon('pin'); marker = new maplibregl.Marker({ element: d, anchor: 'bottom', draggable: true }).setLngLat([lng, lat]).addTo(map); marker.on('dragend', () => { const l = marker.getLngLat(); onPick({ lat: l.lat, lng: l.lng, source: 'drag' }); }); } else marker.setLngLat([lng, lat]); };
    if (point) place(point.lng, point.lat);
    map.on('click', (e) => { place(e.lngLat.lng, e.lngLat.lat); onPick({ lat: e.lngLat.lat, lng: e.lngLat.lng, source: 'click' }); });
    map.setPoint = (lat, lng, zoom) => { place(lng, lat); map.flyTo({ center: [lng, lat], zoom: zoom || 14 }); };
    return map;
  };
})();
