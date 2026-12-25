"""Display evidence from the same cached PDF text used for local matching."""

import re
from datetime import date, datetime
from functools import lru_cache

from .extract import reference_start
from .library import norm, read

MODES = ("First appearance", "Local PDF version", "Journal publication")
OUT = "#c54a09"
IN = "#1268ac"
BOTH = "#7940af"


def version_stamp(text):
    patterns = [
        (r"arXiv:\s*[\w./-]+?(v\d+)\s*(?:\[[^\]]+\])?\s*(\d{1,2} \w+ \d{4})", "arXiv"),
        (r"this version posted\s+(\w+ \d{1,2}, \d{4})", "Posted version"),
        (r"Published (?:online )?on\s+(\d{1,2} \w+ \d{4})", "Published in PDF"),
        (
            r"Published online[: ]+\s*(\w+ \d{1,2}, \d{4}|\d{1,2} \w+ \d{4})",
            "Published in PDF",
        ),
    ]
    for pattern, source in patterns:
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        for fmt in ("%d %b %Y", "%d %B %Y", "%B %d, %Y", "%b %d, %Y"):
            try:
                date = datetime.strptime(m.groups()[-1], fmt).date()
            except ValueError:
                continue
            return date.isoformat(), source + (" " + m[1] if source == "arXiv" else "")
    return "", "No version date found"


@lru_cache(maxsize=2048)
def pdf_info(path):
    body = read(path, [])
    text = " ".join(body)
    _, fallback = reference_start(text)
    return version_stamp(body[0] if body else ""), fallback


def position(p, mode, stamp):
    if mode == 1:
        return stamp
    if mode == 2:
        if p.get("journal_date"):
            return p["journal_date"], "Crossref journal date"
        if p.get("is_journal"):
            if stamp[1] == "Published in PDF":
                return stamp
            value = p.get("date", "")
            if re.fullmatch(r"(?:19|20)\d{2}(?:-\d{2}(?:-\d{2})?)?", value):
                for n in (10, 7, 4):
                    partial = value[:n]
                    try:
                        date.fromisoformat(
                            partial + {4: "-01-01", 7: "-01", 10: ""}[len(partial)]
                        )
                    except ValueError:
                        continue
                    return partial, "Zotero journal date"
        return "", "No journal date found"
    return p["first"], p.get("date_source", "")


def reason(a, b, dates, fallback):
    x, y = dates[a][0], dates[b][0]
    match = "Check match · no clear reference section" if fallback else ""
    if not x or not y:
        return "Check dates · missing date" + ("\n" + match if match else "")
    size = min(len(x), len(y))
    if x[:size] < y[:size]:
        return "Check versions · citing paper appears earlier" + (
            "\n" + match if match else ""
        )
    if size < 10 and x[:size] == y[:size]:
        return "Check dates · overlapping date ranges"
    return match


def evidence(body, target, method):
    text = " ".join(body)
    start, _ = reference_start(text)
    if method == "Title match":
        pattern = r"\W+".join(map(re.escape, norm(target["title"]).split()))
    else:
        value = (
            target.get("doi", "")
            if method == "DOI match"
            else "arxiv:" + target.get("arxiv", "")
        )
        pattern = r"\s*".join(map(re.escape, value))
    if not pattern:
        return ""
    match = re.search(pattern, text[start:], re.I)
    if not match:
        return ""
    pos = start + match.start()
    page = 1
    offset = 0
    for part in body:
        if offset + len(part) >= pos:
            break
        page += 1
        offset += len(part) + 1
    prefix = text[max(start, pos - 200) : pos]
    ref = re.search(r"\[(\d{1,4})\]([^\[\]]*)$", prefix)
    label = f"Reference [{ref[1]}] · " if ref else ""
    tail = text[pos : pos + len(match[0]) + 140].split(" [")[0]
    ar = re.search(r"arxiv(?:\.org/abs/|:\s*)(\d{4}\.\d{4,5}(?:v\d+)?)", tail, re.I)
    return f"{label}PDF p. {page}" + (f" · arXiv {ar[1]}" if ar else "")
