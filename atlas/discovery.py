"""Only opt-in public feed downloads and bibliographic lookups. Rank locally."""

import datetime as dt
import html
import re
import time
from urllib.parse import quote, urlsplit

import feedparser
import requests

from .library import norm


def fetch(url):
    r = requests.get(url, timeout=(5, 18))
    r.raise_for_status()
    return r


def web_url(value):
    value = (value or "").strip()
    try:
        u = urlsplit(value)
        if (
            u.scheme in ("http", "https")
            and u.hostname
            and u.username is None
            and not re.search(r"[\x00-\x20\\]", value)
        ):
            return value
    except ValueError:
        pass
    return ""


def doi_id(p):
    raw = (p.get("doi") or "").strip()
    if not raw:
        raw = (
            re.sub(r"^https?://(?:dx\.)?doi\.org/", "", p.get("url", ""), flags=re.I)
            .split("?")[0]
            .split("#")[0]
        )
    raw = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", raw, flags=re.I)
    return raw if re.fullmatch(r"10\.\d{4,9}/[^\s]+", raw) else ""


def paper_url(p):
    doi = doi_id(p)
    return (
        "https://doi.org/" + quote(doi)
        if doi
        else web_url(p.get("url")) or web_url(p.get("date_url"))
    )


def earlier(p, date, src, url=""):
    try:
        if (
            not re.fullmatch(r"(?:19|20)\d\d-\d\d-\d\d", date or "")
            or dt.date.fromisoformat(date) > dt.date.today()
        ):
            return
    except ValueError:
        return
    if (
        not p["first"]
        or date < p["first"]
        or (
            date.startswith(p["first"])
            and (date != p["first"] or not p.get("date_url"))
        )
    ):
        p.update(first=date, date_source=src, date_url=url)


DATE_LABELS = {
    "published-online": "Published online",
    "published-print": "Published in print",
    "posted": "Posted",
    "published": "Publication date",
}


def crossref_dates(msg, doi):
    dates = {}
    if (
        not isinstance(msg, dict)
        or not doi
        or msg.get("DOI", "").casefold() != doi.casefold()
    ):
        return dates
    for key in DATE_LABELS:
        parts = (msg.get(key) or {}).get("date-parts") or [[]]
        if len(parts[0]) == 3 and all(type(i) is int for i in parts[0]):
            try:
                dates[key] = dt.date(*parts[0]).isoformat()
            except ValueError:
                continue
    return dates


def read_crossref_dates(p):
    doi = doi_id(p) or p.get("matched_doi", "")
    if not doi:
        return {}
    msg = fetch("https://api.crossref.org/works/" + quote(doi)).json().get("message")
    return crossref_dates(msg, doi)


def date_summary(p, dates):
    lines = [
        p["title"],
        "",
        "Timeline date  ·  " + p["first"],
        "Source  ·  " + p["date_source"],
    ]
    if p.get("date"):
        lines.append("Zotero  ·  " + p["date"])
    lines.extend(["", "Crossref  ·  " + (doi_id(p) or p.get("matched_doi", ""))])
    for key, label in DATE_LABELS.items():
        if key in dates and not (
            key == "published"
            and dates[key]
            in [
                dates.get("published-online"),
                dates.get("published-print"),
                dates.get("posted"),
            ]
        ):
            lines.append(label + "  ·  " + dates[key])
    if not dates:
        lines.append("No additional dates available. Showing the saved record.")
    return "\n".join(lines)


def matches_title(p, title, author):
    surname = norm(p.get("author", ""))
    return bool(
        surname
        and norm(title or "") == norm(p["title"])
        and (" " + norm((author or "").split(",")[0])).endswith(" " + surname)
    )


