// Açık WhatsApp Web / Instagram sayfasını okur. Yalnızca OKUR: tıklama ve yazma hesap.py'dedir.
// Site değişirse düzeltilecek tek yer burasıdır. Üretilmiş sınıf adları yerine data-testid, aria ve yapı kullanılır.
(() => {
  const all = (s, r = document) => [...r.querySelectorAll(s)], one = (s, r = document) => r.querySelector(s), tidy = (s) => (s || '').replace(/[\u200e\u200f\u202a-\u202e]/g, '').replace(/\s+/g, ' ').trim();
  const outer = (l) => l.filter((n) => !l.some((m) => m !== n && m.contains(n))), top = (n) => n.getBoundingClientRect().top, body = () => tidy(document.body?.innerText).slice(0, 4000).toLowerCase();
  // Emoji resimleri metne geri çevrilir; satır sonları korunur.
  const read = (n) => { const c = n.cloneNode(true); all('img', c).forEach((i) => i.replaceWith(i.dataset.plainText || i.alt || '')); all('br', c).forEach((b) => b.replaceWith('\n')); return c.textContent.replace(/[\u200e\u200f]/g, '').trim(); };
  // ---- çıkartma, tepki ve medya türü: WhatsApp'ın diline bağlı kalmadan ----
  const EMO = /\p{Extended_Pictographic}/u, emojis = (s) => (s || '').match(/(?:\p{Extended_Pictographic}|\p{Regional_Indicator}{2})(?:\uFE0F|\u200D\p{Extended_Pictographic}|\p{Emoji_Modifier})*/gu) || [];
  const STK = /sticker|stiker|çıkartma|etiketsiz|dekal|pegatina|figurinh|autocollant|adesiv|aufkleber|naklej|наклейк|ملصق/i, BLANK = /no label|without|etiketsiz|etiketi yok|utan etikett|sin etiqueta|sem (?:etiqueta|rótulo)|ohne|sans étiquette|senza|без/i;
  const isEmoji = (i) => i.dataset.plainText || i.classList.contains('emoji') || (i.naturalWidth < 128 && i.alt && !i.alt.replace(/[\p{Extended_Pictographic}\p{Regional_Indicator}\p{Emoji_Modifier}\uFE0F\u200D\s]/gu, ''));
  // Fotoğrafta saydam köşe olmaz, çıkartmada olur: en sağlam ayrım bu.
  const clear = (i) => {
    const w = i.naturalWidth, h = i.naturalHeight; if (!/^(blob|data):/.test(i.currentSrc || i.src) || w < 48 || Math.abs(w - h) > w * .25) return false;
    try { const c = document.createElement('canvas'); c.width = c.height = 16; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(i, 0, 0, 16, 16); const d = x.getImageData(0, 0, 16, 16).data; return [0, 15, 240, 255].filter((p) => d[p * 4 + 3] < 40).length >= 3; } catch { return false; }
  };
  const picture = (m, free) => all('img', m).filter((i) => free(i) && !isEmoji(i) && !/pps\.whatsapp/.test(i.src));
  const sticker = (m, free) => picture(m, free).find((i) => STK.test(i.alt) || i.closest('[data-testid*="sticker"]') || clear(i)) || all('[data-testid*="sticker"], canvas[aria-label], svg[aria-label]', m).find((n) => free(n) && (/sticker/.test(n.dataset.testid) || STK.test(n.getAttribute('aria-label'))));
  // Kimin attığı yazmıyorsa: kendi çıkartman panelin sağında durur.
  const right = (n) => { const p = one('#main')?.getBoundingClientRect(), r = n?.getBoundingClientRect(); return !!p && !!r && r.width < p.width * .6 && r.left + r.width / 2 > p.left + p.width * .55; };
  const label = (n) => { const t = tidy(n.alt || n.getAttribute('aria-label') || ''); if (!t || BLANK.test(t)) return ''; const r = tidy(STK.test(t) ? t.replace(/^[^:：]*[:：]/, '') : t); return STK.test(r) && r.split(' ').length < 3 ? '' : r.slice(0, 250); };
  const has = (m, free, s) => all(s, m).some(free);
  const kind = (m, free) => {
    if (sticker(m, free)) return 'cikartma';
    if (has(m, free, '[data-testid*="audio"], [data-testid*="ptt"], [data-icon*="audio"], [data-icon*="ptt"], [role="slider"]')) return 'ses';
    if (has(m, free, 'video, [data-testid*="video"], [data-icon*="video"], [data-icon="media-play"]')) return 'video';
    if (has(m, free, '[data-testid*="document"], [data-icon*="document"]')) return 'belge';
    return picture(m, free).some((i) => (i.naturalWidth || i.width) >= 48) ? 'foto' : '';
  };
  const NAME = { cikartma: '[çıkartma]', ses: '[ses kaydı]', video: '[video]', belge: '[belge]', foto: '[fotoğraf]' };
  // Tepki: metnin dışında, içinde yalnızca emoji (ve sayı) olan düğme.
  const reactions = (m) => { const r = m.closest('[role="row"]') || m; return all('button, [role="button"]', r).filter((b) => !b.closest('[data-testid="quoted-message"]') && !one('[data-testid="selectable-text"], .selectable-text, video, canvas', b) && !b.closest('.selectable-text') && !/^[\s\S]{60,}$/.test(tidy(b.textContent))).flatMap((b) => { const im = all('img', b).filter(isEmoji), rest = tidy(b.textContent).replace(/[\d\s+.]/g, ''); return im.length ? im.flatMap((i) => emojis(i.dataset.plainText || i.alt)) : rest ? (EMO.test(rest) && !/\p{L}/u.test(rest) ? emojis(rest) : []) : emojis(b.getAttribute('aria-label')); }).slice(0, 6); };
  const b64 = (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 8192) s += String.fromCharCode(...u8.subarray(i, i + 8192)); return btoa(s); };
  // Çıkartma dosyasının içindeki künye (paket adı, emojiler, açıklama): WebP'nin EXIF bölümünde JSON.
  const tag = async (src) => {
    try {
      const b = new Uint8Array(await (await fetch(src)).arrayBuffer()), t = (i, n) => String.fromCharCode(...b.subarray(i, i + n)); if (b.length > 3e6 || t(0, 4) !== 'RIFF' || t(8, 4) !== 'WEBP') return {};
      for (let i = 12; i + 8 < b.length;) { const n = b[i + 4] | b[i + 5] << 8 | b[i + 6] << 16 | b[i + 7] << 24; if (n < 0) break; if (t(i, 4) === 'EXIF') { const x = new TextDecoder().decode(b.subarray(i + 8, i + 8 + n)), j = JSON.parse(x.slice(x.indexOf('{'), x.lastIndexOf('}') + 1)); return { pack: tidy(String(j['sticker-pack-name'] || '')).slice(0, 80), emojis: emojis([j.emojis].flat().join('')).slice(0, 5), text: tidy(String(j['accessibility-text'] || j['accessibility_text'] || '')).slice(0, 250) }; } i += 8 + n + (n & 1); }
    } catch { /* künye yoksa resme bakılır */ } return {};
  };
  const BLOCK = /account (?:has been |is )?(?:temporarily )?banned|hesabın(?:ız)? (?:geçici olarak )?(?:yasaklan|askıya)|unusual activity|olağan dışı|suspicious login|şüpheli giriş/;

  const whatsapp = {
    state() {
      if (one('#pane-side')) return 'hazir';
      if (one('[data-ref], canvas[aria-label*="QR"], [data-testid="qrcode"]')) return 'giris';
      const t = body(); return BLOCK.test(t) ? 'engel' : /use here|burada kullan/.test(t) ? 'baska' : 'yukleniyor';
    },
    rows() { return outer(all('#pane-side [data-testid^="list-item-"], #pane-side [role="listitem"], #pane-side [role="row"]')).sort((a, b) => top(a) - top(b)); },
    name: (r) => { const n = one('[data-testid="cell-frame-title"] span[title], span[dir="auto"][title]', r); return n ? tidy(n.title || n.textContent) : ''; },
    unread(r) { const b = one('[data-testid="icon-unread-count"], [aria-label*="unread message"], [aria-label*="okunmamış"]', r); return b ? +(/\d+/.exec(b.textContent || b.getAttribute('aria-label')) || [1])[0] : 0; },
    group: () => false, pane: () => one('#pane-side'),
    target: (r) => one('[data-testid="cell-frame-container"]', r) || r,
    title: () => tidy(one('#main header [data-testid="conversation-info-header-chat-title"], #main header span[dir="auto"][title], #main header span[dir="auto"]')?.textContent),
    search: () => one('#side [contenteditable="true"], #side input[type="text"]'),
    compose: () => one('#main footer [contenteditable="true"]'),
    scroller: () => one('#main [data-testid="conversation-panel-messages"]') || one('#main .copyable-area > div[tabindex]'),
    messages() {
      const MINE = '.message-out, [aria-label="You:"], [aria-label="Siz:"], [aria-label="Sen:"], [data-testid="tail-out"], [data-icon="tail-out"], [data-testid="msg-meta"][role="button"], [data-icon^="msg-check"], [data-icon^="msg-dblcheck"], [data-icon^="msg-time"], [data-testid^="msg-check"], [data-testid^="msg-dblcheck"]';
      return outer(all('#main [data-id]')).map((m) => {
        const q = one('[data-testid="quoted-message"], .quoted-mention, [aria-label="Quoted message"]', m), free = (n) => !q || !q.contains(n);
        const pre = all('[data-pre-plain-text]', m).map((n) => /^\[([^,\]]+),\s*([^\]]+)\]\s*([\s\S]*?):\s*$/.exec(tidy(n.dataset.prePlainText) || '')).find(Boolean);
        const t = all('[data-testid="selectable-text"], span.selectable-text, [data-testid="msg-text"]', m).find((n) => free(n) && !n.closest('[data-testid="author"]')), text = t ? read(t) : '';
        const label = all('span[aria-label$=":"]', m)[0]?.getAttribute('aria-label') || '', type = kind(m, free);
        if (!text && !type) return null;
        return { id: m.dataset.id, time: pre?.[1] || '', date: pre?.[2] || '', who: tidy(pre?.[3] || label.replace(/:$/, '')), text: text || NAME[type], kind: text ? '' : type, react: reactions(m), mine: m.dataset.id.startsWith('true_') || !!one(MINE, m) || (type === 'cikartma' && !pre && !label && right(sticker(m, free))) };
      }).filter(Boolean);
    },
  };

  const instagram = {
    state() {
      const p = location.pathname, t = body();
      if (/\/challenge|\/two_factor|\/auth_platform/.test(p)) return 'dogrula'; if (BLOCK.test(t)) return 'engel';
      if (/\/accounts\/login/.test(p) || one('input[name="username"], input[name="email"][type="text"], input[type="password"]')) return 'giris';
      return this.list() && this.rows().length ? 'hazir' : 'yukleniyor';
    },
    list: () => all('[role="navigation"]').find((n) => n.getBoundingClientRect().height > 200 && !one('a[href="/explore/"]', n)) || null,
    rows() { const l = this.list(); return l ? outer(all('[role="button"], [role="listitem"], a[href^="/direct/t/"]', l).filter((r) => { const b = r.getBoundingClientRect(), h = b.height; return h > 48 && h < 120 && b.width > l.getBoundingClientRect().width * .6 && one('img', r) && this.name(r); })).sort((a, b) => top(a) - top(b)) : []; },
    lines: (r) => tidyLines(r),
    name(r) { return this.lines(r)[0]?.text || ''; },
    // Kalın ad okunmamış demektir; ama site bütün adları kalın yazıyorsa bu işe yaramaz, o zaman yalnızca açık işarete bakılır.
    bold(r) { const n = this.lines(r)[0]; return !!n && +getComputedStyle(n.el).fontWeight >= 600; },
    unread(r) { if (/\b(unread|okunmamış|okunmadı)\b/i.test(r.textContent) || one('[aria-label*="nread"], [aria-label*="kunmamış"], [aria-label*="kunmadı"]', r)) return 1; const all_ = this.rows(), b = all_.filter((x) => this.bold(x)).length; return this.bold(r) && b <= all_.length * .6 ? 1 : 0; },
    group(r) { return all('img', r).filter((i) => i.getBoundingClientRect().width >= 20).length > 1 || /,.+(?:,| ve | and )/.test(this.name(r)); },
    pane() { const l = this.list(); return l && ([l, ...all('div', l)].filter((n) => /auto|scroll/.test(getComputedStyle(n).overflowY) && n.scrollHeight > n.clientHeight + 4).sort((a, b) => b.clientHeight - a.clientHeight)[0] || null); },
    target: (r) => r, search: () => null,
    panel() { const l = this.list(), m = one('main[role="main"], main') || document.body, x = l ? l.getBoundingClientRect().right : 0; return { m, x }; },
    /** Açık sohbetin adı: listenin sağında, üst şeritteki ilk yazı. Yukarı kaymış mesajlar ad sanılmaz. */
    title() { if (!/^\/direct\/t\//.test(location.pathname)) return ''; const { m, x } = this.panel(), s = this.scroller(); return tidyLines(m).filter(({ el }) => { if (s?.contains(el)) return false; const b = el.getBoundingClientRect(); return b.left >= x - 1 && (s || b.top > -20) && b.top < 130 && b.height; }).sort((a, b) => top(a.el) - top(b.el))[0]?.text || ''; },
    compose() { const { m } = this.panel(); return one('[contenteditable="true"][role="textbox"], [contenteditable="true"]', m); },
    scroller() {
      const { m, x } = this.panel(), box = one('[data-pagelet="IGDMessagesList"]') || m;
      return [box, ...all('div', box)].filter((n) => /auto|scroll/.test(getComputedStyle(n).overflowY) && n.clientHeight > 150 && n.getBoundingClientRect().left >= x - 1).sort((a, b) => b.clientHeight - a.clientHeight)[0] || null;
    },
    messages() {
      const s = this.scroller(); if (!s) return []; let best = s;
      const dig = (n, d) => { for (const c of n.children) { if (c.children.length > best.children.length) best = c; if (d < 4) dig(c, d + 1); } }; dig(s, 0);
      const who = this.title(), right = (n, d = 0) => /^(flex-|flow-)?end$|^right$/.test(getComputedStyle(n).justifyContent) || (d < 8 && [...n.children].some((c) => right(c, d + 1)));
      return [...best.children].sort((a, b) => top(a) - top(b)).map((r, i) => { const l = all('[dir="auto"]', r).filter((n) => !one('[dir="auto"]', n) && !n.closest('h1,h2,h3,h4,h5,h6,button,[role="heading"]')).map(read).filter(Boolean), media = one('img, video', r), mine = right(r); if (!l.length && !(media && r.getBoundingClientRect().height > 80)) return null; return { id: `${l.join(' ').slice(0, 80)}#${mine}`, time: '', date: '', who: mine ? '' : who, text: l.join('\n') || '[medya]', mine }; }).filter(Boolean);
    },
  };
  function tidyLines(r) { const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT), out = []; while (w.nextNode()) { const t = tidy(w.currentNode.data), el = w.currentNode.parentElement; if (t && !el.closest('title, style, script')) out.push({ text: t, el }); } return out; }

  /** Ekrandaki çıkartmaların resmi: 224x224, beyaz zemin, düz RGB (sıkıştırılmış). Yalnızca çekirdeğe, bu bilgisayarın içine verilir. */
  async function stickers(ids) {
    const out = [];
    for (const id of ids) {
      const m = outer(all('#main [data-id]')).find((n) => n.dataset.id === id), q = m && one('[data-testid="quoted-message"], .quoted-mention', m), n = m && sticker(m, (x) => !q || !q.contains(x)); if (!n) continue;
      const it = { id, label: label(n), pack: '', emojis: emojis(n.alt || n.getAttribute('aria-label')).slice(0, 5), rgb: '' };
      if (n.tagName === 'IMG' || n.tagName === 'CANVAS') try {
        if (n.decode) await n.decode(); const w = n.naturalWidth || n.width, h = n.naturalHeight || n.height, k = Math.min(224 / w, 224 / h), c = document.createElement('canvas'); c.width = c.height = 224; const x = c.getContext('2d', { willReadFrequently: true });
        x.fillStyle = '#fff'; x.fillRect(0, 0, 224, 224); x.drawImage(n, (224 - w * k) / 2, (224 - h * k) / 2, w * k, h * k); const d = x.getImageData(0, 0, 224, 224).data, p = new Uint8Array(224 * 224 * 3); for (let i = 0, j = 0; i < d.length; i += 4) { p[j++] = d[i]; p[j++] = d[i + 1]; p[j++] = d[i + 2]; }
        it.rgb = b64(new Uint8Array(await new Response(new Blob([p]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer()));
        if (n.src) { const t = await tag(n.src); it.pack = t.pack || ''; if (t.emojis?.length) it.emojis = t.emojis; it.label ||= t.text || ''; }
      } catch { /* resim okunamadı: yalnızca etiketiyle değerlendirilir */ }
      out.push(it);
    } return out;
  }

  const S = { whatsapp, instagram };
  return {
    state: (k) => S[k].state(), title: (k) => S[k].title(), messages: (k) => S[k].messages(),
    chats: (k) => S[k].rows().map((r) => ({ name: S[k].name(r), unread: S[k].unread(r), group: S[k].group(r) })).filter((c) => c.name),
    row: (k, name) => { const r = S[k].rows().find((x) => S[k].name(x) === name); return r ? S[k].target(r) : null; },
    /** Sohbet listesini kaydırır: 'top' başa, 'next' bir ekran aşağı. Yer değişmediyse false (son). */
    list: (k, how) => { const p = S[k].pane(); if (!p) return false; const b = p.scrollTop; p.scrollTop = how === 'top' ? 0 : b + p.clientHeight * .8; return Math.abs(p.scrollTop - b) > 2; },
    stickers: (k, ids) => (k === 'whatsapp' ? stickers(ids) : []), search: (k) => S[k].search(), compose: (k) => S[k].compose(),
    composed: (k) => { const c = S[k].compose(); return c ? c.innerText.replace(/\u200b/g, '').trim() : null; },
    up: (k) => { const s = S[k].scroller(); if (!s) return false; const b = s.scrollTop; s.scrollTop -= s.clientHeight * .6; return s.scrollTop !== b; },
    down: (k) => { const s = S[k].scroller(); if (s) s.scrollTop = getComputedStyle(s).flexDirection === 'column-reverse' ? 0 : s.scrollHeight; },
  };
})()
