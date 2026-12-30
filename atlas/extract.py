"""Offline metadata, topic classification and local citation matching."""

import re
import unicodedata

import pypdfium2 as pdf

from .library import norm, read, store


def clean(s):
    s = unicodedata.normalize("NFKC", s)
    return " ".join(
        re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", s).replace("\x00", "").split()
    )


def pages(p, home):
    cache = home / "text" / (p["fingerprint"] + ".json")
    if cache.exists():
        return [re.sub(r"[\x00-\x1f]", "", t) for t in read(cache)]
    result = []
    with pdf.PdfDocument(p["path"]) as doc:
        for page in doc:
            text = page.get_textpage()
            result.append(re.sub(r"[\x00-\x1f]", "", clean(text.get_text_bounded())))
            text.close()
            page.close()
    store(cache, result)
    return result


TOPICS = {
    "Quantum computing for chemistry": r"electronic structure|quantum chemistry|molecular hamiltonian|molecular ground|molecular energ|fermion|electronic schr|hartree.fock|coupled.cluster|chemical accuracy|active.space|molecular system|variational quantum eigensolver|\bvqe\b",
    "Quantum computing": r"quantum|qubit|ising model|hamiltonian simulation",
    "Protein modeling": r"protein|amino acid|antibody|peptide|alphafold|enzyme|mutational",
    "Machine learning": r"learning|neural|generative model|transformer|diffusion model|\bllm|language model|deep network|representation model",
    "Molecular modeling": r"drug discovery|molecular dynamics|molecule|molecular docking|ligand|small.molecule",
}


def classify(p):
    text = (p["title"] + " " + p["abstract"]).lower()
    topics = [k for k, v in TOPICS.items() if re.search(v, text)]
    chem, quantum = list(TOPICS)[:2]
    if chem in topics and quantum not in topics:
        topics.remove(chem)
    if "QChem" in p["collections"] and chem not in topics:
        topics.insert(0, chem)
    return topics or ["Other"]


def set_family(p, family):
    if family:
        p.update(manual_family=family, topics=[family])
    else:
        p.pop("manual_family", None)
        p["topics"] = classify(p)


FIELDS = (
    "Contribution",
    "Methods",
    "Data or systems",
    "Findings",
    "Limitations",
    "Comparisons",
)


def reviewed(p):
    return p.get("mode") not in ("Source excerpts", "Unreviewed") and bool(
        p.get("fields")
    )


def review_fields(p):
    fields = p["fields"].copy()
    if "Approach" in fields:
        fields.setdefault("Methods", fields["Approach"])
    return fields


def draft(p, body):
    abstract = p["abstract"]
    if not abstract and body:
        a = re.split(r"\bAbstract\b[. —:-]*", body[0], flags=re.IGNORECASE)
        if len(a) > 1:
            abstract = re.split(r"\bIntroduction\b", a[1])[0][:2400]
    p["abstract"] = clean(abstract)
    p["topics"] = classify(p)
    p.update(fields={}, mode="Unreviewed", page_count=len(body))
    return p


def identifiers(p, body):
    text = " ".join([p["doi"], p["url"], p["extra"], body[0][:4000] if body else ""])
    ar = re.search(
        r"arxiv(?:\.org/(?:abs|pdf)/|[.: ]+)\s*(\d{4}\.\d{4,5})", text, re.IGNORECASE
    )
    p["arxiv"] = ar[1] if ar else ""
    p["first"] = (
        p["date"]
        if re.match(r"(19|20)\d\d-\d\d-\d\d$", p["date"]) and "00" not in p["date"][5:]
        else p["year"]
    )
    if re.fullmatch(r"(?:19|20)\d\d-(?:0[1-9]|1[0-2])(?:-00)?", p["date"]):
        p["first"] = p["date"][:7]
    p["date_source"] = "Zotero or filename"
    if ar:
        code = ar[1]
        date = ("19" if code[:2] >= "91" else "20") + code[:2] + "-" + code[2:4]
        if not p["first"] or date < p["first"][:7] or p["first"] == date[:4]:
            p.update(first=date, date_source="arXiv ID month")
    return p


def reference_start(raw):
    headings = list(
        re.finditer(r"\b(?:references|bibliography|literature cited)\b", raw, re.I)
    )
    if headings and (
        len(raw) - headings[-1].end() > 500
        or re.match(
            r"[ .:]*(?:\[\s*\d{1,4}\s*\]|\(\d{1,4}\)|\d{1,4}\.\s|[A-Z][\w-]+,\s.{0,80}?\b(?:19|20)\d\d\b)",
            raw[headings[-1].end() :],
        )
    ):
        return headings[-1].end(), False
    return len(raw) // 2, True


def references(p, body, library):
    raw = " ".join(body)
    start, _ = reference_start(raw)
    refs = raw[start:]
    flat = norm(refs)
    compact = re.sub(r"\s", "", refs.lower())
    links = {}
    for q in library:
        if q["id"] == p["id"]:
            continue
        if method := match_reference(q, flat, compact):
            links[q["id"]] = method
    return links


def match_reference(q, flat, compact):
    if q.get("arxiv") and "arxiv:" + q["arxiv"] in compact:
        return "arXiv match"
    if q["doi"] and re.search(re.escape(q["doi"].lower()) + r"(?![\w/])", compact):
        return "DOI match"
    title = norm(q["title"])
    if len(title) > 34 and title in flat:
        return "Title match"
    return ""


def review_signal(p, body=()):
    """Describe article type independently of the user's slide review status."""
    title = norm(p["title"])
    if re.search(r"\b(?:protocol|peer review|code review|book review)\b", title):
        return ""
    if body and re.match(
        r"^(?:open access )?(?:review article|article type review|systematic review)\b",
        norm(body[0][:160]),
    ):
        return "First-page review label"
    if re.search(
        r"\b(?:systematic|scoping|literature|narrative|comprehensive|critical|mini|umbrella|integrative) review\b"
        r"|\bmeta analysis\b|\ba (?:comprehensive |systematic )?(?:review|survey)\b"
        r"|^(?:review|survey) (?:of|on)\b|\breview$",
        title,
    ):
        return "Review or survey title"
    if re.search(
        r"\bthis (?:systematic |scoping |literature )?(?:review|survey paper)\b"
        r"|\bwe (?:systematically )?(?:review|survey) (?:the |recent |existing |current |prior )"
        r"|\bwe (?:present|provide|conducted|performed) a (?:systematic |comprehensive |scoping )?(?:review|survey|meta analysis)\b",
        norm(p.get("abstract", "")),
    ):
        return "Review or survey abstract"
    return ""
