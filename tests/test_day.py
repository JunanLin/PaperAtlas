from atlas.map import day
from atlas.review import prompt


def test_precision():
    assert (day("2024-03-01") - day("2024-02-28")).days == 2
    assert day("2025-03").day == 15
    assert day("2025").month == 7
    assert day("") is None and day("2025-02-30") is None


def test_prompt_inspection():
    paper = dict(title="Example title")
    text = prompt(
        paper,
        ["page one", "page two"],
        {"guidance": "Compare units", "token": "not-for-model"},
    )
    assert "Compare units" in text and "not-for-model" not in text
    assert "PDF 2: page two" in text


def test_original_link():
    from atlas.discovery import paper_url

    assert (
        paper_url({"doi": "doi: 10.1234/abc", "url": "https://example.org"})
        == "https://doi.org/10.1234/abc"
    )
    assert (
        paper_url({"url": "https://example.org?a=b&x=y"})
        == "https://example.org?a=b&x=y"
    )
    assert not paper_url({"url": "file:///private"})
    assert not paper_url({"url": "javascript:alert(1)"})


def test_verified_journal_and_preprint(monkeypatch):
    from atlas import discovery

    class Response:
        def json(self):
            return {
                "message": {
                    "DOI": "10.1234/test",
                    "type": "journal-article",
                    "published-print": {"date-parts": [[2021]]},
                    "published-online": {"date-parts": [[2020, 4, 12]]},
                    "created": {"date-parts": [[2018, 1, 1]]},
                }
            }

        content = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/1911.12345v2</id><published>2019-11-12T00:00:00Z</published></entry></feed>'

    monkeypatch.setattr(discovery, "fetch", lambda url: Response())
    monkeypatch.setattr(discovery.time, "sleep", lambda _: None)
    p = dict(doi="10.1234/test", first="2019-11", arxiv="1911.12345")
    r = discovery.resolve(p)
    assert r["first"] == "2019-11-12" and r["date_url"].endswith("1911.12345v1")
    assert r["journal_date"] == "2020-04-12"
    assert r["journal_url"] == "https://api.crossref.org/works/10.1234/test"
    p.update(manual_date="2019-11")
    assert discovery.resolve(p) == p


def test_preserve_precision_and_survive_outage(monkeypatch):
    from atlas import discovery

    class Response:
        def json(self):
            return {
                "message": {
                    "DOI": "10.1234/test",
                    "published-online": {"date-parts": [[2021, 3]]},
                    "published-print": {"date-parts": [[2021, 2, 30]]},
                }
            }

    def fetch(url):
        if "openalex" in url:
            raise discovery.requests.Timeout()
        return Response()

    monkeypatch.setattr(discovery, "fetch", fetch)
    p = discovery.resolve(dict(doi="10.1234/test", first="2021"))
    assert p["first"] == "2021" and p["date_errors"] == ["OpenAlex"]


def test_crossref_display_keeps_online_and_print_separate():
    from atlas.discovery import crossref_dates, date_summary, earlier

    p = dict(title="Test", doi="10.1234/test", first="2026-01-12", date_source="Zotero")
    msg = {
        "DOI": p["doi"],
        "published-online": {"date-parts": [[2025, 12, 31]]},
        "published-print": {"date-parts": [[2026, 1, 12]]},
        "published": {"date-parts": [[2025, 12, 31]]},
        "created": {"date-parts": [[2024, 1, 1]]},
    }
    assert not crossref_dates(msg, "10.1234/other")
    dates = crossref_dates(msg, p["doi"])
    for key, date in dates.items():
        earlier(p, date, key, "https://api.crossref.org/works/10.1234/test")
    assert p["date_source"] == "published-online"
    summary = date_summary(p, dates)
    assert "Published online  ·  2025-12-31" in summary
    assert "Published in print  ·  2026-01-12" in summary
    assert "2024" not in summary
    assert "2025-12-31" in date_summary(p, {})


