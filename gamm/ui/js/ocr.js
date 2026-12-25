// Yerel OCR (tesseract). Dosyalar /varlik/ocr altından gelir; hiçbir görüntü bilgisayardan çıkmaz.
let worker = null;
export const installed = () => fetch('varlik/ocr/worker.min.js', { method: 'HEAD' }).then((r) => r.ok, () => false);
export async function ocr(canvas, onProgress = () => {}) {
  if (!worker) {
    const { default: Te } = await import('/varlik/ocr/tesseract.esm.min.js'), base = `${location.origin}/varlik/ocr`;
    worker = await Te.createWorker('tur+eng', 1, { workerPath: `${base}/worker.min.js`, corePath: base, langPath: base, workerBlobURL: false, cacheMethod: 'none', logger: (m) => m.status === 'recognizing text' && onProgress(m.progress) });
  }
  const { data } = await worker.recognize(canvas);
  return { text: data.text.replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim(), confidence: data.confidence };
}
/** Koyu tema ve küçük yazı için: gri, gerekirse ters çevrilmiş, büyütülmüş kopya. */
export function prepare(src, { x, y, w, h }) {
  const k = Math.min(3, Math.max(1, 1800 / w)), c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(h * k);
  const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(src, x, y, w, h, 0, 0, c.width, c.height);
  const d = g.getImageData(0, 0, c.width, c.height), p = d.data; let sum = 0;
  for (let i = 0; i < p.length; i += 4) { const v = p[i] * .3 + p[i + 1] * .59 + p[i + 2] * .11; p[i] = v; sum += v; }
  const dark = sum / (p.length / 4) < 110; for (let i = 0; i < p.length; i += 4) p[i] = p[i + 1] = p[i + 2] = dark ? 255 - p[i] : p[i];
  g.putImageData(d, 0, 0); return c;
}
