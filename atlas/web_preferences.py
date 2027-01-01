"""Browser preferences and credentials scoped to one local PaperAtlas profile."""

import datetime as dt
import hashlib
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pptx import Presentation
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from PySide6.QtCore import QLockFile

from . import discovery, installer, review, transport
from .credentials import key_path, load_key, save_key
from .decks import STYLES
from .defaults import DEFAULTS
from .index import load, scan
from .library import read, store


class Connection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    route: Literal["", "ssh", "tailscale"] = ""
    endpoint: str = DEFAULTS["endpoint"]
    station: str = ""
    ssh_user: str = ""
    ssh_port: int = Field(22, ge=1, le=65535)
    strata_port: int = Field(8080, ge=1, le=65535)
    station_bind: bool = False
    review_timeout: int = Field(transport.REVIEW_TIMEOUT, ge=60, le=3600)

    def config(self):
        cfg = self.model_dump()
        try:
            cfg["endpoint"] = (
                transport.address(cfg) if self.route else review.endpoint(cfg)
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return cfg


class PreferencesForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    connection: Connection
    model: str = ""
    token: SecretStr = SecretStr("")
    key_action: Literal["keep", "save", "session", "remove"] = "keep"
    root: str = ""
    master: str = ""
    style: str = "Atlantic"
    Core: str = ""
    Adjacent: str = ""
    Explore: str = ""
    daily: bool = False
    lookup: bool = False
    auto: bool = False


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    Maximum: int = Field(12, ge=0, le=100)
    Core: int = Field(6, ge=0, le=100)
    Adjacent: int = Field(4, ge=0, le=100)
    Explore: int = Field(2, ge=0, le=100)


class Preferences:
    def __init__(self, home):
        self.home = home
        self.path = home / "settings.json"
        self.session = None
        self.verified = None
        self.model_cache = None
        self.schedule = discovery.DigestSchedule()

    def key(self, cfg):
        session = self.session
        if session and session[0] == key_path(self.home, cfg):
            return session[1]
        return load_key(self.home, cfg)

    def model_scope(self, cfg, token):
        return key_path(self.home, cfg), hashlib.sha256(token.encode()).digest()

    def cached_models(self, cfg, token):
        cache = self.model_cache
        return cache[1] if cache and cache[0] == self.model_scope(cfg, token) else []

    def fetch_models(self, cfg, token):
        try:
            models = review.model_ids(cfg, token)
        except (ValueError, ConnectionError) as exc:
            raise HTTPException(
                400,
                str(exc).replace(token, "[redacted]") if token else str(exc),
            ) from exc
        except Exception as exc:
            raise HTTPException(
                400,
                "Could not fetch models. Check the connection and credentials.",
            ) from exc
        self.model_cache = self.model_scope(cfg, token), models
        return models

    def settings(self):
        return DEFAULTS | read(self.path, {})

    @contextmanager
    def exclusive(self):
        self.home.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.home / "session.lock"))
        if not lock.tryLock(0):
            raise HTTPException(
                409,
                "Profile busy. Close the desktop app or wait for the current job to finish.",
            )
        try:
            yield
        finally:
            lock.unlock()

    def routes(self):
        router = APIRouter(prefix="/api/preferences")

        def check(request: Request):
            if request.headers.get("x-paperatlas-preferences") != "confirmed":
                raise HTTPException(403, "Confirmation required")

        @router.get("")
        def get():
            cfg = self.settings()
            connection = Connection(
                **{k: cfg[k] for k in Connection.model_fields if k in cfg}
            )
            fields = {
                k: cfg[k]
                for k in (
                    "root",
                    "master",
                    "style",
                    "Core",
                    "Adjacent",
                    "Explore",
                    "daily",
                    "lookup",
                    "model",
                )
            }
            return dict(
                form=dict(fields, connection=connection),
                stored=bool(load_key(self.home, cfg)),
                has_key=bool(self.key(cfg)),
                browse=sys.platform == "darwin",
                styles=list(STYLES),
                miner=installer.VERSION,
                ready=Path(cfg.get("MinerU", "")).is_file()
                or installer.managed().is_file(),
            )

        @router.post("/browse/{kind}")
        def browse(kind: Literal["root", "master"], request: Request):
            check(request)
            if sys.platform != "darwin":
                raise HTTPException(400, "Enter an absolute path instead.")
            prompt = (
                'choose folder with prompt "Select a Zotero data or PDF folder"'
                if kind == "root"
                else 'choose file of type {"pptx"} with prompt "Select an empty 16:9 PowerPoint master"'
            )
            result = subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e",
                    "activate",
                    "-e",
                    f"POSIX path of ({prompt})",
                ],
                capture_output=True,
                text=True,
            )
            if result.returncode and "-128" not in result.stderr:
                raise HTTPException(
                    400, "Could not open the picker. Enter an absolute path instead."
                )
            return {"path": result.stdout.rstrip()}

        @router.post("/key")
        def key_status(connection: Connection, request: Request):
            check(request)
            cfg = connection.config()
            return dict(
                stored=bool(load_key(self.home, cfg)), has_key=bool(self.key(cfg))
            )

        def resolve(form):
            cfg = form.connection.config()
            token = form.token.get_secret_value().strip() or self.key(cfg)
            if form.key_action == "remove":
                token = ""
            return cfg, token

        def verification(cfg, token):
            return cfg["endpoint"], hashlib.sha256(token.encode()).digest()

        @router.post("/models")
        def probe(form: PreferencesForm, request: Request):
            check(request)
            with self.exclusive():
                cfg, token = resolve(form)
                self.verified = None
                try:
                    models = self.fetch_models(cfg, token)
                finally:
                    previous = self.settings().get("endpoint")
                    if (
                        cfg["route"] == "ssh"
                        and transport.tunnel.destination != previous
                    ):
                        transport.tunnel.stop()
                self.verified = verification(cfg, token)
                return {"models": models}

        @router.post("")
        def save(form: PreferencesForm, request: Request, sync: bool = False):
            check(request)
            with self.exclusive():
                old = self.settings()
                connection, token = resolve(form)
                changed = connection["endpoint"] != old.get("endpoint") or connection[
                    "route"
                ] != old.get("route", "")
                if (
                    connection["route"]
                    and (changed or (token and token != self.key(old)))
                    and self.verified != verification(connection, token)
                ):
                    raise HTTPException(
                        400, "Test this remote connection before saving."
                    )
                if form.style not in STYLES:
                    raise HTTPException(400, "Choose a slide design.")
                if form.auto and (not sync or not form.model):
                    raise HTTPException(
                        400, "Automatic reviews need a model and a library sync."
                    )
                root = Path(form.root).expanduser()
                if (sync or form.root != old["root"]) and (
                    not form.root or not root.is_absolute() or not root.is_dir()
                ):
                    raise HTTPException(400, "Choose an existing Zotero or PDF folder.")
                if form.master and (sync or form.master != old["master"]):
                    try:
                        master = Path(form.master).expanduser()
                        if not master.is_absolute() or master.suffix.lower() != ".pptx":
                            raise ValueError
                        deck = Presentation(master)
                        if (
                            len(deck.slides)
                            or abs(deck.slide_width / deck.slide_height - 16 / 9)
                            > 0.015
                        ):
                            raise ValueError
                    except Exception as exc:
                        raise HTTPException(
                            400, "Choose an empty widescreen (16:9) PowerPoint master."
                        ) from exc
                fields = form.model_dump(
                    exclude={"connection", "token", "key_action", "auto"}
                )
                cfg = old | fields | connection
                cfg.update(
                    root=str(root) if form.root else "",
                    master=str(Path(form.master).expanduser()) if form.master else "",
                    auto=False,
                    full_markdown=True,
                    extractor="MinerU",
                )
                cfg.setdefault("miner_tier", "basic")
                cfg.setdefault("MinerU", str(installer.managed()))
                if form.key_action == "save" and not token:
                    raise HTTPException(400, "Enter an API key to save.")
                try:
                    if form.key_action != "keep":
                        save_key(
                            self.home, cfg, token if form.key_action == "save" else ""
                        )
                    store(self.path, cfg)
                except OSError as exc:
                    raise HTTPException(
                        400,
                        "Could not save settings. Check profile and key file permissions.",
                    ) from exc
                self.session = (
                    (key_path(self.home, cfg), token)
                    if token and not load_key(self.home, cfg)
                    else None
                )
                self.verified = None
                if changed:
                    transport.tunnel.stop()
                message = "Preferences saved."
                if sync:
                    try:
                        message = scan(
                            self.home, dict(cfg, auto=form.auto), lambda _: None, token
                        )
                    except Exception as exc:
                        raise HTTPException(
                            400,
                            "Preferences saved. Sync failed. Check the source folder and try again.",
                        ) from exc
                return dict(message=message)

        @router.post("/sync")
        def sync_database(request: Request):
            check(request)
            with self.exclusive():
                cfg = self.settings()
                root = Path(cfg["root"]).expanduser()
                if not root.is_absolute() or not root.is_dir():
                    raise HTTPException(
                        400,
                        "Choose an existing Zotero or PDF folder in Preferences → Library & slides.",
                    )
                before = set(read(self.home / "active.json", []))
                try:
                    message = scan(
                        self.home,
                        dict(cfg, root=str(root), auto=False),
                        lambda _: None,
                        preserve_exports=True,
                    )
                except Exception as exc:
                    raise HTTPException(
                        400,
                        "Sync failed. Check the source folder and its permissions in Preferences.",
                    ) from exc
                added = len(set(read(self.home / "active.json", [])) - before)
                return dict(message=f"{added} new · {message}")

        @router.get("/digest")
        def digest_view(edition: str = ""):
            history = discovery.digest_history(self.home)
            if edition and edition not in history:
                raise HTTPException(404, "Unknown digest")
            selected = edition or next(iter(history), "")
            data = read(self.home / selected, None) if selected else None
            if data:
                authors = read(self.home / "digest-authors.json", {})
                for item in data["items"]:
                    link = item["url"]
                    if not item.get("authors"):
                        item["authors"] = authors.get(link, [])
                    if item["source"] == "bioRxiv":
                        link = discovery.bio_url(link)
                    elif link.startswith("http://arxiv.org/"):
                        link = link.replace("http:", "https:", 1)
                    item["url"] = (
                        discovery.web_url(link) if link.startswith("https://") else ""
                    )
            cfg = self.settings()
            limits = {
                k: cfg.get("cap" + k, n) for k, n in Limits().model_dump().items()
            }
            return dict(
                history=history,
                selected=selected,
                data=data,
                limits=limits,
                daily=cfg["daily"],
            )

        @router.post("/limits")
        def save_limits(request: Request, limits: Limits):
            check(request)
            with self.exclusive():
                cfg = read(self.path, {})
                cfg.update({"cap" + k: n for k, n in limits.model_dump().items()})
                store(self.path, cfg)

        @router.post("/daily")
        def daily(request: Request, manual: bool = False):
            check(request)
            if not manual and not self.settings()["daily"]:
                return
            with self.exclusive():
                cfg = self.settings()
                if not manual and (
                    not cfg["daily"]
                    or not self.schedule.due(
                        dt.datetime.now(), read(self.home / "digest.json", {})
                    )
                ):
                    return
                try:
                    data = discovery.digest(load(self.home), cfg, lambda _: None)
                    discovery.save_digest(self.home, data)
                    self.schedule.record(dt.datetime.now(), data.get("retry", False))
                    error = ""
                except discovery.FeedUnavailable as exc:
                    self.schedule.record(dt.datetime.now(), True)
                    error = str(exc)
                retry = self.schedule.retry_at if cfg["daily"] else None
                return dict(error=error, retry=retry.strftime("%H:%M") if retry else "")

        return router
