"""Build a clean, movable extractor, separate from the Qt interpreter."""

import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.installer import CHECK, VERSION, bundled_name  # noqa: E402


def build():
    build_dir = Path("build").resolve()
    build_dir.mkdir(exist_ok=True)
    uv = Path(sys.executable).with_name("uv")
    with tempfile.TemporaryDirectory(dir=build_dir) as tmp:
        root = Path(tmp)
        subprocess.run(
            [
                uv,
                "--no-config",
                "python",
                "install",
                "--no-bin",
                "--install-dir",
                root,
                "3.12",
            ],
            check=True,
        )
        runtime = next(root.glob("cpython-3.12.*"))
        python = runtime / "bin/python3.12"
        subprocess.run(
            [
                uv,
                "--no-config",
                "pip",
                "install",
                "--python",
                python,
                "--prefix",
                runtime,
                "--link-mode",
                "copy",
                f"mineru=={VERSION}",
            ],
            check=True,
        )
        # Native uv entry points otherwise refer to the temporary build directory.
        for file in (runtime / "bin").iterdir():
            if file.is_file() and not file.is_symlink():
                with file.open("rb") as stream:
                    first = stream.readline(512)
                if first.startswith(b"#!") and os.fsencode(runtime) in first:
                    file.write_bytes(
                        b"#!/usr/bin/env python3\n" + file.read_bytes()[len(first) :]
                    )
        launcher = runtime / "bin/mineru-kit"
        launcher.write_text(
            '#!/bin/sh\nexec "$(dirname "$0")/python3.12" -I -c "from mineru.kit.main import main; main()" "$@"\n'
        )
        if not (runtime / "bin/python").exists():
            (runtime / "bin/python").symlink_to("python3.12")
        result = subprocess.check_output([python, "-I", "-c", CHECK], text=True)
        if not result.strip().endswith(VERSION):
            raise RuntimeError("Unexpected extractor version")
        subprocess.run([launcher, "--help"], check=True, stdout=subprocess.DEVNULL)
        archive = root / bundled_name()
        with tarfile.open(archive, "w:gz", compresslevel=3) as out:
            out.add(
                runtime,
                arcname=".",
                filter=lambda m: None if "__pycache__" in m.name else m,
            )
        archive.replace(build_dir / archive.name)


if __name__ == "__main__":
    build()
