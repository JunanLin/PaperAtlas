"""Loopback-only browser access to an existing PaperAtlas index."""

import argparse
import base64
import os
import re
import sys
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape
from pptx.enum.text import MSO_ANCHOR
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .citations import MODES, evidence, pdf_info, position, reason
from .discovery import (
    citation_counts,
    count_key,
    doi_id,
    journal_lookup,
    paper_url,
    resolve,
)
from .extract import reviewed
from .index import load
from .library import read
from .review import draft_path, markdown
from .web_generation import generation_routes
from .web_preferences import Preferences

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def profile(name):
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / name


def pdf_path(p):
    path = Path(p.get("path") or "")
    if path.suffix.lower() == ".pdf" and not path.is_symlink() and path.is_file():
        return path


def catalog(home):
    # Do not serialize the raw index, which includes local paths and extraction data.
    papers = []
    for p in load(home):
        if not p:
            continue
        directory = home / "papers" / p["id"]
        draft = draft_path(home, p).is_file()
        saved = reviewed(p)
        papers.append(
            {
                **{
                    key: p.get(key, "")
                    for key in (
                        "id",
                        "title",
                        "author",
                        "first",
                        "date_source",
                        "doi",
                        "abstract",
                        "page_count",
                    )
                },
                "reviewSignal": p.get("review_signal") or "",
                "topics": p.get("topics", []),
                "collections": p.get("collections", []),
                "links": list(p.get("links", {})),
                "keywords": " ".join(
                    str(value) for value in p.get("fields", {}).values()
                ),
                "original": paper_url(p),
                "pdf": bool(pdf_path(p)),
                "draft": draft,
                "review": draft or (saved and (directory / "review.md").is_file()),
                "slides": saved and (directory / "slides.pptx").is_file(),
            }
        )
    return {
        "papers": papers,
        "selected": read(home / "selection.json"),
        "profile": home.name,
    }


def text_cache(home, paper):
    fingerprint = paper.get("fingerprint", "")
    if re.fullmatch(r"[a-zA-Z0-9_-]+", fingerprint):
        return home / "text" / (fingerprint + ".json")


def citation_map(home, updates=None, external=None):
    records = {p["id"]: p for p in load(home) if p}
    for key, p in records.items():
        p.update((updates or {}).get((key, p.get("fingerprint")), {}))
    counts = read(home / "counts.json", {}) | (external or {})
    info = {
        key: pdf_info(path)
        if (path := text_cache(home, p)) and path.is_file()
        else (("", "Unknown"), False)
        for key, p in records.items()
    }
    timelines = [
        {
            key: position({"first": "", **p}, mode, info[key][0])
            for key, p in records.items()
        }
        for mode in range(len(MODES))
    ]
    edges = []
    for a, p in records.items():
        for b, method in p.get("links", {}).items():
            if b not in records or a == b:
                continue
            mentions = p.get("mentions", {}).get(b)
            edges.append(
                dict(
                    a=a,
                    b=b,
                    method=method,
                    mentions=mentions,
                    confidence=p.get("mention_method", "") if mentions else "",
                    stamp=info[a][0],
                    warnings=[reason(a, b, dates, info[a][1]) for dates in timelines],
                )
            )
    return dict(
        modes=MODES,
        manual=[k for k, p in records.items() if p.get("manual_date")],
        dates=timelines,
        counts={
            k: counts[count_key(p)]
            for k, p in records.items()
            if count_key(p) in counts
        },
        edges=edges,
    )


def slide_data(deck):
    """Use the same slide coordinates and shape types as the native preview."""
    slides = []
    for slide in deck.slides:
        items = []
        for shape in slide.shapes:
            item = dict(
                x=shape.left / deck.slide_width,
                y=shape.top / deck.slide_height,
                w=shape.width / deck.slide_width,
                h=shape.height / deck.slide_height,
            )
            if shape.shape_type == Shape.PICTURE:
                image = shape.image
                if image.content_type not in {
                    "image/jpeg",
                    "image/png",
                    "image/gif",
                    "image/webp",
                }:
                    continue
                data = base64.b64encode(image.blob).decode("ascii")
                item["image"] = f"data:{image.content_type};base64,{data}"
            elif shape.shape_type == Shape.LINE:
                item["line"] = True
            elif shape.has_text_frame and shape.text:
                font = shape.text_frame.paragraphs[0].font
                try:
                    color = "#" + str(font.color.rgb)
                except (AttributeError, TypeError):
                    color = "#203844"
                item.update(
                    text=shape.text.replace("\v", "\n"),
                    color=color,
                    size=(font.size or 203200) / deck.slide_width,
                    bold=bool(font.bold),
                    font=font.name or "Arial",
                    top=shape.text_frame.vertical_anchor == MSO_ANCHOR.TOP,
                )
            else:
                continue
            items.append(item)
        slides.append(items)
    return slides


