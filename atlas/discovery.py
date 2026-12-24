"""Only opt-in public feed downloads and bibliographic lookups. Rank locally."""

import datetime as dt
import html
import re
import time
from urllib.parse import quote

import feedparser
import requests

from .library import norm


def fetch(url):
    r = requests.get(url, timeout=(5, 18))
    r.raise_for_status()
    return r


def earlier(p, date, src):
    if re.fullmatch(r"(?:19|20)\d\d-\d\d-\d\d", date or ""):
        dt.date.fromisoformat(date)
        if not p["first"] or date < p["first"] or date.startswith(p["first"]):
            p.update(first=date, date_source=src)


def resolve(p):
    """Use linked identifiers only. Do not merge publications by fuzzy title."""
    p = p.copy()
    ar = p["arxiv"]
    doi = p["doi"]
    bio = doi if doi.lower().startswith("10.1101/") else ""
    if doi and not ar and not bio:
        data = fetch(
            "https://api.openalex.org/works/https://doi.org/"
            + quote(doi)
            + "?select=locations,publication_date"
        ).json()
        earlier(p, data.get("publication_date"), "OpenAlex")
        for loc in data.get("locations", []):
            url = (loc.get("landing_page_url") or "") + " " + (loc.get("doi") or "")
            m = re.search(
                r"arxiv(?:\.org/(?:abs|pdf)/|\.)(\d{4}\.\d{4,5})", url, re.IGNORECASE
            )
            if m:
                ar = m[1]
            m = re.search(r"10\.1101/[.\d]+", url)
            if m:
                bio = m[0]
    if ar:
        time.sleep(3.1)
        for entry in feedparser.parse(
            fetch("https://export.arxiv.org/api/query?id_list=" + ar).content
        ).entries:
            if "/abs/" + ar in entry.id:
                earlier(p, entry.published[:10], "arXiv v1 · " + ar)
                p["arxiv"] = ar
    if bio:
        for row in fetch(
            "https://api.biorxiv.org/details/biorxiv/" + quote(bio)
        ).json()["collection"]:
            earlier(p, row["date"], "bioRxiv v" + str(row["version"]) + " · " + bio)
    p["checked"] = str(dt.date.today())
    return p


def rank(items, library, cfg):
    known = {norm(p["title"]) for p in library}

    def keywords(tag):
        return [v.strip().lower() for v in cfg[tag].split(",") if v.strip()]

    bins = {"Core": [], "Adjacent": [], "Explore": []}
    for item in items:
        title = norm(item["title"])
        if title in known:
            continue
        known.add(title)
        txt = item["title"].lower() + " " + item["summary"].lower()
        for tier in bins:
            hits = [w for w in keywords(tier) if w in txt]
            if hits:
                bins[tier].append(
                    (
                        len(hits) + sum(w in title for w in hits),
                        dict(item, tier=tier, hits=hits),
                    )
                )
                break
    output = []
    for tier, n in zip(bins, (6, 4, 2)):
        output.extend(
            x
            for _, x in sorted(bins[tier], key=lambda x: -x[0])[
                : cfg.get("cap" + tier, n)
            ]
        )
    return output[: cfg.get("capMaximum", 12)]


def digest(library, cfg, progress):
    today = dt.date.today()
    items = []
    errors = []
    for cat in ("quant-ph", "cs.LG", "cs.AI", "q-bio.BM"):
        progress("Reading arXiv · " + cat)
        try:
            feed = feedparser.parse(fetch("https://rss.arxiv.org/rss/" + cat).content)
            if not feed.entries:
                raise ValueError("Empty feed")
            for x in feed.entries:
                if x.get("arxiv_announce_type", "new") not in ("new", "cross"):
                    continue
                items.append(
                    dict(
                        title=x.title,
                        summary=html.unescape(re.sub("<[^>]*>", "", x.summary)),
                        url=x.link,
                        source=cat,
                    )
                )
        except Exception as e:
            errors.append(f"{cat}: {e}")
    try:
        yesterday = today - dt.timedelta(days=1)
        for start in range(0, 1500, 30):
            progress(f"Reading bioRxiv · {start} records")
            url = f"https://api.biorxiv.org/details/biorxiv/{yesterday}/{yesterday}/{start}"
            try:
                response = fetch(url).json()
            except (requests.Timeout, requests.ConnectionError):
                time.sleep(1)
                response = fetch(url).json()
            if response["messages"][0]["status"] != "ok":
                raise ValueError(response["messages"][0]["status"])
            rows = response["collection"]
            for x in rows:
                if str(x["version"]) == "1":
                    items.append(
                        dict(
                            title=x["title"],
                            summary=x["abstract"],
                            url=bio_url(x["doi"]),
                            source="bioRxiv",
                        )
                    )
            if not rows or start + len(rows) >= int(response["messages"][0]["total"]):
                break
            time.sleep(0.35)
    except Exception as e:
        errors.append(f"Partial coverage. bioRxiv stopped at record {start}. {e}")
    if not items:
        raise ValueError("No feed entries. " + " ".join(errors))
    return dict(
        date=str(today),
        items=rank(items, library, cfg),
        errors=errors,
        total=len(items),
    )


def citation_counts(records, progress):
    import requests

    dois = [
        p["doi"].lower()
        for p in records
        if re.fullmatch(r"10\.\d{4,9}/[a-zA-Z0-9._/()-]+", p["doi"])
    ]
    counts = {}
    for start in range(0, len(dois), 30):
        progress(f"OpenAlex · {start} of {len(dois)} identifiers")
        r = requests.get(
            "https://api.openalex.org/works",
            params={
                "filter": "doi:" + "|".join(dois[start : start + 30]),
                "select": "doi,cited_by_count",
                "per_page": 30,
            },
            timeout=20,
        )
        r.raise_for_status()
        for work in r.json()["results"]:
            counts[work["doi"].lower().split("doi.org/")[-1]] = work["cited_by_count"]
    return counts


def save_date(home, p):
    """A date edit must never overwrite hand-edited decks or review notes."""
    from .library import store

    store(home / "papers" / p["id"] / "paper.json", p)


def bio_url(value):
    doi = re.sub(r"^https?://doi.org/", "", value.strip(), flags=re.I)
    if not re.fullmatch(r"10\.\d+/[\d.]+", doi):
        return value
    return f"https://www.biorxiv.org/content/{doi}v1"
