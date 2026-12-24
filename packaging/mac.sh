#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python packaging/icon.py
name="${APP_NAME:-PaperAtlas}"
id="${APP_ID:-app.paperatlas.desktop}"
pem=$(python -c 'import ssl,pathlib; print(pathlib.Path(ssl.__file__).with_name("codex-rejected-cas.pem"))')
if [ -f "$pem" ]; then set -- --add-data "$pem:."; else set --; fi
uv_license=$(python -c 'import importlib.metadata as m; d=m.distribution("uv");print(next(d.locate_file(f) for f in d.files if f.name=="LICENSE-MIT"))')
set -- "$@" --add-binary "$(command -v uv):." --add-data "$uv_license:licenses/uv"
python -m PyInstaller "$@" --noconfirm --windowed --osx-bundle-identifier "$id" --onedir --name "$name" --icon build/Atlas.icns --collect-all pypdfium2_raw --collect-data pptx --add-data "packaging/placeholder.txt:pptx/oxml" --exclude-module PySide6.QtNetwork main.py
codesign --verify --deep --strict "dist/$name.app"
QT_QPA_PLATFORM=offscreen "dist/$name.app/Contents/MacOS/$name" --self-test
