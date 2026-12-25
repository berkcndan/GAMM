import hashlib
import io
import json
import zipfile

import pytest

from conftest import answer
from gamm import __version__
from gamm.bridges import guncelle as G


def pack(files=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in (files or {"kod/gamm/__init__.py": "", "kod/gamm/__main__.py": "print('ok')", "app/main.js": "x"}).items():
            z.writestr(n, t)
    return b.getvalue()


class Shell:
    calls = []

    async def call(self, op, **k):
        self.calls.append(op)


@pytest.fixture
async def up(make, net, tmp_path):
    app = await make()
    u = app.updater
    u.home, u.installed, app.egress.shell = tmp_path / "kaynak", True, Shell()
    Shell.calls = []
    u.home.mkdir()
    files = {}

    async def get(name, limit, real=u.get):
        assert {"query"} <= app.gate.granted("guncelleme")
        return files[name]
    u.get = get

    def publish(raw, surum="99.0", taban=G.TABAN, **k):
        files.update({"paket.zip": raw, "surum.json": json.dumps({"surum": surum, "taban": taban, "sha256": hashlib.sha256(raw).hexdigest(), "boyut": len(raw), "notlar": ["yeni"], **k}).encode()})
    return app, u, publish


async def test_check_needs_consent_and_compares_versions(up):
    app, u, publish = up
    publish(pack())
    asked = answer(app, "deny", "always")
    with pytest.raises(ValueError, match="onay"):
        await app.commands["update.check"]({})
    assert (await app.commands["update.check"]({}))["new"] == "99.0" and len(asked) == 2
    publish(pack(), surum=__version__)
    assert (await app.commands["update.check"]({}))["new"] is None
    publish(pack(), surum="99.0", taban=G.TABAN + 1)
    v = await app.commands["update.check"]({})
    assert v["full"] == G.FULL
    with pytest.raises(ValueError):
        await u.apply()


async def test_good_update_is_staged_then_restarts(up):
    app, u, publish = up
    app.gate.grant("guncelleme", {"query"}, "session")
    publish(pack())
    await u.check()
    await u.apply()
    assert json.loads((u.home / "yeni/hazir.json").read_text())["surum"] == "99.0" and Shell.calls == ["restart"]


@pytest.mark.parametrize("raw,why", [(pack({"kod/gamm/__main__.py": "raise SystemExit('bozuk')", "app/main.js": "x"}), "bozuk"), (pack({"kod/../../x": "1"}), "beklenmeyen"), (pack({"python/x.dll": "1"}), "beklenmeyen"), (pack({"kod/a": "1"}), "eksik")])
async def test_bad_packages_never_get_staged(up, raw, why):
    app, u, publish = up
    app.gate.grant("guncelleme", {"query"}, "session")
    publish(raw)
    await u.check()
    with pytest.raises(ValueError, match=why):
        await u.apply()
    assert not (u.home / "yeni").exists() and not Shell.calls and u.state == "hata"


async def test_tampered_package_is_rejected(up):
    app, u, publish = up
    app.gate.grant("guncelleme", {"query"}, "session")
    publish(pack(), sha256="0" * 64)
    await u.check()
    with pytest.raises(ValueError, match="doğrulanamadı"):
        await u.apply()
