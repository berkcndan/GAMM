"""Kurallı simülasyon: değişkenler (en az / beklenen / en çok) + adım formülleri + tohumlu Monte Carlo.

Model en fazla TASLAK kurar; sonucu daima bu motor hesaplar. Her girdi etiketlidir:
veri (GAMM'ın saydığı) · kullanici (sen verdin) · varsayim (tahmin). Aynı tohum aynı sonucu verir.
"""
from __future__ import annotations

import ast
import asyncio
import math
import random
import re
import statistics

from ..core.tools import Tool
from .brain import NoRoute, find_json
from .providers import ProviderError

TAGS = ("veri", "kullanici", "varsayim")
FUNCS = {"min": min, "max": max, "abs": abs, "round": round, "sqrt": math.sqrt, "floor": math.floor, "ceil": math.ceil, "exp": math.exp, "log": math.log}
_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load, ast.Call, ast.IfExp, ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.Not,
          ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
N = 4000


def compile_expr(src: str, names: set[str]):
    """Yalnızca aritmetik. Nitelik, indeks, atama, başka işlev yok; üs sınırlı."""
    if len(src) > 300:
        raise ValueError("formül çok uzun")
    try:
        tree = ast.parse(src, mode="eval")
    except (SyntaxError, ValueError):
        raise ValueError(f"anlaşılmayan formül: {src[:60]}") from None
    for n in ast.walk(tree):
        if not isinstance(n, _NODES):
            raise ValueError(f"formülde izin verilmeyen ifade: {src[:60]}")
        if isinstance(n, ast.Constant) and (isinstance(n.value, bool) or not isinstance(n.value, (int, float)) or abs(n.value) > 1e15):
            raise ValueError("formülde yalnızca sayı olabilir")
        if isinstance(n, ast.Pow):
            continue
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow) and not (isinstance(n.right, ast.Constant) and abs(n.right.value) <= 6):
            raise ValueError("üs en çok 6 olabilir")
        if isinstance(n, ast.Call) and (not isinstance(n.func, ast.Name) or n.func.id not in {*FUNCS, "sans"} or n.keywords):
            raise ValueError("bilinmeyen işlev")
        if isinstance(n, ast.Name) and n.id not in names | set(FUNCS) | {"sans"}:
            raise ValueError(f"tanımsız değişken: {n.id}")
    return compile(tree, "<formül>", "eval")


def clean(m: dict) -> dict:
    vars_, steps, names = [], [], set()
    for v in (m.get("vars") or [])[:20]:
        i = str(v["id"])
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,30}", i) or i in names or i in FUNCS or i == "sans":
            raise ValueError(f"geçersiz değişken adı: {i}")
        lo, mid, hi = (float(v[k]) for k in ("low", "mode", "high"))
        if not all(map(math.isfinite, (lo, mid, hi))) or not lo <= mid <= hi or max(abs(lo), abs(hi)) > 1e12:
            raise ValueError(f"{v.get('label') or i}: en az ≤ beklenen ≤ en çok olmalı")
        names.add(i)
        vars_.append({"id": i, "label": str(v.get("label") or i)[:80], "low": lo, "mode": mid, "high": hi, "unit": str(v.get("unit") or "")[:15],
                      "tag": v.get("tag") if v.get("tag") in TAGS else "varsayim", "why": str(v.get("why") or "")[:160]})
    for s in (m.get("steps") or [])[:20]:
        i = str(s["id"])
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,30}", i) or i in names or i in FUNCS:
            raise ValueError(f"geçersiz adım adı: {i}")
        compile_expr(str(s["expr"]), names)
        names.add(i)
        steps.append({"id": i, "label": str(s.get("label") or i)[:80], "expr": str(s["expr"]), "unit": str(s.get("unit") or "")[:15]})
    if not vars_ or not steps:
        raise ValueError("en az bir değişken ve bir formül gerekli")
    g = m.get("goal") if isinstance(m.get("goal"), dict) else None
    goal = {"op": "<=" if g.get("op") == "<=" else ">=", "value": float(g["value"])} if g and g.get("value") not in (None, "") else None
    return {"title": str(m.get("title") or "Simülasyon")[:100], "vars": vars_, "steps": steps, "goal": goal}


