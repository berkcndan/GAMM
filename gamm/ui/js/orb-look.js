// Kürenin durum tepkileri. Çizimden bağımsız saf veri: hız, dalgalanma, yayılma, halka hızı, renk.
export const STATES = {
  idle:      { spin: .12, amp: .035, spread: 1,    ring: .15, pulse: .5 },
  listening: { spin: .2,  amp: .06,  spread: 1.06, ring: .3,  pulse: 1.2 },
  thinking:  { spin: .9,  amp: .1,   spread: .86,  ring: 1.4, pulse: 2.2 },
  speaking:  { spin: .3,  amp: .13,  spread: 1.05, ring: .5,  pulse: 3 },
  scanning:  { spin: .5,  amp: .03,  spread: 1.12, ring: 2,   pulse: 1, color: '#7cc7d9' },
  alert:     { spin: .1,  amp: .2,   spread: .95,  ring: .2,  pulse: 4, color: '#ff6b5e' },
};
/** Sesin üç bandı (0..1): kalın, orta, tiz. bins: AnalyserNode'un 0-255 frekans değerleri. */
export function bands(bins, rate) {
  const hz = rate / 2 / bins.length, avg = (a, b) => { let s = 0, n = 0; for (let i = Math.max(1, Math.floor(a / hz)); i < Math.min(bins.length, b / hz); i++) { s += bins[i]; n++; } return n ? s / n / 255 : 0; };
  const f = (x, lo) => Math.min(1, Math.max(0, (x - lo) / (.72 - lo))); return [f(avg(90, 350), .18), f(avg(350, 1800), .12), f(avg(1800, 6500), .06)];
}
// Kare hızından bağımsız yumuşatma: 30 ve 144 fps'te aynı süre.
export const ease = (from, to, dt, tau = .25) => to + (from - to) * Math.exp(-dt / tau);
export const targetFps = (state, docked, hidden, game = false) => (hidden || game ? 0 : state === 'idle' ? 30 : docked ? 30 : 60);
