/** Kelimelerin cümle içindeki zaman payı: uzun kelime ve noktalama daha uzun sürer. */
export function timing(text) { const w = text.split(/\s+/).filter(Boolean), c = w.map((x) => x.length + 1.5 + (/[,;:]$/.test(x) ? 3 : 0)), all = c.reduce((a, b) => a + b, 0); let s = 0; return w.map((x, i) => { const r = [x, s / all]; s += c[i]; return r; }); }
