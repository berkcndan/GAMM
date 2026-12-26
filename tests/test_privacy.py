import json

import pytest

from gamm.brain.providers import is_ollama_cloud
from gamm.core.privacy import PrivacyBlocked, PrivacyGate, redact
from gamm.core.bus import Bus
from conftest import answer, say

GROQ = "https://api.groq.com/openai/v1/chat/completions"


@pytest.fixture
def gate(tmp_path):
    return PrivacyGate(tmp_path, Bus())


def blocked(gate, dest="groq", classes=frozenset({"chat"}), url=GROQ, body=b"x", ticket=None):
    with pytest.raises(PrivacyBlocked) as e:
        gate.check(dest, set(classes), url, body, ticket)
    return e.value.reason


def test_default_is_no(gate):
    for dest, url in (("groq", GROQ), ("gemini", "https://generativelanguage.googleapis.com/v1beta/x")):
        assert "onay" in blocked(gate, dest, url=url)
    assert "tanınmayan" in blocked(gate, "openai", url="https://api.openai.com")


def test_grant_is_per_class_and_per_destination(gate):
    gate.grant("groq", {"chat"}, "session")
    gate.check("groq", {"chat"}, GROQ, b"x")
    blocked(gate, classes={"chat", "profile"})
    blocked(gate, "gemini", url="https://generativelanguage.googleapis.com/x")


def test_grant_does_not_open_other_hosts(gate):
    gate.grant("groq", {"chat"}, "always")
    for u in ("https://evil.com/", "http://api.groq.com/", "https://api.groq.com.evil.com/", "https://api.groq.com@evil.com/", "https://api.groq.com:8443/"):
        assert "adres" in blocked(gate, url=u)


def test_unlabelled_data_never_leaves(gate):
    gate.grant("groq", {"chat"}, "always")
    blocked(gate, classes=set())
    blocked(gate, classes={"chat", "uydurma"})


def test_lock_overrides_everything(gate):
    gate.grant("groq", {"chat"}, "always")
    t = gate.ticket("groq", {"chat"}, b"x")
    gate.set_lock(True)
    assert "kilid" in blocked(gate, ticket=t)


def test_ticket_is_single_use_and_bound_to_body(gate):
    t = gate.ticket("groq", {"chat"}, b"gorulen")
    blocked(gate, body=b"baska", ticket=t)
    gate.check("groq", {"chat"}, GROQ, b"gorulen", t)
    blocked(gate, body=b"gorulen", ticket=t)


def test_persistence_and_corruption_fail_closed(tmp_path):
    g = PrivacyGate(tmp_path, Bus())
    g.grant("groq", {"chat"}, "always")
    g.grant("gemini", {"chat"}, "session")
    g2 = PrivacyGate(tmp_path, Bus())
    assert g2.granted("groq") == {"chat"} and g2.granted("gemini") == set()
    (tmp_path / "consents.json").write_text("{bozuk")
    assert PrivacyGate(tmp_path, Bus()).granted("groq") == set()
    for junk in ("[]", '{"grants":[1]}', '{"grants":{"groq":"chat","x":["chat"]}}'):
        (tmp_path / "consents.json").write_text(junk)
        assert PrivacyGate(tmp_path, Bus()).granted("groq") == set()


def test_remote_ollama_is_not_local(gate):
    gate.check("ollama", {"screen"}, "http://127.0.0.1:11434/api/chat", b"")
    assert "bu bilgisayarda değil" in blocked(gate, "ollama", url="http://192.168.1.5:11434/api/chat")


def test_ollama_cloud_models_are_not_local():
    assert is_ollama_cloud({"name": "gpt-oss:120b-cloud"}) and is_ollama_cloud({"name": "kimi:cloud"})
    assert is_ollama_cloud({"name": "x:latest", "remote_host": "https://ollama.com"})
    assert not is_ollama_cloud({"name": "gemma3:4b"})


def test_audit_has_no_content(gate, tmp_path):
    gate.grant("groq", {"chat"}, "session")
    gate.check("groq", {"chat"}, GROQ, "çok gizli cümle".encode())
    raw = (tmp_path / "egress.jsonl").read_text()
    assert "gizli" not in raw and json.loads(raw)["ok"] is True


def test_redaction():
    s = redact("anahtar gsk_abcdefghijklmnop1234 kart 4111 1111 1111 1111 tc 10000000146 şifrem: kedi123 IBAN TR33 0006 1005 1978 6457 8413 26")
    for leak in ("gsk_abc", "4111", "10000000146", "kedi123", "6457"):
        assert leak not in s
    assert redact("sipariş 1234567890123, tel 05551234567") == "sipariş 1234567890123, tel 05551234567"


async def test_no_consent_means_zero_cloud_bytes(make, net):
    app = await make()
    asked = answer(app, "deny")
    d = await say(app, "bana bir şey anlat")
    assert d["text"] == "yerel cevap" and not net.cloud and len(asked) == 1


async def test_silence_is_no(make, net):
    app = await make()
    app.approvals.timeout = .05
    assert (await say(app, "bana bir şey anlat"))["text"] == "yerel cevap" and not net.cloud


async def test_profile_and_archive_stay_home_unless_ticked(make, net):
    app = await make()
    app.profile.learn("fact", "gizli proje adı Zümrüt", source="told")
    app.archive.add_note("Zümrüt bütçesi beş milyon", "decision")
    asked = answer(app, "session")
    await say(app, "Zümrüt hakkında ne düşünüyorsun")
    body = json.loads(net.to("api.groq.com")[0].content)
    text = json.dumps(body, ensure_ascii=False)
    assert "gizli proje" not in text and "milyon" not in text
    assert {e["id"] for e in asked[0]["extras"]} == {"profile", "archive"}


async def test_answer_fed_by_profile_is_tainted(make, net):
    """Yerel modelin profilden ürettiği cevap, sonraki bulut isteğinin geçmişinde sızmamalı."""
    app = await make()
    app.profile.learn("fact", "kan grubu sıfır", source="told")
    net.reply["ollama"] = "Kan grubun sıfır."
    answer(app, "deny", "session")
    await say(app, "kan grubum ne")
    await say(app, "peki sinema nasıl")
    assert "Kan grubun" not in net.to("api.groq.com")[0].content.decode()
