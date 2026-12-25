import pytest

from conftest import answer
from gamm.brain.selfedit import check_path

OK_PATCH = "DOSYA: gamm/ornek.py\n<<<<<<< ESKI\nX = 1\n=======\nX = 2\n>>>>>>> YENI\nDOSYA: tests/test_yama_x.py\n<<<<<<< ESKI\n=======\nfrom gamm.ornek import X\n\n\ndef test_x():\n    assert X == 2\n>>>>>>> YENI\n"


@pytest.fixture
async def shop(make, tmp_path):
    root = tmp_path / "kaynak"
    (root / "gamm").mkdir(parents=True); (root / "tests").mkdir()
    (root / "gamm/__init__.py").write_text(""); (root / "gamm/ornek.py").write_text("X = 1\nY = 5\n")
    (root / "tests/test_a.py").write_text("from gamm.ornek import Y\n\n\ndef test_y():\n    assert Y == 5\n")
    (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["."]\n')
    app = await make()
    app.workshop.root = root
    return app, root


@pytest.mark.parametrize("p", ["gamm/core/privacy.py", "gamm/core/permissions.py", "gamm/brain/selfedit.py", "../x.py", "/etc/x.py", "gamm/../gamm/core/egress.py", "gamm\\core\\privacy.py", "gamm/ui/vendor/a.js", "data/x.py", "gamm/x.exe", ".env", "gamm/./core/privacy.py"])
def test_protected_paths(p):
    with pytest.raises(ValueError):
        check_path(p)


async def test_full_flow_live_code_untouched_until_second_approval(shop):
    app, root = shop
    c = app.commands
    i = await c["self.propose"]({"wish": "X iki olsun", "patch": OK_PATCH})
    assert (root / "gamm/ornek.py").read_text().startswith("X = 1")
    with pytest.raises(ValueError, match="testlerden"):
        app.workshop.apply(app.workshop.get(i["id"]))
    asked = answer(app, "yes", "deny", "yes", "yes")
    await c["self.test"](i)
    assert app.workshop.get(i["id"])["status"] == "gecti", app.workshop.get(i["id"])["log"]
    await c["self.apply"](i)
    assert (root / "gamm/ornek.py").read_text().startswith("X = 1")
    await c["self.apply"](i)
    assert (root / "gamm/ornek.py").read_text() == "X = 2\nY = 5\n" and (root / "tests/test_yama_x.py").exists()
    await c["self.undo"](i)
    assert (root / "gamm/ornek.py").read_text() == "X = 1\nY = 5\n" and not (root / "tests/test_yama_x.py").exists()
    assert "+X = 2" in asked[0]["preview"] and asked[0]["kind"] == "diff"


async def test_failing_tests_block_apply(shop):
    app, root = shop
    i = await app.commands["self.propose"]({"patch": "DOSYA: gamm/ornek.py\n<<<<<<< ESKI\nY = 5\n=======\nY = 6\n>>>>>>> YENI\n"})
    answer(app, "yes", "yes")
    await app.commands["self.test"](i)
    assert app.workshop.get(i["id"])["status"] == "kaldi"
    with pytest.raises(ValueError):
        await app.commands["self.apply"](i)
    assert "Y = 5" in (root / "gamm/ornek.py").read_text()


async def test_live_change_or_tampering_blocks_apply(shop):
    app, root = shop
    w, i = app.workshop, await app.commands["self.propose"]({"patch": OK_PATCH})
    item = w.get(i["id"])
    item["status"] = "gecti"
    (root / "gamm/ornek.py").write_text("X = 1\nY = 5\n# elle\n")
    with pytest.raises(ValueError, match="değişmiş"):
        w.apply(item)
    (w.dir / i["id"] / "kopya/gamm/ornek.py").write_text("X = 3\n")
    with pytest.raises(ValueError, match="testlerden"):
        w.apply(item)


@pytest.mark.parametrize("patch,why", [("merhaba", "anlaşılmadı"), (OK_PATCH.replace("X = 1", "Z = 1"), "0 kez"), (OK_PATCH.replace("X = 2\n>>>>>>> YENI\nDOSYA", "X = (\n>>>>>>> YENI\nDOSYA"), "sözdizimi"), (OK_PATCH.replace("tests/test_yama_x.py", "tests/test_a.py"), "var olan testler")])
async def test_bad_patches_leave_nothing(shop, patch, why):
    app, _ = shop
    with pytest.raises(ValueError, match=why):
        await app.commands["self.propose"]({"patch": patch})
    assert not app.workshop.items and not [p for p in app.workshop.dir.glob("*") if p.is_dir()]


async def test_model_draft_two_steps(shop, net):
    app, _ = shop
    app.gate.grant("groq", {"chat"}, "session")
    net.queue["groq"] = ['{"dosyalar":["gamm/ornek.py","gamm/core/privacy.py"]}', OK_PATCH]
    answer(app, "yes")
    i = await app.commands["self.propose"]({"wish": "X iki olsun"})
    assert app.workshop.get(i["id"])["files"] == ["gamm/ornek.py", "tests/test_yama_x.py"] and "X = 1" in net.cloud[-1].content.decode()
