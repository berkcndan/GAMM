"""Mimari kuralları kaynak kodda denetler; ihlal eden değişiklik testten geçemez."""
import ast
import re
from pathlib import Path

from gamm.core.events import EVENTS

ROOT = Path(__file__).resolve().parents[1]
PY = list((ROOT / "gamm").rglob("*.py"))
JS = list((ROOT / "gamm" / "ui" / "js").rglob("*.js"))


def imports(p):
    for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            yield "." * n.level + (n.module or "")


def test_only_egress_touches_the_network():
    net = {"requests", "urllib.request", "http.client", "aiohttp", "websockets", "groq", "ollama", "google", "openai", "socket", "playwright", "selenium"}
    for p in PY:
        if p.name in ("__main__.py", "kur.py"):          # biri kendi portunu yoklar, diğeri elle başlatılan kurulum indiricisi
            continue
        allowed = {"websockets", "playwright.async_api"} if p.name == "egress.py" else set()
        bad = {i for i in imports(p) if i in net or i.split(".")[0] in net - {"urllib", "http"}} - allowed
        assert not bad, f"{p.name}: {bad}"
        if p.name != "egress.py":
            assert not re.search(r"httpx\.(AsyncClient|Client|get|post|stream|request)\b", p.read_text(encoding="utf-8")), p


def test_installer_is_never_called_by_the_app():
    for p in PY:
        assert not any(i.split(".")[-1] == "kur" for i in imports(p)), p


def test_core_never_imports_visual_or_bridges():
    for p in PY:
        if p.parent.name in ("core", "brain", "memory", "voice"):
            assert not [i for i in imports(p) if re.search(r"\b(eye|bridges)\b", i)], p


def test_ui_has_no_external_resource_or_cloud_speech():
    for p in [*JS, ROOT / "gamm/ui/index.html", ROOT / "gamm/ui/app.css"]:
        t = p.read_text(encoding="utf-8")
        assert not re.search(r"(?:src|href|from|import|url)\W{1,3}(?:https?:)?//", t), p
        assert "SpeechRecognition" not in t and "innerHTML" not in t, p


def test_no_giant_files():
    for p in PY + JS:
        assert p.stat().st_size < 20_000, f"{p.name} şişti, böl"


def test_every_event_is_documented_and_used_events_exist():
    doc = (ROOT / "docs" / "MIMARI.md").read_text(encoding="utf-8")
    for e in EVENTS:
        assert f"`{e}`" in doc, e
    js = "".join(p.read_text(encoding="utf-8") for p in JS)
    for e in re.findall(r"\bon\('([a-z]+\.[a-z]+)'", js):
        assert e in EVENTS, e


async def test_every_ui_command_exists(make):
    app = await make()
    js = "".join(p.read_text(encoding="utf-8") for p in JS)
    used = set(re.findall(r"call\('([a-z]+\.[a-z_]+)'", js))
    assert used and used <= set(app.commands), used - set(app.commands)
