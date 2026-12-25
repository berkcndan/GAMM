import json

import httpx
import pytest

from gamm.core.app import App
from gamm.core.config import Config
from gamm.eklenti import attach


class Net:
    """Sahte internet: gerçekte dışarı çıkacak her isteği kaydeder."""

    def __init__(self):
        self.sent: list[httpx.Request] = []
        self.ollama = {"models": [{"name": "gemma3:4b"}]}
        self.reply = {"groq": "groq cevabı", "gemini": "gemini cevabı", "ollama": "yerel cevap"}
        self.fail: dict[str, tuple] = {}
        self.queue: dict[str, list] = {}               # sağlayıcı -> sıradaki cevaplar (metin ya da araç çağrısı listesi)
        self.web: dict[str, object] = {}               # sunucu -> json
        self.caps = ["tools", "vision"]
        self.usage = False

    def to(self, host):
        return [r for r in self.sent if r.url.host == host]

    @property
    def cloud(self):
        return [r for r in self.sent if r.url.host != "127.0.0.1"]

    async def handle(self, req: httpx.Request) -> httpx.Response:
        self.sent.append(req)
        if req.url.host in self.web:
            return httpx.Response(200, json=self.web[req.url.host])
        if req.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": self.caps})
        name = {"api.groq.com": "groq", "generativelanguage.googleapis.com": "gemini"}.get(req.url.host, "ollama")
        f = self.fail.get(name)
        if f == "down":
            raise httpx.ConnectError("kapalı")
        if req.url.path == "/api/tags":
            return httpx.Response(200, json=self.ollama)
        if f:
            return httpx.Response(f[0], headers=f[1], text=f[2] if len(f) > 2 else "")
        if req.url.path.endswith("transcriptions"):
            return httpx.Response(200, json={"text": "merhaba dünya"})
        t = self.queue[name].pop(0) if self.queue.get(name) else self.reply[name]
        if isinstance(t, list):
            return httpx.Response(200, text=self.calls(name, t))
        if name == "groq":
            body = "".join(f'data: {json.dumps({"choices": [{"delta": {"content": c}}]})}\n\n' for c in (t[:3], t[3:])) + ('data: {"choices":[],"usage":{"prompt_tokens":120,"completion_tokens":30}}\n\n' if self.usage else "") + "data: [DONE]\n\n"
        elif name == "gemini":
            body = f'data: {json.dumps({"candidates": [{"content": {"parts": [{"text": t}]}}]})}\n\n'
        else:
            body = json.dumps({"message": {"content": t}}) + "\n" + json.dumps({"done": True}) + "\n"
        return httpx.Response(200, text=body)


    @staticmethod
    def calls(name, items):
        if name == "groq":                              # argümanlar gerçekte parça parça gelir
            rows = []
            for i, (fn, args) in enumerate(items):
                a = json.dumps(args)
                rows += [{"index": i, "id": f"c{i}", "function": {"name": fn, "arguments": a[:4]}}, {"index": i, "function": {"arguments": a[4:]}}]
            return "".join(f'data: {json.dumps({"choices": [{"delta": {"tool_calls": [r]}}]})}\n\n' for r in rows)
        if name == "gemini":
            return f'data: {json.dumps({"candidates": [{"content": {"parts": [{"functionCall": {"name": f, "args": a}, "thoughtSignature": "imza"} for f, a in items]}}]})}\n\n'
        return json.dumps({"message": {"content": "", "tool_calls": [{"function": {"name": f, "arguments": a}} for f, a in items]}}) + "\n"


@pytest.fixture
def net():
    return Net()


@pytest.fixture
async def make(tmp_path, net):
    apps = []

    async def _make(**env):
        cfg = Config(tmp_path, {"GAMM_DATA": str(tmp_path / "data"), "GROQ_API_KEY": "groq-test-key", "GEMINI_API_KEY": "gem-test-key", **env})
        a = App(cfg, httpx.MockTransport(net.handle))
        attach(a)
        a.approvals.timeout = 2
        a.wake.human = lambda *x: True                           # test sesi gerçek ses değil
        await a.brain.probe(force=True)
        apps.append(a)
        return a
    yield _make
    for a in apps:
        await a.stop()


def answer(app, *choices, extra=()):
    """Sıradaki onay isteklerini verilen seçimlerle cevaplar; istekleri döndürür."""
    seen, left = [], list(choices)

    async def h(ev):
        seen.append(ev.data)
        app.approvals.answer(ev.id, left.pop(0) if left else "deny", list(extra))
    app.bus.on("approval.request", handler=h, name="test-user")
    return seen


async def say(app, text):
    sub = app.bus.open("chat.done")
    await app.assistant.submit(text)
    ev = await sub.get()
    sub.close()
    await app.assistant.wait()
    return ev.data