def test_year_lookup_title_consent_and_identity(monkeypatch):
    from atlas import discovery

    p = dict(title="A test paper", author="Kendall", first="2017")
    item = dict(
        title=p["title"],
        publication_year=2017,
        doi="https://doi.org/10.48550/arXiv.1703.04977",
        authorships=[dict(author=dict(display_name="Kendall, Alex"))],
    )
    hits = [item]

    class Response:
        def json(self):
            return dict(results=hits)

        content = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1703.04977v2</id><title>A test paper</title><author><name>Alex Kendall</name></author><author><name>Yarin Gal</name></author><published>2017-03-15T07:27:12Z</published></entry></feed>'

    calls = []
    monkeypatch.setattr(discovery, "fetch", lambda url: calls.append(url) or Response())
    monkeypatch.setattr(discovery.time, "sleep", lambda _: None)
    assert discovery.resolve(p)["first"] == "2017" and not calls
    result = discovery.resolve(p, allow_title=True)
    assert result["first"] == "2017-03-15" and result["date_url"].endswith(
        "1703.04977v1"
    )
    assert "doi" not in result
    assert (
        discovery.resolve(dict(p, author="Smith"), allow_title=True)["first"] == "2017"
    )
    hits.append(item)
    assert discovery.resolve(p, allow_title=True)["first"] == "2017"


def test_pubmed_requires_matching_doi(monkeypatch):
    from atlas import discovery

    monkeypatch.setattr(discovery.time, "sleep", lambda _: None)
    p = dict(first="2024")

    def get(url, name):
        return {
            "result": {
                "123": {
                    "pubdate": "2024 Feb 1",
                    "articleids": [dict(idtype="doi", value="10.1234/test")],
                }
            }
        }

    discovery.pubmed_dates(p, "10.1234/other", {"pmid": "123"}, get)
    assert p["first"] == "2024"
    discovery.pubmed_dates(p, "10.1234/test", {"pmid": "123"}, get)
    assert p["first"] == "2024-02-01"
    assert p["date_url"] == "https://pubmed.ncbi.nlm.nih.gov/123/"
    assert (
        discovery.resolve(dict(first="2024", date="2024-02-00"))["first"] == "2024-02"
    )


def test_digest_history(tmp_path):
    from atlas.discovery import save_digest
    from atlas.library import read

    first = dict(date="2026-01-01", items=[{"title": "A"}])
    second = dict(first, items=[{"title": "B"}])
    third = dict(second, date="2026-01-02")
    for record in [first, first, second, third]:
        save_digest(tmp_path, record)
    folder = tmp_path / "digests"
    assert len(list(folder.glob("*.json"))) == 3
    assert read(folder / "2026-01-01_earlier 001.json") == first
    assert read(folder / "2026-01-01.json") == second
    assert read(tmp_path / "digest.json") == third


def test_journal_lookup_respects_manual_date(monkeypatch):
    from atlas import discovery
    from atlas.citations import position

    class Response:
        def json(self):
            return dict(
                message={
                    "type": "journal-article",
                    "DOI": "10.1234/test",
                    "published-online": {"date-parts": [[2020, 3, 14]]},
                }
            )

    monkeypatch.setattr(discovery, "fetch", lambda url: Response())
    p = dict(first="2017", manual_date="2017", doi="10.1234/test")
    updated = discovery.journal_lookup(p)
    assert updated["first"] == "2017"
    assert position(updated, 1, ("", ""))[0] == "2020-03-14"


def test_counts_for_library(monkeypatch):
    from atlas import discovery

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [
                    {"doi": "https://doi.org/10.1234/test", "cited_by_count": 0}
                ]
            }

    monkeypatch.setattr("requests.get", lambda *args, **kwargs: Response())
    monkeypatch.setattr(discovery, "title_work", lambda p, get: dict(cited_by_count=8))
    papers = [
        dict(id="a", doi="10.1234/test"),
        dict(id="b", title="Example", author="Smith"),
    ]
    assert discovery.citation_counts(papers, print) == {"10.1234/test": 0, "paper/b": 8}
