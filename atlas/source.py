import re


def read_pages(path, p):
    text = path.read_text(encoding="utf8")
    text = re.sub(r"(?m)^\[Original page image\]\([^\n]*\)\s*$", "", text)
    text = text.replace("<!-- page -->", "")
    parts = re.split(r"(?m)^## PDF page (\d+)\s*$", text)
    numbers = list(map(int, parts[1::2]))
    if not numbers or numbers != list(range(1, p.get("page_count", len(numbers)) + 1)):
        raise ValueError(
            "Keep every ## PDF page N heading in order in the source Markdown."
        )
    return [
        (parts[0] if i == 1 else "") + f"## PDF page {i}\n\n" + body.strip()
        for i, body in enumerate(parts[2::2], 1)
    ]


def source_file(p, home, cfg, progress=lambda s: None):
    from .engines import editable_source

    return editable_source(p, home, cfg, progress)


def evidence(p, home, cfg, progress=lambda s: None):
    return read_pages(source_file(p, home, cfg, progress), p)
