/* Live chat for signed-in users.
   The open conversation listens on a WebSocket. A light poll refreshes unread badges and
   previews, and stands in for the socket whenever it is not connected. */
(function () {
  const BP = window.BP, D = BP.data, CFG = window.BP_CONFIG;
  const POLL_MS = 5000, MAX_WAIT_MS = 30000;
  let watched = null, socket = null, connected = false, retry = null, wait = 1000, busy = false;

  const token = () => { const s = BP.state.session; return s && s.token; };

  function close() {
    clearTimeout(retry); retry = null; connected = false;
    const s = socket; socket = null;
    if (s) { s.onopen = s.onmessage = s.onclose = null; s.close(); }
  }

  function connect() {
    close();
    if (!watched || !BP.isLive() || !('WebSocket' in window)) return;
    const id = watched;
    const url = `${CFG.apiBase.replace(/\/$/, '').replace(/^http/, 'ws')}/ws/conversations/${encodeURIComponent(id)}?token=${encodeURIComponent(token())}`;
    socket = new WebSocket(url);
    socket.onopen = () => { connected = true; wait = 1000; D.syncMessages(id).catch(() => {}); }; // catch up on anything missed
    socket.onmessage = (e) => {
      let m; try { m = JSON.parse(e.data); } catch { return; }
      if (m.type === 'message_created') D.receiveMessage(id, m.data);
    };
    socket.onclose = () => { connected = false; socket = null; retry = setTimeout(connect, wait); wait = Math.min(wait * 2, MAX_WAIT_MS); };
  }

  let ticks = 0;
  async function poll() {
    if (busy || document.hidden || !BP.isLive()) return;
    busy = true;
    try {
      await D.refreshSession();
      await D.syncConversations();
      if (ticks++ % 6 === 0) await D.syncNotifications(); // every 30 s
      if (watched && !connected) await D.syncMessages(watched);
    } catch { /* offline or signed out: the next tick tries again */ }
    finally { busy = false; }
  }

  BP.live = {
    /* The messages page says which conversation is open (null when none). */
    watch(id) { if (id === watched && (socket || retry)) return; watched = id || null; wait = 1000; connect(); },
    stop() { watched = null; close(); },
    active: () => watched,
    connected: () => connected
  };
  BP.on('session', () => { if (!BP.isLive()) BP.live.stop(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  setInterval(poll, POLL_MS);
})();