def title_work(p, get):
    query = quote(norm(p["title"]), safe="")
    data = get(
        "https://api.openalex.org/works?filter=title.search:"
        + query
        + "&per_page=25&select=title,doi,publication_year,authorships,locations,ids,cited_by_count",
        "OpenAlex",
    )
    matches = []
    for item in data.get("results") or []:
        authors = item.get("authorships") or []
        if not authors or not matches_title(
            p, item.get("title"), (authors[0].get("author") or {}).get("display_name")
        ):
            continue
        if (
            p.get("first")
            and abs((item.get("publication_year") or 0) - int(p["first"][:4])) > 2
        ):
            continue
        matches.append(item)
    if (
        len(matches) == 1
        and not (data.get("meta") or {}).get("next_cursor")
        and (data.get("meta") or {}).get("count", 0) <= 25
    ):
        return matches[0]
    return {}


def pubmed_dates(p, doi, ids, get):
    pmid = (ids.get("pmid") or "").rstrip("/").split("/")[-1]
    if not pmid.isdigit():
        return
    url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id="
        + pmid
    )
    time.sleep(0.35)
    record = get(url, "PubMed").get("result", {}).get(pmid, {})
    if not any(
        i.get("idtype") == "doi" and i.get("value", "").lower() == doi.lower()
        for i in record.get("articleids", [])
    ):
        return
    for key in ("epubdate", "pubdate"):
        try:
            day = dt.datetime.strptime(record.get(key, ""), "%Y %b %d").date()
        except (TypeError, ValueError):
            continue
        earlier(
            p,
            day.isoformat(),
            "PubMed · " + key,
            "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/",
        )


def resolve(p, *, allow_title=False):
    """Title search requires a separate user action. Never replace the Zotero DOI."""
    p = p.copy()
    if p.get("manual_date"):
        return p
    doi = doi_id(p)
    ar = p.get("arxiv", "")
    bio = doi if doi.lower().startswith("10.1101/") else ""
    errors = []

    def get(url, service, xml=False):
        try:
            r = fetch(url)
            return feedparser.parse(r.content).entries if xml else r.json()
        except (requests.RequestException, ValueError):
            errors.append(service)
            return [] if xml else {}

    if len(p["first"]) == 4 and re.fullmatch(
        p["first"] + r"-(0[1-9]|1[0-2])(?:-00)?", p.get("date", "")
    ):
        p.update(first=p["date"][:7], date_source="Zotero")
    by_title = bool(
        allow_title and not doi and not ar and p.get("title") and p.get("author")
    )
    work = title_work(p, get) if by_title else {}
    if work:
        doi = doi_id({"doi": work.get("doi") or ""})
        bio = doi if doi.startswith("10.1101/") else ""
        for loc in work.get("locations") or []:
            match = re.search(
                r"arxiv\.org/abs/(\d{4}\.\d{4,5})",
                loc.get("landing_page_url") or "",
                re.I,
            )
            if match:
                ar = match[1]
                break
    if doi and not doi.lower().startswith("10.48550/arxiv."):
        cross = "https://api.crossref.org/works/" + quote(doi)
        msg = get(cross, "Crossref").get("message", {})
        if isinstance(msg, dict) and msg.get("DOI", "").casefold() == doi.casefold():
            journal = {"first": ""}
            p["crossref_dates"] = crossref_dates(msg, doi)
            for key, date in p["crossref_dates"].items():
                earlier(p, date, "Crossref · " + key, cross)
                if msg.get("type") == "journal-article" and key != "posted":
                    earlier(journal, date, key, cross)
            if journal["first"]:
                p.update(journal_date=journal["first"], journal_url=cross)
        if not bio and (not ar or work):
            data = work or get(
                "https://api.openalex.org/works/https://doi.org/"
                + quote(doi)
                + "?select=locations,ids",
                "OpenAlex",
            )
            if len(p["first"]) < 10:
                pubmed_dates(p, doi, data.get("ids") or {}, get)
            for loc in data.get("locations") or []:
                url = (loc.get("landing_page_url") or "") + " " + (loc.get("doi") or "")
                match = re.search(
                    r"arxiv(?:\.org/(?:abs|pdf)/|\.)(\d{4}\.\d{4,5})", url, re.I
                )
                if match:
                    ar = match[1]
                match = re.search(r"10\.1101/[.\d]+", url)
                if match:
                    bio = match[0]
    if doi.lower().startswith("10.48550/arxiv."):
        ar = doi.split(".", 2)[-1]
    if re.fullmatch(r"\d{4}\.\d{4,5}", ar):
        time.sleep(3.1)
        for entry in get(
            "https://export.arxiv.org/api/query?id_list=" + ar, "arXiv", True
        ):
            if by_title and not matches_title(
                p, entry.get("title"), (entry.get("authors") or [{}])[0].get("name")
            ):
                continue
            if re.fullmatch(
                r"https?://arxiv\.org/abs/" + re.escape(ar) + r"(?:v\d+)?",
                entry.get("id", ""),
            ):
                earlier(
                    p,
                    entry.get("published", "")[:10],
                    "arXiv v1 · " + ar,
                    "https://arxiv.org/abs/" + ar + "v1",
                )
                p["arxiv"] = ar
    if bio:
        data = get("https://api.biorxiv.org/details/biorxiv/" + quote(bio), "bioRxiv")
        for row in data.get("collection") or []:
            version = str(row.get("version", ""))
            if row.get("doi", "").lower() == bio.lower() and version.isdigit():
                earlier(
                    p,
                    row.get("date"),
                    "bioRxiv v" + version + " · " + bio,
                    "https://www.biorxiv.org/content/" + quote(bio) + "v" + version,
                )
    if by_title and work and p.get("date_url"):
        p["matched_doi"] = doi
    p.update(checked=str(dt.date.today()), date_errors=errors)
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


