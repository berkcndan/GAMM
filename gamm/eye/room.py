"""3B oda: görüş açısı, kör nokta ve yerleşim önerisi. Saf geometri; model ya da internet gerekmez.

Eksenler metre: x genişlik (0..w), y derinlik (0..d), z yükseklik. yaw 0 = +x yönü, 90 = +y. pitch eksi = aşağı bakar.
"""
from __future__ import annotations

import asyncio
import base64
import math

from ..brain.brain import NoRoute, find_json
from ..brain.providers import ProviderError
from ..core.store import read_json, write_json
from ..core.tools import Tool

KINDS = {"kamera": {"label": "Kamera", "fov": 90, "range": 8}, "hub": {"label": "Kumanda vericisi (IR)", "fov": 360, "range": 8},
         "sensor": {"label": "Hareket sensörü", "fov": 110, "range": 6}}
DEFAULT = {"w": 5.0, "d": 4.0, "h": 2.6, "boxes": [], "targets": [], "devices": []}
EPS = 1e-6


def _num(v, lo: float, hi: float, default: float = 0.0) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return round(min(hi, max(lo, v)), 3) if math.isfinite(v) else default


def clean(r: dict) -> dict:
    """Dışarıdan gelen odayı sınırlar içine alır."""
    w, d, h = _num(r.get("w"), 1, 30, 5), _num(r.get("d"), 1, 30, 4), _num(r.get("h"), 1.8, 8, 2.6)
    name = lambda x, alt: (str(x.get("name") or "").strip() or alt)[:40]
    boxes = [{"name": name(b, "Eşya"), "x": _num(b.get("x"), 0, w), "y": _num(b.get("y"), 0, d), "w": _num(b.get("w"), .05, w, .5),
              "d": _num(b.get("d"), .05, d, .5), "h": _num(b.get("h"), .05, h, .8), "tag": "varsayim" if b.get("tag") == "varsayim" else "kullanici"}
             for b in (r.get("boxes") or [])[:40] if isinstance(b, dict)]
    targets = [{"name": name(t, "Cihaz"), "x": _num(t.get("x"), 0, w), "y": _num(t.get("y"), 0, d), "z": _num(t.get("z"), 0, h, 1)}
               for t in (r.get("targets") or [])[:20] if isinstance(t, dict)]
    devices = [{"kind": v["kind"], "name": name(v, KINDS[v["kind"]]["label"]), "x": _num(v.get("x"), 0, w), "y": _num(v.get("y"), 0, d),
                "z": _num(v.get("z"), 0, h, h - .2), "yaw": _num(v.get("yaw"), -360, 360), "pitch": _num(v.get("pitch"), -89, 89, -20),
                "fov": _num(v.get("fov"), 10, 360, KINDS[v["kind"]]["fov"]), "range": _num(v.get("range"), .5, 40, KINDS[v["kind"]]["range"])}
               for v in (r.get("devices") or [])[:12] if isinstance(v, dict) and v.get("kind") in KINDS]
    return {"w": w, "d": d, "h": h, "boxes": boxes, "targets": targets, "devices": devices}


def blocked(a: tuple, b: tuple, box: dict) -> bool:
    """a-b doğru parçası kutunun İÇİNDEN geçiyor mu? (yüzeye değmek engel sayılmaz)"""
    t0, t1 = 0.0, 1.0
    for p, q, lo, hi in ((a[0], b[0], box["x"], box["x"] + box["w"]), (a[1], b[1], box["y"], box["y"] + box["d"]), (a[2], b[2], 0.0, box["h"])):
        v = q - p
        if abs(v) < EPS:
            if p <= lo + EPS or p >= hi - EPS:
                return False
            continue
        s, e = sorted(((lo - p) / v, (hi - p) / v))
        t0, t1 = max(t0, s), min(t1, e)
    return t1 - t0 > EPS


def clear(a: tuple, b: tuple, boxes: list[dict]) -> bool:
    return not any(blocked(a, b, x) for x in boxes)


def in_view(dev: dict, p: tuple) -> bool:
    """Menzil + yatay/dikey görüş açısı (16:9). 360 derece cihazlarda yön önemsizdir."""
    v = (p[0] - dev["x"], p[1] - dev["y"], p[2] - dev["z"])
    n = math.sqrt(sum(c * c for c in v))
    if n > dev["range"] or n < EPS:
        return n < EPS
    if dev["fov"] >= 360:
        return True
    y, t = math.radians(dev["yaw"]), math.radians(dev["pitch"])
    along = v[0] * math.cos(y) + v[1] * math.sin(y)
    side = -v[0] * math.sin(y) + v[1] * math.cos(y)
    fwd, up = along * math.cos(t) + v[2] * math.sin(t), -along * math.sin(t) + v[2] * math.cos(t)
    half = math.radians(min(dev["fov"], 178) / 2)
    vert = math.atan(math.tan(half) * 9 / 16) if dev["fov"] < 170 else half
    return fwd > 0 and abs(math.atan2(side, fwd)) <= half + EPS and abs(math.atan2(up, math.hypot(fwd, side))) <= vert + EPS


