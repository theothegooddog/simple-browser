"""Removes the parts of the PyInstaller bundle the browser never loads.

PyInstaller's PyQt6 hooks copy in all of Qt (Quick3D, Multimedia, Sensors, ...) plus every
Chromium translation. This keeps only the Qt frameworks reachable from what the app links,
and the English locale. Usage: prune_bundle.py "dist/Simple Browser.app"
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

app = Path(sys.argv[1])
pyqt = app / "Contents" / "Frameworks" / "PyQt6"
lib = pyqt / "Qt6" / "lib"


def size_mb(path):
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file() and not f.is_symlink()) / 2**20


def qt_deps(binary):
    out = subprocess.run(["otool", "-L", str(binary)], capture_output=True, text=True).stdout
    return set(re.findall(r"@rpath/(Qt\w+)\.framework", out)) | set(re.findall(r"@rpath/(Qt\w+) ", out))


before = size_mb(app)

# What the app actually loads: the PyQt modules browser.py imports, the platform/image plugins, and
# the Chromium helper process. Everything they link to (recursively) stays.
roots = [pyqt / f"{m}.abi3.so" for m in ("QtCore", "QtGui", "QtWidgets", "QtNetwork",
                                          "QtWebEngineCore", "QtWebEngineWidgets")]
roots += list((pyqt / "Qt6" / "plugins").rglob("*.dylib"))
roots += list(lib.glob("QtWebEngineCore.framework/Versions/A/Helpers/*/Contents/MacOS/*"))
keep, todo = set(), set()
for r in roots:
    todo |= qt_deps(r)
while todo:
    name = todo.pop()
    if name in keep:
        continue
    keep.add(name)
    todo |= qt_deps(lib / f"{name}.framework" / "Versions" / "A" / name)

for fw in lib.glob("*.framework"):
    if fw.stem not in keep:
        shutil.rmtree(fw)
for so in pyqt.glob("Qt*.abi3.so"):  # PyQt modules import each other, so keep any whose Qt library stays
    if so.name.split(".")[0] not in keep:
        so.unlink()
shutil.rmtree(pyqt / "Qt6" / "qml", ignore_errors=True)  # QML modules; this is a widgets app

locales = lib / "QtWebEngineCore.framework" / "Versions" / "A" / "Resources" / "qtwebengine_locales"
for pak in locales.glob("*.pak"):
    if pak.name != "en-US.pak":
        pak.unlink()

# links to the pieces removed above now point nowhere, which makes the code signature invalid
for link in app.rglob("*"):
    if link.is_symlink() and not link.exists():
        link.unlink()

# editing the bundle breaks PyInstaller's ad-hoc signature, so sign it again
subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True, capture_output=True)
subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
print(f"pruned {before:.0f} MB -> {size_mb(app):.0f} MB, kept Qt frameworks: {', '.join(sorted(keep))}")
