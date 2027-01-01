"""A single worker serializes indexing, review edits and exports."""

from datetime import datetime
from pathlib import Path

from .decks import write_deck
from .extract import (
    draft,
    identifiers,
    pages,
    references,
    review_signal,
    reviewed,
    set_family,
)
from .library import inventory, read, store
from .markers import citation_mentions
from .review import draft_path, generate, markdown
from .source import evidence


def save(home, p, by_id, cfg):
    dst = home / "papers" / p["id"]
    if reviewed(p):
        write_deck([p], dst / "slides.pptx", cfg["style"], cfg.get("master"))
        store(dst / "review.md", markdown(p, by_id))
    store(dst / "paper.json", p)


def load(home):
    return [
        read(home / "papers" / k / "paper.json") for k in read(home / "active.json", [])
    ]


def scan(home, cfg, progress=print, key="", *, preserve_exports=False):
    incoming = list(inventory(Path(cfg["root"])))
    catalog = {}
    changed = set()
    generated = set()
    type_updates = 0
    errors = []
    for n, p in enumerate(incoming):
        k = p["id"]
        old = read(home / "papers" / k / "paper.json", {})
        if (
            old.get("fingerprint") == p["fingerprint"]
            and old.get("collections") == p["collections"]
            and (
                not reviewed(old)
                or (
                    (home / "papers" / k / "slides.pptx").exists()
                    and (home / "papers" / k / "review.md").exists()
                )
            )
        ):
            if old.get("is_journal", False) != p.get("is_journal", False):
                old["is_journal"] = p["is_journal"]
                store(home / "papers" / k / "paper.json", old)
                type_updates += 1
            catalog[k] = old
            continue
        if old.get("fingerprint") == p["fingerprint"]:
            old["collections"] = p["collections"]
            old["is_journal"] = p.get("is_journal", False)
            catalog[k] = old
            changed.add(k)
            continue
        progress(f"Reading {n + 1} of {len(incoming)} · {p['author']}")
        try:
            body = pages(p, home)
            draft(identifiers(p, body), body)
            if cfg.get("lookup"):
                from .discovery import resolve

                try:
                    p.update(resolve(p))
                except Exception as exc:
                    errors.append(f"{k} date: {exc}")
            if cfg.get("auto") and not old:
                try:
                    from .installer import install

                    if not Path(cfg.get("MinerU", "")).is_file():
                        cfg = dict(cfg, MinerU=str(install(progress)))
                    run = home / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                    p.update(
                        generate(
                            p,
                            evidence(p, home, cfg, progress),
                            dict(cfg, run_dir=run, draft_home=home),
                            key,
                        )
                    )
                    generated.add(k)
                except Exception as exc:
                    errors.append(f"{k} AI: {exc}")
            if old.get("manual_family"):
                set_family(p, old["manual_family"])
            if old.get("manual_date"):
                p.update(
                    manual_date=old["manual_date"],
                    first=old["manual_date"],
                    date_source="Manual",
                    prior_date=[p["first"], p["date_source"]],
                )
            if old and reviewed(old):
                store(home / "archive" / k / (old["fingerprint"] + ".json"), old)
                errors.append(f"{k} changed. Prior review archived for verification.")
            catalog[k] = p
            changed.add(k)
        except Exception as exc:
            errors.append(f"{k}: {exc}")
            if old:
                catalog[k] = old
    ids = list(catalog)
    relink = bool(changed) or ids != read(home / "active.json", [])
    backfill = {
        k
        for k, p in catalog.items()
        if "links" in p and ("mentions" not in p or "mention_method" not in p)
    }
    updated = changed | backfill
    if relink or backfill:
        for i, p in enumerate(catalog.values()):
            if not relink and p["id"] not in backfill:
                continue
            progress(f"Linking and exporting {i + 1} of {len(ids)}")
            body = pages(p, home)
            links = references(p, body, catalog.values())
            if links == p.get("links") and p["id"] not in updated:
                continue
            p["review_signal"] = review_signal(p, body)
            p["mentions"], p["mention_method"] = citation_mentions(
                body, links, catalog, p, home
            )
            export = p["id"] in changed or (relink and links != p.get("links"))
            p["links"] = links
            # A database-only sync can relink existing papers without replacing edited files.
            if preserve_exports and reviewed(p) and p["id"] not in generated:
                export = False
            if export:
                save(home, p, catalog, cfg)
                if p["id"] in generated:
                    draft_path(home, p).unlink(missing_ok=True)
            else:
                # Adding map metadata alone must preserve edited slides and notes.
                store(home / "papers" / p["id"] / "paper.json", p)
        store(home / "active.json", ids)
    if errors:
        store(home / "last-errors.txt", "\n".join(errors))
    return f"{len(ids)} papers  ·  {len(updated) + type_updates} updated" + (
        f"  ·  {len(errors)} warnings in last-errors.txt" if errors else ""
    )