def grid(r: dict, step: float, z: float) -> list[tuple]:
    nx, ny = max(1, round(r["w"] / step)), max(1, round(r["d"] / step))
    pts = [((i + .5) * r["w"] / nx, (j + .5) * r["d"] / ny, z) for j in range(ny) for i in range(nx)]
    return [p for p in pts if not any(b["x"] < p[0] < b["x"] + b["w"] and b["y"] < p[1] < b["y"] + b["d"] and b["h"] > z for b in r["boxes"])]


def coverage(r: dict, z: float = 1.0, step: float = .25) -> dict:
    """z yüksekliğinde (varsayılan bel hizası) hangi noktaları kaç cihaz görüyor?"""
    pts, dev = grid(r, step, z), r["devices"]
    seen = [sum(in_view(d, p) and clear((d["x"], d["y"], d["z"]), p, r["boxes"]) for d in dev) for p in pts]
    tg = [{"name": t["name"], "by": [d["name"] for d in dev if in_view(d, (t["x"], t["y"], t["z"])) and clear((d["x"], d["y"], d["z"]), (t["x"], t["y"], t["z"]), r["boxes"])]}
          for t in r["targets"]]
    blind = [p for p, s in zip(pts, seen) if not s]
    return {"z": z, "step": step, "cells": [[round(p[0], 3), round(p[1], 3), s] for p, s in zip(pts, seen)],
            "percent": round(100 * (1 - len(blind) / len(pts)), 1) if pts else 0.0, "blind_m2": round(len(blind) * r["w"] * r["d"] / max(1, round(r["w"] / step) * round(r["d"] / step)), 2), "targets": tg}


def suggest(r: dict, kind: str, n: int = 1, z: float = 1.0) -> dict:
    """Duvarlarda aday noktalar + açılar; her adımda EN ÇOK yeni nokta kazandıran seçilir (açgözlü)."""
    k, step = KINDS[kind], .3 if r["w"] * r["d"] <= 40 else .5
    pts = grid(r, step, z)
    tgt = [(t["x"], t["y"], t["z"]) for t in r["targets"]] if kind == "hub" else []
    allp = pts + tgt
    weight = [1.0] * len(pts) + [len(pts)] * len(tgt)             # vericide asıl iş, hedef cihazları görmek
    m, hz = .05, round(min(r["h"] - .15, 2.4), 2)
    xs, ys = [r["w"] * i / 4 for i in range(5)], [r["d"] * i / 4 for i in range(5)]
    spots = {(min(max(x, m), r["w"] - m), y) for x in xs for y in (m, r["d"] - m)} | {(x, min(max(y, m), r["d"] - m)) for y in ys for x in (m, r["w"] - m)}
    spots = [s for s in sorted(spots) if not any(b["x"] < s[0] < b["x"] + b["w"] and b["y"] < s[1] < b["y"] + b["d"] and b["h"] > hz for b in r["boxes"])]
    have = [any(in_view(d, p) and clear((d["x"], d["y"], d["z"]), p, r["boxes"]) for d in r["devices"]) for p in allp]
    los = {s: [i for i, p in enumerate(allp) if math.dist((*s, hz), p) <= k["range"] and clear((*s, hz), p, r["boxes"])] for s in spots}
    added = []
    for i in range(max(1, min(6, n))):
        best = (0.0, None, ())
        for s in spots:
            left = [j for j in los[s] if not have[j]]
            if sum(weight[j] for j in left) <= best[0]:
                continue
            for yaw in ([0] if k["fov"] >= 360 else range(0, 360, 15)):
                for pitch in ([0] if k["fov"] >= 360 else (-10, -25, -40)):
                    d = {"kind": kind, "x": round(s[0], 2), "y": round(s[1], 2), "z": hz, "yaw": yaw, "pitch": pitch, "fov": k["fov"], "range": k["range"]}
                    got = [j for j in left if in_view(d, allp[j])]
                    score = sum(weight[j] for j in got)
                    if score > best[0]:
                        best = (score, d, got)
        if not best[1]:
            break
        added.append({**best[1], "name": f"{k['label']} {sum(d['kind'] == kind for d in r['devices']) + len(added) + 1}"})
        for j in best[2]:
            have[j] = True
    return {"devices": added}


