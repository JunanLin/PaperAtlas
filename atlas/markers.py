"""Infer one citation style per PDF. Keep uncertain matches unweighted."""

import re
from collections import Counter
from ctypes import c_double

import pypdfium2 as pdf
import pypdfium2.raw as raw

from .extract import match_reference, reference_start
from .library import norm, read, store

GROUP = r"([0-9]{1,4}(?:\s*[,;–—−-]\s*[0-9]{1,4})*)"
HEADINGS = re.compile(r"\b(?:references|bibliography|literature cited)\b", re.I)
LABELS = (
    r"\[\s*(\d{1,4})\s*\]",
    r"\((\d{1,4})\)",
    r"(?<!\S)(?!(?:19|20)\d\d\.)(\d{1,4})\.(?=\s+[^\W\d_])",
)


def group_labels(group, valid):
    labels = set()
    for part in re.split("[,;]", group):
        span = re.split("[-–—−]", part)
        first, last = int(span[0]), int(span[-1])
        if len(span) > 2 or not first <= last <= first + 500:
            return set()
        labels.update(range(first, last + 1))
    return labels if labels <= valid else set()


def numbered_entries(refs):
    for pattern in LABELS:
        if not re.match(pattern, refs):
            continue
        labels = list(re.finditer(pattern, refs))
        numbers = [int(m[1]) for m in labels]
        if not numbers[0] or any(b != a + 1 for a, b in zip(numbers, numbers[1:])):
            return {}
        entries = {}
        for i, label in enumerate(labels):
            end = labels[i + 1].start() if i + 1 < len(labels) else len(refs)
            entry = refs[label.end() : end]
            entries[numbers[i]] = (norm(entry), re.sub(r"\s", "", entry.lower()))
        return entries
    return {}


def glyph(page, offset):
    index = raw.FPDFText_GetCharIndexFromTextIndex(page, offset)
    x, y = c_double(), c_double()
    if index < 0 or not raw.FPDFText_GetCharOrigin(page, index, x, y):
        return 0, 0, 0
    return x.value, y.value, raw.FPDFText_GetFontSize(page, index)


# Require prose before the number. Skip common units, powers and chemical symbols.
RAISED = re.compile(r"\b([A-Za-z]{3,})([.,;:]?)\s*" + GROUP + r"(?!\w)")


def raised_groups(page, last_page):
    text = page.get_text_range()
    if last_page:
        headings = list(HEADINGS.finditer(text))
        if not headings:
            return
        text = text[: headings[-1].start()]
    for match in RAISED.finditer(text):
        if match[1].isupper() or match[1].lower() in {
            "mol",
            "min",
            "sec",
            "fig",
            "eqs",
            "ref",
        }:
            continue
        x, y, size = glyph(page, match.end(2) - 1)
        if not size:
            continue
        for offset in range(match.start(3), match.end(3)):
            if not text[offset].isdigit():
                continue
            dx, dy, small = glyph(page, offset)
            if not (
                0.4 * size <= small <= 0.9 * size
                and 0.15 * size <= dy - y <= 0.85 * size
                and 0 <= dx - x <= (2 + offset - match.start(3)) * size
            ):
                break
        else:
            yield match[3]


def superscripts(source, home, body, start, valid):
    if not source or not source.get("path") or not home:
        return Counter()
    cache = home / "markers" / (source["fingerprint"] + ".json")
    saved = read(cache)
    if saved is not None:
        return Counter({int(k): v for k, v in saved.items()})
    counts = Counter()
    remaining = start
    try:
        with pdf.PdfDocument(source["path"]) as doc:
            for i, part in enumerate(body):
                last = remaining <= len(part)
                if RAISED.search(part[:remaining]):
                    page = doc[i]
                    text = page.get_textpage()
                    try:
                        for group in raised_groups(text, last):
                            counts.update(group_labels(group, valid))
                    finally:
                        text.close()
                        page.close()
                if last:
                    break
                remaining -= len(part) + 1
    except (pdf.PdfiumError, OSError, IndexError, ValueError):
        # A failed optional layout check must not drop the bibliography link.
        return Counter()
    store(cache, counts)
    return counts


def numeric_counts(text, valid, source, home, body, start):
    counts = Counter()
    for m in re.finditer(r"(?<!\w)\[\s*" + GROUP + r"\s*\]", text):
        counts.update(group_labels(m[1], valid))
    if counts:
        return counts, "High confidence · bracketed"
    for m in re.finditer(r"(?<!\w)\(\s*" + GROUP + r"\s*\)", text):
        prefix = text[max(0, m.start() - 35) : m.start()]
        if not re.search(r"[a-zA-Z]{3,}[.,]?\s*$", prefix) or re.search(
            r"\b(?:eqs?|equations?|figs?|figures?|tables?|sections?|steps?|cases?|theorems?|lemmas?)\.?\s*$",
            prefix,
            re.I,
        ):
            continue
        counts.update(group_labels(m[1], valid))
    if len(counts) >= 2:
        return counts, "Medium confidence · parenthetical"
    counts = superscripts(source, home, body, start, valid)
    if counts.total() >= 2:
        return counts, "Medium confidence · superscript"
    return {}, ""


def author_year(text, refs, links, catalog):
    pairs = {
        key: (catalog[key].get("author", "").lower(), catalog[key].get("year", ""))
        for key in links
    }
    frequency = Counter(pairs.values())
    result = {}
    for key, (name, year) in pairs.items():
        if not name or not year or frequency[name, year] != 1:
            continue
        author = r"\b" + re.escape(name) + r"\b"
        date = re.escape(year) + r"\b"
        if not re.search(author + r".{0,160}?" + date, refs, re.I):
            continue
        cited = author + r"(?:\s+et\s+al\.?)?"
        pattern = rf"(?:[(;]\s*{cited},?\s+{date}(?=\s*[;)])|{cited}\s*\({date}\))"
        count = len(re.findall(pattern, text, re.I))
        if count:
            result[key] = count
    return result, "Medium confidence · author–year"


def citation_mentions(body, links, catalog, source=None, home=None):
    if not links:
        return {}, ""
    text = " ".join(body)
    start, fallback = reference_start(text)
    if fallback:
        return {}, ""
    refs = text[start:].lstrip(" .:")
    entries = numbered_entries(refs)
    if not entries:
        if any(re.match(pattern, refs) for pattern in LABELS):
            return {}, ""
        return author_year(text[:start], refs, links, catalog)
    counts, method = numeric_counts(
        text[:start], entries.keys(), source, home, body, start
    )
    result = {}
    for key, match in links.items():
        numbers = [
            n
            for n, entry in entries.items()
            if match_reference(catalog[key], *entry) == match
        ]
        if len(numbers) == 1 and counts.get(numbers[0]):
            result[key] = counts[numbers[0]]
    return result, method
