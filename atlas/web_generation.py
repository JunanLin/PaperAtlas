"""Run the same review pipeline as the desktop app with one writer per profile."""

from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from PySide6.QtCore import QLockFile

from . import batch, installer, prompts
from .index import load
from .library import read, store
from .review import endpoint, slide_sections, with_draft
from .transport import address


class ModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    destination: str
    token: SecretStr = SecretStr("")


class Plan(ModelRequest):
    ids: list[str] = Field(min_length=1)
    reuse: list[str] = []
    run_model: str | None = None
    review_prompt: str | None = None
    slide_prompt: str | None = None
    focus: str | None = None
    published: bool = False
    remember: bool = False


def destination(cfg):
    if not cfg.get("model") or not cfg.get("endpoint"):
        return ""
    try:
        if cfg.get("route"):
            return address(cfg) if address(cfg) == cfg["endpoint"] else ""
        return endpoint(cfg)
    except (ValueError, KeyError, TypeError):
        return ""


def generation_routes(home: Path, preferences):
    router = APIRouter(prefix="/api/generation")
    guard = Lock()
    stop = Event()
    state = {"running": False, "id": ""}
    settings = home / "settings.json"

    @router.get("/options")
    def options():
        cfg = read(settings, {})
        papers = {}
        for p in load(home):
            if not p:
                continue
            effective = prompts.for_paper(cfg, p)
            papers[p["id"]] = dict(
                reusable=bool(
                    slide_sections(with_draft(home, p).get("sections") or [])
                ),
                previous=p.get("model", ""),
                review=effective["review_prompt"],
                slides=effective["slide_prompt"],
                focus=effective["slide_keywords"],
            )
        target = destination(cfg)
        token = preferences.key(cfg) if target else ""
        return dict(
            model=cfg.get("model", ""),
            destination=target,
            stored=bool(token),
            models=preferences.cached_models(cfg, token) if target else [],
            papers=papers,
        )

    @router.get("")
    def status():
        with guard:
            return state.copy()

    def check(request):
        if request.headers.get("x-paperatlas-generation") != "confirmed":
            raise HTTPException(403, "Confirmation required")

    def resolve(plan):
        cfg = read(settings, {})
        if (
            not plan.destination
            or destination(cfg) != plan.destination
            or cfg.get("model") != plan.model
        ):
            raise HTTPException(
                409,
                "Model settings changed. Reopen Generate to check the destination.",
            )
        return cfg, plan.token.get_secret_value().strip() or preferences.key(cfg)

    @router.post("/models")
    def models(plan: ModelRequest, request: Request):
        check(request)
        with preferences.exclusive():
            cfg, token = resolve(plan)
            return {"models": preferences.fetch_models(cfg, token)}

    @router.post("/{job}/stop")
    def cancel(job: str, request: Request):
        check(request)
        with guard:
            if state["running"] and state["id"] == job:
                stop.set()
                state["stopping"] = True
            return state.copy()

    def execute(lock, plan, cfg, db, records, token):
        report = []
        error = ""

        def progress(message):
            with guard:
                state["message"] = message

        try:
            choices = {
                key: {"text": value.strip()}
                for key in prompts.KEYS
                if (value := getattr(plan, key)) and value.strip()
            }
            if plan.remember:
                prompts.save_choices(cfg, records, choices)
                if plan.focus is not None:
                    for key in plan.ids:
                        cfg.setdefault("paper_focus", {})[key] = plan.focus.strip()
                store(settings, cfg)
            if plan.run_model is not None:
                cfg["model"] = plan.run_model
            if plan.focus is not None:
                cfg["session_focus"] = plan.focus.strip()
            if (
                len(plan.reuse) != len(records)
                and not Path(cfg.get("MinerU", "")).is_file()
            ):
                progress("Preparing MinerU for local extraction…")
                cfg["MinerU"] = str(installer.install(progress))
                cfg["miner_tier"] = "basic"
            cfg["reuse_ids"] = set(plan.reuse)
            cfg.update(prompt_choices=choices, published_figures=plan.published)
            # A full run must never silently reuse sections on other records.
            report = batch.run_batch(
                records, db, home, cfg, token, progress, stop.is_set
            )
        except Exception as exc:
            error = str(exc) or type(exc).__name__
        finally:
            lock.unlock()

            def clean(text):
                return text.replace(token, "[redacted]") if token else text

            with guard:
                state.update(
                    running=False,
                    message=clean(error),
                    results=[
                        dict(key=p["id"], title=title, status=clean(result))
                        for p, (title, result) in zip(records, report)
                    ],
                )

    @router.post("", status_code=202)
    def start(plan: Plan, request: Request):
        check(request)
        if (
            len(set(plan.ids)) != len(plan.ids)
            or len(set(plan.reuse)) != len(plan.reuse)
            or not set(plan.reuse) <= set(plan.ids)
        ):
            raise HTTPException(400, "Invalid paper selection.")
        with guard:
            if state["running"]:
                raise HTTPException(409, "A review is already running.")
            lock = QLockFile(str(home / "session.lock"))
            if not lock.tryLock(0):
                raise HTTPException(
                    409, "Close the desktop app for this profile before generating."
                )
            try:
                cfg, token = resolve(plan)
                if (
                    plan.run_model is not None
                    and plan.run_model not in preferences.cached_models(cfg, token)
                ):
                    raise HTTPException(
                        409, "Refresh the model list and select a model again."
                    )
                cfg.setdefault("style", "Atlantic")
                db = {p["id"]: p for p in load(home) if p}
                records = []
                for key in plan.ids:
                    if (
                        key not in db
                        or not key.replace("-", "").replace("_", "").isalnum()
                    ):
                        raise HTTPException(
                            404, "Refresh the library to update the paper list."
                        )
                    p = db[key]
                    if key in plan.reuse:
                        p = with_draft(home, p)
                        if not slide_sections(p.get("sections") or []):
                            raise HTTPException(
                                409, "Saved sections changed. Reopen Generate."
                            )
                    else:
                        path = Path(p.get("path", ""))
                        if (
                            path.suffix.lower() != ".pdf"
                            or path.is_symlink()
                            or not path.is_file()
                        ):
                            raise HTTPException(
                                409, "Source PDF unavailable for " + p["title"]
                            )
                    records.append(p)
                stop.clear()
                state.update(
                    id=uuid4().hex,
                    running=True,
                    stopping=False,
                    total=len(records),
                    message="Starting…",
                    results=[],
                )
                Thread(
                    target=execute,
                    args=(lock, plan, cfg, db, records, token),
                    daemon=False,
                ).start()
            except Exception:
                state["running"] = False
                lock.unlock()
                raise
            return state.copy()

    return router
