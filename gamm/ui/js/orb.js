// WebGL küre. Bu dosya hiç yüklenmese bile asistan çalışır (main.js CSS küreye düşer).
import * as T from '../vendor/three.module.min.js';
import { STATES, ease, targetFps } from './orb-look.js';

const VERT = `uniform float t,amp,spread,level,size;uniform vec3 band;attribute float seed;varying float vA;
void main(){vec3 p=position*spread;float w=sin(p.x*4.+t*1.3+seed)*sin(p.y*5.-t)*sin(p.z*4.+t*.7);
p+=normalize(position+1e-4)*(w*(amp+level*.35)+level*.06);
float k=fract(seed*3.17),q=fract(seed*5.71+.13);vec3 d=normalize(position+1e-4);
float n=.5+.5*sin(position.x*6.+t*3.+seed)*sin(position.y*7.-t*2.4);
p+=d*(band.x*.13+band.y*n*.24*step(.001,seed)+band.z*.3*step(.82,k)*(.4+.6*q));
p+=cross(d,vec3(0.,1.,0.))*band.y*(q-.5)*.22*step(.001,seed);vec4 m=modelViewMatrix*vec4(p,1.);
vA=smoothstep(-4.7,-2.6,m.z);gl_Position=projectionMatrix*m;gl_PointSize=(1.+band.y*.35+band.z*.9*step(.82,k))*size*(.6+.8*fract(seed*7.3))*(3.6/-m.z);}`;
const FRAG = `uniform vec3 color;uniform float alpha,dots;varying float vA;
void main(){float a=alpha*(.18+.82*vA);if(dots>.5){float d=length(gl_PointCoord-.5);a*=smoothstep(.5,.15,d);}
gl_FragColor=vec4(mix(color,vec3(1.),vA*.35),a);}`;

function fib(n, f) {
  const out = [];
  for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), a = i * 2.399963; out.push(...f(Math.cos(a) * r, y, Math.sin(a) * r, i)); }
  return out;
}
const wire = (g) => new T.WireframeGeometry(g).getAttribute('position').array;
// Çekirdek geometrileri: { dots: [...], lines: [...] }
const CORES = {
  kure: () => ({ dots: fib(2600, (x, y, z) => [x, y, z]) }),
  bulut: () => ({ dots: fib(2600, (x, y, z, i) => { const r = .25 + .85 * Math.cbrt((i * .754877) % 1); return [x * r, y * r, z * r]; }) }),
  kristal: () => ({ lines: [...wire(new T.IcosahedronGeometry(1, 1)), ...wire(new T.OctahedronGeometry(.5))], dots: [...new T.IcosahedronGeometry(1, 1).getAttribute('position').array] }),
  dugum: () => ({ dots: [...new T.TorusKnotGeometry(.68, .2, 220, 12).getAttribute('position').array] }),
  kafes: () => { const d = []; for (let x = -3; x <= 3; x++) for (let y = -3; y <= 3; y++) for (let z = -3; z <= 3; z++) d.push(x * .21, y * .21, z * .21); return { dots: d, lines: wire(new T.BoxGeometry(1.36, 1.36, 1.36)) }; },
};
function loop(r, wave = 0) { const p = []; for (let i = 0; i < 180; i++) { const a = i / 180 * Math.PI * 2, q = r + Math.sin(a * 9) * wave; p.push(Math.cos(a) * q, Math.sin(a * 6) * wave, Math.sin(a) * q); } return p; }
const RINGS = { yok: [], halka: [[1.32, 0, .35], [1.42, 0, .42]], dalga: [[1.35, .05, .3], [1.4, .09, .55]], yorunge: [[1.3, 0, 0], [1.36, 0, 1.05], [1.42, 0, 2.1]] };

