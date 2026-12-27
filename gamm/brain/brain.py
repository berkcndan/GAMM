"""TEK yönlendirme katmanı. Rota: Groq -> Gemini -> Ollama (en son).

1. Rota "auto" ise sırayla dene; kullanıcı rota seçtiyse o rota + yerel yedek; "local" ise yalnızca Ollama.
2. Bulut rotası için onay yoksa bir kez sor. "Hayır" denirse o mesajda başka bulut SORULMAZ, Ollama'ya geçilir.
3. İzin verilmeyen veri sınıfı (profil, arşiv) yapısal olarak çıkarılır: gövdeye hiç girmez.
4. İlk işaret gelmeden hata/gecikme olursa sıradaki rotaya geç. Metin geldiyse model değiştirme.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

import httpx

from ..core.approvals import Approvals
from ..core.bus import Bus
from ..core.egress import Egress
from ..core.privacy import CLASSES, CLOUD, PrivacyBlocked, PrivacyGate, redact
from ..core.tools import Tool
from .providers import Gemini, Groq, Ollama, Provider, ProviderError, ToolCall, http_error
from .quota import BLOCKED, Quota

ORDER = ("groq", "gemini", "ollama")
ROUTES = ("auto", "local", "groq", "gemini")
LABEL = {"groq": "Groq", "gemini": "Gemini", "ollama": "Ollama (yerel)"}
_HEAVY = re.compile(r"\b(analiz|karşılaştır|incele|planla|tasarla|kod yaz|hata ayıkla|adım adım|detaylı|ayrıntılı|rapor)", re.I)
THINKING = 45.0            # sn: model "düşünüyorum" işareti verdikten sonra metin için ek süre


@dataclass
class Context:
    """Modele verilebilecek her şey, veri sınıfıyla etiketli."""
    system: str
    history: list[dict]                                    # providers.py'deki ortak biçim + "classes"
    extras: dict[str, str] = field(default_factory=dict)   # sınıf -> sistem eki (izin yoksa çıkarılır)
    needs: set[str] = field(default_factory=lambda: {"chat"})      # bunlar gitmeden soru cevaplanamaz
    max_tokens: int = 800
    tools: list[Tool] = field(default_factory=list)
    once: dict[str, set[str]] = field(default_factory=dict)        # "yalnızca bu mesaj" onayları
    many: bool = False                                     # art arda birçok istek (tartışma): "bu mesaj" seçeneği anlamsız

    @property
    def images(self) -> list[str]:
        return [i for m in self.history for i in m.get("images") or []]

    def build(self, allowed: set[str], cloud: bool) -> tuple[list[dict], set[str]]:
        """İzinli sınıflardan mesaj listesi kurar; gövdede gerçekten bulunan sınıfları da döndürür."""
        used, sys = set(self.needs), [self.system]
        for cls, text in self.extras.items():
            if text and (cls in allowed or cls in self.needs):
                sys.append(text)
                used.add(cls)
        msgs = [{"role": "system", "content": "\n\n".join(s for s in sys if s)}]
        for m in self.history:
            cl = set(m.get("classes") or {"chat"})
            if cl <= allowed | self.needs:
                used |= cl
                msgs.append({k: v for k, v in m.items() if k != "classes"})
        if cloud:
            msgs = [_redacted(m) for m in msgs]
        return msgs, used


def _redacted(m: dict) -> dict:
    out = {**m, "content": redact(m["content"] or "")}
    if m.get("calls"):
        out["calls"] = [ToolCall(c.id, c.name, {k: redact(v) if isinstance(v, str) else v for k, v in (c.args or {}).items()}, c.sig)
                        for c in m["calls"]]
    return out


def is_heavy(text: str) -> bool:
    return len(text) > 600 or bool(_HEAVY.search(text))


def find_json(text: str):
    """Model cevabındaki ilk geçerli JSON nesnesi/dizisi; yoksa None."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"[{\[]", text):
        try:
            return dec.raw_decode(text, m.start())[0]
        except ValueError:
            continue
    return None


class ThinkFilter:
    """Bazı modeller düşüncesini <think>…</think> içinde metne yazar; kullanıcıya gösterilmez."""

    def __init__(self) -> None:
        self.buf, self.inside, self.open = "", False, True

    def feed(self, s: str) -> str:
        if not self.open:
            return s
        self.buf += s
        if not self.inside:
            t = self.buf.lstrip()
            if t.startswith("<think>"):
                self.inside, self.buf = True, t[7:]
            elif "<think>".startswith(t):
                return ""                                  # henüz belli değil
            else:
                self.open = False
                return self.buf
        end = self.buf.find("</think>")
        if end < 0:
            self.buf = self.buf[-8:]
            return ""
        self.open = False
        return self.buf[end + 8:].lstrip("\n")

    def close(self) -> str:
        return self.buf if self.open and not self.inside else ""


OWN = frozenset({"chat", "profile", "archive", "query", "place"})      # “Bir daha sorma” yalnızca bunları kapsar


class NoRoute(Exception):
    def __init__(self, trace: list[dict]):
        super().__init__("Hiçbir model cevap veremedi")
        self.trace = trace


class Brain:
    def __init__(self, bus: Bus, gate: PrivacyGate, egress: Egress, approvals: Approvals, quota: Quota,
                 groq: Groq, gemini: Gemini, ollama: Ollama):
        self.bus, self.gate, self.egress, self.approvals, self.quota = bus, gate, egress, approvals, quota
        self.p: dict[str, Provider] = {"groq": groq, "gemini": gemini, "ollama": ollama}
        self.ollama = ollama
        self.route = "auto"
        self._probed = 0.0
        self.meter = lambda **k: None               # telemetri buraya takılır; yönlendirmeyi etkilemez

    def plan(self, route: str | None = None) -> list[str]:
        route = route or self.route
        if route == "local" or self.gate.lock:
            return ["ollama"]
        return list(ORDER) if route == "auto" else [route, "ollama"]

    # ---- yerel model keşfi ----
    async def _local(self, req) -> dict:
        async with self.egress.open(req, {"chat"}, timeout=2) as r:
            return json.loads(await r.aread())

    async def probe(self, force: bool = False) -> bool:
        """Ollama ayakta mı, hangi GERÇEKTEN yerel modeller var, neler yapabiliyorlar?"""
        if not force and time.monotonic() - self._probed < 15:
            return self.ollama.up
        self._probed = time.monotonic()
        o = self.ollama
        try:
            o.load(await self._local(o.tags_request()))
            for m in [m for m in o.models if m not in o.caps][:20]:
                try:
                    o.caps[m] = set((await self._local(o.show_request(m))).get("capabilities") or ())
                except (httpx.HTTPError, ValueError, AttributeError):
                    o.caps[m] = set()
        except (httpx.HTTPError, ValueError, AttributeError, PrivacyBlocked):
            o.up, o.models = False, []
        return o.up

    # ---- onay ----
    async def _consent(self, name: str, ctx: Context) -> set[str] | None:
        """Bu istekte gidebilecek sınıflar ya da None (hayır)."""
        have = self.gate.granted(name) | ctx.once.get(name, set())
        if ctx.needs <= have:
            return have
        if name in self.gate.refused:
            return None
        msgs, _ = ctx.build(set(ctx.needs), True)
        extras = [{"id": c, "label": CLASSES[c], "preview": redact(t)[:1500]}
                  for c, t in ctx.extras.items() if t and c not in have and c not in ctx.needs]
        what = ", ".join(CLASSES[c].lower() for c in sorted(ctx.needs - have))
        options = [("session", "Bu oturum"), ("always", "Her zaman"), ("all", "Bir daha sorma"), ("deny", "Hayır"), ("refuse", "Hayır, bu oturumda sorma")]
        ans = await self.approvals.ask(
            f"{LABEL[name]} ile cevaplansın mı?",
            f"Gidecek veri: {what}. İnternet üzerinden {LABEL[name]} sunucularına ulaşır. Hayır dersen Ollama kullanılır. \n“Bir daha sorma”: mesajların, profilin, eski sohbet ve notların, genel sorgular ve seçtiğin şehir Groq ve Gemini'ye sormadan gidebilir. Ekran, kamera, mikrofon ve başkalarının mesajları yine sorulur.",
            options if ctx.many else [("once", "Yalnızca bu mesaj"), *options], extras=extras, kind="privacy",
            image=(ctx.images or [""])[0], preview="\n\n".join(f"{m['role']}: {m['content']}" for m in msgs)[-4000:])
        classes = set(ctx.needs) | set(ans.extra)
        if ans.choice == "all":                              # açık ve kapsamı yazılı onay: iki bulut, yalnızca kendi metinleri
            for c in CLOUD:
                self.gate.grant(c, set(OWN), "always")
            self.gate.grant(name, classes, "always")
            return self.gate.granted(name)
        if ans.choice in ("session", "always"):
            self.gate.grant(name, classes, ans.choice)
            return self.gate.granted(name)
        if ans.choice == "once":
            ctx.once[name] = ctx.once.get(name, set()) | classes
            return have | classes
        if ans.choice == "refuse":
            self.gate.refuse(name)
        return None

    # ---- akış ----
    async def stream(self, ctx: Context, *, heavy: bool = False, route: str | None = None,
                     corr: str | None = None, info: dict | None = None) -> AsyncIterator[str | ToolCall]:
        """info doldurulur: provider, classes (cevabın hangi verilerden beslendiği)."""
        trace: list[dict] = []
        cloud_denied = False
        for name in self.plan(route):
            p, cloud = self.p[name], name in CLOUD

            def skip(why: str) -> None:
                trace.append({"provider": name, "ok": False, "why": why})

            if name == "ollama":
                await self.probe(force=not self.ollama.up)
            if cloud and cloud_denied and not ctx.needs <= self.gate.granted(name):
                skip("bulut reddedildi")
                continue
            if why := p.ready() or self.quota.blocked(name) or (None if not ctx.images or p.sees() else "resim anlayan model yok"):
                skip(why)
                continue
            allowed: set[str] | None = set(CLASSES)
            if cloud:
                allowed = await self._consent(name, ctx)
                if allowed is None:
                    cloud_denied = True
                    skip("onay verilmedi")
                    continue
            msgs, used = ctx.build(allowed, cloud)
            req = p.build(msgs, heavy, ctx.max_tokens, [t.spec() for t in ctx.tools])
            ticket = self.gate.ticket(name, used, req.body) if cloud and used <= allowed else None
            started, first, use, err, dt = time.monotonic(), True, {}, None, None
            if cloud:
                self.quota.spend(name)
            try:
                async for item in self._read(p, req, used, ticket, use):
                    if first:
                        first = False
                        dt = time.monotonic() - started
                        self.quota.ok(name, dt)
                        trace.append({"provider": name, "ok": True, "why": f"ilk parça {dt * 1000:.0f} ms"})
                        if info is not None:
                            info.update(provider=name, classes=used)
                        self.bus.publish("route.decided", {"provider": name, "model": p.model(heavy, bool(ctx.images)), "trace": trace,
                                                           "classes": sorted(used)}, src="brain", corr=corr)
                    yield item
                if not first:
                    return
                err = "boş cevap"
                skip("boş cevap")
                self.quota.fail(name, "server")
            except PrivacyBlocked as e:                    # ör. onaydan sonra kilit açıldı
                if not first:
                    raise
                skip(e.reason)
            except ProviderError as e:
                err = e.kind
                self.quota.fail(name, e.kind, e.retry_after)
                if not first:
                    raise
                skip({"unreachable": "ulaşılamadı", "rate": "kota doldu", "auth": "anahtar geçersiz", "net": BLOCKED, "timeout": "çok yavaş",
                      "model": f"model bulunamadı: {p.model(heavy, bool(ctx.images))}"}.get(e.kind, str(e)))
            finally:
                tin, tout = use.get("usage", (0, 0))
                self.meter(provider=name, model=p.model(heavy, bool(ctx.images)), tin=tin, tout=tout, first_ms=None if first else round(dt * 1000), total_ms=round((time.monotonic() - started) * 1000),
                           tools=len(ctx.tools), error=err)
        raise NoRoute(trace)

    async def read_with(self, p: Provider, req, reader, ticket, wait: float) -> str:
        """Özel okuyucuyla tek istek (web araştırması)."""
        return "".join([x async for x in self._read(p, req, {"chat"}, ticket, {}, reader, wait) if isinstance(x, str)])

    async def _read(self, p: Provider, req, classes, ticket, use: dict, reader=None, wait: float | None = None) -> AsyncIterator[str | ToolCall]:
        reader, wait, think, loop = reader or p.reader(), wait or p.first_token, ThinkFilter(), asyncio.get_running_loop()
        try:
            async with asyncio.timeout_at(loop.time() + wait) as guard:
                async with self.egress.open(req, classes, timeout=max(wait, 30), ticket=ticket) as r:
                    if r.status_code != 200:
                        raise http_error(r.status_code, r.headers, (await r.aread()).decode("utf-8", "replace"))
                    alive = False
                    async for line in r.aiter_lines():
                        try:
                            items = list(reader.feed(line))
                        except (ValueError, KeyError, TypeError, AttributeError) as e:
                            raise ProviderError("server", f"anlaşılmayan yanıt: {e}") from None
                        for item in items:
                            if not alive:
                                alive = True
                                guard.reschedule(loop.time() + max(wait, THINKING))
                            if isinstance(item, str):
                                item = think.feed(item)
                            if item:
                                guard.reschedule(None)      # cevap başladı: süre sınırı kalktı
                                yield item
            if rest := think.close():
                yield rest
            for call in reader.close():
                yield call
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout", "süre doldu") from None
        except httpx.HTTPError as e:
            raise ProviderError("unreachable", type(e).__name__) from None
        finally:
            use["usage"] = reader.usage

    # ---- özelliklerin kullandığı kısa yollar ----
    async def ask(self, prompt: str, *, system: str = "Kısa ve doğru yaz.", needs: set[str] = frozenset(), heavy: bool = False,
                  route: str | None = None, max_tokens: int = 600, images: list[str] = (), info: dict | None = None, only: bool = False) -> str:
        """Tek soru, tek metin. Rota bulunamazsa NoRoute fırlatır. only: istekte sohbet yok, yalnızca needs sınıfları var."""
        ctx = Context(system, [{"role": "user", "content": prompt, "classes": set(needs) if only else {"chat"}, **({"images": list(images)} if images else {})}],
                      needs=set(needs) if only else {"chat"} | set(needs), max_tokens=max_tokens)
        return "".join([x async for x in self.stream(ctx, heavy=heavy, route=route, info=info) if isinstance(x, str)])

    async def local_text(self, prompt: str) -> str | None:
        """Arka plan işleri: yalnızca yerel, sormadan, başarısızsa None."""
        try:
            return await self.ask(prompt, route="local", max_tokens=300)
        except (NoRoute, ProviderError):
            return None

    def status(self) -> dict:
        return {"route": self.route, "order": list(ORDER), "providers": [
            {"id": n, "label": LABEL[n], "model": p.model(False), "problem": p.ready() or self.quota.blocked(n),
             "has_key": bool(self.p[n].cfg.key(n)) if n in CLOUD else None, "used": self.quota.used(n),
             "latency_ms": round(self.quota.latency[n] * 1000) if n in self.quota.latency else None}
            for n, p in self.p.items()]}
