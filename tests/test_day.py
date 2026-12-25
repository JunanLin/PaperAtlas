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
