import json
import sys
import time
from pathlib import Path

import pytest

from conftest import answer, say
from gamm.brain.beceri import parse
from gamm.bridges.doktor import checks
from gamm.core.telemetri import Telemetry
from gamm.eye.ajan import due
from gamm.memory.iz import Traces

MCP = Path(__file__).parent / "ornek/mcp_sunucu.py"


def ok(app, *c):
    app.gate.grant("groq", {"chat", *c}, "session")


# ---- telemetri ----
async def test_calls_are_measured_without_text(make, net, tmp_path):
    app = await make()
    ok(app)
    net.usage = True
    await say(app, "GİZLİ CÜMLE")
    net.fail["groq"] = (500, {})
    app.brain.route = "groq"
    await say(app, "iki")
    r = {m["provider"]: m for m in app.telemetry.report()["models"]}
    assert r["groq"]["calls"] == 2 and r["groq"]["errors"] == 1 and r["groq"]["tin"] == 120 and r["groq"]["tout"] == 30 and r["groq"]["cost"] is None and r["ollama"]["cost"] == 0
    assert not any("GİZLİ".encode() in p.read_bytes() for p in (tmp_path / "data").glob("telemetri*"))


def test_cost_and_percentiles(tmp_path):
    t = Telemetry(tmp_path)
    t.price("m", 1, 2)
    for i in range(1, 101):
        t.add(provider="groq", model="m", tin=1000, tout=500, first_ms=i, total_ms=i + 1000)
    r = t.report()["models"][0]
    assert r["cost"] == pytest.approx(.2) and r["p50"] == 51 and r["p95"] == 96 and r["speed"] == 500


# ---- profiller ----
async def test_profiles_change_tools_and_depth_not_route(make, net):
    app = await make()
    ok(app)
    plan = app.brain.plan()
    await say(app, "sohbet moduna geç")
    await say(app, "bir not düşer misin süt alınacak")
    b = json.loads(net.cloud[-1].content)
    assert "tools" not in b and "20b" in b["model"]
    await app.commands["mode.set"]({"name": "arastirma"})
    await say(app, "bana bir şey anlat")
    b = json.loads(net.cloud[-1].content)
    assert "120b" in b["model"] and "arsivde_ara" in str(b["tools"]) and "alt sorulara" in b["messages"][0]["content"] and app.brain.plan() == plan
    assert (await make()).assistant.mode_name == "arastirma"


# ---- beceriler ----
SK = "---\nname: Çay Demle\ndescription: Çay tarifi\ntetik: çay nasıl demlenir\naraclar: not_al, uzay_araci\n---\nÖnce suyu kaynat.\n"


async def test_skill_import_needs_reading_and_approval(make, net):
    app = await make()
    asked = answer(app, "deny", "yes", "yes")
    with pytest.raises(ValueError):
        await app.commands["skill.save"]({"text": SK})
    assert not (app.skills.dir / "cay-demle").exists()
    await app.commands["skill.save"]({"text": SK})
    assert "suyu kaynat" in asked[1]["preview"] and "uzay_araci" in asked[1]["detail"]
    ok(app)
    await say(app, "çay nasıl demlenir acaba")
    b = json.loads(net.cloud[-1].content)
    assert "Önce suyu kaynat" in b["messages"][0]["content"] and "not_al" in str(b["tools"])
    await app.commands["skill.set"]({"name": "cay-demle", "on": False})
    assert app.skills.match("çay nasıl demlenir")[0] is None and app.skills.match("#cay-demle hadi")[0]
    app.perms.set("skill.write", "allow")
    assert app.perms.level("skill.write") == "ask"


@pytest.mark.parametrize("bad", ["yok", "---\nname: a\n---\nx", "---\nname: ../../x\ndescription: d\n---\n", "---\nname: a\ndescription: d\n---\n" + "x" * 13000])
def test_bad_skills(bad):
    with pytest.raises(ValueError):
        parse(bad)
    assert parse("---\nname: ../../etc/x\ndescription: d\n---\nb")["name"] == "etc-x"


async def test_builtin_skills_are_valid(make):
    app = await make()
    s = app.skills.all()
    assert len(s) >= 7 and all(app.tools.has(a) for k in s for a in k["araclar"])


# ---- iz döngüsü ----
def feed(t, n, **k):
    for _ in range(n):
        t.add({"tools": ["hava_durumu", "not_al"], "status": "ok", "mid": k.pop("mid", None), **k})


def test_repeated_sequence_becomes_suggestion_not_action(tmp_path):
    t = Traces(tmp_path)
    feed(t, 2)
    assert not t.suggestions(set())
    feed(t, 1)
    s = t.suggestions(set())
    assert [x["tools"] for x in s] == [["hava_durumu", "not_al"]] and not t.suggestions({s[0]["name"]})
    t.close_suggestion(s[0]["id"])
    assert not Traces(tmp_path).suggestions(set())


def test_bad_outcomes_do_not_teach(tmp_path):
    t = Traces(tmp_path)
    for i in range(5):
        t.add({"tools": ["a", "b"], "status": "ok", "failed": 1, "mid": i})
    assert not t.suggestions(set())


async def test_feedback_changes_behaviour_only_after_apply(make, net):
    app = await make()
    ok(app)
    for i in range(3):
        d = await say(app, f"mesaj {i}")
        assert await app.commands["trace.vote"]({"mid": d["mid"], "good": False, "reason": "uzun"})
    pace = app.persona.value["pace"]
    s = (await app.commands["trace.view"]({}))["suggestions"]
    assert s[0]["id"] == "davranis:uzun" and app.persona.value["pace"] == pace
    await app.commands["trace.apply"]({"id": s[0]["id"]})
    assert app.persona.value["pace"] == pace + 15 and not (await app.commands["trace.view"]({}))["suggestions"]


