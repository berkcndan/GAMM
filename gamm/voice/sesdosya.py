"""Yazıdan ses dosyası: GAMM'ın kendi sesiyle, bu bilgisayarda. WAV olarak İndirilenler'e yazılır; metin hiçbir yere gitmez."""
from __future__ import annotations

import base64
import io
import re
import time
import wave
from pathlib import Path

from ..core.tools import Tool, ToolError

LIMIT, PART, GAP = 20_000, 320, .22                              # harf · bir seferde okunan parça · cümle arası sessizlik (sn)


def parts(text: str) -> list[str]:
    """Cümleleri bozmadan okunabilir parçalar; çok uzun cümle virgülden ya da boşluktan bölünür."""
    out: list[str] = []
    for s in re.findall(r"[^.!?…\n]+[.!?…]*", text):
        s = " ".join(s.split())
        while len(s) > PART:
            cut = max(s.rfind(c, 0, PART) for c in (",", ";", ":"))
            cut = cut + 1 if cut > 60 else s.rfind(" ", 0, PART) if s.rfind(" ", 0, PART) > 0 else PART
            out.append(s[:cut].strip())
            s = s[cut:].strip()
        if re.search(r"\w", s):
            if out and len(out[-1]) + len(s) < 90:
                out[-1] += " " + s
            else:
                out.append(s)
    return out


def to_wav(pcm: list[bytes], rate: int) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((b"\0\0" * int(rate * GAP)).join(pcm))
    return b.getvalue()


def file_name(text: str) -> str:
    words = re.sub(r"[^\w\s-]", "", text)[:48].split()
    return "GAMM " + (" ".join(words[:6]) or "ses")


def free(folder: Path, name: str, ext: str) -> Path:
    p, i = folder / f"{name}{ext}", 2
    while p.exists():
        p, i = folder / f"{name} ({i}){ext}", i + 1
    return p


def register(app) -> None:
    made: set[str] = set()

    async def folder() -> Path:
        if app.egress.shell:
            return Path(await app.egress.shell.call("indirilenler"))
        d = Path.home() / "Downloads"
        return d if d.is_dir() else app.cfg.data / "ses"

    async def make(text: str, voice: str = "", speed: float = 1.0) -> dict:
        rows = parts(str(text)[:LIMIT])
        if not rows:
            raise ValueError("Okunacak bir metin yok.")
        if why := app.tts.problem():
            raise ValueError(f"Ses kurulu değil: {why}. Panel > GAMM > Doğal ses'ten kur.")
        pcm, rate = [], 0
        for i, s in enumerate(rows):
            r = await app.tts.say(s, speed, voice)
            pcm.append(base64.b64decode(r["pcm"]))
            rate = r["rate"]
            app.bus.publish("voicefile.progress", {"i": i + 1, "n": len(rows)}, src="sesdosya")
        d = await folder()
        d.mkdir(parents=True, exist_ok=True)
        p = free(d, file_name(rows[0]), ".wav")
        p.write_bytes(to_wav(pcm, rate))
        made.add(str(p))
        if app.egress.shell:
            await app.egress.shell.call("goster", yol=str(p))
        return {"yol": str(p), "ad": p.name, "sn": round(sum(map(len, pcm)) / 2 / rate + GAP * (len(pcm) - 1), 1), "t": time.time()}

    async def cmd(d):
        return await make(d.get("text", ""), str(d.get("voice") or ""), float(d.get("speed", 1)))

    async def show(d):
        if str(d["yol"]) in made and app.egress.shell:           # yalnızca burada üretilen dosya
            await app.egress.shell.call("goster", yol=str(d["yol"]))
    app.command("voicefile.make", cmd)
    app.command("voicefile.show", show)

    async def run(metin: str) -> str:
        if metin == "*son*":
            metin = app.assistant.last_reply
        try:
            r = await make(metin)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return f"Ses dosyası hazır efendim, {r['sn']:.0f} saniye: {r['ad']}. İndirilenler klasöründe."

    def opened() -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "sesdosya"}, src="sesdosya")
        return "Ses dosyası ekranını açtım."
    kind = r"(?:ses dosyası|ses kaydı|sesli dosya|wav|mp3)"
    app.tools.add(
        Tool("ses_dosyasi", "Verilen metni GAMM'ın sesiyle ses dosyasına çevirip İndirilenler'e kaydeder", run, "agent.write", {"metin": ("string", "Okunacak metin")}, ("metin",), (
            (rf"(?:son |az önceki )?(?:cevabını|dediğini|söylediğini|bunu) {kind}(?:na çevir| yap| olarak ver| olarak kaydet)[.!?]*", lambda m: {"metin": "*son*"}),
            (rf"(?:şunu|bunu) {kind}(?:na çevir| yap| olarak ver)?\s*:\s*([\s\S]+)", lambda m: {"metin": m[1]}),
            (rf"{kind}(?:na çevir| yap| oluştur| üret)?\s*:\s*([\s\S]+)", lambda m: {"metin": m[1]})), hint=r"ses dosya|ses kayd|sesli dosya|\bwav\b|\bmp3\b"),
        Tool("ses_ekrani", "", opened, None, says=((rf"{kind} (?:oluştur|üret|yap|hazırla)[.!?]*", lambda m: {}),), model=False))
