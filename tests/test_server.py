import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import httpx
from gamm.core.app import App
from gamm.core.config import Config
from gamm.core.server import create

OK = {"origin": "http://127.0.0.1:8765", "host": "127.0.0.1:8765"}


@pytest.fixture
def client(tmp_path, net):
    app = App(Config(tmp_path, {"GAMM_DATA": str(tmp_path / "d"), "GROQ_API_KEY": "cok-gizli-anahtar"}), httpx.MockTransport(net.handle))
    with TestClient(create(app), base_url="http://127.0.0.1:8765") as c:
        c.app_ = app
        yield c


def test_foreign_sites_cannot_connect(client):
    for h in ({"origin": "https://evil.com", "host": "127.0.0.1:8765"}, {"origin": "http://evil.com:8765", "host": "evil.com:8765"}, {"host": "127.0.0.1:8765"}):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws", headers=h):
                pass
    assert client.get("/", headers={"host": "evil.com"}).status_code == 403


def test_page_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and "connect-src 'self'" in r.headers["content-security-policy"]


def test_script_types_do_not_depend_on_the_system(client):
    assert client.get("/js/main.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/data/world.json").status_code == 200 and client.get("/varlik/../consents.json").status_code == 404


def test_hello_reply_and_no_key_leak(client):
    with client.websocket_connect("/ws", headers=OK) as w:
        raw = w.receive_text()
        assert "cok-gizli" not in raw and '"hello"' in raw
        w.send_text("bozuk json")
        w.send_json({"type": "yok.boyle", "id": "1"})
        w.send_json({"type": "chat.send", "id": "2", "data": {"text": "not al: süt"}})
        got = {}
        while "chat.done" not in got:
            m = w.receive_json()
            got[m.get("corr") if m["type"] == "reply" else m["type"]] = m
        assert got["1"]["ok"] is False and got["2"]["ok"] is True
    assert client.app_.archive.notes()[0]["text"] == "süt"


def test_env_injection_refused(client):
    with pytest.raises(ValueError):
        client.app_.cfg.set_key("groq", "abcdefghijkl\nGAMM_X=1")
