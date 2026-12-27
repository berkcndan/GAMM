export const $ = (id) => document.getElementById(id);
/** el('div.sinif', {onclick, title}, ...çocuklar) — metin her zaman textContent'tir, HTML asla yorumlanmaz. */
export function el(sel, props = {}, ...kids) {
  const [tag, ...cls] = sel.split('.'), n = document.createElement(tag || 'div');
  if (cls.length) n.className = cls.join(' ');
  for (const [k, v] of Object.entries(props)) { if (k in n && k !== 'list') n[k] = v; else n.setAttribute(k, v); }
  n.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return n;
}
let timer;
export function toast(t) { const n = $('toast'); n.textContent = t; n.classList.add('show'); clearTimeout(timer); timer = setTimeout(() => n.classList.remove('show'), 5000); }
/** Düğme kısayolu. */
export const btn = (label, onclick, cls = '') => el(`button.btn${cls}`, { type: 'button', onclick }, label);
export const seg = (opts, cur, pick) => el('div.seg', {}, opts.map(([id, label]) => el('button', { type: 'button', 'aria-pressed': String(id === cur), onclick: () => pick(id) }, label)));

function inline(s) {
  return s.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((p) => (/^`.+`$/.test(p) ? el('code', {}, p.slice(1, -1)) : /^\*\*.+\*\*$/.test(p) ? el('strong', {}, p.slice(2, -2)) : p));
}
/** Küçük ve güvenli markdown: paragraf, liste, kod, kalın. */
export function rich(text) {
  const out = [];
  text.split(/```\w*\n?([\s\S]*?)(?:```|$)/).forEach((part, i) => {
    if (i % 2) return out.push(el('pre', {}, part.trimEnd()));
    for (const block of part.split(/\n{2,}/)) {
      if (!block.trim()) continue;
      let ul = null, p = null;
      for (const line of block.trim().split('\n')) {
        const li = /^\s*(?:[-*•]|\d+[.)])\s+(.*)/.exec(line);
        if (li) { p = null; if (!ul) out.push(ul = el('ul')); ul.append(el('li', {}, inline(li[1]))); }
        else { ul = null; const h = line.replace(/^#+\s*/, ''); if (!p) out.push(p = el('p')); else p.append(el('br')); p.append(...(h !== line ? [el('strong', {}, h)] : inline(line))); }
      }
    }
  });
  return out;
}
