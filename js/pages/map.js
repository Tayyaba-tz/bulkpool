(function () {
  const BP = window.BP, U = BP.u, ui = BP.ui, { esc, icon, $ } = U, S = BP.state, sel = BP.sel, M = BP.maps;
  let st = null;

  function visiblePools() {
    return S.pools.filter((p) => p.lat != null && p.lng != null && (!st.radius || U.km(S.location, p) <= st.radius));
  }
  function render({ params }) {
    return `${ui.pageHead('LOCAL DEMAND', 'Demand map', 'See what people around you are trying to source.', `<button class="btn btn-outline" type="button" data-action="location">${icon('pin')} <span>${esc(S.location.short)}</span> ${icon('down')}</button><a class="btn btn-primary" href="#post">${icon('plus')} Post demand</a>`)}
<div class="map-layout"><section class="map-canvas live" aria-label="Map of demand pools"><div id="map-el" class="map-el"></div>
<div class="map-toolbar"><div class="field geo-field"><div class="geo-input">${icon('search')}<input id="map-search" type="search" placeholder="Search an area or address" aria-label="Search an area or address" aria-describedby="map-search-hint">${BP.geo.mode() === 'submit' ? '<button class="btn btn-small btn-primary geo-go" type="button" id="map-go">Search</button>' : ''}</div><ul class="geo-list" id="map-list" role="listbox" hidden></ul><span class="sr-only" id="map-search-hint">${BP.geo.mode() === 'typeahead' ? 'Suggestions appear as you type.' : 'Press Enter to search.'}</span><span class="sr-only" id="map-status" aria-live="polite"></span></div>
<div class="map-controls"><label class="select-chip">Radius <select id="radius" aria-label="Radius filter"><option value="0">Any</option><option value="1">1 km</option><option value="5">5 km</option><option value="10">10 km</option><option value="25">25 km</option><option value="50">50 km</option></select></label><button class="btn btn-small btn-outline" type="button" id="near-me">${icon('locate')} Near me</button><label class="toggle-chip"><input type="checkbox" id="heat-toggle"> ${icon('flame')} Heatmap</label></div><div class="form-message" id="map-msg"></div></div>
<div class="map-zoom"><button type="button" id="zoom-in" aria-label="Zoom in">${icon('plus')}</button><button type="button" id="zoom-out" aria-label="Zoom out">${icon('minus')}</button></div>
<div class="map-legend" aria-label="Marker legend"><span><i class="lg open"></i>Open</span><span><i class="lg near"></i>Near MOQ</span><span><i class="lg met"></i>MOQ reached</span></div>
<div class="map-notice" id="map-notice" hidden>${icon('wifioff')}<span>The street basemap could not load. Pool markers still work.</span></div>
<aside class="pool-panel" id="pool-panel" hidden aria-live="polite"></aside></section>
<aside class="map-results card" aria-label="Pools in this area"><div class="results-head"><div><h2>Near ${esc(S.location.short)}</h2><p id="area-count"></p></div><button class="icon-btn" type="button" data-action="location" aria-label="Change location">${icon('settings')}</button></div><div id="area-list"></div></aside></div>
<p class="sr-only" id="params" data-pool="${esc(params.get('pool') || '')}"></p>`;
  }

  async function mount(v, { params }) {
    st = { map: null, markers: new Map(), selected: params.get('pool') || null, radius: 0, heat: false, pin: null, view: v };
    const el = $('#map-el', v);
    try { await M.ensure(); } catch { /* fallback below */ }
    if (!el.isConnected) return;
    if (!M.supported()) { el.innerHTML = `<div class="map-fallback big">${ui.emptyBlock({ icon: 'map', title: 'The interactive map is not available', text: 'Your browser blocked WebGL. The list on the right still shows every pool.' })}</div>`; renderList(v, S.pools); return; }
    const notice = $('#map-notice', v);
    const map = (st.map = M.create(el, { center: S.location, zoom: 11, onBasemapError: () => { notice.hidden = false; }, onTileError: () => { notice.hidden = false; } }));
    map.onStyle(() => addLayers(map));
    map.on('moveend', () => { syncMarkers(); updateList(v); });
    map.on('sourcedata', (e) => { if (e.sourceId === 'pools' && e.isSourceLoaded) { syncMarkers(); updateList(v); } });
    $('#zoom-in', v).onclick = () => map.zoomIn(); $('#zoom-out', v).onclick = () => map.zoomOut();
    $('#radius', v).onchange = (e) => { st.radius = Number(e.target.value); applyData(); drawRadius(); if (st.radius) { const c = M.circleGeoJSON(S.location, st.radius).geometry.coordinates[0]; const b = new maplibregl.LngLatBounds(); c.forEach((p) => b.extend(p)); map.fitBounds(b, { padding: 40, duration: 500 }); } };
    $('#heat-toggle', v).onchange = (e) => { st.heat = e.target.checked; if (map.getLayer('heat')) map.setLayoutProperty('heat', 'visibility', st.heat ? 'visible' : 'none'); };
    const msg = $('#map-msg', v);
    $('#near-me', v).onclick = async (e) => {
      const b = e.currentTarget; ui.busy(b, true, 'Locating…'); ui.formMessage(msg, '', '');
      try { const p = await BP.locate(); setLocation({ label: 'Current location', short: 'Near me', lat: p.lat, lng: p.lng }, 13); ui.formMessage(msg, 'success', 'Showing pools near your current location.'); }
      catch (err) { ui.formMessage(msg, 'error', esc(err.message)); } finally { ui.busy(b, false); }
    };
    const g = BP.geo.attach({ input: $('#map-search', v), list: $('#map-list', v), status: $('#map-status', v), onSelect: (it) => { ui.formMessage(msg, '', ''); setLocation(it, 12); } });
    const go = $('#map-go', v); if (go) go.onclick = () => g.run();
    v.onclick = (e) => {
      const m = e.target.closest('[data-pool]'), c = e.target.closest('[data-cluster]'), r = e.target.closest('[data-select]');
      if (c) { zoomCluster(c); return; }
      if (m) { select(m.dataset.pool, { fly: false }); return; }
      if (r) { select(r.dataset.select, { fly: true }); return; }
      if (e.target.closest('[data-close-panel]')) { select(null); }
      if (e.target.closest('[data-show-all]')) fitAll();
    };
    if (st.selected) { const p = sel.pool(st.selected); if (p) setTimeout(() => select(p.id, { fly: true }), 400); }
  }

  function addLayers(map) {
    if (map.getSource('pools')) return;
    const data = M.toGeoJSON(visiblePools());
    map.addSource('pools', { type: 'geojson', data, cluster: true, clusterRadius: 55, clusterMaxZoom: 14, clusterProperties: { sumQty: ['+', ['get', 'qty']] } });
    map.addSource('heat', { type: 'geojson', data });
    map.addSource('radius', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'radius-fill', type: 'fill', source: 'radius', paint: { 'fill-color': '#f45b38', 'fill-opacity': 0.08 } });
    map.addLayer({ id: 'radius-line', type: 'line', source: 'radius', paint: { 'line-color': '#f45b38', 'line-width': 2, 'line-dasharray': [2, 2] } });
    map.addLayer({ id: 'heat', type: 'heatmap', source: 'heat', layout: { visibility: st.heat ? 'visible' : 'none' }, paint: { 'heatmap-weight': ['interpolate', ['linear'], ['get', 'qty'], 0, 0.2, 200, 1], 'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 0, 1, 14, 3], 'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 0, 12, 14, 60], 'heatmap-opacity': 0.8, 'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(244,91,56,0)', 0.25, '#f9d38a', 0.55, '#f7a23c', 0.85, '#f45b38', 1, '#b52a12'] } });
    map.addLayer({ id: 'pools-hit', type: 'circle', source: 'pools', paint: { 'circle-radius': 1, 'circle-opacity': 0 } });
    drawRadius(); fitAll(true);
  }
  function applyData() {
    const map = st.map; if (!map) return; const d = M.toGeoJSON(visiblePools());
    ['pools', 'heat'].forEach((s) => map.getSource(s) && map.getSource(s).setData(d));
  }
  function drawRadius() {
    const map = st.map, src = map && map.getSource('radius'); if (!src) return;
    src.setData({ type: 'FeatureCollection', features: st.radius ? [M.circleGeoJSON(S.location, st.radius)] : [] });
  }
  function fitAll(initial) {
    const map = st.map, pools = visiblePools(); if (!map || !pools.length) return;
    const near = pools.filter((p) => U.km(S.location, p) < 80);
    const use = near.length ? near : pools; const b = new maplibregl.LngLatBounds(); use.forEach((p) => b.extend([p.lng, p.lat]));
    map.fitBounds(b, { padding: { top: 90, bottom: 60, left: 60, right: 60 }, maxZoom: 13, duration: initial ? 0 : 600 });
  }
  function setLocation(it, zoom) {
    BP.data.setLocation(it); if (!st || !st.map) return; const map = st.map;
    if (st.pin) st.pin.remove(); const d = document.createElement('div'); d.className = 'search-pin'; d.innerHTML = icon('pin'); d.title = it.short || it.label;
    st.pin = new maplibregl.Marker({ element: d, anchor: 'bottom' }).setLngLat([it.lng, it.lat]).addTo(map);
    map.flyTo({ center: [it.lng, it.lat], zoom: zoom || 12 }); drawRadius();
    const h = $('.results-head h2', st.view); if (h) h.textContent = `Near ${S.location.short}`;
    const lb = st.view.querySelector('.page-head [data-action="location"] span'); if (lb) lb.textContent = S.location.short;
    updateList(st.view);
  }
  async function zoomCluster(btn) {
    const map = st.map, src = map.getSource('pools'), id = Number(btn.dataset.cluster);
    const m = [...st.markers.entries()].find(([k]) => k === 'c' + id); if (!m) return;
    try { const z = await src.getClusterExpansionZoom(id); map.easeTo({ center: m[1].getLngLat(), zoom: Math.min(z + 0.5, 16) }); } catch { map.zoomIn(); }
  }
  function syncMarkers() {
    const map = st && st.map; if (!map || !map.getStyle() || !map.getSource('pools') || !map.isSourceLoaded('pools')) return;
    const seen = new Set();
    map.querySourceFeatures('pools').forEach((f) => {
      const p = f.properties, key = p.cluster ? 'c' + p.cluster_id : 'p' + p.id; if (seen.has(key)) return; seen.add(key);
      if (!st.markers.has(key)) st.markers.set(key, new maplibregl.Marker({ element: M.markerEl(f, st.selected), anchor: 'center' }).setLngLat(f.geometry.coordinates).addTo(map));
    });
    st.markers.forEach((m, k) => { if (!seen.has(k)) { m.remove(); st.markers.delete(k); } });
    markSelected();
  }
  function markSelected() { st.markers.forEach((m, k) => m.getElement().classList.toggle('selected', k === 'p' + st.selected)); }
  function inView(p) { const b = st.map.getBounds(); return b.contains([p.lng, p.lat]); }
  function updateList(v) {
    if (!st) return;
    const pools = st.map ? visiblePools().filter(inView) : visiblePools();
    renderList(v, pools);
  }
  function renderList(v, pools) {
    if (!st || !$('#area-list', v)) return;
    pools = [...pools].sort((a, b) => (sel.distance(a) ?? 1e9) - (sel.distance(b) ?? 1e9));
    $('#area-count', v).textContent = `${pools.length} active pool${pools.length === 1 ? '' : 's'} in this area`;
    $('#area-list', v).innerHTML = pools.length ? pools.map((p) => { const stt = sel.status(p); return `<button type="button" class="result-row ${p.id === st.selected ? 'active' : ''}" data-select="${esc(p.id)}"><span class="result-thumb ${p.thumb ? '' : p.art}">${esc(p.symbol)}</span><span><strong>${esc(p.name)}</strong><small>${esc(p.locationLabel || p.city)} · ${p.qty} units${sel.distance(p) != null ? ' · ' + U.fmtKm(sel.distance(p)) : ''}</small></span><span class="pill ${stt.cls}"><i class="dot"></i>${sel.pct(p)}%</span></button>`; }).join('') : ui.emptyBlock({ icon: 'map', title: 'No pools in this part of the map', text: st.radius ? 'Try a larger radius or move the map.' : 'Move the map or zoom out to find pools.', actions: '<button class="btn btn-outline btn-small" type="button" data-show-all>Show all pools</button>' });
  }
  function select(id, { fly } = {}) {
    if (!st || !$('#pool-panel', st.view)) return;
    st.selected = id; const panel = $('#pool-panel', st.view); markSelected();
    st.view.querySelectorAll('.result-row').forEach((r) => r.classList.toggle('active', r.dataset.select === id));
    if (!id) { panel.hidden = true; return; }
    const p = sel.pool(id); if (!p) { panel.hidden = true; return; }
    const s = sel.status(p), price = sel.estPrice(p), own = sel.isMine(p), d = sel.distance(p);
    panel.hidden = false;
    panel.innerHTML = `<button class="icon-btn panel-close" type="button" data-close-panel aria-label="Close details">${icon('x')}</button><div class="panel-top">${ui.thumb(p)}<div><h3>${esc(p.name)}</h3>${ui.pill(s.label, s.cls)}</div></div><p class="panel-meta">${icon('pin')} ${esc(p.locationLabel || p.city)}${d != null ? ' · ' + U.fmtKm(d) : ''}<br>${icon('clock')} ${esc(U.daysLeftLabel(p.deadlineDate))}</p>${ui.progress(p)}<dl class="panel-stats"><div><dt>Demand</dt><dd>${p.qty} units</dd></div><div><dt>MOQ</dt><dd>${p.goal} units</dd></div><div><dt>Est. price</dt><dd>${price != null ? U.money(price) + ' / unit' : 'Not provided'}</dd></div></dl><div class="panel-actions"><a class="btn btn-outline btn-small" href="#order?id=${encodeURIComponent(p.id)}">View details</a>${own ? `<a class="btn btn-primary btn-small" href="#post?edit=${encodeURIComponent(p.id)}">Edit post</a>` : `<a class="btn btn-primary btn-small" href="#participate?id=${encodeURIComponent(p.id)}">Participate</a>`}</div>`;
    if (fly && st.map && p.lat != null) st.map.flyTo({ center: [p.lng, p.lat], zoom: Math.max(st.map.getZoom(), 15) });
  }
  function destroy() { if (st && st.map) { st.markers.forEach((m) => m.remove()); st.map.remove(); } st = null; }
  BP.maps.current = () => st && st.map;
  BP.registerPage('map', { render, mount, destroy });
})();
