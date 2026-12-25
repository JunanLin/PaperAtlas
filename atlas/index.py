"""A single worker serializes indexing, review edits and exports."""

from pathlib import Path

from .decks import write_deck
from .extract import draft, identifiers, pages, references, reviewed
from .library import inventory, read, store
from .review import generate, markdown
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


def scan(home, cfg, progress=print, key=""):
    incoming = list(inventory(Path(cfg["root"])))
    catalog = {}
    changed = set()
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
                    p.update(generate(p, evidence(p, home, cfg, progress), cfg, key))
                except Exception as exc:
                    errors.append(f"{k} AI: {exc}")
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
    if changed or ids != read(home / "active.json", []):
        for i, p in enumerate(catalog.values()):
            progress(f"Linking and exporting {i + 1} of {len(ids)}")
            links = references(p, pages(p, home), catalog.values())
            if links != p.get("links") or p["id"] in changed:
                p["links"] = links
                save(home, p, catalog, cfg)
        store(home / "active.json", ids)
    if errors:
        store(home / "last-errors.txt", "\n".join(errors))
    return f"{len(ids)} papers  ·  {len(changed) + type_updates} updated" + (
        f"  ·  {len(errors)} warnings in last-errors.txt" if errors else ""
    )
