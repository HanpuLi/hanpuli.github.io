"""Deterministic publication identity for the public Poetry Voucher bundle.

A fingerprint identifies build inputs, not a promise of pixel-identical rendering
across browsers. No private files or device configuration are included.
"""
import hashlib
import json
import re

PIXEL_META = "assets/fonts/fusion-pixel-catalogue.meta.json"
PIXEL_FACE = {"zh-Hans": "zh-hans", "ja": "ja", "en": "latin", "de": "latin", "fr": "latin", "ru": "latin"}
ASCII = {chr(code) for code in range(0x20, 0x7F)}
LATIN = {chr(code) for first, last in ((0xA0, 0x17F), (0x401, 0x45F), (0x2010, 0x2026)) for code in range(first, last + 1)} | set("‹›€№")


def pixel_characters(catalogue):
    """The characters the shop prints in each pixel face; gallery.js sets the same strings in the same faces."""
    faces = {"zh-hk": set("李函璞"), "zh-hans": set("李函璞"), "ja": set(), "latin": set(LATIN)}
    for work in catalogue["works"]:
        faces["zh-hk"] |= set(work["title"] + work["poem"] + work["edition"])
        faces["zh-hans"] |= set(work["edition"])
        for locale, text in work["translations"].items():
            faces[PIXEL_FACE[locale]] |= set(text["title"] + text["body"])
    return {name: (characters | ASCII) - {"\n"} for name, characters in faces.items()}


def publication_data(root):
    app = root / "content" / "poetry-voucher-app"
    paths = [app / name for name in (
        "gallery.js", "shop.js", "order-core.js", "h10-print.js", "order-reading.js", "shop-copy.js", "i18n.js",
        "studio.css", "shop.css", "accessibility.css",
    )]
    paths.append(root / "templates" / "poetry-voucher-shop.html")
    used = "".join((app / name).read_text(encoding="utf-8") for name in ("studio.css", "gallery.js"))
    for relative in sorted(set(re.findall(r"/assets/fonts/[^\s)'\"]+", used))):
        paths.append(root / relative.lstrip("/"))
    hashes = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(set(paths))}
    fingerprint = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    data = {
        "schema": 1,
        "renderer": "pv-render-" + fingerprint[:16],
        "renderer_sha256": fingerprint,
        "catalogue_sha256": hashlib.sha256((app / "editions.json").read_bytes()).hexdigest(),
        "files": hashes,
    }
    return data


def build_publication(root, *, check=False):
    data = publication_data(root)
    content = "'use strict';\nconst PUBLICATION_BUILD = Object.freeze(" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ");\n"
    target = root / "poetry-voucher" / "publication-build.js"
    if target.exists() and target.read_text(encoding="utf-8") == content:
        return []
    if not check:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return [target]
