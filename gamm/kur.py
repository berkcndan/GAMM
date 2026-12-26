"""İsteğe bağlı yerel modelleri kurar.   python -m gamm.kur  [ses] [ses-hizli] [ses-buyuk] [el] [ocr] [hepsi]

Kullanıcının elle başlattığı tek seferlik İNDİRMEDİR: hiçbir kullanıcı verisi göndermez, GAMM çalışırken çağrılmaz.
Her dosyanın sürümü ve SHA-256 özeti sabittir; özet tutmazsa dosya kullanılmadan silinir.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from .core.config import Config

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
NPM = "https://registry.npmjs.org/"


def _whisper(size: str, sha: str):
    n = f"sherpa-onnx-whisper-{size}"
    return (SHERPA + f"asr-models/{n}.tar.bz2", sha, "stt",
            {f"{n}/{size}-{a}": b for a, b in (("encoder.int8.onnx", "encoder.onnx"), ("decoder.int8.onnx", "decoder.onnx"), ("tokens.txt", "tokens.txt"))})


_VOICE = "vits-piper-tr_TR-fahrettin-medium-int8"      # erkek sesi (ortanca 104 Hz), CC0
TTS = (SHERPA + f"tts-models/{_VOICE}.tar.bz2", "9897e4da7f26be2bd03dc920d9c698634060832cbdb18b7d2908728db1465089", "tts-erkek",
       {f"{_VOICE}/tr_TR-fahrettin-medium.onnx": "voice.onnx", f"{_VOICE}/tokens.txt": "tokens.txt",
        f"{_VOICE}/MODEL_CARD": "MODEL_CARD", f"{_VOICE}/espeak-ng-data/": "espeak-ng-data/"})
_ST = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"             # 31 dilli doğal ses, MIT
NATURAL = (SHERPA + f"tts-models/{_ST}.tar.bz2", "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427", "tts-dogal",
           {**{f"{_ST}/{n}.int8.onnx": f"{n}.onnx" for n in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")},
            **{f"{_ST}/{n}": n for n in ("tts.json", "unicode_indexer.bin", "voice.bin", "LICENSE")}})
_CORE = "package/tesseract-core-"
# (adres, sha256, hedef klasör, {arşivdeki ad: diskteki ad}); arşiv değilse son alan dosya adıdır
PARTS: dict[str, list[tuple]] = {
    "ses": [_whisper("small", "486a46afbb7ba798507190ffe02fea2dd726049af212e774537efac6afb210a6"), TTS],
    "ses-hizli": [_whisper("base", "911b2083efd7c0dca2ac3b358b75222660dc09fb716d64fbfc417ba6c99ff3de"), TTS],
    "ses-buyuk": [_whisper("turbo", "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22"), TTS],
    "ses-erkek": [TTS],
    "ses-dogal": [NATURAL],
    "el": [
        (NPM + "@mediapipe/tasks-vision/-/tasks-vision-0.10.35.tgz", "84597a25e13d123b5f4cbe768bb72e97a2c28c7a465f0ace287d8cbe5246bff0", "el",
         {"package/vision_bundle.mjs": "vision_bundle.mjs", "package/wasm/vision_wasm_module_internal.js": "vision_wasm_module_internal.js",
          "package/wasm/vision_wasm_module_internal.wasm": "vision_wasm_module_internal.wasm"}),
        ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
         "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1", "el", "hand_landmarker.task")],
    "nesne": [                                                   # telefondaki kamerada nesne tanıma: bilgisayarda çalışır
        (NPM + "@mediapipe/tasks-vision/-/tasks-vision-0.10.35.tgz", "84597a25e13d123b5f4cbe768bb72e97a2c28c7a465f0ace287d8cbe5246bff0", "nesne",
         {"package/vision_bundle.mjs": "vision_bundle.mjs", "package/wasm/vision_wasm_module_internal.js": "vision_wasm_module_internal.js",
          "package/wasm/vision_wasm_module_internal.wasm": "vision_wasm_module_internal.wasm"}),
        ("https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite2/int8/1/efficientdet_lite2.tflite",
         "b3f50554cb0ea559e90328845f7d9ba4d13c8bff372914d24e06bc8bb72fa896", "nesne", "nesne.tflite")],
    "ocr": [
        (NPM + "tesseract.js/-/tesseract.js-7.0.0.tgz", "9a93bf51c3387f945d10a24bf8b3a4bf2e45c7c7161b8242aafbaf9d3c4b606a", "ocr",
         {"package/dist/tesseract.esm.min.js": "tesseract.esm.min.js", "package/dist/worker.min.js": "worker.min.js"}),
        (NPM + "tesseract.js-core/-/tesseract.js-core-7.0.0.tgz", "ba584355515eaff877552022853c0e71f2cb70466e759d1d6940484929718ee0", "ocr",
         {f"{_CORE}{v}lstm.wasm.js": f"tesseract-core-{v}lstm.wasm.js" for v in ("", "simd-", "relaxedsimd-")}),
        (NPM + "@tesseract.js-data/tur/-/tur-1.0.0.tgz", "654a9480a3db18d18c31effd9cfd4d2a8c0acb26538fc5017cc6e53a5212e26e", "ocr",
         {"package/4.0.0_best_int/tur.traineddata.gz": "tur.traineddata.gz"}),
        (NPM + "@tesseract.js-data/eng/-/eng-1.0.0.tgz", "c9bddf2e2f0a214ac7918f3f4a3caf45e09ce8674fe26662ae7787ac8927f7bb", "ocr",
         {"package/4.0.0_best_int/eng.traineddata.gz": "eng.traineddata.gz"})],
}


def fetch(url: str, sha: str, to: Path) -> None:
    h, done = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=60) as r, to.open("wb") as f:
        total = int(r.headers.get("content-length") or 0)
        while chunk := r.read(1 << 18):
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            print(f"\r  {done >> 20} / {total >> 20} MB", end="", flush=True)
    print()
    if h.hexdigest() != sha:
        to.unlink()
        raise SystemExit(f"Dosya beklenenle aynı değil, kullanılmadı: {url}")


def unpack(src: Path, out: Path, members: dict[str, str]) -> None:
    """Yalnızca listelenen dosyalar çıkarılır; arşivdeki yollar hedefi belirlemez."""
    want, got = dict(members), set()
    with tarfile.open(src) as t:
        for m in t:
            if not m.isfile():
                continue
            for a, b in want.items():
                if m.name == a or (a.endswith("/") and m.name.startswith(a)):
                    rel = b + m.name[len(a):] if a.endswith("/") else b
                    if ".." in Path(rel).parts:
                        raise SystemExit("Arşivde beklenmeyen yol var, durduruldu.")
                    p = out / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with p.open("wb") as f:
                        shutil.copyfileobj(t.extractfile(m), f)
                    got.add(a)
    if missing := set(want) - got:
        raise SystemExit(f"Arşivde eksik dosya: {missing}")


def install(part: str, models: Path) -> None:
    for url, sha, folder, what in PARTS[part]:
        out = models / folder
        out.mkdir(parents=True, exist_ok=True)
        print(f"- {url.rsplit('/', 1)[1]}")
        with tempfile.TemporaryDirectory(dir=models) as tmp:
            f = Path(tmp) / "indirilen"
            fetch(url, sha, f)
            if isinstance(what, str):
                os.replace(f, out / what)
            else:
                print("Açılıyor…", flush=True)
                unpack(f, out, what)


def main(argv: list[str]) -> None:
    parts = argv or ["hepsi"]
    if "hepsi" in parts:
        parts = ["ses", "el", "ocr"]
    if bad := [p for p in parts if p not in PARTS]:
        raise SystemExit(f"Bilinmeyen: {', '.join(bad)}. Seçenekler: hepsi, {', '.join(PARTS)}")
    models = Config.load().data / "models"
    models.mkdir(parents=True, exist_ok=True)
    for p in parts:
        print(f"[{p}]")
        install(p, models)
    if any(p.startswith("ses") for p in parts):
        try:
            import sherpa_onnx  # noqa: F401
        except ImportError:
            print('Ses için ayrıca:  pip install "sherpa-onnx>=1.13.8,<2" numpy')
    print("Tamam. GAMM açıksa yeniden başlat.")


if __name__ == "__main__":
    main(sys.argv[1:])
