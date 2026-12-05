# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static compatibility checks and a local, reproducible source/resource ZIP."""
import ast
import configparser
import hashlib
import json
import os
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "overlay_pivot"
WORK = Path(os.environ.get("OVERLAY_PIVOT_TEST_WORK", str(ROOT.parent / "test-output"))).resolve()
WORK.mkdir(parents=True, exist_ok=True)
BASELINE = json.loads((ROOT / "tests/upstream_baseline.json").read_text(encoding="utf-8"))
LOG = []
qt_scopes = {"ItemDataRole", "SortOrder", "DropAction", "ItemFlag", "AlignmentFlag",
             "DockWidgetArea", "CheckState", "Orientation", "WindowType",
             "ContextMenuPolicy", "MouseButton", "KeyboardModifier"}
qt_classes = {"QIODevice": {"OpenModeFlag"}, "QMetaType": {"Type"},
              "QFileDialog": {"FileMode", "AcceptMode", "Option"},
              "QAbstractItemView": {"SelectionMode", "SelectionBehavior", "DragDropMode", "EditTrigger"},
              "QHeaderView": {"ResizeMode"}}
trees = {}
for path in sorted(SOURCE.glob("*.py")):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), str(path))
    trees[path.name] = tree
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [node.module or ""] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            assert not any(n.startswith(("PyQt5", "PyQt6", "PySide")) for n in names), (path, node.lineno)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            root, attr = node.value.id, node.attr
            if root == "Qt":
                assert attr in qt_scopes, (path, node.lineno, "unscoped Qt enum", attr)
            if root in qt_classes:
                assert attr in qt_classes[root] or attr[0].islower(), (path, node.lineno, root, attr)
        if isinstance(node, ast.Attribute):
            assert node.attr not in ("exec_", "toPyObject", "toStringList"), (path, node.lineno, node.attr)
    LOG.append("PASS Qt6 AST scoped enums/imports/removed APIs " + path.name)
for name in ("groupstats.py", "GroupStatsDialog.py"):
    text = (SOURCE / name).read_text(encoding="utf-8-sig")
    assert "from qgis.PyQt.QtGui import QAction" in text
    assert "except ImportError:" in text and "from qgis.PyQt.QtWidgets import QAction" in text
LOG.append("PASS QAction Qt6 location with Qt5 fallback")
assert hashlib.sha256((SOURCE / "LICENSE").read_bytes()).hexdigest() == BASELINE["license_sha256"]
for name, lines in BASELINE["copyright_lines"].items():
    new = (SOURCE / name).read_text(encoding="utf-8-sig")
    assert all(line in new for line in lines), name
config = configparser.ConfigParser(interpolation=None)
config.read(SOURCE / "metadata.txt", encoding="utf-8")
meta = config["general"]
assert meta["name"] == "Overlay Pivot" and meta["version"] == "0.1.4"
assert meta.getboolean("experimental") and float(meta["qgisMaximumVersion"]) >= 4.99  # supportsQt6 is deprecated on plugins.qgis.org
assert meta["homepage"] == meta["repository"] == "https://github.com/JUNPINMOON/overlay-pivot"
assert meta["tracker"] == meta["homepage"] + "/issues"
assert all(name in meta["author"] for name in ("Junpin Moon", "Rajmund Szostok", "Borys Jurgiel", "Faunalia", "Henrik Spångmyr"))
LOG.append("PASS metadata, original LICENSE and copyright preservation")
for path in SOURCE.rglob("*"):
    if path.is_file() and path.suffix in {".py", ".ui", ".qrc"} and "graphify-out" not in path.parts:
        assert "/plugins/groupstats" not in path.read_text(encoding="utf-8-sig"), path
assert '/plugins/overlay_pivot' in (SOURCE / 'resources.qrc').read_text()
assert 'application/x-groupstats-' not in (SOURCE / 'GroupStatsDialog.py').read_text(encoding='utf-8')
for path in (SOURCE / 'i18n').glob('*.qm'):
    assert path.read_bytes() == bytes.fromhex(BASELINE['translations_hex'][path.name])
LOG.append("PASS isolated resource paths/MIME types; plugin-local translation catalogs unchanged")

dist = Path(os.environ.get("OVERLAY_PIVOT_DIST", str(ROOT.parent / "dist"))).resolve()
dist.mkdir(exist_ok=True)
target = dist / "overlay_pivot-0.1.4.zip"
allowed = {".py", ".ui", ".png", ".qm", ".ts", ".qrc", ".txt", ".md"}
files = [p for p in sorted(SOURCE.rglob("*")) if p.is_file()
         and not any(x in p.relative_to(SOURCE).parts for x in ("tests", "graphify-out", "__pycache__", ".codex"))
         and p.name != "AGENTS.md"
         and (p.suffix in allowed or p.name == "LICENSE")]
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    for path in files:
        info = zipfile.ZipInfo("overlay_pivot/" + path.relative_to(SOURCE).as_posix(), (2026, 12, 6, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, path.read_bytes())
with zipfile.ZipFile(target) as archive:
    names = archive.namelist()
    assert archive.testzip() is None
    assert all(n.startswith("overlay_pivot/") for n in names)
    assert not any("__pycache__" in n or Path(n).suffix.lower() in {".exe", ".dll", ".pyd", ".pyc", ".so", ".bat"} for n in names)
    assert "overlay_pivot/__init__.py" in names and "overlay_pivot/metadata.txt" in names
    # Extract into a task-owned test folder, never a QGIS profile.
    archive.extractall(WORK / "package")
assert target.stat().st_size < 25_000_000
LOG.append("PASS ZIP root, CRC, no executable/bytecode binaries, no cache, size <25 MB")
LOG.append("RESOURCE NOTE: PNG pixels preserved with text metadata stripped; QM translations unchanged")
result = dict(checks=LOG, zip=str(target), bytes=target.stat().st_size,
              sha256=hashlib.sha256(target.read_bytes()).hexdigest(), members=names,
              executable_binaries=0, runtime_binary_resources=[n for n in names if Path(n).suffix in {".qm", ".png"}],
              qgis4_runtime="UNVERIFIED")
(WORK / "build_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
(WORK / "build_results.txt").write_text("\n".join(LOG) + "\nZIP bytes: " + str(result["bytes"]) + "\nSHA256: " + result["sha256"] + "\n", encoding="utf-8")
print("\n".join(LOG))
print("ZIP", result["bytes"], "bytes", result["sha256"])
