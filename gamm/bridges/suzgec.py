"""+18 süzgeci. Çıkartma resmi hiçbir yere gitmeden, bu bilgisayarda denetlenir; uygunsuz görünen baştan atlanır.

Model: nsfwjs 4.3 "MobileNetV2Mid" (MIT, Infinite Red). Ek paket istemesin diye ağ numpy ile çalıştırılır; suzgec.npz işlem listesi
ve ağırlıklardır. Sonuç tensorflow.js ile sayısal olarak karşılaştırılmıştır. Kusursuz değildir: şüphede kalınca atlamayı seçer.
"""
from __future__ import annotations

import importlib.util
import json
import re
import threading
from pathlib import Path

from ..core.text import fold

FILE = Path(__file__).with_name("suzgec.npz")
SIZE = 224
KINDS = ("cizim", "cizim18", "uygun", "porno", "mustehcen")      # modelin çıktı sırası
_WORDS = re.compile(r"🔞|\+ ?18|18 ?\+|\b(?:porn\w*|porno\w*|sex\w*|seks\w*|xxx|nsfw|hentai|nude\w*|ciplak\w*|erotik\w*|erotic\w*|onlyfans|adult only)\b")


def words(text: str) -> bool:
    """Etiketi ya da paket adı zaten söylüyorsa resme bakmaya gerek yok."""
    return bool(_WORDS.search(fold(text)))


class Filter:
    def __init__(self):
        self._net, self._lock = None, threading.Lock()

    @staticmethod
    def problem() -> str | None:
        return None if importlib.util.find_spec("numpy") and FILE.exists() else "süzgeç kurulu değil"

    def _load(self):
        import numpy as np
        with np.load(FILE, allow_pickle=False) as z:
            d, raw = json.loads(z["plan"].tobytes()), z["w"]
        w = [(raw[i["at"]:i["at"] + i["n"]].astype(np.float32) * np.float32(i["scale"]) + np.float32(i["min"])).reshape(i["shape"]) for i in d["weights"]]
        self._net = (d["plan"], w)

    def scores(self, rgb: bytes) -> dict[str, float]:
        """224x224 düz RGB baytları -> her türün olasılığı."""
        import numpy as np
        if len(rgb) != SIZE * SIZE * 3:
            raise ValueError("resim 224x224 RGB olmalı")
        with self._lock:                                          # ağırlıklar bir kez yüklenir
            if self._net is None:
                self._load()
        plan, w = self._net
        out: list = [None] * len(plan)
        last = {j: i for i, o in enumerate(plan) for j in o["in"]}
        for i, o in enumerate(plan):
            x = [out[j] for j in o["in"]]
            out[i] = _step(np, o, x, [w[j] for j in o["w"]], rgb)
            for j in o["in"]:
                if last[j] == i:
                    out[j] = None                                # bellek: artık gerekmeyen ara sonuç bırakılır
        return dict(zip(KINDS, map(float, out[-1].reshape(-1))))

    def unfit(self, rgb: bytes) -> bool:
        """+18 görünüyor mu? Eşikler bilerek sıkı: yanlışlıkla atlanan masum çıkartma, kaçan uygunsuzdan iyidir."""
        s = self.scores(rgb)
        return s["porno"] + s["cizim18"] >= .3 or s["mustehcen"] >= .6 or s["porno"] + s["cizim18"] + s["mustehcen"] >= .55


def _step(np, o: dict, x: list, w: list, rgb: bytes):
    op, act = o["op"], o.get("act", ())
    if op == "Placeholder":
        return np.frombuffer(rgb, np.uint8).reshape(SIZE, SIZE, 3).astype(np.float32) / 255
    if op == "Mul":
        return x[0] * w[0]
    if op == "Sub":
        return x[0] - w[0]
    if op == "AddV2":
        return x[0] + x[1]
    if op == "AvgPool":
        return x[0].mean((0, 1))                                 # 7x7 ızgaranın tamamı
    if op in ("Squeeze", "Identity"):
        return x[0]
    if op == "Softmax":
        e = np.exp(x[0] - x[0].max())
        return e / e.sum()
    a, k = x[0], w[0]
    if op == "_FusedMatMul":
        r = a.reshape(1, -1) @ k
    elif op == "_FusedConv2D" and k.shape[0] == 1:
        r = (a.reshape(-1, a.shape[2]) @ k.reshape(k.shape[2], k.shape[3])).reshape(a.shape[0], a.shape[1], -1)
    elif op in ("_FusedConv2D", "FusedDepthwiseConv2dNative"):
        s, n = o["stride"], k.shape[0]
        h, v = -(-a.shape[0] // s), -(-a.shape[1] // s)
        pad = [(t // 2, t - t // 2) for t in (max((h - 1) * s + n - a.shape[0], 0), max((v - 1) * s + n - a.shape[1], 0))]
        p = np.pad(a, (*pad, (0, 0)))
        cut = lambda i, j: p[i:i + (h - 1) * s + 1:s, j:j + (v - 1) * s + 1:s]
        if op == "_FusedConv2D":
            r = sum(cut(i, j).reshape(-1, a.shape[2]) @ k[i, j] for i in range(n) for j in range(n)).reshape(h, v, -1)
        else:
            r = np.zeros((h, v, a.shape[2]), np.float32)
            for i in range(n):
                for j in range(n):
                    r += cut(i, j) * k[i, j, :, 0]
    else:
        raise ValueError(f"bilinmeyen işlem {op}")
    if "BiasAdd" in act:
        r += w[1]
    return np.clip(r, 0, 6, out=r) if "Relu6" in act else r
