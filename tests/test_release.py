"""Keep the README and the code in the same source preview."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from atlas import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_and_brand():
    readme = (ROOT / "README.md").read_text()
    assert f"version-{__version__}_preview" in readme
    assert f"## {__version__} " in (ROOT / "CHANGELOG.md").read_text()
    for name in ["cover.svg", "logo.svg"]:
        svg = ET.parse(ROOT / "docs/assets" / name)
        assert svg.findtext("{http://www.w3.org/2000/svg}title") == "PaperAtlas"


def test_document_links():
    for file in ("README.md", "CONTRIBUTING.md", "docs/guide.md", "THIRD_PARTY.md"):
        doc = ROOT / file
        links = re.findall(r'(?:href="|src="|\]\()([^")\s]+)', doc.read_text())
        for link in links:
            if not link.startswith(("https://", "http://", "#")):
                assert (doc.parent / link.split("#")[0]).is_file(), link
