/* BulkPool service worker: caches the app shell for offline use. Never caches API calls or map tiles. */
const VERSION = 'bp-shell-v26';
const SHELL = ['./', 'index.html', 'offline.html', 'styles.css', 'css/extra.css', 'css/fonts.css', 'manifest.webmanifest', 'robots.txt', 'sitemap.xml', 'favicon.ico', 'vendor/maplibre-gl.js', 'vendor/maplibre-gl.css',
  'js/config.js', 'js/utils.js', 'js/data.js', 'js/live.js', 'js/features.js', 'js/components.js', 'js/geo.js', 'js/layout.js', 'js/main.js',
  'js/pages/overview.js', 'js/pages/map.js', 'js/pages/pool.js', 'js/pages/post.js', 'js/pages/messages.js', 'js/pages/account.js', 'js/pages/static.js', 'js/pages/auth.js',
  'fonts/space-grotesk-latin-400-normal.woff2', 'fonts/space-grotesk-latin-500-normal.woff2', 'fonts/space-grotesk-latin-600-normal.woff2', 'fonts/space-grotesk-latin-700-normal.woff2',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/maskable-512.png', 'icons/apple-touch-icon.png', 'icons/favicon.svg'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', (e) => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url); if (url.origin !== location.origin || url.pathname.startsWith('/api/')) return;   // tiles, geocoding and API stay on the network
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then((r) => { const copy = r.clone(); caches.open(VERSION).then((c) => c.put('index.html', copy)); return r; }).catch(() => caches.match('index.html').then((r) => r || caches.match('offline.html'))));
    return;
  }
  // Network first, so pages and styles always match; the cache is only for offline use.
  e.respondWith(fetch(req).then((r) => { if (r && r.ok) { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); } return r; }).catch(() => caches.match(req)));
});

self.addEventListener('push', (e) => {
  let data = {}; try { data = e.data.json(); } catch { /* empty push */ }
  e.waitUntil(self.registration.showNotification(data.title || 'BulkPool', { body: data.body || '', icon: 'icons/icon-192.png', data: { url: data.url || '#home' } }));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = new URL(`index.html${e.notification.data.url}`, self.registration.scope).href;
  e.waitUntil(clients.openWindow(url));
});