def _ranks(x: list[float]) -> list[float]:
    order, r, i = sorted(range(len(x)), key=x.__getitem__), [0.0] * len(x), 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def run(m: dict, seed: int = 1, n: int = N) -> dict:
    m, rnd = clean(m), random.Random(seed)
    names = {v["id"] for v in m["vars"]}
    code = []
    for s in m["steps"]:
        code.append((s["id"], compile_expr(s["expr"], names)))
        names.add(s["id"])
    env = {"__builtins__": {}, **FUNCS, "sans": lambda p: 1 if rnd.random() < p else 0}
    draws, out, bad = {v["id"]: [] for v in m["vars"]}, [], 0
    for _ in range(n):
        loc = {v["id"]: v["mode"] if v["low"] == v["high"] else rnd.triangular(v["low"], v["high"], v["mode"]) for v in m["vars"]}
        got = dict(loc)
        try:
            for i, c in code:
                loc[i] = float(eval(c, env, loc))              # yalnızca compile_expr'den geçmiş aritmetik
            y = loc[code[-1][0]]
            if not math.isfinite(y):
                raise ValueError
        except (ArithmeticError, ValueError, TypeError):
            bad += 1
            continue
        out.append(y)
        for k, v in got.items():
            draws[k].append(v)
    if len(out) < n / 2:
        raise ValueError("Formül çoğu denemede hesaplanamadı (sıfıra bölme olabilir).")
    q = sorted(out)
    pick = lambda p: q[min(len(q) - 1, int(p * len(q)))]
    lo, hi = pick(.005), pick(.995)
    bins = [0] * 24
    for y in out:
        if hi > lo and lo <= y <= hi:
            bins[min(23, int((y - lo) / (hi - lo) * 24))] += 1
    ry = _ranks(out)
    drivers = []
    for v in m["vars"]:
        x = draws[v["id"]]
        if v["low"] != v["high"] and hi > lo:
            drivers.append({"id": v["id"], "label": v["label"], "tag": v["tag"], "effect": round(statistics.correlation(_ranks(x), ry), 2)})
    g = m["goal"]
    guess = [v["label"] for v in m["vars"] if v["tag"] == "varsayim"]
    return {"model": m, "seed": seed, "n": len(out), "failed": bad, "result": {**{k: m["steps"][-1][k] for k in ("label", "unit")}, "p10": pick(.1), "p50": pick(.5), "p90": pick(.9)},
            "hist": {"lo": lo, "hi": hi, "bins": bins}, "chance": round(sum(y <= g["value"] if g["op"] == "<=" else y >= g["value"] for y in out) / len(out), 3) if g else None,
            "drivers": sorted(drivers, key=lambda d: -abs(d["effect"])), "guesses": guess}


def _v(i, label, lo, mid, hi, unit="", why="", tag="varsayim"):
    return {"id": i, "label": label, "low": lo, "mode": mid, "high": hi, "unit": unit, "why": why, "tag": tag}


TEMPLATES = {
    "proje": {"title": "Proje ne zaman biter?", "vars": [_v("is_sayisi", "Kalan iş", 8, 12, 20, "iş"), _v("is_gun", "İş başına süre", .5, 1, 3, "gün"), _v("haftalik", "Haftada çalışılan gün", 3, 4, 5, "gün"), _v("aksama", "Aksama payı", 0, .15, .5, "", "Beklenmeyen işlerin eklediği oran")],
              "steps": [{"id": "is_yuku", "label": "Toplam iş", "expr": "is_sayisi * is_gun * (1 + aksama)", "unit": "gün"}, {"id": "hafta", "label": "Bitiş süresi", "expr": "is_yuku / haftalik", "unit": "hafta"}], "goal": {"op": "<=", "value": 5}},
    "birikim": {"title": "Hedef tutar birikir mi?", "vars": [_v("gelir", "Aylık gelir", 40000, 45000, 50000, "TL"), _v("gider", "Aylık gider", 28000, 33000, 42000, "TL"), _v("ay", "Süre", 12, 12, 12, "ay"), _v("surpriz", "Beklenmeyen gider", 0, 10000, 60000, "TL")],
                "steps": [{"id": "birikim", "label": "Birikim", "expr": "(gelir - gider) * ay - surpriz", "unit": "TL"}], "goal": {"op": ">=", "value": 100000}},
    "etkinlik": {"title": "Etkinliğe kaç kişi gelir?", "vars": [_v("davetli", "Davetli", 40, 40, 40, "kişi"), _v("evet", "Evet deme oranı", .3, .5, .75), _v("gelmeme", "Evet deyip gelmeyen", .05, .2, .4)],
                 "steps": [{"id": "gelen", "label": "Gelen kişi", "expr": "davetli * evet * (1 - gelmeme)", "unit": "kişi"}], "goal": {"op": ">=", "value": 15}},
}
DRAFT = """Kullanıcının sorusunu küçük bir sayısal simülasyon modeline çevir. Yalnızca JSON döndür:
{"title":"...","vars":[{"id":"kisi","label":"Kişi sayısı","low":1,"mode":2,"high":4,"unit":"kişi","why":"kısa gerekçe"}],
"steps":[{"id":"sonuc","label":"Sonuç","expr":"kisi * 2","unit":""}],"goal":{"op":">=","value":5}}
Kurallar: id küçük harf ASCII; formülde yalnızca + - * / ** karşılaştırma, min max abs round sqrt floor ceil ve sans(olasılık) kullan. Son adım cevaptır.
En çok 8 değişken, 5 adım. Kullanıcının verdiği sayıyı aynen kullan. Soru: """


