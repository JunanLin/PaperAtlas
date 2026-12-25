"""Read a consistent private snapshot. Never open the user's DB with SQLite."""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import unicodedata
from pathlib import Path


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        data
        if isinstance(data, str) and path.suffix != ".json"
        else json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    os.replace(tmp, path)


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def norm(s):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", s).lower()))


def signature(files):
    return [
        (f.stat().st_mtime_ns, f.stat().st_size) if f.exists() else None for f in files
    ]


def snapshot(root, target):
    files = [root / "zotero.sqlite", root / "zotero.sqlite-wal"]
    for _ in range(4):
        before = signature(files)
        for f in files:
            dest = target / f.name
            dest.unlink(missing_ok=True)
            if f.exists():
                shutil.copyfile(f, dest)
        if before == signature(files):
            return
        time.sleep(0.3)
    raise RuntimeError("Zotero is busy. Retry in a minute.")


def metadata(root):
    if not (root / "zotero.sqlite").is_file():
        return {}
    with tempfile.TemporaryDirectory() as td:
        snapshot(root, Path(td))
        db = sqlite3.connect(Path(td) / "zotero.sqlite")
        try:
            if db.execute("pragma quick_check").fetchone()[0] != "ok":
                raise ValueError("Snapshot incomplete")
            rows = {}
            for (
                key,
                pid,
                parent,
                journal,
                deleted,
            ) in db.execute("""select a.key,p.itemID,p.key, t.typeName='journalArticle',
            exists(select 1 from deletedItems where itemID in (a.itemID,p.itemID))
            from itemAttachments x join items a on a.itemID=x.itemID
            left join items p on x.parentItemID=p.itemID left join itemTypes t on t.itemTypeID=p.itemTypeID where x.contentType='application/pdf'"""):
                if deleted:
                    rows[key] = None
                    continue
                info = dict(
                    db.execute(
                        """select fieldName,value from itemData join fields using(fieldID)
                join itemDataValues using(valueID) where itemID=?""",
                        (pid,),
                    )
                )
                names = [
                    n
                    for (n,) in db.execute(
                        "select lastName from creators join itemCreators using(creatorID) where itemID=? order by orderIndex",
                        (pid,),
                    )
                ]
                groups = [
                    n
                    for (n,) in db.execute(
                        "select collectionName from collections join collectionItems using(collectionID) where itemID=?",
                        (pid,),
                    )
                ]
                rows[key] = dict(
                    info,
                    key=parent or key,
                    author=names[0] if names else "",
                    collections=groups,
                    _journal=bool(journal),
                )
            return rows
        finally:
            db.close()


def inventory(root):
    meta = metadata(root)
    folder = root / "storage" if (root / "storage").is_dir() else root
    groups = {}
    for f in sorted(folder.rglob("*")):
        if f.suffix.lower() != ".pdf" or not f.is_file() or f.is_symlink():
            continue
        k = f.parent.name
        info = meta.get(k, {})
        if info is None:
            continue
        if re.search(r"(?i)(supplement|_MOESM|supporting.info|[._-]supp[._-])", f.name):
            continue
        key = info.get("key") or hashlib.sha256(str(f).encode()).hexdigest()[:12]
        group = (
            info.get("DOI", "").lower().strip() or norm(info.get("title", "")) or key
        )
        groups.setdefault(group, []).append((f, key, info))
    for files in groups.values():
        f, key, m = max(
            files,
            key=lambda item: (item[0].name.count("_") >= 2, item[0].stat().st_size),
        )
        # Keep the display-only type out of the existing PDF and review cache key.
        m = m.copy()
        journal = m.pop("_journal", False)
        title = re.sub("<[^>]*>", "", m.get("title", "")) or f.stem.replace("_", " ")
        year = re.search(r"(?:19|20)\d{2}", m.get("date", "") or f.name)
        yield dict(
            id=key,
            path=str(f),
            title=title,
            author=m.get("author") or f.stem.split("_")[0],
            collections=sorted(
                {c for _, _, info in files for c in info.get("collections", [])}
            ),
            year=year[0] if year else "",
            date=m.get("date", "").split(" ")[0],
            doi=m.get("DOI", ""),
            abstract=m.get("abstractNote", ""),
            url=m.get("url", ""),
            extra=m.get("extra", ""),
            fingerprint=hashlib.sha256(
                str((m, signature([f]), str(f))).encode()
            ).hexdigest(),
            attachments=len(files),
            is_journal=journal,
        )
