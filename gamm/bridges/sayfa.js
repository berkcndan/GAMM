// Açık WhatsApp Web / Instagram sayfasını okur. Yalnızca OKUR: tıklama ve yazma hesap.py'dedir.
// Site değişirse düzeltilecek tek yer burasıdır. Üretilmiş sınıf adları yerine data-testid, aria ve yapı kullanılır.
(() => {
  const all = (s, r = document) => [...r.querySelectorAll(s)], one = (s, r = document) => r.querySelector(s), tidy = (s) => (s || '').replace(/[\u200e\u200f\u202a-\u202e]/g, '').replace(/\s+/g, ' ').trim();
  const outer = (l) => l.filter((n) => !l.some((m) => m !== n && m.contains(n))), top = (n) => n.getBoundingClientRect().top, body = () => tidy(document.body?.innerText).slice(0, 4000).toLowerCase();
  // Emoji resimleri metne geri çevrilir; satır sonları korunur.
  const read = (n) => { const c = n.cloneNode(true); all('img', c).forEach((i) => i.replaceWith(i.dataset.plainText || i.alt || '')); all('br', c).forEach((b) => b.replaceWith('\n')); return c.textContent.replace(/[\u200e\u200f]/g, '').trim(); };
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
    target: (r) => one('[data-testid="cell-frame-container"]', r) || r,
    title: () => tidy(one('#main header [data-testid="conversation-info-header-chat-title"], #main header span[dir="auto"][title], #main header span[dir="auto"]')?.textContent),
    search: () => one('#side [contenteditable="true"], #side input[type="text"]'),
    compose: () => one('#main footer [contenteditable="true"]'),
    scroller: () => one('#main [data-testid="conversation-panel-messages"]') || one('#main .copyable-area > div[tabindex]'),
    messages() {
      const MINE = '.message-out, [aria-label="You:"], [aria-label="Siz:"], [aria-label="Sen:"], [data-testid="tail-out"], [data-icon="tail-out"], [data-testid="msg-meta"][role="button"]';
      return outer(all('#main [data-id]')).map((m) => {
        const q = one('[data-testid="quoted-message"], .quoted-mention, [aria-label="Quoted message"]', m), free = (n) => !q || !q.contains(n);
        const pre = all('[data-pre-plain-text]', m).map((n) => /^\[([^,\]]+),\s*([^\]]+)\]\s*([\s\S]*?):\s*$/.exec(tidy(n.dataset.prePlainText) || '')).find(Boolean);
        const t = all('[data-testid="selectable-text"], span.selectable-text, [data-testid="msg-text"]', m).find((n) => free(n) && !n.closest('[data-testid="author"]')), text = t ? read(t) : '';
        const label = all('span[aria-label$=":"]', m)[0]?.getAttribute('aria-label') || '', media = !text && one('img, video, [data-testid*="audio"], [data-testid*="document"], [role="slider"]', m);
        if (!text && !media) return null;
        return { id: m.dataset.id, time: pre?.[1] || '', date: pre?.[2] || '', who: tidy(pre?.[3] || label.replace(/:$/, '')), text: text || '[medya]', mine: m.dataset.id.startsWith('true_') || !!one(MINE, m) };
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
    rows() { const l = this.list(); return l ? outer(all('[role="button"], [role="listitem"], a[href^="/direct/t/"]', l).filter((r) => { const h = r.getBoundingClientRect().height; return h > 48 && h < 120 && one('img', r) && this.name(r); })).sort((a, b) => top(a) - top(b)) : []; },
    lines: (r) => tidyLines(r),
    name(r) { return this.lines(r)[0]?.text || ''; },
    unread(r) { const n = this.lines(r)[0]; return /\b(unread|okunmamış|okunmadı)\b/i.test(r.textContent) || (n && +getComputedStyle(n.el).fontWeight >= 600) ? 1 : 0; },
    target: (r) => r, search: () => null,
    panel() { const l = this.list(), m = one('main[role="main"], main') || document.body, x = l ? l.getBoundingClientRect().right : 0; return { m, x }; },
    /** Açık sohbetin adı: listenin sağında, üst şeritteki ilk yazı. */
    title() { if (!/^\/direct\/t\//.test(location.pathname)) return ''; const { m, x } = this.panel(); return tidyLines(m).filter(({ el }) => { const b = el.getBoundingClientRect(); return b.left >= x - 1 && b.top < 130 && b.height; }).sort((a, b) => top(a.el) - top(b.el))[0]?.text || ''; },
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

  const S = { whatsapp, instagram };
  return {
    state: (k) => S[k].state(), title: (k) => S[k].title(), messages: (k) => S[k].messages(),
    chats: (k) => S[k].rows().map((r) => ({ name: S[k].name(r), unread: S[k].unread(r) })).filter((c) => c.name),
    row: (k, name) => { const r = S[k].rows().find((x) => S[k].name(x) === name); return r ? S[k].target(r) : null; },
    search: (k) => S[k].search(), compose: (k) => S[k].compose(),
    composed: (k) => { const c = S[k].compose(); return c ? c.innerText.replace(/\u200b/g, '').trim() : null; },
    up: (k) => { const s = S[k].scroller(); if (!s) return false; const b = s.scrollTop; s.scrollTop -= s.clientHeight * .85; return s.scrollTop !== b; },
    down: (k) => { const s = S[k].scroller(); if (s) s.scrollTop = getComputedStyle(s).flexDirection === 'column-reverse' ? 0 : s.scrollHeight; },
  };
})()
