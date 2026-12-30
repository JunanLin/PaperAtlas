"""Optional PMC Open Data artwork. Never follow links supplied by article XML."""

import hashlib
import json
import re
from io import BytesIO
from time import monotonic

import requests
from lxml import etree
from PIL import Image

from .visuals import canonical

IDS = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com/"
ERRORS = (ValueError, OSError, SyntaxError, Image.DecompressionBombError)


def _fetch(url, params, deadline, limit=4_000_000):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    with requests.get(
        url,
        params=params,
        stream=True,
        timeout=min(3, remaining),
        allow_redirects=False,
    ) as response:
        if response.status_code != 200:
            raise ValueError("Unavailable")
        data = bytearray()
        for chunk in response.iter_content(65536):
            if len(data) + len(chunk) > limit or monotonic() > deadline:
                raise ValueError("Artwork budget exceeded")
            data.extend(chunk)
        return bytes(data)


def _xml(data):
    return etree.fromstring(
        data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    )


def _assets(doi, inventory, deadline):
    info = json.loads(_fetch(IDS, dict(ids=doi, format="json"), deadline))
    records = info.get("records") if isinstance(info, dict) else None
    if (
        not isinstance(records, list)
        or len(records) != 1
        or not isinstance(records[0], dict)
    ):
        return {}
    pmc = records[0].get("pmcid")
    if not re.fullmatch(r"PMC[0-9]+", str(pmc)):
        return {}
    listing = _xml(_fetch(BUCKET, {"list-type": 2, "prefix": pmc + "."}, deadline))
    keys = {k.text for k in listing.findall(".//{*}Key") if k.text}
    versions = [
        m[1] for k in keys if (m := re.fullmatch(r"(" + pmc + r"\.[0-9]+)/\1\.xml", k))
    ]
    if not versions:
        return {}
    version = max(versions, key=lambda v: int(v.split(".")[1]))
    article = _xml(_fetch(BUCKET + version + "/" + version + ".xml", {}, deadline))
    if doi not in [
        (i.text or "").strip().lower()
        for i in article.findall("./front/article-meta/article-id[@pub-id-type='doi']")
    ]:
        return {}
    assets = {}
    for node in article.iter("fig", "table-wrap"):
        name = canonical(node.findtext("label"))
        graphics = node.findall(".//graphic")
        if name not in inventory or len(graphics) != 1:
            continue
        if name in assets:
            assets[name] = None
            continue
        cap = node.find("caption")
        if cap is None:
            continue
        words = re.findall(r"\w+", inventory[name]["caption"].lower())[:5]
        actual = re.findall(r"\w+", " ".join(cap.itertext()).lower())
        if len(words) < 3 or actual[: len(words)] != words:
            continue
        ref = graphics[0].get("{http://www.w3.org/1999/xlink}href", "")
        if not re.fullmatch(r"[\w.-]+", ref):
            continue
        matches = [
            key
            for key in keys
            if key.rsplit(".", 1)[-1].lower() in ("png", "jpg", "jpeg")
            and key
            in {
                version + "/" + ref,
                version + "/" + ref + ".jpg",
                version + "/" + ref + ".png",
                version + "/" + ref + ".jpeg",
            }
        ]
        if len(matches) == 1:
            assets[name] = matches[0]
    return assets


def published(doi, labels, inventory, home):
    """Fail closed to local crops for missing, ambiguous or invalid assets."""
    result = {}
    doi = (doi or "").strip().lower()
    if not re.fullmatch(r"10\.\d{4,9}/\S{1,240}", doi):
        return result
    deadline = monotonic() + 12
    try:
        assets = _assets(doi, inventory, deadline)
    except ERRORS:
        return result
    for slot, name in labels.items():
        key = assets.get(name)
        if not key:
            continue
        try:
            data = _fetch(BUCKET + key, {}, deadline, 8_000_000)
            with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as img:
                if max(img.size) < 600 or img.width * img.height > 20_000_000:
                    continue
                img.verify()
            with Image.open(BytesIO(data)) as img:
                img.load()
            path = home / "figures" / hashlib.sha256(data).hexdigest()
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                path.write_bytes(data)
            result[slot] = dict(
                path=str(path), credit=key.split("/")[0], url=BUCKET + key
            )
        except ERRORS:
            continue
    return result
