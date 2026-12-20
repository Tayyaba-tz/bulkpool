(function () {
  const BP = window.BP;
  async function start() {
    BP.initChrome();
    try { await BP.data.init(); } catch (e) { console.error(e); }
    if (!location.hash) { location.replace(BP.data.isLoggedIn() ? '#home' : '#login'); }
    await BP.render();
    BP.updateChrome();
    if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
      navigator.serviceWorker.register('sw.js').catch((e) => console.warn('Service worker not registered:', e.message));
    }
  }
  start();
})();