def label_numbers(m: dict, text: str) -> dict:
    """Modelin 'kesin' demesine bakılmaz: sayı kullanıcının cümlesinde geçiyorsa 'kullanici', geçmiyorsa 'varsayim'."""
    said = {float(x.replace(".", "").replace(",", ".")) if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", x) else float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)*", text) if x.count(",") + x.count(".") <= 1 or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", x)}
    for v in m["vars"]:
        v["tag"] = "kullanici" if v["mode"] in said and v["mode"] != 0 else "varsayim"
    return m


def register(app) -> None:
    async def templates(d):
        out = {k: t["title"] for k, t in TEMPLATES.items()}
        ppl = getattr(app, "people", None)
        return {"templates": out, "people": [{"key": k, "name": c["name"]} for k, c in ppl.cards.items() if len(c["reply"]) >= 5] if ppl else []}

    async def load(d):
        if d.get("person"):                                                # kişinin GERÇEK cevap sürelerinden kurulan model
            c = app.people.cards[str(d["person"])]
            r = sorted(x / 3600 for x in c["reply"])
            at = lambda p: round(r[int(p * (len(r) - 1))], 2)
            lo, mid, hi = at(.1), at(.5), max(at(.9), .01)
            return clean({"title": f"{c['name']} ne zaman döner?", "vars": [_v("yanit", "Geçmişteki cevap süresi", lo, mid, hi, "saat", f"{len(r)} gerçek cevaptan: %10, ortanca, %90", "veri"),
                          _v("mesgul", "Bugünkü yoğunluk çarpanı", .8, 1, 2, "", "Bugün meşgul olup olmadığını bilmiyorum")],
                          "steps": [{"id": "sure", "label": "Dönüş süresi", "expr": "yanit * mesgul", "unit": "saat"}], "goal": {"op": "<=", "value": max(1, round(mid))}})
        return clean(TEMPLATES[str(d["id"])])

    async def go(d):
        return await asyncio.to_thread(run, d["model"], int(d.get("seed", 1)))

    async def draft(d):
        text = str(d["text"])[:1500]
        try:
            j = find_json(await app.brain.ask(DRAFT + text, heavy=True, max_tokens=1200))
        except NoRoute as e:
            raise ValueError("Model yok; hazır şablonlardan başlayabilirsin. (" + "; ".join(t["why"] for t in e.trace) + ")") from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        try:
            return label_numbers(clean(j), text)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"Modelin taslağı kullanılamadı ({e}). Tekrar dene ya da şablondan başla.") from None
    for n, f in (("templates", templates), ("load", load), ("run", go), ("draft", draft)):
        app.command(f"sim.{n}", f)

    def opened(soru: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "sim", "arg": {"text": soru} if soru else None}, src="sim")
        return "Simülasyonu kuruyorum; varsayımları ekranda düzeltebilirsin." if soru else "Simülasyon ekranını açtım."
    app.tools.add(Tool("simulasyon", "Sayısal bir 'ya şöyle olursa' sorusu için simülasyon ekranı açar", opened, None, {"soru": ("string", "Simüle edilecek soru")}, (),
                       ((r"simüle et\s*[:,]\s*(.+)", lambda m: {"soru": m[1]}), (r"simülasyon(?:u)? aç[.!?]*", lambda m: {})), hint=r"simul|ya soyle olursa|ihtimal|olasilik"))
