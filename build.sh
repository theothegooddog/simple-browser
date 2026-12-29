#!/bin/zsh
# Builds dist/Simple Browser.app
set -e
cd "${0:A:h}"
.venv/bin/pip install -q pyinstaller
.venv/bin/python build_assets/make_icon.py
# An empty QtWebEngineCore.framework/Versions/Resources dir (left behind by the PyQt wheel/Qt at runtime)
# makes PyInstaller put QtWebEngineProcess in the wrong place, so the app can't load pages.
rmdir .venv/lib/python3.*/site-packages/PyQt6/Qt6/lib/QtWebEngineCore.framework/Versions/Resources 2>/dev/null || true
.venv/bin/pyinstaller --noconfirm --clean --windowed --name "Simple Browser" --icon build_assets/icon.icns \
  --osx-bundle-identifier com.theo.simplebrowser --workpath build --distpath dist browser.py
.venv/bin/python build_assets/prune_bundle.py "dist/Simple Browser.app"
echo "Built: $(pwd)/dist/Simple Browser.app"
