#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python packaging/icon.py
python packaging/bundle_mineru.py
miner=$(python -c 'from atlas.installer import bundled_name; print(bundled_name())')
name="${APP_NAME:-PaperAtlas}"
id="${APP_ID:-app.paperatlas.desktop}"
pem=$(python -c 'import ssl,pathlib; print(pathlib.Path(ssl.__file__).with_name("codex-rejected-cas.pem"))')
if [ -f "$pem" ]; then set -- --add-data "$pem:."; else set --; fi
uv_license=$(python -c 'import importlib.metadata as m; d=m.distribution("uv");print(next(d.locate_file(f) for f in d.files if f.name=="LICENSE-MIT"))')
set -- "$@" --add-data "build/$miner:." --add-binary "$(command -v uv):." --add-data "$uv_license:licenses/uv"
python -m PyInstaller "$@" --noconfirm --windowed --osx-bundle-identifier "$id" --onedir --name "$name" --icon build/Atlas.icns --collect-all pypdfium2_raw --collect-data pptx --add-data "packaging/placeholder.txt:pptx/oxml" --exclude-module PySide6.QtNetwork main.py
version=$(python -c 'from atlas import __version__; print(__version__)')
plist="dist/$name.app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
plutil -insert CFBundleVersion -string "$version" "$plist"
codesign --force --sign - "dist/$name.app"
codesign --verify --deep --strict "dist/$name.app"
QT_QPA_PLATFORM=offscreen "dist/$name.app/Contents/MacOS/$name" --self-test