class FeedUnavailable(Exception):
    """No usable papers. Leave the saved digest alone."""


def feed_error(error):
    if isinstance(error, requests.Timeout):
        return "request timed out"
    if isinstance(error, requests.ConnectionError):
        if "Failed to resolve" in str(error) or "NameResolutionError" in str(error):
            return "DNS lookup failed"
        return "connection failed"
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return f"HTTP {error.response.status_code}"
    return "no readable entries"


class DigestSchedule:
    def __init__(self):
        self.day = None
        self.attempts = 0
        self.retry_at = None

    def due(self, now, saved):
        if self.day == now.date() and self.retry_at:
            return now >= self.retry_at
        return saved.get("date") != now.date().isoformat() or bool(saved.get("retry"))

    def record(self, now, incomplete):
        if not incomplete or self.day != now.date():
            self.attempts = 0
        self.day = now.date()
        self.retry_at = None
        if incomplete:
            minutes = (2, 5, 15, 60)[min(self.attempts, 3)]
            self.attempts += 1
            self.retry_at = now + dt.timedelta(minutes=minutes)


def feed_authors(entry, bio=False):
    if bio:
        return [a.strip() for a in entry.get("authors", "").split(";") if a.strip()]
    names = [a.get("name", "").strip() for a in entry.get("authors", [])]
    if len(names) > 1:
        return [n for n in names if n]
    # arXiv RSS packs multiple names into a single dc:creator.
    raw = html.unescape(next(iter(names), "") or entry.get("author", ""))
    return [
        n.strip() for n in re.split(r",\s+(?!Jr\.|Sr\.|II\b|III\b)", raw) if n.strip()
    ]


def digest(library, cfg, progress):
    today = dt.date.today()
    items = []
    errors = []
    retry = False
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
                        authors=feed_authors(x),
                        summary=html.unescape(re.sub("<[^>]*>", "", x.summary)),
                        url=x.link,
                        source=cat,
                    )
                )
        except Exception as e:
            retry = retry or isinstance(e, requests.RequestException)
            errors.append(f"{cat}: {feed_error(e)}")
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
                            authors=feed_authors(x, bio=True),
                            summary=x["abstract"],
                            url=bio_url(x["doi"]),
                            source="bioRxiv",
                        )
                    )
            if not rows or start + len(rows) >= int(response["messages"][0]["total"]):
                break
            time.sleep(0.35)
    except Exception as e:
        retry = retry or isinstance(e, requests.RequestException)
        errors.append(f"bioRxiv stopped at record {start}: {feed_error(e)}")
    if not items:
        if retry:
            reason = (
                "DNS lookup failed"
                if any("DNS lookup failed" in e for e in errors)
                else "Feed request failed"
            )
            raise FeedUnavailable(reason + ". Check your connection or VPN.")
        raise FeedUnavailable("No readable feed entries were available.")

    return dict(
        date=str(today),
        items=rank(items, library, cfg),
        retry=retry,
        errors=errors,
        total=len(items),
    )