export class Orb {
  constructor(canvas, { onLost, onBack }) {
    this.r = new T.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    this.r.setClearColor(0x000000, 0);                    // tuval her zaman saydam; asla zemin boyamaz
    this.r.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.scene = new T.Scene(); this.cam = new T.PerspectiveCamera(63.1, 1, .1, 20); this.cam.position.z = 4.1;
    this.core = new T.Group(); this.rings = new T.Group(); this.scene.add(this.core, this.rings);
    this.color = new T.Color('#ff9d5c'); this.now = { ...STATES.idle }; this.state = 'idle'; this.level = 0; this.docked = false; this.lost = false;
    this.u = { t: { value: 0 }, amp: { value: 0 }, spread: { value: 1 }, level: { value: 0 }, band: { value: new T.Vector3() }, color: { value: this.color.clone() } };
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.lost = true; onLost(); });
    canvas.addEventListener('webglcontextrestored', () => { this.lost = false; onBack(); });
    new ResizeObserver(() => this._size()).observe(canvas);
    this.last = 0; this._loop = this._loop.bind(this); requestAnimationFrame(this._loop);
  }
  kapat() { this.bitti = true; try { this.r.dispose(); } catch { /* bağlam zaten yok */ } }
  _size() { const c = this.r.domElement; if (c.clientWidth) { this.r.setSize(c.clientWidth, c.clientHeight, false); } }
  _mat(dots, alpha) {
    return new T.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false,
      uniforms: { ...this.u, dots: { value: dots ? 1 : 0 }, alpha: { value: alpha }, size: { value: 4.6 * this.r.getPixelRatio() } } });
  }
  _geo(pos, still = false) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('seed', new T.Float32BufferAttribute(Float32Array.from({ length: pos.length / 3 }, (_, i) => (still ? 0 : (i * 2.399) % 6.283)), 1)); return g; }
  _clear(g) { for (const o of [...g.children]) { g.remove(o); o.geometry.dispose(); o.material.dispose(); } }

  setLook({ core, ring, color, motion }) {
    const c = (CORES[core] || CORES.kure)();
    this._clear(this.core); this._clear(this.rings);
    if (c.dots) this.core.add(new T.Points(this._geo(c.dots), this._mat(true, .95)));
    if (c.lines) this.core.add(new T.LineSegments(this._geo(c.lines, true), this._mat(false, .5)));
    for (const [r, wave, tilt] of RINGS[ring] || []) { const l = new T.LineLoop(this._geo(loop(r, wave), true), this._mat(false, .55)); l.rotation.set(.35 + tilt * .4, 0, tilt); this.rings.add(l); }
    this.color.set(color); this.calm = motion === 'sakin' || matchMedia('(prefers-reduced-motion: reduce)').matches;
    this._size();
  }
  setState(s) { this.state = STATES[s] ? s : 'idle'; }
  _loop(ms) { if (this.bitti) return;
    requestAnimationFrame(this._loop);
    const fps = targetFps(this.state, this.docked, document.hidden, this.game), dt = Math.min((ms - this.last) / 1000, .1);
    if (!fps || this.lost || dt < 1 / fps - .003) return;
    this.last = ms;
    const s = STATES[this.state], k = this.calm ? .35 : 1, n = this.now;
    for (const key of ['spin', 'amp', 'spread', 'ring', 'pulse']) n[key] = ease(n[key], s[key], dt);
    // Ses bandı: hızlı çıkar, yavaş söner; kelimeler tek tek okunur ama titremez.
    const snd = this.sound?.() || [0, 0, 0], v = this.u.band.value; ['x', 'y', 'z'].forEach((a, i) => { const to = Math.min(1, snd[i]) * k; v[a] = ease(v[a], to, dt, to > v[a] ? .035 : .16); });
    this.u.level.value = ease(this.u.level.value, Math.min(1, this.level), dt, .06);
    this.u.t.value += dt * n.pulse * k; this.u.amp.value = n.amp * k; this.u.spread.value = n.spread;
    this.u.color.value.lerp(this._tmp ? this._tmp.set(s.color || this.color) : (this._tmp = new T.Color(s.color || this.color)), 1 - Math.exp(-dt / .25));
    this.core.rotation.y += dt * n.spin * k; this.core.rotation.x = Math.sin(this.u.t.value * .15) * .2;
    this.rings.children.forEach((r, i) => { r.rotation.y += dt * n.ring * k * (i % 2 ? -1 : 1); });
    this.r.render(this.scene, this.cam);
  }
}
