"""Build the macOS icon and README cover from the shared vector mark."""

import subprocess
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

assets = Path("docs/assets")
logo = assets / "logo.svg"


def cover():
    # Inline the mark because GitHub serves SVGs as standalone images.
    mark = logo.read_text().split("</title>", 1)[1].split("</svg>")[0]
    contours = "\n".join(
        f'    <path transform="translate({x * 13} {x * 2})" d="M630 325 C655 155 870 260 808 95 S910 -58 960 -122"/>'
        for x in range(42)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 270" width="1200" height="270">
  <title>PaperAtlas</title>
  <rect width="1200" height="270" rx="22" fill="#103344"/>
  <g stroke="#29606a" stroke-width="1" fill="none">
{contours}
  </g>
  <g transform="translate(52 39) scale(.75)">{mark}  </g>
  <text x="261" y="165" fill="#fff9ed" font-family="Helvetica Neue,Helvetica,Arial,sans-serif" font-size="94" letter-spacing="-4" font-weight="700">Paper<tspan fill="#72dfc7">Atlas</tspan></text>
  <g stroke="#77c7bb" stroke-width="2" fill="none">
    <path d="M760 184 857 137 936 179 1050 71 1164 115 M857 137 940 60 1050 71 1102 204 936 179"/>
    <path stroke-dasharray="5 7" d="M857 137 1050 71 M1102 204 1164 115"/>
  </g>
  <g fill="#9ae9d8" stroke="#103344" stroke-width="4">
    <circle cx="760" cy="184" r="8"/><circle cx="857" cy="137" r="13"/>
    <circle cx="936" cy="179" r="10"/><circle cx="940" cy="60" r="7"/>
    <circle cx="1102" cy="204" r="8"/><circle cx="1164" cy="115" r="7"/>
    <circle cx="1050" cy="71" r="18" fill="#ff8148"/>
  </g>
</svg>
"""


def build():
    icons = Path("build/Atlas.iconset")
    icons.mkdir(exist_ok=True, parents=True)
    renderer = QSvgRenderer(str(logo))
    if not renderer.isValid():
        raise ValueError("Invalid PaperAtlas logo")
    for n in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            size = n * scale
            image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            renderer.render(
                painter, QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
            )
            painter.end()
            path = icons / (f"icon_{n}x{n}" + ("@2x" if scale == 2 else "") + ".png")
            if not image.save(str(path)):
                raise OSError(path)
    subprocess.run(["iconutil", "-c", "icns", str(icons)], check=True)


if __name__ == "__main__":
    (assets / "cover.svg").write_text(cover())
    build()
