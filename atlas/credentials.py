"""Opt-in, profile-local plaintext API keys. Never put keys in settings or exports."""

import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path


def key_path(home, cfg):
    route = cfg.get("route", "")
    scope = [route, cfg["endpoint"].strip().rstrip("/")]
    if route:
        scope.extend(cfg.get(k) for k in ("station", "strata_port"))
    if route == "ssh":
        scope.extend(cfg.get(k) for k in ("ssh_user", "ssh_port", "station_bind"))
    name = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    return home / "api-keys" / (name + ".key")


def private(path, expected):
    info = path.lstat()
    return (
        expected(info.st_mode)
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o077
    )


def load_key(home, cfg):
    path = key_path(home, cfg)
    try:
        if private(path.parent, stat.S_ISDIR) and private(path, stat.S_ISREG):
            return path.read_text(encoding="utf8").strip()
    except (OSError, UnicodeError):
        pass
    return ""


def save_key(home, cfg, token):
    path = key_path(home, cfg)
    folder = path.parent
    token = token.strip()
    if not token and not load_key(home, cfg):
        return
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    if not private(folder, stat.S_ISDIR):
        raise PermissionError("The api-keys directory must be private to your account.")
    if not token:
        path.unlink(missing_ok=True)
        return
    fd, name = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            f.write(token)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
