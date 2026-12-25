// Kürenin durum tepkileri. Çizimden bağımsız saf veri: hız, dalgalanma, yayılma, halka hızı, renk.
export const STATES = {
  idle:      { spin: .12, amp: .035, spread: 1,    ring: .15, pulse: .5 },
  listening: { spin: .2,  amp: .06,  spread: 1.06, ring: .3,  pulse: 1.2 },
  thinking:  { spin: .9,  amp: .1,   spread: .86,  ring: 1.4, pulse: 2.2 },
  speaking:  { spin: .3,  amp: .13,  spread: 1.05, ring: .5,  pulse: 3 },
  scanning:  { spin: .5,  amp: .03,  spread: 1.12, ring: 2,   pulse: 1, color: '#7cc7d9' },
  alert:     { spin: .1,  amp: .2,   spread: .95,  ring: .2,  pulse: 4, color: '#ff6b5e' },
};
// Kare hızından bağımsız yumuşatma: 30 ve 144 fps'te aynı süre.
export const ease = (from, to, dt, tau = .25) => to + (from - to) * Math.exp(-dt / tau);
export const targetFps = (state, docked, hidden) => (hidden ? 0 : state === 'idle' ? 30 : docked ? 30 : 60);
