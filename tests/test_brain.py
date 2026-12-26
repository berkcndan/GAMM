import asyncio
import json

from conftest import answer, say


def grant_all(app):
    app.gate.grant("groq", {"chat"}, "session")
    app.gate.grant("gemini", {"chat"}, "session")


async def test_order_is_groq_gemini_ollama_last(make):
    assert (await make()).brain.plan() == ["groq", "gemini", "ollama"]


async def test_groq_first_when_allowed(make, net):
    app = await make()
    grant_all(app)
    assert (await say(app, "bana bir şey anlat"))["text"] == "groq cevabı"
    assert not net.to("generativelanguage.googleapis.com")
    assert not [r for r in net.to("127.0.0.1") if r.url.path == "/api/chat"]


async def test_gemini_only_after_groq_fails_then_ollama(make, net):
    app = await make()
    grant_all(app)
    net.fail["groq"] = "down"
    assert (await say(app, "bir"))["text"] == "gemini cevabı"
    net.fail["gemini"] = (500, {})
    assert (await say(app, "iki"))["text"] == "yerel cevap"


async def test_denying_groq_does_not_nag_for_gemini(make, net):
    app = await make()
    asked = answer(app, "deny", "session")
    await say(app, "bana bir şey anlat")
    assert len(asked) == 1 and not net.cloud


async def test_refuse_for_session_stops_asking(make, net):
    app = await make()
    asked = answer(app, "refuse")
    await say(app, "bir")
    await say(app, "iki")
    assert len(asked) == 1 and not net.cloud


async def test_once_covers_exactly_one_message(make, net):
    app = await make()
    asked = answer(app, "once", "deny")
    assert (await say(app, "bir"))["text"] == "groq cevabı"
    assert (await say(app, "iki"))["text"] == "yerel cevap"
    assert len(asked) == 2 and len(net.cloud) == 1


async def test_lock_routes_local_without_asking(make, net):
    app = await make()
    grant_all(app)
    app.gate.set_lock(True)
    asked = answer(app)
    assert (await say(app, "bana bir şey anlat"))["text"] == "yerel cevap" and not asked and not net.cloud


async def test_rate_limit_respects_retry_after(make, net):
    app = await make()
    grant_all(app)
    net.fail["groq"] = (429, {"retry-after": "120"})
    await say(app, "bir")
    del net.fail["groq"]
    assert (await say(app, "iki"))["text"] == "gemini cevabı" and len(net.to("api.groq.com")) == 1
    app.quota.clock = lambda: __import__("time").time() + 121
    assert (await say(app, "üç"))["text"] == "groq cevabı"


async def test_slow_first_token_falls_through(make, net):
    app = await make()
    grant_all(app)
    app.brain.p["groq"].first_token = .05
    orig = net.handle

    async def slow(req):
        if req.url.host == "api.groq.com":
            await asyncio.sleep(1)
        return await orig(req)
    app.egress._cloud._transport.handler = slow
    assert (await say(app, "bana bir şey anlat"))["text"] == "gemini cevabı"


async def test_no_model_at_all_explains_itself(make, net):
    app = await make(GROQ_API_KEY="", GEMINI_API_KEY="")
    net.fail["ollama"] = "down"
    d = await say(app, "bana bir şey anlat")
    assert d["status"] == "error" and "Groq: API anahtarı yok" in d["text"] and "Ollama (yerel): ulaşılamadı" in d["text"]
    assert app.archive.messages(app.assistant.session)[0]["text"] == "bana bir şey anlat"


async def test_only_cloud_ollama_model_is_rejected(make, net):
    net.ollama = {"models": [{"name": "gpt-oss:120b-cloud"}]}
    app = await make(GROQ_API_KEY="", GEMINI_API_KEY="")
    d = await say(app, "bana bir şey anlat")
    assert d["status"] == "error" and not [r for r in net.sent if r.url.path == "/api/chat"]


async def test_heavy_uses_big_model(make, net):
    app = await make()
    grant_all(app)
    await say(app, "bunu ayrıntılı analiz et")
    assert json.loads(net.cloud[0].content)["model"] == "openai/gpt-oss-120b"


async def test_new_message_interrupts_old_and_partial_is_saved(make, net):
    app = await make()
    grant_all(app)

    async def endless(ctx, **kw):
        yield "yarım"
        yield " kalacak uzun bir cevap, çünkü kullanıcı birazdan lafa girecek."
        await asyncio.sleep(60)
    real, app.brain.stream = app.brain.stream, endless
    tok = app.bus.open("chat.token")
    await app.assistant.submit("uzun anlat")
    await tok.get()
    app.brain.stream = real
    await say(app, "boşver")
    m = app.archive.messages(app.assistant.session)
    assert [(x["text"], x["status"]) for x in m[:3]] == [("uzun anlat", "ok"), ("yarım kalacak uzun bir cevap, çünkü kullanıcı birazdan lafa girecek.", "cancelled"), ("boşver", "ok")]
