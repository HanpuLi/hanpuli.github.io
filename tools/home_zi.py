"""Home page body in the 大字小注 system (all seven locales).

Every string comes from the authored locale data; this module only arranges it.
"""
from __future__ import annotations

import functools
import html
import json
import re
import struct
from pathlib import Path
from typing import Any

import zi_layout as Z
from editorial_notes import draft_quotes, money

ROOT = Path(__file__).resolve().parents[1]
PHOTO_DIR = ROOT / "assets/photos"
RECEIPT = "assets/projects/poetry-voucher/poetry-voucher-receipt.png"
RECEIPT_CUT = 1262  # rows of the receipt the home page shows: down to the blank under CUT HERE


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from a PNG header, so the markup cannot drift from the file."""
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    return struct.unpack(">II", data[16:24])


@functools.cache
def jpeg_size(path: Path) -> tuple[int, int]:
    """Width and height from a JPEG frame header."""
    data, i = path.read_bytes(), 2
    if data[:2] != b"\xff\xd8":
        raise ValueError(f"{path}: not a JPEG")
    while i + 9 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        else:
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    raise ValueError(f"{path}: no JPEG frame header")


E = html.escape

# id: (webp widths, jpg files). <id>.jpg is the intrinsic frame; sizes are read from the files.
PHOTOS: dict[str, tuple[list[int], list[str]]] = {
    "01": ([480, 660, 800, 990], ["01-800.jpg", "01-800w.jpg", "01.jpg"]),
    "02": ([480, 660, 800, 1200], ["02-800.jpg", "02.jpg"]),
    "03": ([480, 660, 800, 1200], ["03-800.jpg", "03.jpg"]),
    "04": ([480, 660, 800, 1200], ["04-800.jpg", "04.jpg"]),
    "05": ([480, 660, 800, 1200], ["05-800.jpg", "05.jpg"]),
    "06": ([480, 660, 800], ["06-800.jpg", "06.jpg"]),
    "07": ([480, 660, 800, 817], ["07-800.jpg", "07.jpg"]),
    "08": ([480, 660, 800, 1200, 1600], ["08-800.jpg", "08.jpg", "08-1600.jpg"]),
    "09": ([480, 660, 800, 1200, 1600], ["09-800.jpg", "09.jpg", "09-1600.jpg"]),
    "10": ([480, 660, 735], ["10-800.jpg", "10.jpg"]),
    "11": ([480, 660, 800, 1200], ["11-800.jpg", "11.jpg"]),
    "12": ([480, 660, 800, 1158], ["12-800.jpg", "12.jpg"]),
}
# Both photo sequences open on 08 (inside Soto's Pénétrable BBL Jaune). The
# photographs page then orders the rest by strength, with media mixed inside each
# row so no stretch reads as one style. York frames are y*.
PHOTO_ROWS = [["08"], ["02", "09"], ["12", "04", "01"], ["07", "05", "10"],
              ["06", "yrose", "11"], ["03", "yhigh", "yclock"]]
# The home page keeps 08 and the strongest row; 01, instant film, is its cover.
HOME_PHOTO_ROWS = PHOTO_ROWS[:2]
YORK = {"high": "high-petergate.jpg", "rose": "rose-window.jpg", "clock": "street-clock.jpg"}
PLATES = [
    ("spatial", [480, 720, 1200], 1800, 720, 403),
    ("ndvi", [480, 720, 1200], 1341, 720, 360),
    ("ecostress", [480, 720, 1200], 1600, 720, 403),
]
# Share of the photograph measure (page minus margins and the 10u note column)
# that each frame occupies at one common height.
MEASURE_VW = 76.6


def frame_size(pid: str) -> tuple[int, int]:
    """Intrinsic size of one photograph: 01 to 12, or a York frame as y<name>."""
    return jpeg_size(PHOTO_DIR / (f"york/{YORK[pid[1:]]}" if pid.startswith("y") else f"{pid}.jpg"))


def ratio_css() -> str:
    """The aspect ratio of every frame that stands in a row, and of the receipt as far as it is shown,
    for the marked block of site.css. With it a row has its height before an image arrives, and one
    height once they all have."""
    sizes = {f"z-ph-{pid}": frame_size(pid) for pid in [*PHOTOS, *("y" + key for key in YORK)]}
    sizes.update({f"z-pl-{key}": (width, height) for key, _widths, _full, width, height in PLATES})
    sizes["z-rcpt"] = (png_size(ROOT / RECEIPT)[0], RECEIPT_CUT)
    return "\n".join(f".{name} {{ --a: {f'{width / height:.4f}'.rstrip('0').rstrip('.')}; }}"
                     for name, (width, height) in sizes.items())


def _shares(ids: list[str]) -> dict[str, float]:
    ratios = {i: frame_size(i)[0] / frame_size(i)[1] for i in ids}
    return {i: value / sum(ratios.values()) for i, value in ratios.items()}


class HomeZi:
    def __init__(self, base: Any):
        self.b = base

    # ── helpers ──
    def picture(self, pid: str, alt: str, share: float, *, eager: bool = False,
                sizes: str | None = None) -> str:
        p = self.prefix
        webp, jpgs = PHOTOS[pid]
        w, h = frame_size(pid)
        if sizes is None:
            sizes = (f"(max-width: 599px) calc(100vw - 40px), (max-width: 899px) {share * 96:.1f}vw, "
                     f"{share * MEASURE_VW:.1f}vw")
        source = ", ".join(f"{p}assets/photos/webp/{pid}-{x}.webp {x}w" for x in webp)
        jpg = ", ".join(f"{p}assets/photos/{f} {jpeg_size(PHOTO_DIR / f)[0]}w" for f in jpgs)
        load = ' fetchpriority="high"' if eager else ' loading="lazy"'
        return (f'<picture><source type="image/webp" srcset="{source}" sizes="{sizes}">'
                f'<img src="{p}assets/photos/{pid}.jpg" srcset="{jpg}" sizes="{sizes}" width="{w}" height="{h}" '
                f'alt="{E(alt, quote=True)}"{load} decoding="async"></picture>')

    def positions(self, count: int) -> list[str]:
        pos = self.home["photos"]["positions"]
        if count == 1:
            return [""]
        if count == 2:
            return [pos["left"], pos["right"]]
        return [pos["left"], pos["centre"], pos["right"]]

    def row_note(self, captions: list[str]) -> str:
        """One note per row: identical captions once; otherwise each with its place."""
        bodies = [Z.caption_body(c) for c in captions]
        if len(set(bodies)) == 1:
            return f'<span class="z-cap">{E(bodies[0])}</span>'
        places = self.positions(len(bodies))
        groups: list[tuple[list[str], str]] = []
        for place, body in zip(places, bodies):
            if groups and groups[-1][1] == body:
                groups[-1][0].append(place)
            else:
                groups.append(([place], body))
        sep = "、" if self.locale_id in {"zh", "zh-hans", "ja"} else ", "
        return "".join(
            f'<span class="z-cap"><span class="z-pos">{E(sep.join(pl))}</span> {E(body)}</span>'
            for pl, body in groups)

    # ── sections ──
    def hero(self) -> str:
        b, s, h = self.b, self.s, self.home
        lang = Z.han_lang(self.locale_id)
        name = b.IDENTITY["chinese_name"]
        rows = []
        notes = [
            f'<h1 id="hero-title"><span class="visually-hidden" lang="zh-Hant-HK">{E(name)} </span>{E(b.IDENTITY["primary_name"])}</h1>',
            '<template data-regional-alias></template>',
            f'<template data-regional-education></template><p>{E(h["location"])}</p>',
        ]
        for i, (ch, note) in enumerate(zip(name, notes)):
            rows.append(Z.unit(ch, Z.reading(ch) + f'<div class="z-g">{note}</div>', 8,
                               cls="z-name-row", lang="zh-Hant-HK", dot=(i == len(name) - 1)))
        cover_alt = h["photos"]["alt"]["01"]
        sizes = "(max-width: 899px) calc(100vw - 40px), (min-width: 1560px) 500px, 32vw"
        cover = (f'<figure class="z-cover">{self.picture("01", cover_alt, 1, eager=True, sizes=sizes)}'
                 f'<figcaption>{E(Z.caption_body(h["photos"]["caption"]["01"]))}</figcaption></figure>')
        note = h["lede_note"].strip()
        mark = '<sup class="z-fn-mark" aria-hidden="true">*</sup>' if note else ""
        foot = (f'<p class="z-fn" role="note"><span aria-hidden="true">*</span> {E(note)}</p>' if note else "")
        # The opening line comes before the photograph: on a phone it has to be on the first screen. Where it is
        # two sentences each keeps to one line, so a line ends between them and the note's mark stays with the last.
        sentence = r"[^\s.。][^.。]*(?:[.。]|$)"
        lede = h["lede"] + mark
        if len(re.findall(sentence, h["lede"])) > 1:
            lede = re.sub(sentence, r'<span class="z-sent">\g<0></span>', h["lede"]).removesuffix("</span>") + mark + "</span>"
            lede = lede.replace("</span><span", "</span><wbr><span")
        return (f'<section class="z-hero" aria-labelledby="hero-title"><div class="z-name">{"".join(rows)}</div>'
                f'<p class="z-lede z-s1">{lede}</p>{cover}<div class="z-s2"><p>{h["intro"]}</p></div>'
                f'<div class="z-s3"><p class="z-hn">{h["method"]}</p>{foot}</div></section>')

    def writing(self) -> str:
        b, s, h, lid = self.b, self.s, self.home, self.locale_id
        w = h["writing"]
        head = Z.section_head("writing", lid, "writing-heading", E(h["sections"]["writing"]["title"]),
                              E(Z.kicker_text(h["sections"]["writing"]["kicker"], lid)))
        doi = s["FIRST_LOVE_DATA_URL"].split("doi.org/", 1)[-1]
        links = (f'<p class="z-more">{Z.ext_link(s["FIRST_LOVE_VERIFY_URL"], E(w["first_love_verify"]))}{Z.stop(lid)}'
                 f'{"" if lid in {"zh", "zh-hans", "ja"} else " "}{E(w["first_love_data"])}{Z.label_colon(lid)}'
                 f'{Z.ext_link(s["FIRST_LOVE_DATA_URL"], "DOI ", '<span class="z-rec">' + E(doi) + "</span>")}{Z.stop(lid)}</p>')
        kind_sep = "、" if lid in {"zh", "zh-hans", "ja"} else ", "
        kind = f'<p class="z-mg">{E(w["first_love_meta"].replace(" · ", kind_sep))}</p>'
        items = [(f'<article class="z-tk"><h3 class="z-tt"><a href="{s["FIRST_LOVE_HREF"]}">{w["first_love_title"]}</a></h3>'
                  f'<div class="z-ab"><p>{w["first_love_description"]}</p>{links}</div></article>')]
        for essay in b.ESSAY_REGISTRY:
            slug = essay["slug"]
            meta = b.ESSAY_METADATA[slug][lid]
            href = E(b.essay_page_path(lid, slug), quote=True)
            title = b.essay_display_title_html(meta["display_title"], slug=slug, locale_id=lid)
            english = E(essay["title"])
            if lid != b.ROOT_LOCALE and title.startswith(english):
                title = f'<span lang="en-GB">{english}</span>{title[len(english):]}'
            items.append(f'<article class="z-tk"><h3 class="z-tt"><a href="{href}">{title}</a></h3>'
                         f'<div class="z-ab"><p>{E(meta["meta_description"])}</p></div></article>')
        return (f'<section id="writing" class="z-sec" aria-labelledby="writing-heading">{head}'
                f'<div class="z-wrow">{kind}<div class="z-toc">{"".join(items)}</div></div></section>')

    def ci(self) -> str:
        b, s, h, lid = self.b, self.s, self.home, self.locale_id
        head = Z.section_head("ci", lid, "ci-heading", E(h["sections"]["ci"]["title"]),
                              E(Z.kicker_text(h["sections"]["ci"]["kicker"], lid)), href=s["CI_HREF"])
        text_id = "zhegutian-20260909-text"
        source_id = "zh-hans" if lid == "zh-hans" else "zh"
        original = b.POETRY.edition(text_id, source_id)
        rhymes = json.loads((b.CONTENT / "poetry/rhymes.json").read_text(encoding="utf-8"))["texts"][text_id]["rhymes"]
        lang = Z.han_lang(lid)
        poem = Z.vertical_poem(original["title"], original["body"], rhymes, lang)
        spoken = (f'<div class="visually-hidden" lang="{lang}"><p>{E(original["title"])}</p>'
                  + "".join(f"<p>{E(x)}</p>" for x in original["body"].split("\n") if x) + "</div>")
        if lid in {"zh", "zh-hans"}:
            aids = json.loads((b.CONTENT / "poetry/reading-aids.json").read_text(encoding="utf-8"))
            title = E(aids["labels"][lid]["paraphrase"])
            body = aids["texts"][text_id][lid]["body"]
            stanzas = [[ln for ln in st.split("\n") if ln] for st in body.split("\n\n")]
            render = lambda st: "".join(f"<p>{E(ln)}</p>" for ln in st)
        else:
            # The tune's name is italic: "To the tune of Zhegutian · …", 「鷓鴣天の調べ · …」.
            title = re.sub(r"^(.+?)(?=の調べ)|\S+(?= · )", r"<em>\g<0></em>", E(b.POETRY.title("zhegutian-20260909", lid)), count=1)
            body = b.POETRY.edition(text_id, lid)["body"]
            stanzas = [[ln for ln in st.split("\n") if ln] for st in body.split("\n\n")]
            render = lambda st: "".join(f'<p class="z-l">{E(ln)}</p>' for ln in st)
        first, rest = stanzas[0], [ln for st in stanzas[1:] for ln in st]
        tr = (f'<div class="z-tr"><div><p class="z-tu">{title}</p><div class="z-st">{render(first)}</div></div>'
              f'<div><div class="z-st">{render(rest)}</div><p class="z-date">{h["poetry"]["preview_date"]}</p></div></div>')
        p = h["poetry"]
        latest = sorted((w for w in b.POETRY.works.values() if w["form"] == "ci" and not b.POETRY.is_another(w["id"])),
                        key=lambda w: (w["composed"]["start"], w["id"]), reverse=True)[:2]
        recent = '<span class="z-sep" aria-hidden="true"> · </span>'.join(
            f'<a href="{b.POETRY.work_url(w["id"], lid)}">{E(b.POETRY.short_title(w["id"], lid))}</a>' for w in latest)
        idx = (f'<p class="z-ci-idx"><span>{E(p["recent"])}{Z.label_colon(lid)}{recent}</span>'
               f'<a href="{s["POETRY_COLLECTION_HREF"]}">{E(b.POETRY.name("jia-yi", lid))}</a><a href="{s["CI_HREF"]}">{p["full_cycle"]}</a>'
               f'<a href="{s["SHI_HREF"]}chronology/">{p["poem_link"]}</a></p>')
        return (f'<section id="ci" class="z-sec" aria-labelledby="ci-heading">{head}'
                f'<div class="z-ci">{tr}{poem}{spoken}{idx}</div></section>')

    def work(self) -> str:
        b, s, h, lid = self.b, self.s, self.home, self.locale_id
        head = Z.section_head("work", lid, "work-heading", E(Z.kicker_text(h["sections"]["work"]["title"], lid)))
        pv = b.POETRY_VOUCHER[lid]
        sentences = Z.split_sentences(pv["description"])
        first, middle, last = sentences[0], sentences[1:-1], sentences[-1] if len(sentences) > 1 else ""
        gl = (f'<p class="z-gl z-gl1">{E(pv["subtitle"])}</p><p class="z-gl z-gl2">{E(first)}</p>'
              f'<div class="z-gl z-gl3">{"".join(f"<p>{E(x)}</p>" for x in middle)}</div>'
              f'<p class="z-gl z-gl4">{E(last)}</p><p class="z-gl z-gl5"><a href="{s["PV_MAKE_URL"]}">{E(pv["pick"])}</a></p>')
        comma = "，" if lid in {"zh", "zh-hans"} else "、" if lid == "ja" else ", "
        drafts = draft_quotes(b.POETRY, lid)
        prices = (f'<div class="z-two"><p>{Z.poem_title(E(drafts[0]["title"]), lid)}</p>'
                  + "".join(f'<p><b>{money(d["price"])}</b><span>{E(d["label"] + comma + pv["count_characters"].replace("{n}", str(d["characters"])))}</span></p>'
                            for d in drafts) + "</div>")
        rw, rh = png_size(ROOT / RECEIPT)
        voucher = (f'<article id="poetry-voucher" class="z-vrow"><p class="z-mg">{E(pv["type"])}</p>'
                   f'<figure class="z-rcpt"><img src="{self.prefix}{RECEIPT}" '
                   f'width="{rw}" height="{rh}" alt="{E(pv["editorial_preview_alt"], quote=True)}" loading="lazy" decoding="async"></figure>'
                   f'<div class="z-vgl"><h3 class="z-tt"><a href="{s["PV_HREF"]}">{E(pv["title"])}</a></h3>{gl}</div>{prices}</article>')
        m = h["projects"]["material"]
        plates = []
        for key, widths, full, w, hh in PLATES:
            src = ", ".join(f"{self.prefix}assets/projects/shepperton/{key}-{x}.webp {x}w" for x in widths)
            src += f", {self.prefix}assets/projects/shepperton/{key}.webp {full}w"
            label = {"spatial": "evidence_spatial", "ndvi": "evidence_vegetation", "ecostress": "evidence_thermal"}[key]
            plates.append(
                f'<figure class="z-pl-{key}"><img src="{self.prefix}assets/projects/shepperton/{key}-720.webp" srcset="{src}" '
                f'sizes="(max-width: 599px) calc(100vw - 40px), 25vw" width="{w}" height="{hh}" alt="{E(m[label + "_alt"], quote=True)}" '
                f'loading="lazy" decoding="async"><figcaption>{E(m[label])}{Z.label_colon(lid)}{E(m[label + "_note"])}</figcaption></figure>')
        material = (f'<article class="z-ent z-feature"><p class="z-mg">{E(m["type"])}</p>'
                    f'<div class="z-tk"><h3 class="z-tt">{Z.ext_link(s["MATERIAL_URL"], s["MATERIAL_TITLE"])}</h3>'
                    f'<div class="z-ab"><p>{E(m["description"])}</p><p class="z-stk"><span class="z-rec">{s["MATERIAL_STACK"]}</span></p></div></div>'
                    f'<p class="z-mg z-mg-plates">{E(self.locale["common"]["evidence"])}</p>'
                    f'<div class="z-wide"><div class="z-prow">{"".join(plates)}</div></div></article>')
        sr = h["projects"]["scoperail"]
        flow = "".join("<li>" + Z.unit(Z.NUMERALS[i], '<span class="z-label">' + E(x) + "</span>", 2,
                                        tag="div", lang=Z.han_lang(lid)) + "</li>"
                       for i, x in enumerate(sr["flow"]))
        scoperail = (f'<article class="z-ent"><p class="z-mg">{E(sr["type"])}</p>'
                     f'<div class="z-tk"><h3 class="z-tt">{Z.ext_link(s["SCOPERAIL_URL"], s["SCOPERAIL_TITLE"])}</h3>'
                     f'<div class="z-ab"><p>{E(sr["description"])}</p><p class="z-stk"><span class="z-rec">{s["SCOPERAIL_STACK"]}</span></p></div></div>'
                     f'<div class="z-wide"><ol class="z-flow">{flow}</ol></div></article>')
        return f'<section id="work" class="z-sec" aria-labelledby="work-heading">{head}{voucher}{material}{scoperail}</section>'

    def frame(self, pid: str, share: float, *, eager: bool = False) -> tuple[str, str]:
        """One photograph as a figure, and the caption its row note repeats."""
        h = self.home
        if pid.startswith("y"):
            key = pid[1:]
            y = h["york"]
            w, hh = frame_size(pid)
            digital = Z.caption_body(h["photos"]["caption"]["02"]).split(" · ")[0]
            cap = f'{digital} · {y["caption"][key]}'
            sizes = f"(max-width: 599px) calc(100vw - 40px), (max-width: 899px) {share * 96:.1f}vw, {share * MEASURE_VW:.1f}vw"
            img = (f'<img src="{self.prefix}assets/photos/york/{YORK[key]}" width="{w}" height="{hh}" sizes="{sizes}" '
                   f'alt="{E(y["alt"][key], quote=True)}" loading="lazy" decoding="async">')
        else:
            cap = Z.caption_body(h["photos"]["caption"][pid])
            img = self.picture(pid, h["photos"]["alt"][pid], share, eager=eager)
        return (f'<figure class="z-ph-{pid}">{img}<figcaption class="z-each">{E(cap)}</figcaption></figure>', cap)

    def photo_rows(self, rows: list[list[str]], *, opening: str | None = None) -> str:
        """Rows of photographs; ``opening`` names the frame on the first screen, which loads at once."""
        out = []
        for row in rows:
            sh = _shares(row)
            frames = [self.frame(i, sh[i], eager=i == opening) for i in row]
            out.append(f'<div class="z-prow-r"><p class="z-mg z-rn">{self.row_note([c for _f, c in frames])}</p>'
                       f'<div class="z-prow">{"".join(f for f, _c in frames)}</div></div>')
        return "".join(out)

    def photo(self) -> str:
        s, h, lid = self.s, self.home, self.locale_id
        head = Z.section_head("photo", lid, "photo-heading", E(h["sections"]["photo"]["title"]), s["PHOTO_NOTE"],
                              href=s["PHOTOGRAPHS_HREF"])
        more = (f'<p class="z-more z-photo-more"><a href="{E(s["PHOTOGRAPHS_HREF"], quote=True)}">'
                f'{E(h["photos"]["all_link"])}</a></p>')
        return (f'<section id="photo" class="z-sec z-dark" aria-labelledby="photo-heading">{head}'
                + self.photo_rows(HOME_PHOTO_ROWS) + more + "</section>")

    def photographs(self, locale_id: str, locale: dict[str, Any], specials: dict[str, Any]) -> str:
        self.locale_id, self.locale, self.s = locale_id, locale, specials
        self.home = locale["home"]
        self.prefix = specials["ASSET_PREFIX"]
        head = Z.section_head("photo", locale_id, "photo-heading", E(self.home["sections"]["photo"]["title"]),
                              specials["PHOTO_NOTE"], level_tag="h1")
        return (f'<section id="photo" class="z-sec z-dark" aria-labelledby="photo-heading">{head}'
                + self.photo_rows(PHOTO_ROWS, opening=PHOTO_ROWS[0][0]) + "</section>")

    def other(self) -> str:
        h, lid = self.home, self.locale_id
        o = h["other"]
        head = Z.section_head("other", lid, "other-work-heading", E(o["title"]), E(o["intro"]))
        ph = self.home["phonetics"]
        plate = (f'<article class="z-ent z-ink z-phon"><p class="z-mg">{E(ph["kicker"])}</p>'
                 f'<figure class="z-fig"><img src="{self.prefix}assets/other/phonetics-process.jpg" width="1200" height="900" '
                 f'alt="{E(ph["alt"], quote=True)}" loading="lazy" decoding="async"></figure>'
                 f'<div class="z-en"><h3>{E(ph["title"])}</h3><p>{E(ph["note"])}</p>'
                 f'<p class="z-cap-line">{E(ph["caption"])}</p></div></article>')
        return (f'<aside id="other-work" class="z-sec" aria-labelledby="other-work-heading">{head}'
                f'<article class="z-ent z-ink"><p class="z-mg">{E(o["ink"]["caption"])}</p>'
                f'<figure class="z-fig"><img src="{self.prefix}assets/other/ink-landscape.jpg" width="900" height="1200" '
                f'alt="{E(o["ink"]["alt"], quote=True)}" loading="lazy" decoding="async"></figure>'
                f'<div class="z-en"><h3>{E(o["ink"]["title"])}</h3><p>{E(o["ink"]["note"])}</p></div></article>{plate}</aside>')

    def profile(self) -> str:
        s, h, lid = self.s, self.home, self.locale_id
        head = Z.section_head("profile", lid, "profile-heading", E(h["sections"]["profile"]["title"]),
                              E(Z.kicker_text(h["sections"]["profile"]["kicker"], lid)))
        rows = "".join(f'<div class="z-credit"><time>{E(item["time"])}</time><p>{item["text"]}</p></div>'
                       for item in h["chronology"])
        return (f'<section id="profile" class="z-sec" aria-labelledby="profile-heading">{head}'
                f'<div class="z-chr" data-chronology>{rows}</div>'
                f'<p class="z-more z-chr-more"><a href="{s["CONTEXTS_HREF"]}">{s["CONTEXTS_LINK_LABEL"]}</a></p></section>')

    def main(self, locale_id: str, locale: dict[str, Any], specials: dict[str, Any]) -> str:
        self.locale_id, self.locale, self.s = locale_id, locale, specials
        self.home = locale["home"]
        self.prefix = specials["ASSET_PREFIX"]
        return "\n".join([self.hero(), self.writing(), self.ci(), self.work(), self.photo(), self.other(), self.profile()])
