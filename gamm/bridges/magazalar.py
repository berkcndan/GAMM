"""Mağaza listesi, istek çözme ve ürün sıralama. Ağa çıkmaz."""
from __future__ import annotations

import re
import statistics
from urllib.parse import urlsplit

from ..core.text import fold, stems

# kimlik: (ad, arama adresi, sepet adresi ya da "" (yalnızca fiyat), küme)
SHOPS = {
    "trendyol": ("Trendyol", "https://www.trendyol.com/sr?q={}", "https://www.trendyol.com/sepet", "genel"),
    "hepsiburada": ("Hepsiburada", "https://www.hepsiburada.com/ara?q={}", "https://checkout.hepsiburada.com/sepetim", "genel"),
    "amazon": ("Amazon", "https://www.amazon.com.tr/s?k={}", "https://www.amazon.com.tr/gp/cart/view.html", "genel"),
    "n11": ("N11", "https://www.n11.com/arama?q={}", "https://www.n11.com/sepetim", "genel"),
    "pttavm": ("PttAVM", "https://www.pttavm.com/arama?q={}", "https://www.pttavm.com/sepet", "genel"),
    "akakce": ("Akakçe", "https://www.akakce.com/arama/?q={}", "", "genel"),
    "robotistan": ("Robotistan", "https://www.robotistan.com/arama?q={}", "https://www.robotistan.com/sepet", "parca"),
    "direnc": ("Direnç.net", "https://www.direnc.net/arama?q={}", "https://www.direnc.net/sepet", "parca"),
    "robolink": ("Robolink", "https://www.robolinkmarket.com/arama?q={}", "https://www.robolinkmarket.com/sepet", "parca"),
    "itopya": ("İtopya", "https://www.itopya.com/arama/?text={}", "https://www.itopya.com/sepet", "bilgisayar"),
    "incehesap": ("İncehesap", "https://www.incehesap.com/q/{}/", "https://www.incehesap.com/sepet/", "bilgisayar"),
    "vatan": ("Vatan", "https://www.vatanbilgisayar.com/arama/{}/", "https://www.vatanbilgisayar.com/sepet", "bilgisayar"),
    "teknosa": ("Teknosa", "https://www.teknosa.com/arama/?s={}", "https://www.teknosa.com/sepet", "bilgisayar"),
    "mediamarkt": ("MediaMarkt", "https://www.mediamarkt.com.tr/tr/search.html?query={}", "https://www.mediamarkt.com.tr/tr/checkout", "bilgisayar"),
    "koctas": ("Koçtaş", "https://www.koctas.com.tr/search?q={}", "https://www.koctas.com.tr/sepet", "ev"),
    "idefix": ("İdefix", "https://www.idefix.com/arama?q={}", "https://www.idefix.com/sepetim", "kitap"),
}
GROUPS = {"genel": "Genel", "parca": "Elektronik parça", "bilgisayar": "Bilgisayar", "ev": "Ev ve yapı", "kitap": "Kitap"}
_PART = re.compile(r"arduino|raspberry|esp ?(?:32|8266)|sensor|servo|step motor|dc motor|breadboard|jumper|direnc|kondansator|transistor|\bled\b|role|lehim|filament|hc.?(?:sr04|05|06)|l298|lipo|modul|devre|\bpcb\b|potansiyometre|mosfet|regulator|18650|drone")
_PC = re.compile(r"ekran karti|islemci|anakart|\bram\b|\bssd\b|laptop|monitor|klavye|\bmouse\b|kulaklik|\brtx\b|ryzen|\bpsu\b|power supply|notebook|oyuncu")
_HOME = re.compile(r"\bmatkap\b|vida|\bboya\b|musluk|\bampul\b|zimpara|tornavida|silikon|hortum")
_BOOK = re.compile(r"\bkitap|\broman|yayin")
# Aranan sözde geçmeyip üründe geçiyorsa büyük ihtimalle aksesuardır: en ucuz diye önerilmez, yine de listede görünür
_SIDE = ("kilif", "shield", "kutu", "kutusu", "muhafaza", "plaka", "pleksi", "sticker", "etiket", "aksesuar", "yedek", "koruyucu", "kitap", "kitabi", "e-kitap", "tutucu", "stand", "aparat", "kablosu", "konnektor", "soketi", "adaptoru", "tasma", "kordon", "manuel", "poster", "egitimi", "uyumlu kilif")


def shop_of(url: str) -> str | None:
    h = (urlsplit(url).hostname or "").lower()
    return next((k for k, s in SHOPS.items() if h == (r := urlsplit(s[1]).hostname.removeprefix("www.")) or h.endswith("." + r)), None)


def suggest(texts: list[str]) -> list[str]:
    """İsteğe uygun mağazalar: genel olanlar her zaman, uzman olanlar konuya göre."""
    f = " ".join(fold(t) for t in texts)
    want = {"genel"} | {g for g, rx in (("parca", _PART), ("bilgisayar", _PC), ("ev", _HOME), ("kitap", _BOOK)) if rx.search(f)}
    return [k for k, s in SHOPS.items() if s[3] in want]


def parse(text: str) -> list[dict]:
    """"2 tane arduino uno, hc-sr04 ve jumper kablo" -> [{q, n}]"""
    nums = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "on": 10}
    out = []
    for p in re.split(r"[,;\n•]+|\s+ve\s+|\s+bir de\s+|\s+ayrıca\s+", text):
        p = re.sub(r"^[\s\-*\d.]*(?<=[.)])\s*|^\s*[-*]\s*", "", p) if re.match(r"\s*(?:\d+[.)]\s|[-*])", p) else p
        p = re.sub(r"\s+", " ", p).strip(" .!?")
        n = 1
        if m := re.match(rf"(\d{{1,3}}|{'|'.join(nums)})\s*(?:tane|adet|x)\s+(.+)", p, re.I):
            n, p = int(m[1]) if m[1].isdigit() else nums[m[1].lower()], m[2]
        elif m := re.match(r"(.+?)\s*(?:x\s*(\d{1,2})|\((\d{1,2})\))$", p):
            n, p = int(m[2] or m[3]), m[1]
        p = re.sub(r"ğ[ıiuü]$", "k", p)                          # kulaklığı -> kulaklık
        if 1 < len(p) < 120:
            out.append({"q": p, "n": max(1, min(99, n))})
    return out[:25]


def rank(q: str, found: list[dict]) -> list[dict]:
    """Aranana uymayanı atar, aksesuarı ve kuşkulu ucuz olanı geriye alır, kalanı fiyata göre dizer."""
    want, f = {w for w in re.findall(r"[a-z0-9]+", fold(q)) if len(w) > 1 or w.isdigit()}, fold(q)
    out = []
    for x in found:
        n = fold(x["name"])
        flat = re.sub(r"[^a-z0-9]", "", n)
        hit = sum(w in n or w in flat or bool(stems(w) & stems(n)) for w in want)
        if want and hit < max(1, -(-len(want) * 3 // 4)):
            continue
        side = any(re.search(rf"\b{re.escape(s)}", n) and s not in f for s in _SIDE) or (" icin " in f" {n} " and " icin " not in f" {f} ")
        out.append({**x, "side": side})
    main = [x["price"] for x in out if not x["side"] and x["stock"]]
    if len(main) >= 4:                                           # ortancanın beşte birinden ucuzsa aynı ürün değildir
        mid = statistics.median(main)
        for x in out:
            x["side"] = x["side"] or x["price"] < mid / 5
    return sorted(out, key=lambda x: (not x["stock"], x["side"], x["price"]))
