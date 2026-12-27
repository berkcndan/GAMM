// El algılama kendi iş parçacığında: yavaşlasa bile arayüz takılmaz. Kare bu bilgisayardan çıkmaz.
let lm = null, make = null, cpu = false;
onmessage = async ({ data }) => {
  try {
    if (data.init) {
      const { HandLandmarker } = await import('/varlik/el/vision_bundle.mjs');
      make = (delegate) => HandLandmarker.createFromOptions({ wasmLoaderPath: '/varlik/el/vision_wasm_module_internal.js', wasmBinaryPath: '/varlik/el/vision_wasm_module_internal.wasm' },
        { baseOptions: { modelAssetPath: '/varlik/el/hand_landmarker.task', delegate }, runningMode: 'VIDEO', numHands: 2 });
      lm = await make('GPU').catch(() => { cpu = true; return make('CPU'); });
      return postMessage({ ready: true });
    }
    const t0 = performance.now(), r = lm.detectForVideo(data.frame, data.t); data.frame.close();
    postMessage({ t: data.t, ms: performance.now() - t0, hands: r.landmarks, sides: r.handedness.map((h) => h[0]?.categoryName) });
  } catch (e) {
    data.frame?.close?.(); if (!data.init && !cpu && make) { cpu = true; try { lm = await make('CPU'); return postMessage({ ready: true }); } catch { /* aşağıda bildirilir */ } }      // ekran kartı düştü: işlemciyle sürer
    postMessage({ error: String(e?.message || e) }); }
};