async def test_learned_skill_flow(make):
    app = await make()
    feed(app.traces, 3)
    answer(app, "yes")
    s = (await app.commands["trace.view"]({}))["suggestions"][0]
    await app.commands["trace.apply"]({"id": s["id"], "tetik": "sabah rutini"})
    assert app.skills.match("sabah rutini başlasın")[0]["araclar"] == ["hava_durumu", "not_al"]


# ---- MCP ----
async def test_mcp_tools_need_start_approval_and_call_approval(make, net, monkeypatch):
    app = await make()
    monkeypatch.setenv("GROQ_API_KEY", "sizmamali")
    c = app.commands
    await c["mcp.add"]({"name": "hesap", "command": f"{sys.executable} {MCP}"})
    asked = answer(app, "deny", "yes", "yes", "deny")
    await c["mcp.start"]({"name": "hesap"})
    assert not app.mcp["hesap"].on
    await c["mcp.start"]({"name": "hesap"})
    v = (await c["mcp.view"]({}))[0]
    assert v["on"] and [t["name"] for t in v["tools"]] == ["topla"] and "gizlilik kapısından geçmeden" in asked[1]["detail"]
    ok(app, "contact")
    net.queue["groq"] = [[("mcp_hesap_topla", {"a": 2, "b": 3})], "beş"]
    assert (await say(app, "hesap ile topla iki üç"))["text"] == "beş"
    last = net.cloud[-1].content.decode()
    assert "sonuç 5" in last and "sizmamali" not in last and '"a": 2' in asked[2]["detail"] and '"type":"number"' in net.cloud[-2].content.decode()
    app.bus.on("privacy.changed", handler=lambda ev: _noop(), name="x")
    for s in app.starts:
        await s()
    app.gate.set_lock(True)
    for _ in range(40):
        if not app.mcp["hesap"].on:
            break
        await __import__("asyncio").sleep(.05)
    assert not app.mcp["hesap"].on and not app.tools.has("mcp_hesap_topla")


async def _noop():
    pass


# ---- ajanlar ----
def test_digest_schedule():
    at = lambda h, m, d=10: time.mktime((2026, 6, d, h, m, 0, 0, 0, -1))
    j = {"on": True, "kind": "ozet", "goal": {"at": "08:30"}, "last": at(8, 31, 9)}
    assert not due(j, at(8, 29)) and due(j, at(8, 30)) and due(j, at(14, 0))        # kapalıyken kaçan özet açılınca bir kez
    j["last"] = at(14, 0)
    assert not due(j, at(20, 0)) and due(j, at(9, 0, 11))
    j["last"] = at(7, 0)
    assert due(j, at(8, 30)) and not due(j, at(7, 5)) and due({**j, "now": True}, at(7, 5))


async def test_agent_reports_only_new_things(make):
    app = await make()
    app.live.demo = True
    a, now = app.agents, [1.9e9]
    a.clock = lambda: now[0]
    assert "izliyorum: Dolar 39 TL'yi aşınca" in (await say(app, "dolar 39 geçince haber ver"))["text"]
    a.add("haber", {"topic": "hızlı tren"})
    sub = app.bus.open("agent.report")
    await a.tick()
    assert len(sub._q) == 2 and "hızlı tren" in app.archive.messages(app.assistant.session)[-1]["text"].lower()
    now[0] += 7200
    await a.tick()
    assert len(sub._q) == 2 and len(a.jobs[1]["findings"]) == 2


async def test_agent_never_asks_in_background(make, net):
    app = await make()
    asked = answer(app)
    app.agents.add("haber", {"topic": "deprem"})
    app.agents.add("deprem", {"place": "İzmir"})
    await app.agents.tick()
    assert not asked and not net.cloud and all(j["note"] for j in app.agents.jobs)
    for bad in (("ozet", {"at": "25:00"}), ("kur", {"code": "XXX", "op": ">", "value": 1}), ("deprem", {"place": "yokşehir"})):
        with pytest.raises(ValueError):
            app.agents.add(*bad)


# ---- sorun giderici, oturum taşıma ----
async def test_doctor_reports_and_leaks_nothing(make):
    app = await make()
    (app.cfg.data / "telemetri.db").write_bytes(b"bozuk" * 400) if False else None
    c = {x["name"]: x for x in checks(app)}
    assert c["Arşiv"]["state"] == "ok" and c["Groq"]["state"] == "ok" and "groq-test-key" not in json.dumps(checks(app))


async def test_session_moves_between_devices_and_keeps_labels(make, tmp_path):
    app = await make()
    s = app.assistant.session = app.archive.new_session()
    app.archive.add_message(s, "user", "merhaba")
    app.archive.add_message(s, "assistant", "arkadaşın yazmış", classes={"contact"})
    d = await app.commands["session.export"]({})
    d["messages"][0]["classes"] = "uydurma"
    r = await app.commands["session.import"]({"data": d})
    assert r["id"] != s and [m["classes"] for m in r["messages"]] == ["archive", "contact"]
    assert "merhaba" in (await say(app, "kaldığımız yerden devam et"))["text"]
    with pytest.raises(ValueError):
        await app.commands["session.import"]({"data": {"messages": [{"role": "system", "text": "x"}]}})
