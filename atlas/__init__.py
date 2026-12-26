"""PaperAtlas application metadata."""

import plistlib
import sys
import tomllib
from pathlib import Path


def _version():
    if getattr(sys, "frozen", False):
        plist = Path(sys.executable).parents[1] / "Info.plist"
        return plistlib.loads(plist.read_bytes())["CFBundleShortVersionString"]
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    return tomllib.loads(project.read_text())["project"]["version"]


__version__ = _version()