def create_app(home):
    app = FastAPI(openapi_url=None)
    preferences = Preferences(home)
    app.include_router(preferences.routes())
    app.include_router(generation_routes(home, preferences))
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.headers.get(
            "sec-fetch-site"
        ) in {"cross-site", "same-site"}:
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        if request.url.path.startswith("/api/"):
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/library")
    def library():
        return catalog(home)

    def paper(key):
        if re.fullmatch(r"[A-Za-z0-9_-]+", key) and key in read(
            home / "active.json", []
        ):
            p = read(home / "papers" / key / "paper.json")
            if p and p["id"] == key:
                return p
        raise HTTPException(404, "Paper unavailable")

    # Network lookups are explicit and never write to the desktop index.
    updates = {}
    external = {}

    @app.post("/api/map/lookup/{kind}")
    def lookup(
        request: Request,
        kind: Literal["counts", "first", "journal"],
        keys: list[str],
        titles: bool = False,
    ):
        if request.headers.get("x-paperatlas-lookup") != "confirmed":
            raise HTTPException(403, "Confirmation required")
        if not keys or len(keys) > (30 if kind == "counts" else 1):
            raise HTTPException(400, "Invalid lookup batch")
        records = [paper(k) for k in keys]
        if kind == "counts":
            result = citation_counts(records, lambda _: None)
            external.update(result)
            return {"found": len(result)}
        p = records[0]
        journal = kind == "journal"
        doi = doi_id(p) or (p.get("matched_doi", "") if journal else "")
        usable = (
            bool(doi and not doi.lower().startswith(("10.48550/arxiv.", "10.1101/")))
            if journal
            else bool(doi or p.get("arxiv"))
        )
        if not usable and not titles or not journal and p.get("manual_date"):
            return {"found": 0}
        result = (journal_lookup if journal else resolve)(p, allow_title=titles)
        field = "journal_date" if journal else "first"
        fields = [field] if journal else [field, "date_source"]
        updates.setdefault((p["id"], p.get("fingerprint")), {}).update(
            {k: result[k] for k in fields if result.get(k)}
        )
        return {"found": int(len(result.get(field, "")) == 10)}

    @app.get("/api/map")
    def timeline():
        return citation_map(home, updates, external)

    @app.get("/api/map/{source}/{target}")
    def match(source: str, target: str):
        a, b = paper(source), paper(target)
        if target not in a.get("links", {}):
            raise HTTPException(404, "Citation unavailable")
        path = text_cache(home, a)
        return {
            "evidence": evidence(read(path, []), b, a["links"][target]) if path else ""
        }

    @app.get("/api/papers/{key}/pdf")
    def pdf(key: str):
        path = pdf_path(paper(key))
        if not path:
            raise HTTPException(404, "PDF unavailable")
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=f"{key}.pdf",
            content_disposition_type="inline",
        )

    @app.get("/api/papers/{key}/review")
    def review(key: str):
        p = paper(key)
        draft = read(draft_path(home, p))
        if draft:
            record = dict(
                p, **draft, mode="Draft · no new slides", model=draft["review_model"]
            )
            return {"text": markdown(record, {v["id"]: v for v in load(home) if v})}
        path = home / "papers" / key / "review.md"
        if reviewed(p) and path.is_file():
            return {"text": path.read_text(encoding="utf8")}
        raise HTTPException(404, "Review unavailable")

    def slides_path(key):
        path = home / "papers" / key / "slides.pptx"
        if not reviewed(paper(key)) or not path.is_file():
            raise HTTPException(404, "Slides unavailable")
        return path

    @app.get("/api/papers/{key}/slides")
    def slides(key: str):
        return slide_data(Presentation(slides_path(key)))

    @app.get("/api/papers/{key}/slides.pptx")
    def download(key: str):
        return FileResponse(slides_path(key), filename=f"{key}.pptx")

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=profile("PaperAtlas Dev"))
    parser.add_argument("--port", type=int, default=5173)
    args = parser.parse_args()
    if not (DIST / "index.html").exists():
        parser.error("Build the web interface with npm --prefix web run build first.")
    uvicorn.run(
        create_app(args.home.expanduser()),
        host="127.0.0.1",
        port=args.port,
        access_log=False,
    )
