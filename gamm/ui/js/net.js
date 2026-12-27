// Çekirdekle tek bağlantı. Koparsa kendiliğinden bağlanır; "hello" ile tam eşitlenir.
const handlers = new Map(), waiting = new Map();
let ws = null, n = 0, delay = 300;
export let online = false;

export function on(type, fn) {
  if (!handlers.has(type)) handlers.set(type, new Set());
  handlers.get(type).add(fn); return () => handlers.get(type).delete(fn);
}

function emit(type, data, ev) {
  for (const fn of handlers.get(type) || []) {
    try { fn(data, ev); } catch (e) { console.error(`[${type}]`, e); }      // bir parçanın hatası diğerini durdurmaz
  }
}

export function connect() {
  const s = ws = new WebSocket(`ws://${location.host}/ws`), birak = setTimeout(() => { if (!online || ws !== s) koptu(); }, 7000); let bitti = false;      // askıda kalan bağlantı beklenmez
  ws.binaryType = 'arraybuffer';
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.type === 'reply') {
      const w = waiting.get(msg.corr); waiting.delete(msg.corr);
      if (w) msg.ok ? w.ok(msg.data) : w.no(new Error(msg.error));
      return;
    }
    if (msg.type === 'hello') { clearTimeout(birak); online = true; document.body.dataset.hat = 'var'; delay = 300; }
    emit(msg.type, msg.data, msg);
  };
  const koptu = s.onclose = () => {
    if (bitti) return; bitti = true; clearTimeout(birak); s.onmessage = null; try { s.close(); } catch { /* zaten kapalı */ }
    const was = online; online = false; document.body.dataset.hat = 'yok';
    if (was) emit('offline', {});
    for (const w of waiting.values()) w.no(new Error('Bağlantı koptu'));
    waiting.clear();
    setTimeout(connect, delay); delay = Math.min(delay * 1.7, 5000);
  };
}

export function call(type, data = {}) {
  return new Promise((ok, no) => {
    if (!online) return no(new Error('GAMM çekirdeğine bağlı değil'));
    const id = String(++n);
    waiting.set(id, { ok, no });
    ws.send(JSON.stringify({ type, id, data }));
  });
}
export function voice(op, extra = {}) { if (online) ws.send(JSON.stringify({ type: 'voice', data: { op, ...extra } })); }
export function audio(buf) { if (online) ws.send(buf); }
