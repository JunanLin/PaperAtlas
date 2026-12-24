#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
APP_NAME="PaperAtlas Dev" APP_ID=app.paperatlas.dev sh packaging/mac.sh
ditto -c -k --keepParent --norsrc "dist/PaperAtlas Dev.app" dist/PaperAtlas-Dev.zip
shasum -a 256 dist/PaperAtlas-Dev.zip >dist/SHA256.txt
# PyInstaller's unbundled staging copy is redundant after signing and archiving.
python - <<'PY'
import shutil
from pathlib import Path
staging=Path("dist/PaperAtlas Dev")
if (staging/"PaperAtlas Dev").is_file() and (staging/"_internal").is_dir():
    shutil.rmtree(staging)
PY
