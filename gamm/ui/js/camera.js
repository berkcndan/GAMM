// Kamera: görüntü bu sayfadan dışarı çıkmaz. Durum: off -> opening -> live
// Beyaz ekran önlemi: video ancak ilk gerçek kare çizildikten sonra görünür olur.
export class Camera {
  constructor(video, { onState, media = navigator.mediaDevices, frameTimeout = 8000 }) {
    this.v = video; this.onState = onState; this.media = media; this.frameTimeout = frameTimeout;
    this.state = 'off'; this.gen = 0; this.stream = null;
  }

  _set(state, error = '') { this.state = state; this.onState(state, error); }

  async open() {
    if (this.state !== 'off') return;
    const gen = ++this.gen;
    this._set('opening');                       // küre köşeye ŞİMDİ gider, izin penceresini beklemez
    let stream;
    try {
      if (!this.media?.getUserMedia) throw Object.assign(new Error(), { name: 'Unsupported' });
      stream = await this.media.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } }, audio: false });
      if (gen !== this.gen) { stream.getTracks().forEach((t) => t.stop()); return; }       // bu arada kapatıldı
      this.stream = stream;
      stream.getVideoTracks()[0].onended = () => gen === this.gen && this.close('Kamera bağlantısı kesildi.');
      this.v.srcObject = stream;
      await this.v.play();
      await this._firstFrame();
      if (gen !== this.gen) return;
      this.v.classList.add('live');
      this._set('live');
    } catch (e) {
      if (gen === this.gen) this.close(explain(e)); else stream?.getTracks().forEach((t) => t.stop());
    }
  }

  _firstFrame() {
    return new Promise((ok, no) => {
      const t = setTimeout(() => no(Object.assign(new Error(), { name: 'NoFrame' })), this.frameTimeout);
      const done = () => { clearTimeout(t); ok(); };
      if (this.v.requestVideoFrameCallback) this.v.requestVideoFrameCallback(done);
      else { const poll = () => (this.v.readyState >= 2 && this.v.videoWidth ? done() : setTimeout(poll, 50)); poll(); }
    });
  }

  close(error = '') {
    if (this.state === 'off') return;
    const gen = ++this.gen, s = this.stream;
    this.stream = null;
    s?.getTracks().forEach((t) => { t.onended = null; t.stop(); });        // kamera ışığı hemen söner
    this.v.classList.remove('live');
    setTimeout(() => { if (gen === this.gen) this.v.srcObject = null; }, 400);   // önce kararsın, sonra boşalsın
    this._set('off', error);
  }
}

export function explain(e) {
  return {
    NotAllowedError: 'Kamera izni verilmedi. Adres çubuğundaki kamera simgesinden izin verebilirsin.',
    NotFoundError: 'Bağlı bir kamera bulamadım.',
    NotReadableError: 'Kamerayı başka bir uygulama kullanıyor (Zoom, Teams, OBS…).',
    NoFrame: 'Kamera açıldı ama görüntü gelmedi. Fiziksel kapağını kontrol et.',
    Unsupported: 'Bu pencere kamerayı desteklemiyor.',
  }[e.name] || `Kamera açılamadı (${e.name}).`;
}
