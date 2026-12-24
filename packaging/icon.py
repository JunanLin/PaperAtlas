"""Generate PaperAtlas' macOS icon at build time."""

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

icons = Path("build/Atlas.iconset")
icons.mkdir(exist_ok=True, parents=True)
im = Image.new("RGBA", (1024, 1024))
pen = ImageDraw.Draw(im)
pen.rounded_rectangle((66, 66, 958, 958), 205, "#123a46")
pen.rounded_rectangle((318, 200, 803, 740), 45, "#60cdb5")
pen.rounded_rectangle((222, 286, 713, 825), 45, "#f4fcfa")
pts = [(307, 663), (421, 518), (511, 568), (624, 411)]
pen.line(pts, fill="#0d7368", width=26)
for x, y in pts:
    pen.ellipse((x - 34, y - 34, x + 34, y + 34), fill="#0d7368")
for n in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        im.resize((n * scale, n * scale), Image.Resampling.LANCZOS).save(
            icons / (f"icon_{n}x{n}" + ("@2x" if scale == 2 else "") + ".png")
        )
subprocess.run(["iconutil", "-c", "icns", str(icons)], check=True)
