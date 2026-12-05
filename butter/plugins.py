"""Engine 08 — Plugin architecture. Owner: agent D.

Discover and load external Butter plugin modules that each expose
`register(sub)` to add commands. Enables provider extensions and third-party
engines without touching the core.

CLI (register under `sub`):
    butter plugins list|install
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path


def plugin_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("BUTTER_PLUGINS", "")
    for part in env.split(os.pathsep):
        part = part.strip()
        if part:
            dirs.append(Path(part))
    return dirs


def default_plugin_dir() -> Path:
    dirs = plugin_dirs()
    return dirs[0] if dirs else Path("plugins")


def discover_plugins(dirs) -> list:
    """Import every .py module in `dirs` that exposes `register(sub)`.

    Only .py files in the designated dirs are imported; underscore-prefixed
    files are skipped and every import is wrapped so a broken plugin can never
    take the whole run down.
    """
    found: list = []
    seen: set = set()
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for py in sorted(d.glob("*.py")):
            if py.name.startswith("_"):
                continue
            key = str(py.resolve())
            if key in seen:
                continue
            seen.add(key)
            try:
                mod_name = f"butter_plugin_{py.stem}"
                spec = importlib.util.spec_from_file_location(mod_name, py)
                if spec is None or spec.loader is None:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if hasattr(mod, "register") and callable(mod.register):
                    found.append(mod)
            except Exception:
                continue
    return found


def list_plugin_files(dirs) -> list[Path]:
    out: list[Path] = []
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for py in sorted(d.glob("*.py")):
            if not py.name.startswith("_"):
                out.append(py)
    return out


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_list(args) -> int:
    d = default_plugin_dir()
    files = list_plugin_files([d])
    mods = discover_plugins([d])
    names = {m.__name__ for m in mods}
    if args.json:
        print(json.dumps([{"file": str(f), "name": f.stem,
                           "loads": f"butter_plugin_{f.stem}" in names} for f in files],
                         indent=2))
        return 0
    print(f"plugins dir: {d}")
    if not files:
        print("no plugins found. drop a .py with `def register(sub)` in the dir.")
        return 0
    for f in files:
        ok = f"butter_plugin_{f.stem}" in names
        print(f"  {f.name:<24} register={'yes' if ok else 'no'}")
    return 0


def cmd_install(args) -> int:
    d = default_plugin_dir()
    src = Path(args.src)
    if not src.exists():
        print(f"error: no such file {src}", file=sys.stderr)
        return 1
    if src.suffix != ".py":
        print("error: plugin must be a .py file", file=sys.stderr)
        return 1
    d.mkdir(parents=True, exist_ok=True)
    dest = d / src.name
    shutil.copy2(src, dest)
    print(f"installed {dest}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("plugins", help="discover and manage plugins")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    l = sp.add_parser("list", help="list plugins in the plugins dir")
    l.add_argument("--json", action="store_true")
    l.set_defaults(func=cmd_list)

    i = sp.add_parser("install", help="copy a .py plugin into the plugins dir")
    i.add_argument("src", help="path to the plugin .py file")
    i.set_defaults(func=cmd_install)