def citation_counts(records, progress):
    import requests

    keys = {count_key(p): p for p in records}
    dois = [key for key in keys if re.fullmatch(r"10\.\d{4,9}/[a-zA-Z0-9._/()-]+", key)]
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
            key = doi_id(work).lower()
            if key in keys and type(work.get("cited_by_count")) is int:
                counts[key] = work["cited_by_count"]
    missing = [
        (key, p)
        for key, p in keys.items()
        if key not in counts and p.get("title") and p.get("author")
    ]
    for i, (key, p) in enumerate(missing, 1):
        progress(f"OpenAlex · matching title {i} of {len(missing)}")
        try:
            work = title_work(p, lambda url, _: fetch(url).json())
        except (requests.RequestException, ValueError):
            if not counts:
                raise
            break
        if work and type(work.get("cited_by_count")) is int:
            counts[key] = work["cited_by_count"]
    return counts


def digest_history(home):
    """Map profile-relative archive names to labels, newest first."""
    from .library import read

    current = read(home / "digest.json", {}).get("date")
    history = {"digest.json": "Latest · " + current} if current else {}
    for path in sorted((home / "digests").glob("*.json"), reverse=True):
        if path.stem == current or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}(_earlier \d+)?", path.stem
        ):
            continue
        day, _, suffix = path.stem.partition("_earlier ")
        history[str(path.relative_to(home))] = day + (
            f" · Earlier list {int(suffix)}" if suffix else ""
        )
    return history


def save_digest(home, data):
    """Preserve the previous same-day selection when a refresh changes it."""
    from .library import read, store

    folder = home / "digests"
    path = folder / (data["date"] + ".json")
    old = read(path)
    if old and old["items"] != data["items"]:
        n = 1
        while (archive := folder / f"{data['date']}_earlier {n:03}.json").exists():
            n += 1
        store(archive, old)
    store(path, data)
    store(home / "digest.json", data)


def save_date(home, p):
    """A date edit must never overwrite hand-edited decks or review notes."""
    from .library import store

    store(home / "papers" / p["id"] / "paper.json", p)


def bio_url(value):
    doi = re.sub(r"^https?://doi.org/", "", value.strip(), flags=re.I)
    if not re.fullmatch(r"10\.\d+/[\d.]+", doi):
        return value
    return f"https://www.biorxiv.org/content/{doi}v1"


def count_key(p):
    doi = (
        doi_id(p)
        or p.get("matched_doi")
        or ("10.48550/arXiv." + p["arxiv"] if p.get("arxiv") else "")
    )
    return doi.lower() or "paper/" + p["id"]


def journal_lookup(p, allow_title=False):
    """Find a journal record without changing first-appearance metadata."""
    result = p.copy()
    errors = []

    def get(url, name):
        try:
            return fetch(url).json()
        except (ValueError, requests.RequestException):
            errors.append(name)
            return {}

    doi = doi_id(p) or p.get("matched_doi", "")
    if (
        allow_title
        and (not doi or doi.lower().startswith(("10.48550/arxiv.", "10.1101/")))
        and p.get("author")
        and p.get("title")
    ):
        work = title_work(p, get) or {}
        doi = doi_id(work) or doi
    if doi and not doi.lower().startswith("10.48550/arxiv."):
        url = "https://api.crossref.org/works/" + quote(doi)
        msg = get(url, "Crossref").get("message", {})
        dates = crossref_dates(msg, doi)
        if dates and msg.get("type") == "journal-article":
            valid = [
                v
                for k, v in dates.items()
                if k != "posted" and v <= dt.date.today().isoformat()
            ]
            if valid:
                result.update(journal_date=min(valid), journal_url=url)
    result["journal_errors"] = errors
    return result
