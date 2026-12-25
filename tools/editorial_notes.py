"""Render the two editorial essays and their explicit, shared references.

No markup is accepted from copy. [[reference-id]] is the only inline notation;
unknown references fail the build. Tariff figures come from the public renderer,
not a second set of editable prices in a template.
"""
from __future__ import annotations

import html

import zi_layout as ZI
import json
import re
import unicodedata
from pathlib import Path

from voucher_publication import publication_data

ROOT = Path(__file__).resolve().parents[1]
IMPLEMENTATION_SOURCE_URL = "https://github.com/HanpuLi/hanpuli.github.io/tree/main/content/poetry-voucher-app/"
IMPLEMENTATION_MANIFEST_URL = "/poetry-voucher/publication-build.js"
REFERENCES = json.loads((ROOT / "content/editorial-references.json").read_text(encoding="utf-8"))
CITATION = re.compile(r"\[\[([a-z][a-z-]*)\]\]")


def reference_ids(sections: list[dict]) -> list[str]:
    used: list[str] = []
    for section in sections:
        for paragraph in section["body"]:
            for key in CITATION.findall(paragraph):
                if key not in REFERENCES:
                    raise ValueError(f"Unknown editorial reference: {key}")
                if key not in used:
                    used.append(key)
    return used


def paragraph_html(text: str, used: list[str], label: str) -> str:
    parts: list[str] = []
    end = 0
    for match in CITATION.finditer(text):
        key = match.group(1)
        number = used.index(key) + 1
        parts.append(html.escape(text[end:match.start()]))
        parts.append(
            f'<sup class="editorial-citation"><a href="#ref-{key}" '
            f'aria-label="{html.escape(label, quote=True)} {number}: '
            f'{html.escape(REFERENCES[key]["author"], quote=True)}">[{number}]</a></sup>'
        )
        end = match.end()
    parts.append(html.escape(text[end:]))
    return "".join(parts)


def tariff_values() -> dict[str, int | str]:
    source = (ROOT / "content/poetry-voucher-app/gallery.js").read_text(encoding="utf-8")
    match = re.search(r"const TARIFF=Object\.freeze\(\{(.*?)\}\);", source, re.S)
    if not match:
        raise ValueError("The public tariff declaration could not be read")
    body = match.group(1)
    required = ["base", "character", "line", "stanza", "roundUnit", "roundEnding", "addOn"]
    values: dict[str, int | str] = {}
    for key in required:
        field = re.search(rf"\b{key}:([0-9]+)\b", body)
        if not field:
            raise ValueError(f"Missing numeric public tariff field: {key}")
        values[key] = int(field.group(1))
    version = re.search(r"\bversion:'([^']+)'", body)
    if not version:
        raise ValueError("Missing public tariff version")
    values["version"] = version.group(1)
    return values


def money(pence: int) -> str:
    return f"£{pence // 100}.{pence % 100:02d}"