def floor_points(points: list, fov: float, height: float, horizon: float, ratio: float) -> list[tuple[float, float]]:
    """Fotoğraftaki zemin noktaları -> metre (kameraya göre sağ, ileri). horizon: göz hizasının kare içindeki yeri (0..1),
    ratio: yükseklik/genişlik. Tek kareden ölçüm: kamera yüksekliği doğruysa ölçek doğrudur."""
    f = .5 / math.tan(math.radians(fov) / 2)
    th = math.atan((.5 - horizon) * ratio / f)
    out = []
    for u, v in points:
        dx, dy = u - .5, (v - .5) * ratio
        fwd, down = math.cos(th) * f - math.sin(th) * dy, math.sin(th) * f + math.cos(th) * dy
        if down <= .01:
            raise ValueError("Nokta göz hizasının üstünde ya da çok yakınında; zeminde bir nokta seç.")
        t = height / down
        out.append((round(dx * t, 2), round(fwd * t, 2)))
    return out


LOOK = """Odanın fotoğrafındaki büyük eşyaları listele. Oda yaklaşık %s m genişlik (x), %s m derinlik (y); fotoğraf y=0 duvarından içeri bakıyor.
Yalnızca JSON: {"esyalar":[{"name":"koltuk","x":0.5,"y":1.0,"w":2.0,"d":0.9,"h":0.8}]} — x,y eşyanın sol-ön köşesi, metre. Emin olmadığını yazma. En çok 10."""


def register(app) -> None:
    path = app.cfg.data / "room.json"
    raw = read_json(path, {})
    app.room = clean(raw if isinstance(raw, dict) and raw else DEFAULT)

    async def view(d):
        return {"room": app.room, "kinds": KINDS, "cover": await asyncio.to_thread(coverage, app.room)}

    async def save(d):
        app.room = clean(d["room"])
        write_json(path, app.room)
        return await view(d)

    async def propose(d):
        if d["kind"] not in KINDS:
            raise ValueError("bilinmeyen cihaz türü")
        s = await asyncio.to_thread(suggest, app.room, d["kind"], int(d.get("n", 1)))
        if not s["devices"]:
            raise ValueError("Bu türden cihaz daha eklemek yeni bir nokta kazandırmıyor.")
        trial = {**app.room, "devices": app.room["devices"] + s["devices"]}
        return {**s, "before": coverage(app.room)["percent"], "after": coverage(trial)["percent"]}

    async def measure(d):
        pts = floor_points([(float(u), float(v)) for u, v in d["points"][:20]], _num(d.get("fov"), 30, 120, 65), _num(d.get("height"), .3, 3, 1.4),
                           _num(d.get("horizon"), -1, 2, .5), _num(d.get("ratio"), .3, 2, .5625))
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return {"points": pts, "w": round(max(xs) - min(xs), 2), "d": round(max(ys), 2)}

    async def look(d):
        img = str(d["image"])
        if len(img) > 4_000_000 or not base64.b64decode(img, validate=True).startswith(b"\xff\xd8"):
            raise ValueError("görüntü okunamadı")
        try:
            j = find_json(await app.brain.ask(LOOK % (app.room["w"], app.room["d"]), needs={"camera"}, images=[img], heavy=True))
        except (NoRoute, ProviderError) as e:
            raise ValueError(f"Model bakamadı: {'; '.join(t['why'] for t in e.trace) if isinstance(e, NoRoute) else e}") from None
        items = j.get("esyalar") if isinstance(j, dict) else j
        return clean({**app.room, "boxes": [{**b, "tag": "varsayim"} for b in items or [] if isinstance(b, dict)]})["boxes"]
    for n, f in (("view", view), ("save", save), ("suggest", propose), ("measure", measure), ("look", look)):
        app.command(f"room.{n}", f)

    def opened() -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "oda"}, src="room")
        return "Oda görünümünü açtım."
    app.tools.add(Tool("oda_ac", "Kamera/cihaz yerleşimi için 3B oda ekranını açar", opened, None,
                       says=((r"(?:3b |3d |üç boyutlu )?oda(?:yı|m[ıi]?| görünümünü)? (?:aç|göster)[.!?]*", lambda m: {}),
                             (r"kamerayı nereye koy(?:malıyım|ayım|sam)[.!?]*", lambda m: {})), hint=r"\boda|yerlesim|kor nokta|gorus acisi"))
