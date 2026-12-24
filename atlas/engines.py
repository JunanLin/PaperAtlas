"""MinerU runs in a separate environment with page-indexed output."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .library import store


def miner_pages(items, count):
    pages = [[] for _ in range(count)]
    for item in items:
        i = item["page_idx"]
        if not 0 <= i < count:
            raise ValueError("MinerU returned an invalid page.")
        for k in (
            "text",
            "table_caption",
            "table_body",
            "table_footnote",
            "image_caption",
            "image_footnote",
            "code_body",
            "list_items",
        ):
            value = item.get(k)
            if k == "text" and item.get("type") == "equation" and value:
                value = "$$\n" + value + "\n$$"
            if value:
                pages[i].extend(value if isinstance(value, list) else [value])
    return ["\n\n".join(map(str, page)) for page in pages]


def external(p, home, cfg, progress):
    import pypdfium2 as pdf

    engine = "MinerU"
    binary = Path(cfg.get(engine, "")).expanduser()
    tier = cfg.get("miner_tier", "basic")
    if tier not in ("flash", "basic", "standard", "advanced"):
        raise ValueError("Invalid MinerU tier")
    if not binary.is_file() or not binary.is_absolute():
        raise ValueError(f"Choose the {engine} mineru-kit executable in Preferences.")
    path = Path(p["path"]).resolve()
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256")
    digest.update(f"v2{tier}{binary}/{binary.stat().st_mtime_ns}".encode())
    dest = home / "sources" / f"{digest.hexdigest()}-{engine}.md"
    sep = "\n\n<!-- page -->\n\n"
    if not dest.exists():
        progress(
            f"{engine} · reading PDF locally. First run may download model weights."
        )
        with pdf.PdfDocument(path) as doc:
            count = len(doc)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            args = ["parse", str(path), "-o", tmp, "--tier", tier, "-f", "middle_json"]
            env = {
                k: v
                for k, v in os.environ.items()
                if k
                in {
                    "HOME",
                    "USER",
                    "PATH",
                    "LANG",
                    "TMPDIR",
                    "HF_HOME",
                    "HTTPS_PROXY",
                    "HTTP_PROXY",
                    "NO_PROXY",
                    "SSL_CERT_FILE",
                }
            }
            env["PATH"] = str(binary.parent) + os.pathsep + env.get("PATH", "")
            with tempfile.TemporaryFile() as log:
                result = subprocess.run(
                    [str(binary), *args],
                    cwd=tmp,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    timeout=3600,
                )
            files = list(out.rglob("*.json"))
            if result.returncode or len(files) != 1:
                raise RuntimeError(
                    f"{engine} extraction failed. Check CLI version and model downloads in its environment."
                )
            # Use the same environment's public renderer to handle the versioned schema.
            renderer = """
import json,sys
from pathlib import Path
from mineru.types import MiddleJson
from mineru.render.content_list import render_content_list
doc=MiddleJson.model_validate_json(Path(sys.argv[1]).read_bytes())
if len(doc.pages)!=int(sys.argv[2]): raise ValueError("Incomplete extraction")
print(json.dumps(render_content_list(doc)))
"""
            data = subprocess.check_output(
                [
                    str(binary.with_name("python")),
                    "-I",
                    "-c",
                    renderer,
                    str(files[0]),
                    str(count),
                ],
                cwd=tmp,
                env=env,
                timeout=120,
            )
            pages = miner_pages(json.loads(data), count)
            if not any(s.strip() for s in pages):
                raise ValueError(f"{engine} produced no text.")
            store(
                dest,
                sep.join(
                    f"## PDF page {i}\n\n" + s.replace("<!-- page -->", "")
                    for i, s in enumerate(pages, 1)
                ),
            )
    return dest, dest.read_text(encoding="utf8").split(sep)


def linked_source(p, home, cfg, progress):
    """Link original pages for inspection without adding local paths to model input."""
    import pypdfium2 as pdf

    source, pages = external(p, home, cfg, progress)
    dest = source.with_suffix(".linked.md")
    if dest.exists():
        return dest
    folder = source.with_suffix("")
    folder.mkdir(exist_ok=True)
    output = []
    with pdf.PdfDocument(p["path"]) as doc:
        for i, text in enumerate(pages):
            filename = f"page-{i + 1:03}.png"
            if not (folder / filename).exists():
                progress(f"Rendering original page {i + 1} of {len(doc)}")
                doc[i].render(scale=1.8).to_pil().save(folder / filename)
            heading, _, body = text.partition("\n")
            output.append(
                f"{heading}\n\n[Original page image]({folder.name}/{filename})\n{body}"
            )
    store(dest, "\n\n".join(output))
    return dest