def quote(text: str) -> dict[str, int]:
    """What the shop asks for one source text, and the count behind it: the tariff of gallery.js, read there."""
    tariff = tariff_values()
    characters = lines = stanzas = 0
    inside = False
    for line in unicodedata.normalize("NFC", text).split("\n"):
        characters += sum(unicodedata.category(mark)[0] in "LN" for mark in line)
        if line.strip():
            lines += 1
            stanzas += not inside
        inside = bool(line.strip())
    total = (tariff["base"] + characters * tariff["character"] + lines * tariff["line"] + stanzas * tariff["stanza"])
    unit, ending = tariff["roundUnit"], tariff["roundEnding"]
    return {"characters": characters, "lines": lines, "stanzas": stanzas, "total": total,
            "price": -((ending - total) // unit) * unit + ending}


def draft_quotes(library, locale_id: str) -> list[dict]:
    """The two drafts of The Roof Splits Open: title, label, first stanzas in the reader's language, and what each costs."""
    drafts = []
    for ident in library.works["roof-splits"]["versions"]:
        parts = library.versions[ident]["parts"]
        drafts.append({"title": library.title("roof-splits", locale_id), "label": library.name(ident, locale_id),
                       "opening": library.edition(parts[0], locale_id)["body"].split("\n\n")[:3],
                       **quote(library.offered_edition(parts, "zh")["body"])})
    return drafts


def tariff_html(copy: dict) -> str:
    extra = money(int(tariff_values()["addOn"]))
    return ('<p class="pv-rule">' + html.escape(copy["tariff_note"]) + " " + html.escape(copy["tariff_extras"].replace("{extra}", extra)) + "</p>")


COLON = {"zh": "：", "zh-hans": "：", "ja": "：", "fr": "\u202f: "}


def drafts_html(copy: dict, library, locale_id: str) -> str:
    """The formula in the open: each draft's first stanzas, its count, and the price the count comes to."""
    tariff = tariff_values()
    drafts = []
    for draft in draft_quotes(library, locale_id):
        lines = "".join("<p>" + "<br>".join(html.escape(line) for line in stanza.split("\n")) + "</p>"
                        for stanza in draft["opening"])
        rows = [(copy["count_" + part].replace("{n}", str(draft[part])), copy["count_unit"].replace("{n}", str(tariff[unit])),
                 draft[part] * tariff[unit]) for part, unit in (("characters", "character"), ("lines", "line"), ("stanzas", "stanza"))]
        rows += [(copy["tariff_base"], "", tariff["base"]), (copy["count_total"], "", draft["total"])]
        drafts.append(f'<section><h3>{ZI.poem_draft(html.escape(draft["title"]), html.escape(draft["label"]), locale_id)}</h3>'
                      f'<div class="pv-draft-lines">{lines}</div><dl class="pv-count">'
                      + "".join(f"<div><dt>{html.escape(label)}</dt><dd>{html.escape(unit)}</dd><dd>{money(amount)}</dd></div>" for label, unit, amount in rows)
                      + f'</dl><p class="pv-price"><span class="visually-hidden">{html.escape(copy["tariff_price"])}{COLON.get(locale_id, ": ")}</span>{money(draft["price"])}</p></section>')
    return '<div class="pv-drafts">' + "".join(drafts) + "</div>"


def paper_values() -> dict[str, int]:
    source = (ROOT / "content/poetry-voucher-app/gallery.js").read_text(encoding="utf-8")
    match = re.search(r"const PAPER_CONFIG=Object\.freeze\(\{(.*?)\}\);", source, re.S)
    if not match:
        raise ValueError("The public paper declaration could not be read")
    values: dict[str, int] = {}
    for key in ("paperMm", "printableDots", "dotsPerMm"):
        field = re.search(rf"\b{key}:([0-9]+)\b", match.group(1))
        if not field:
            raise ValueError(f"Missing numeric public paper field: {key}")
        values[key] = int(field.group(1))
    if values["printableDots"] > values["paperMm"] * values["dotsPerMm"]:
        raise ValueError("The printable image is wider than the declared paper")
    if "/BitsPerComponent 1" not in source:
        raise ValueError("The public PDF is no longer one-bit")
    return values


def implementation_html(copy: dict) -> str:
    build = publication_data(ROOT)
    paper = paper_values()
    steps = (
        ("catalogue", "catalogue_note"),
        ("configure", "configure_note"),
        ("freeze", "freeze_note"),
        ("render", "render_note"),
        ("keep", "keep_note"),
        ("print", "print_note"),
    )
    items = "".join(
        '<li><span class="pv-implementation-no">' + str(number) + '</span><div><strong>'
        + html.escape(copy[f"implementation_{label}"]) + '</strong><span>'
        + html.escape(copy[f"implementation_{note}"]) + '</span></div></li>'
        for number, (label, note) in enumerate(steps, 1)
    )
    spec = f'{paper["paperMm"]} mm · {paper["printableDots"]} dots · 1 bit'
    return (
        '<figure class="pv-implementation"><figcaption>'
        + html.escape(copy["implementation_flow_label"]) + '</figcaption>'
        '<ol>' + items + '</ol></figure>'
        '<dl class="pv-implementation-meta"><div><dt>'
        + html.escape(copy["implementation_build_label"]) + '</dt><dd><code>'
        + html.escape(build["renderer"]) + '</code></dd></div><div><dt>'
        + html.escape(copy["implementation_paper_label"]) + '</dt><dd>'
        + html.escape(spec) + '</dd></div></dl>'
        '<nav class="pv-implementation-links" aria-label="'
        + html.escape(copy["implementation_links_label"], quote=True) + '">'
        '<a href="' + html.escape(IMPLEMENTATION_SOURCE_URL, quote=True) + '">'
        + html.escape(copy["implementation_source"]) + '</a>'
        '<a href="' + html.escape(IMPLEMENTATION_MANIFEST_URL, quote=True) + '">'
        + html.escape(copy["implementation_manifest"]) + '</a></nav>'
    )


def sections_html(sections: list[dict], copy: dict, library=None, locale_id: str = "en") -> str:
    used = reference_ids(sections)
    blocks: list[str] = []
    for section in sections:
        sid = html.escape(section["id"], quote=True)
        body = "\n".join('<p>' + paragraph_html(p, used, copy["references_title"]) + '</p>'
                         for p in section["body"])
        if section.get("subhead"):
            body = f'<h3>{html.escape(section["subhead"])}</h3>\n' + body
        feature_kind, below = section.get("feature"), ""
        if feature_kind == "tariff":
            feature, below = tariff_html(copy), drafts_html(copy, library, locale_id)
        elif feature_kind == "implementation":
            feature = implementation_html(copy)
        else:
            feature = ""
        facts = section.get("facts", [])
        if facts:
            feature += '<dl class="about-facts">' + ''.join(
                '<div><dt>' + html.escape(f["label"]) + '</dt><dd>' + html.escape(f["value"]) + '</dd></div>'
                for f in facts) + '</dl>'
        blocks.append(
            f'<section class="about-section editorial-section z-asec" id="{sid}" aria-labelledby="heading-{sid}">'
            + ZI.numbered_head(section["number"], f"heading-{section['id']}", html.escape(section["title"]),
                               html.escape(section["dek"]), locale_id)
            + f'<div class="about-section-copy z-abody">{body}{feature}</div>{below}</section>'
        )
    return "\n".join(blocks)


def references_html(sections: list[dict], copy: dict, locale_id: str = "en") -> str:
    """The numbered sources. ``{sections}`` in the introduction becomes links to the sections that cite them."""
    used = reference_ids(sections)
    if not used:
        return ""
    cited = ("、" if locale_id in {"zh", "zh-hans", "ja"} else ", ").join(
        f'<a href="#{html.escape(s["id"], quote=True)}" '
        f'aria-label="{ZI.numeral(s["number"])} · {html.escape(s["title"], quote=True)}">'
        f'<span lang="{ZI.han_lang(locale_id)}">{ZI.numeral(s["number"])}</span></a>'
        for s in sections if reference_ids([s]))
    entries = []
    for key in used:
        item = REFERENCES[key]
        extra = ""
        if item.get("reading_url"):
            extra = (' <a class="reference-copy" href="' + html.escape(item["reading_url"], quote=True)
                     + '">' + html.escape(item["reading_label"]) + '</a>')
        entries.append(
            f'<li id="ref-{key}"><span lang="en">{html.escape(item["author"])}. '
            f'<a href="{html.escape(item["url"], quote=True)}"><cite>{html.escape(item["title"])}</cite></a>. '
            f'{html.escape(item["publication"])}.{extra}</span></li>'
        )
    return ('<section id="references" class="editorial-references" aria-labelledby="references-heading">'
            '<h2 id="references-heading">' + html.escape(copy["references_title"]) + '</h2><p>'
            + html.escape(copy["references_intro"]).replace("{sections}", cited) + '</p><ol>' + ''.join(entries) + '</ol></section>')


def project_toc(copy: dict, locale_id: str, plates_title: str) -> str:
    entries = [(s["id"], ZI.numeral(s["number"]), s["title"]) for s in copy["notes"]]
    entries.append(("plates", ZI.plates_glyph(locale_id), plates_title))
    links = ''.join(f'<li><a href="#{html.escape(ident, quote=True)}"><span lang="{ZI.han_lang(locale_id)}" aria-hidden="true">'
                    f'{glyph}</span> {html.escape(title)}</a></li>' for ident, glyph, title in entries)
    return ('<nav class="pv-contents" aria-label="' + html.escape(copy["toc_label"], quote=True)
            + '"><h2>' + html.escape(copy["toc_label"]) + '</h2><ol>' + links + '</ol></nav>')


def prints_note(copy: dict, locale_id: str) -> str:
    """What the two scans show, as one line of sentences."""
    stop = "。" if locale_id in {"zh", "zh-hans", "ja"} else ". "
    return html.escape(copy["physical_material"] + stop + copy["physical_configuration"] + stop + copy["physical_provenance"])
