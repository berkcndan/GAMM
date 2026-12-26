// Alışveriş sayfası okuyucusu: siteye özel kural yok, sayfada görünen fiyat ve bağlantılardan ürünleri çıkarır. Yalnızca okur; tıklanacak öğeyi gösterir ama tıklamaz.
(() => {
  const PRICE = /(?:₺|TL)\s*(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)|(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:TL|₺)/g;
  const NOISE = /taksit|üzeri|kargo|kupon|puan|kazan|indirim|\/\s*ay|aylık|peşin fiyatına|adet fiyat|birim|limit|en az|sepette ek/i, OUT = /tükendi|stokta yok|stok yok|stoklar(?:ımız)?da yok|gelince haber ver|satışa kapalı|temin edilemiyor/i;
  const low = (s) => (s || '').toLocaleLowerCase('tr'), clean = (s) => (s || '').replace(/\s+/g, ' ').trim(), num = (s) => parseFloat(s.replace(/\./g, '').replace(',', '.'));
  const seen = (n) => { const r = n.getBoundingClientRect(), c = getComputedStyle(n); return r.width > 1 && r.height > 1 && c.visibility !== 'hidden' && c.display !== 'none' && +c.opacity > .05; };
  const struck = (n, top) => { for (let e = n; e && e !== top; e = e.parentElement) if (/^(DEL|S|STRIKE)$/.test(e.tagName) || /line-through/.test(getComputedStyle(e).textDecorationLine) || /(?:^|[-_ ])(?:old|eski|original|list|strike|before)[-_ ]?(?:price|fiyat)?/i.test(String(e.className?.baseVal ?? e.className))) return true; return false; };
  /** Bir kutudaki geçerli satış fiyatı: üstü çizili, taksit ve kargo tutarları sayılmaz. Kuruşu ayrı öğede olan fiyatlar birleştirilir. */
  function price(box) {
    const got = [], done = new Set(), w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      if (!/\d/.test(w.currentNode.data)) continue; let e = w.currentNode.parentElement; if (!e || /^(SCRIPT|STYLE|NOSCRIPT|OPTION)$/.test(e.tagName)) continue;
      for (let i = 0; i < 3 && e && e !== box.parentElement; i++, e = e.parentElement) { const t = clean(e.textContent); if (t.length > 60) break; PRICE.lastIndex = 0; const m = [...t.matchAll(PRICE)]; if (!m.length) continue; if (done.has(e)) break; done.add(e); if (NOISE.test(t) || struck(e, box) || !seen(e)) break; got.push(...m.map((x) => ({ v: num(x[1] || x[2]), big: parseFloat(getComputedStyle(e).fontSize) || 0 }))); break; }
    }
    const ok = got.filter((x) => x.v > 0 && x.v < 1e8); if (!ok.length) return null; const top = Math.max(...ok.map((x) => x.big)); return Math.min(...ok.filter((x) => x.big >= top * .8).map((x) => x.v));
  }
  const site = (h) => h.replace(/^www\./, '').split('.').slice(-3).join('.'), good = (a) => { try { const u = new URL(a.href, location.href); return /^https?:$/.test(u.protocol) && u.hostname.endsWith(site(location.hostname)) && u.pathname.length > 4 && !/\/(?:sepet|cart|giris|login|uye|hesap|favori|kategori|marka|blog|yardim|kampanya|search|arama)(?:\/|$)/i.test(u.pathname) && !/^#/.test(a.getAttribute('href') || '#'); } catch { return false; } };
  const key = (a) => { const u = new URL(a.href, location.href); return u.origin + u.pathname + (/^\/(?:urun|product|p)\/?$/i.test(u.pathname) ? u.search : ''); };
  function name(card, link) {
    const same = [...card.querySelectorAll('a[href]')].filter((a) => a.href && key(a) === link), c = [];
    for (const n of card.querySelectorAll('h1,h2,h3,h4,h5,[class*="name" i],[class*="title" i],[class*="baslik" i],[class*="urun-adi" i]')) c.push([clean(n.textContent), 3]);
    for (const a of same) { c.push([clean(a.title), 2.5], [clean(a.textContent), 2], [clean(a.getAttribute('aria-label')), 2]); } for (const i of card.querySelectorAll('img[alt]')) c.push([clean(i.alt), 1.5]);
    return c.filter(([t]) => t.length > 5 && t.length < 260 && !/^[\d.,\s₺TL%]+$/i.test(t) && !/sepete ekle|karşılaştır|favori|hızlı bakış|inceleyin/i.test(t)).map(([t, p]) => [t.replace(PRICE, '').replace(/\s*en ucuz\s*(?:\+?\d+|tek) f[iİ]yat.*$/i, '').trim(), p * Math.min(t.length, 60)]).sort((a, b) => b[1] - a[1])[0]?.[0] || '';
  }
  /** Kutuda resmi olan kaç ayrı ürün var? Birden çoksa fiyat başka ürününki olabilir. */
  const many = (e) => new Set([...e.querySelectorAll('a[href]')].filter((a) => a.querySelector('img,picture') && good(a)).map(key)).size > 1;
  /** Sonuç sayfasındaki ürünler: [{name, price, url, image, stock}] */
  function list(max = 60) {
    const cards = new Map(), links = [...document.querySelectorAll('a[href]')].filter(good);
    for (const a of links) { const k = key(a); if (!cards.has(k)) cards.set(k, []); cards.get(k).push(a); }
    const out = [];
    for (const [k, as] of cards) {
      let best = null;
      for (const a of as.slice(0, 4)) {
        let e = a; for (let i = 0; i < 9 && e && e !== document.body; i++) { if (e !== a && (many(e) || new Set([...e.querySelectorAll('a[href]')].filter(good).map(key)).size > 4)) break; if (e.textContent.length > 1500) break; const p = price(e); if (p) { best = { e, p }; break; } e = e.parentElement; }
        if (best) break;
      }
      if (!best) continue; let box = best.e; for (let i = 0; i < 3; i++) { const p = box.parentElement; if (!p || p === document.body || p.textContent.length > 900 || many(p) || new Set([...p.querySelectorAll('a[href]')].filter(good).map(key)).size > 4) break; box = p; }
      if (box.closest('header,footer,nav,[role=navigation]')) continue; const n = name(box, k); if (!n) continue; const img = [...box.querySelectorAll('img')].find((i) => (i.currentSrc || i.src || '').startsWith('http'));
      out.push({ name: n.slice(0, 200), price: price(box) || best.p, url: k, image: img ? (img.currentSrc || img.src) : '', stock: !OUT.test(box.textContent) });
    }
    const uniq = []; for (const x of out) if (!uniq.some((y) => y.name === x.name && y.price === x.price)) uniq.push(x); return uniq.slice(0, max);
  }
  function data() {
    const all = []; for (const s of document.querySelectorAll('script[type="application/ld+json"]')) { try { const w = (o) => { if (!o || typeof o !== 'object') return; if (Array.isArray(o)) return o.forEach(w); if ([o['@type']].flat().includes('Product')) all.push(o); if (o['@graph']) w(o['@graph']); if (o.mainEntity) w(o.mainEntity); }; w(JSON.parse(s.textContent)); } catch { /* bozuk veri */ } }
    return all[0] || null;
  }
  /** Ürün sayfası: ad, fiyat, stok. */
  function product() {
    const d = data(), h1 = document.querySelector('h1'); let gor = null; for (let i = 0, e = h1; h1 && i < 6 && e.parentElement && e.textContent.length < 6000; i++) { e = e.parentElement; if (gor = price(e)) break; }      // ekranda yazan fiyat esastır: gizli veri KDV'siz olabiliyor
    const o = [d?.offers].flat()[0], h = document.querySelector('h1'), raw = o?.price ?? o?.lowPrice ?? document.querySelector('[itemprop=price]')?.getAttribute('content') ?? document.querySelector('meta[property="product:price:amount"]')?.content;
    let p = raw != null ? parseFloat(String(raw).includes(',') ? String(raw).replace(/\./g, '').replace(',', '.') : raw) : null; if (!p && h) { let e = h; for (let i = 0; i < 6 && e.parentElement; i++) { e = e.parentElement; p = price(e); if (p) break; } }
    const b = button(); return { name: clean(d?.name || h?.textContent).slice(0, 200), price: gor && p && gor < p * .5 ? p : gor || p || null, stock: b ? true : o?.availability ? /InStock|LimitedAvailability|PreOrder/i.test(o.availability) : false, button: !!b };
  }
  const label = (n) => clean(n.innerText || n.value || n.getAttribute('aria-label') || n.title);
  /** Yalnızca "Sepete ekle". Hemen al, satın al ve ödeme düğmeleri asla seçilmez. */
  function button() {
    const h = document.querySelector('h1')?.getBoundingClientRect(), ok = [...document.querySelectorAll('button,a,input[type=submit],input[type=button],[role=button]')].filter((n) => /^(?:ürünü )?sepet(?:e|im(?:e)?) (?:ekle|at)$/i.test(label(n)) && seen(n) && !n.disabled && n.getAttribute('aria-disabled') !== 'true');
    return ok.map((n) => { const r = n.getBoundingClientRect(); return [n, (h ? Math.abs(r.top - h.top) : r.top) - r.width * .5]; }).sort((a, b) => a[1] - b[1])[0]?.[0] || null;
  }
  const added = () => /sepet(?:in)?(?:iz)?e (?:başarıyla )?eklen(?:di|miştir)|sepete eklendi|ürün sepet(?:in(?:iz)?)?de/i.test(document.body.innerText);
  const inCart = (words) => { const t = low(document.body.innerText); return words.length > 0 && words.filter((w) => t.includes(low(w))).length >= Math.ceil(words.length * .7); };
  /** Doğrulama ekranı mı? Aşılmaz; kullanıcı kendisi geçer. */
  const wall = () => { const t = `${document.title}\n${document.body?.innerText.slice(0, 1500) || ''}`; return /attention required|sorry, you have been blocked|you are unable to access/i.test(t) ? 'engel' : /güvenlik doğrulaması|bir dakika lütfen|just a moment|verify you are human|robot olmadığınızı|captcha|güvenlik$/im.test(t) && (document.links.length < 25) ? 'dogrula' : ''; };
  const cookies = () => [...document.querySelectorAll('button,a,[role=button]')].find((n) => /^(?:tümünü )?(?:reddet|yalnızca gerekli(?:leri)?|sadece gerekli)/i.test(label(n)) && seen(n)) || null;
  return { list, product, button, added, inCart, wall, cookies, ready: () => document.readyState !== 'loading' && !!document.body, text: () => document.body.innerText.length };
})()
