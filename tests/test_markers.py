from atlas.extract import pages
from atlas.markers import citation_mentions

TARGET = dict(doi="10.1234/example", title="Example", author="Smith", year="2023")
LINKS = {"t": "DOI match"}
CATALOG = {"t": TARGET}


def test_parentheses():
    refs = " References 1. Smith. 2023. Study. 10.1234/example. 2. Jones."
    text = "Equation (1) and Fig. (1). Results (1) agree with studies (1, 2)."
    assert citation_mentions([text + refs], LINKS, CATALOG) == (
        {"t": 2},
        "Medium confidence · parenthetical",
    )
    assert citation_mentions(["Sample (1)" + refs], LINKS, CATALOG)[0] == {}


def test_author_year():
    text = "Smith et al. (2023) and (Smith, 2023) compare with (Smith, 2023b)."
    refs = " References Smith, A. (2023). 10.1234/example. "
    assert citation_mentions([text + refs], LINKS, CATALOG) == (
        {"t": 2},
        "Medium confidence · author–year",
    )
    assert (
        citation_mentions(
            [text + refs], dict(LINKS, b="Title match"), dict(CATALOG, b=TARGET)
        )[0]
        == {}
    )


def make_pdf(path):
    # A single page of genuine PDF text with baseline shifts and smaller type.
    stream = b"""BT /F 12 Tf 40 700 Td (Several studies.) Tj
    /F 8 Tf 5 Ts (1) Tj /F 12 Tf 0 Ts ( Earlier findings) Tj
    /F 8 Tf 5 Ts (1,2) Tj /F 12 Tf 0 Ts ( and sample 1.) Tj
    0 -24 Td (The power x) Tj /F 8 Tf 5 Ts (1) Tj
    /F 12 Tf 0 Ts ( and normal type) Tj /F 8 Tf (1) Tj
    0 -24 Td /F 12 Tf (References) Tj
    0 -20 Td (1. Smith. 10.1234/example.) Tj
    0 -20 Td (2. Jones.) Tj ET"""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    start = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets:
        data += b"%010d 00000 n \n" % offset
    data += b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start
    path.write_bytes(data)


def test_raised_numbers_and_cache(tmp_path):
    path = tmp_path / "paper.pdf"
    make_pdf(path)
    source = dict(path=str(path), fingerprint="test")
    body = pages(source, tmp_path)
    expected = ({"t": 2}, "Medium confidence · superscript")
    assert citation_mentions(body, LINKS, CATALOG, source, tmp_path) == expected
    path.unlink()
    assert citation_mentions(body, LINKS, CATALOG, source, tmp_path) == expected
