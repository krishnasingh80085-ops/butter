from butter.plugins import discover_plugins


def test_discover_plugins_finds_plugin(tmp_path):
    (tmp_path / "hello_plugin.py").write_text(
        "def register(sub):\n    sub.add_parser('hello').set_defaults(func=lambda a: 0)\n",
        encoding="utf-8",
    )
    mods = discover_plugins([tmp_path])
    assert len(mods) == 1
    assert callable(mods[0].register)
    assert "hello_plugin" in mods[0].__name__


def test_discover_plugins_ignores_non_plugins(tmp_path):
    (tmp_path / "no_register.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a plugin", encoding="utf-8")
    (tmp_path / "__init__.py").write_text("", encoding="utf-8")
    assert discover_plugins([tmp_path]) == []


def test_discover_plugins_empty_dir(tmp_path):
    assert discover_plugins([tmp_path / "nope"]) == []
