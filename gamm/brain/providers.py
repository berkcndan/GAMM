"""Model bağdaştırıcıları. Her biri yalnızca iki şey bilir: isteği kur, akışı çöz.

Ortak iç biçim (geçmiş):
  {"role": "user"|"assistant"|"system", "content": str, "images"?: [base64 jpeg], "calls"?: [ToolCall]}
  {"role": "tool", "id": str, "name": str, "content": str}
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterator

from ..core.config import Config
from ..core.egress import Request


class ProviderError(Exception):
    """kind: unreachable | rate | auth | model | timeout | server"""

    def __init__(self, kind: str, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.kind, self.retry_after = kind, retry_after


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict
    sig: str | None = None          # Gemini'nin düşünce imzası; sonraki turda aynen geri verilmek zorunda


def http_error(status: int, headers, body: str) -> ProviderError:
    ra = headers.get("retry-after", "")
    try:
        wait = float(ra) if ra else None
    except ValueError:
        wait = None
    kind = {401: "auth", 403: "auth", 404: "model", 429: "rate", 408: "timeout"}.get(status, "server")
    low = body.lower()
    if status == 400 and "api key" in low:
        kind = "auth"
    elif status == 403 and "api key" not in low and "api_key" not in low or status == 400 and "location is not supported" in low:
        kind = "net"                                             # anahtar sağlam; ağ ya da VPN adresi engelli
    return ProviderError(kind, f"HTTP {status}: {body[:200]}", wait)


def _dump(d: dict) -> bytes:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode()


class Reader:
    """Akış çözücü. feed() metin, ToolCall ya da '' (canlı ama metin yok, ör. düşünüyor) üretir. usage: (giren, çıkan) jeton."""
    usage: tuple[int, int] = (0, 0)

    def feed(self, line: str) -> Iterator[str | ToolCall]:
        raise NotImplementedError

    def close(self) -> Iterator[ToolCall]:
        return iter(())


@dataclass
class Provider:
    cfg: Config
    name = ""
    first_token = 10.0         # sn: ilk işaret bu sürede gelmezse sıradaki rotaya geç

    def ready(self) -> str | None:
        """None = kullanılabilir; aksi halde kısa Türkçe sebep."""
        return None if self.cfg.key(self.name) else "API anahtarı yok"

    def sees(self) -> bool:
        """Resim anlayabiliyor mu?"""
        return True

    def model(self, heavy: bool, vision: bool = False) -> str:
        raise NotImplementedError

    def build(self, messages: list[dict], heavy: bool, max_tokens: int, tools: list[dict] | None = None) -> Request:
        raise NotImplementedError

    def reader(self) -> Reader:
        raise NotImplementedError


def mime(b64: str) -> str:
    return "image/png" if b64.startswith("iVBOR") else "image/jpeg"


def has_image(messages: list[dict]) -> bool:
    return any(m.get("images") for m in messages)


# ------------------------------------------------------------------ Groq (OpenAI biçimi)
class _OpenAiReader(Reader):
    def __init__(self):
        self.calls: dict[int, dict] = {}

    def feed(self, line):
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            return
        d = json.loads(line[5:])
        if "error" in d:
            raise ProviderError("server", str(d["error"])[:200])
        if u := d.get("usage") or (d.get("x_groq") or {}).get("usage"):
            self.usage = (u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0)
        delta = (d.get("choices") or [{}])[0].get("delta") or {}
        for c in delta.get("tool_calls") or []:
            slot = self.calls.setdefault(c.get("index", 0), {"id": "", "name": "", "args": ""})
            fn = c.get("function") or {}
            slot["id"] = c.get("id") or slot["id"]
            slot["name"] += fn.get("name") or ""
            slot["args"] += fn.get("arguments") or ""
        yield delta.get("content") or ""

    def close(self):
        for i, c in sorted(self.calls.items()):
            try:
                args = json.loads(c["args"] or "{}")
            except ValueError:
                args = None                                   # araç katmanı "geçersiz argüman" der
            yield ToolCall(c["id"] or f"call_{i}", c["name"], args)


class Groq(Provider):
    name, first_token = "groq", 8.0

    def model(self, heavy, vision=False):
        if vision:
            return self.cfg.get("GROQ_MODEL_VISION", "qwen/qwen3.8-27b")
        return self.cfg.get("GROQ_MODEL_HEAVY", "openai/gpt-oss-120b") if heavy else self.cfg.get("GROQ_MODEL", "openai/gpt-oss-20b")

    @staticmethod
    def _message(m: dict) -> dict:
        if m["role"] == "tool":
            return {"role": "tool", "tool_call_id": m["id"], "content": m["content"]}
        if m.get("calls"):
            return {"role": "assistant", "content": m["content"] or None, "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.args or {}, ensure_ascii=False)}}
                for c in m["calls"]]}
        if m.get("images"):
            return {"role": m["role"], "content": [{"type": "text", "text": m["content"]}] + [
                {"type": "image_url", "image_url": {"url": f"data:{mime(i)};base64,{i}"}} for i in m["images"]]}
        return {"role": m["role"], "content": m["content"]}

    def build(self, messages, heavy, max_tokens, tools=None):
        model = self.model(heavy, has_image(messages))
        body = {"model": model, "messages": [self._message(m) for m in messages], "stream": True, "stream_options": {"include_usage": True}}
        if "gpt-oss" in model:            # düşünme payı da bu bütçeden düşer; yoksa cevap boş gelebilir
            body["reasoning_effort"] = "medium" if heavy else "low"
        body["max_completion_tokens"] = max_tokens + (2000 if heavy else 600)
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        return Request("groq", "https://api.groq.com/openai/v1/chat/completions", _dump(body),
                       {"Authorization": f"Bearer {self.cfg.key('groq')}", "Content-Type": "application/json"})

    def reader(self):
        return _OpenAiReader()


# ------------------------------------------------------------------ Gemini
class _GeminiReader(Reader):
    n = 0

    def feed(self, line):
        if not line.startswith("data:"):
            return
        d = json.loads(line[5:])
        if "error" in d:
            raise ProviderError("server", str(d["error"])[:200])
        if u := d.get("usageMetadata"):
            self.usage = (u.get("promptTokenCount") or 0, (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0))
        yield ""
        for p in ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []:
            if fc := p.get("functionCall"):
                self.n += 1
                yield ToolCall(fc.get("id") or f"call_{self.n}", fc.get("name", ""), fc.get("args") or {}, p.get("thoughtSignature"))
            elif not p.get("thought") and p.get("text"):
                yield p["text"]


class Gemini(Provider):
    name, first_token = "gemini", 12.0

    def model(self, heavy, vision=False):
        return self.cfg.get("GEMINI_MODEL", "gemini-flash-latest")

    @staticmethod
    def _content(m: dict) -> dict:
        if m["role"] == "tool":
            return {"role": "user", "parts": [{"functionResponse": {"name": m["name"], "response": {"result": m["content"]}}}]}
        parts = [{"text": m["content"]}] if m["content"] else []
        parts += [{"inlineData": {"mimeType": mime(i), "data": i}} for i in m.get("images") or []]
        for c in m.get("calls") or []:       # imzası olmayan (başka modelden gelen) çağrı için Google'ın belgelediği geçiş değeri
            parts.append({"functionCall": {"name": c.name, "args": c.args or {}},
                          "thoughtSignature": c.sig or "skip_thought_signature_validator"})
        return {"role": "model" if m["role"] == "assistant" else "user", "parts": parts}

    def build(self, messages, heavy, max_tokens, tools=None):
        body = {"systemInstruction": {"parts": [{"text": "\n\n".join(m["content"] for m in messages if m["role"] == "system")}]},
                "contents": [self._content(m) for m in messages if m["role"] != "system"],
                "generationConfig": {"maxOutputTokens": max_tokens + 2000}}      # düşünme payı
        if tools:
            body["tools"] = [{"functionDeclarations": [t if t["parameters"]["properties"] else {k: t[k] for k in ("name", "description")}
                                                       for t in tools]}]
        return Request("gemini", "https://generativelanguage.googleapis.com/v1beta/models/"
                       f"{self.model(heavy)}:streamGenerateContent?alt=sse", _dump(body),
                       {"x-goog-api-key": self.cfg.key("gemini"), "Content-Type": "application/json"})

    def reader(self):
        return _GeminiReader()


# ------------------------------------------------------------------ Ollama
def is_ollama_cloud(entry: dict) -> bool:
    """Ollama'nın 'cloud' modelleri 127.0.0.1'den çağrılır ama veriyi ollama.com'a yollar: yerel SAYILMAZ."""
    tag = str(entry.get("name", "")).rpartition(":")[2].lower()
    return tag == "cloud" or tag.endswith("-cloud") or bool(entry.get("remote_host") or entry.get("remote_model"))


