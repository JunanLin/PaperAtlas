"""Install into a fresh directory and publish only after local verification."""

import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

VERSION = "4.4.6"
ROOT = Path.home() / ".local/share/paperatlas"
CHECK = """from importlib.metadata import version
from mineru.types import MiddleJson
from mineru.render.content_list import render_content_list
print(version('mineru'))
"""


def bundled_name():
    return f"mineru-{VERSION}.tar.gz"


def bundle():
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / bundled_name()


def managed(root=ROOT):
    return root / ("mineru-" + VERSION) / "bin/mineru-kit"


def run(args):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "HOME",
            "USER",
            "LANG",
            "TMPDIR",
            "PATH",
            "HTTPS_PROXY",
            "HTTP_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
        }
    }
    result = subprocess.run(
        args,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=3600,
    )
    if result.returncode:
        raise RuntimeError(
            "MinerU setup failed. Check network and disk space, then retry.\n"
            + result.stdout[-550:]
        )
    return result.stdout.strip()


def install(progress, root=ROOT):
    exe = managed(root)
    target = exe.parent.parent
    if target.exists():
        if exe.is_file() and run([exe.with_name("python"), "-I", "-c", CHECK]).endswith(
            VERSION
        ):
            return exe
        raise RuntimeError(
            f"Existing installation failed verification. Choose another executable or move {target} aside."
        )
    uv = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "uv"
    if not uv.is_file() and not bundle().is_file():
        raise RuntimeError("Run uv sync --locked or use the packaged app.")
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="environment-", dir=root))
    try:
        python = folder / "bin/python"
        if bundle().is_file():
            progress(f"Preparing bundled MinerU {VERSION}…")
            with tarfile.open(bundle(), "r:gz") as archive:
                archive.extractall(folder, filter="data")
        else:
            progress("Setting up isolated Python 3.12…")
            run(
                [
                    uv,
                    "--no-config",
                    "venv",
                    "--python",
                    "3.12",
                    "--managed-python",
                    folder,
                ]
            )
            progress(
                f"Downloading MinerU {VERSION} and dependencies. This can take several minutes…"
            )
            run(
                [
                    uv,
                    "--no-config",
                    "pip",
                    "install",
                    "--python",
                    python,
                    f"mineru=={VERSION}",
                ]
            )
        progress("Checking MinerU…")
        if not run([python, "-I", "-c", CHECK]).endswith(VERSION):
            raise RuntimeError("Unexpected MinerU version")
        run([folder / "bin/mineru-kit", "--help"])
        target.symlink_to(folder, target_is_directory=True)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return exe
