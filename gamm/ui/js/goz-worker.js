// Nesne tanıma kendi iş parçacığında. Kare bu bilgisayardan çıkmaz.
let od = null;
onmessage = async ({ data }) => {
  try {
    if (data.init) {
      const { ObjectDetector } = await import('/varlik/nesne/vision_bundle.mjs');
      od = await ObjectDetector.createFromOptions({ wasmLoaderPath: '/varlik/nesne/vision_wasm_module_internal.js', wasmBinaryPath: '/varlik/nesne/vision_wasm_module_internal.wasm' }, { baseOptions: { modelAssetPath: '/varlik/nesne/nesne.tflite', delegate: 'CPU' }, runningMode: 'VIDEO', scoreThreshold: .4, maxResults: 14 });
      return postMessage({ ready: true });
    }
    const { width: w, height: h } = data.frame, r = od.detectForVideo(data.frame, data.t); data.frame.close();
    postMessage({ t: data.t, found: r.detections.map(({ boundingBox: b, categories: [c] }) => ({ ad: c.categoryName, p: c.score, x: b.originX / w, y: b.originY / h, w: b.width / w, h: b.height / h })) });
  } catch (e) { data.frame?.close?.(); postMessage({ error: String(e?.message || e) }); }
};