class _OllamaReader(Reader):
    n = 0

    def feed(self, line):
        if not line.strip():
            return
        d = json.loads(line)
        if "error" in d:
            raise ProviderError("server", str(d["error"])[:200])
        if d.get("done"):
            self.usage = (d.get("prompt_eval_count") or 0, d.get("eval_count") or 0)
        m = d.get("message") or {}
        yield m.get("content") or ""
        for c in m.get("tool_calls") or []:
            self.n += 1
            fn = c.get("function") or {}
            yield ToolCall(f"call_{self.n}", fn.get("name", ""), fn.get("arguments") or {})


@dataclass
class Ollama(Provider):
    models: list[str] = field(default_factory=list)
    caps: dict[str, set[str]] = field(default_factory=dict)      # model -> {"tools", "vision", "thinking"}
    up: bool = False
    name, first_token = "ollama", 60.0      # ilk çağrıda model belleğe yüklenir

    def ready(self):
        if not self.up:
            return "Ollama çalışmıyor"
        return None if self.model(False) else "yerel model kurulu değil"

    def _with(self, cap: str) -> str:
        return next((m for m in self.models if cap in self.caps.get(m, ())), "")

    def sees(self):
        return bool(self._with("vision"))

    def model(self, heavy, vision=False):
        want = self.cfg.get("OLLAMA_MODEL")
        chosen = next((m for m in (want, f"{want}:latest") if m in self.models), "") if want else (self.models or [""])[0]
        if vision and "vision" not in self.caps.get(chosen, ()):
            return self._with("vision")
        return chosen

    def tags_request(self) -> Request:
        return Request("ollama", self.cfg.ollama_url + "/api/tags", method="GET")

    def show_request(self, model: str) -> Request:
        return Request("ollama", self.cfg.ollama_url + "/api/show", _dump({"model": model}), {"Content-Type": "application/json"})

    def load(self, tags: dict) -> None:
        self.up = True
        self.models = [m["name"] for m in tags.get("models", [])
                       if m.get("name") and not is_ollama_cloud(m) and "embed" not in m["name"]]

    @staticmethod
    def _message(m: dict) -> dict:
        out = {"role": m["role"], "content": m["content"]}
        if m.get("images"):
            out["images"] = m["images"]
        if m.get("calls"):
            out["tool_calls"] = [{"function": {"name": c.name, "arguments": c.args or {}}} for c in m["calls"]]
        if m["role"] == "tool":
            out["tool_name"] = m["name"]
        return out

    def build(self, messages, heavy, max_tokens, tools=None):
        model = self.model(heavy, has_image(messages))
        caps = self.caps.get(model, set())
        body = {"model": model, "messages": [self._message(m) for m in messages], "stream": True, "keep_alive": "30m",
                "options": {"num_predict": max_tokens + 600, "num_ctx": 8192}}
        if tools and "tools" in caps:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        if "thinking" in caps and not heavy:
            body["think"] = False                                # kısa sohbette düşünme beklemesi olmasın
        return Request("ollama", self.cfg.ollama_url + "/api/chat", _dump(body), {"Content-Type": "application/json"})

    def reader(self):
        return _OllamaReader()
