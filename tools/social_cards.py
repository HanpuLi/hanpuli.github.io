#!/usr/bin/env python3
"""What stands on each social preview card, taken from the site's own text.

``cards()`` returns the markup of every card by file name under assets/social/.  Poems come from the
literary library character by character, essays from their own heading and deck, the home cards from
the first line of the home page.  build_social_cards.py renders them; publishedcheck.py compares
them with the library and with the addresses the last rendering recorded, so a card cannot fall
behind the page it stands for.

Standard library only.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path

import zi_layout as Z
from poetry_library import LANGS, Library

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
MANIFEST = "assets/social/cards.json"
WIDTH, HEIGHT = 1200, 630
PHOTOGRAPH = "02"  # the photographs page; the home cards show the home page's own cover, 01
WHOLE_POEM = True  # the poem runs on small beside its first sentence, as far as whole columns fit
LIB = Library(ROOT)
RHYMES = json.loads((CONTENT / "poetry/rhymes.json").read_text(encoding="utf-8"))["texts"]
COLOURS = ("ecf0ef", "18201e", "3b4643", "c0391f", "0d1210", "e4e9e6", "ff5f3f")  # paper, ink, notes and red, then the dark room's
THEMED = {"night-river": ("0c1021", "dac697", "cfd4dc", "abb1bd", "ebedf1", "f9e0a2")}  # a work's own theme: paper, gold, silver, notes, marks, lamp
FORMS = {"ci": "詞", "shi": "詩", "modern-poem": "詩", "qu": "曲"}
E = html.escape
BRAND = '<div class="brand"><span class="g">李函璞</span><span class="sm">Hanpu Li</span></div>'


def card(kind: str, body: str, theme: str | None = None) -> str:
    themed = f' data-theme="{theme}"' if theme else ""
    return f'<div class="card {kind}"{themed}>{body}</div>'


def theme_of(markup: str) -> str | None:
    found = re.match(r'<div class="card [^"]*" data-theme="([^"]+)"', markup)
    return found[1] if found else None


def theme_sheet(theme: str) -> bytes:
    return (ROOT / f"tools/social-cards-{theme}.css").read_bytes()


def section(glyph: str, label: str = "") -> str:
    return f'<div class="sec"><span class="g">{glyph}<i class="dot"></i></span>{label}</div>'


def page_card(glyph: str, title: str, deck: str, extra: str = "") -> str:
    """A section glyph, the page's own heading and one line of its own text; title and deck are HTML."""
    return card("essay" + (" with-paper" if extra else ""), section(glyph) + f'<h1>{title}</h1><p class="deck">{deck}</p>{extra}' + BRAND)


def inline(source: str) -> str:
    """The text of a heading or deck with its italics, and nothing else."""
    return re.sub(r"\s+", " ", re.sub(r"<(?!/?em>)[^>]+>", " ", source)).strip()


def first(source: str, pattern: str) -> str:
    return inline(re.search(pattern, source, re.S)[1])


def home_card(locale: str) -> str:
    copy = json.loads((CONTENT / f"locales/{locale}.json").read_text(encoding="utf-8"))["home"]
    page = (ROOT / ("" if locale == "en" else locale) / "index.html").read_text(encoding="utf-8")
    city = re.findall(r'<p>([^<]*)</p></div></div></div></div><p class="z-lede', page)[0]
    rows = [(char, Z.IPA[char], note) for char, note in zip("李函璞", ("Hanpu Li", "", city))]
    name = "".join(f'<div class="row"><span class="g">{char}{"<i class=dot></i>" if char == "璞" else ""}</span>'
                   f'<div class="n"><span class="ipa">[{ipa}]</span>{f"<span class=sm>{E(note)}</span>" if note else ""}</div></div>' for char, ipa, note in rows)
    # Each sentence begins a line, as it is spoken.
    lede = "".join(f"<span>{E(sentence.strip())}</span>" for sentence in re.findall(r"[^.。]+[.。]", copy["lede"]))
    return card(f"home locale-{locale}", f'<div class="name">{name}</div><img src="/assets/photos/01.jpg" alt=""><p class="say" lang="{Z.han_lang(locale) if locale.startswith("zh") else locale}">{lede}</p>')


def poem_label(tid: str) -> str:
    """The tune, and the poem's own name where it has one; past eight characters the tune alone."""
    title = LIB.title(LIB.work_for_text(tid)["id"], "zh").strip("《》")
    own = title if LIB.texts[tid]["part"] else LIB.edition(tid, "zh")["title"].strip("《》")
    name = re.sub(r"\s*·\s*", "・", title if own == title else f"{own}・{title}")
    return name if len(name) <= 8 else name.split("・")[0]


def stanzas_of(tid: str) -> list[list[str]]:
    return [[line for line in stanza.split("\n") if line.strip()] for stanza in re.split(r"\n\s*\n", LIB.edition(tid, "zh")["body"])]


def letters(text: str) -> str:
    return re.sub(r"\s", "", text)


def opening(stanza: list[str]) -> tuple[int, list[tuple[int, int, str]]]:
    """The first sentence as columns of (line, start, text), and how many of its characters end the last line.
    A sentence closes at 。！？ in the first or second line; a poem without stops opens with its first line."""
    lines = 1
    if not re.search(r"[。！？]", stanza[0]) and len(stanza) > 1 and (stop := re.search(r"[。！？]", stanza[1])) and len(stanza[0]) + stop.end() <= 20:
        lines = 2
    columns: list[tuple[int, int, str]] = []
    for number, line in enumerate(stanza[:lines]):
        stop = re.search(r"[。！？]", line)
        sentence = line[:stop.end()] if stop else line
        for clause in re.finditer(r"[^，、。；：！？\u3000 ]+[，、。；：！？]?", sentence):
            last = columns[-1] if columns and columns[-1][0] == number else None
            if last and clause.end() - last[1] <= 8 and not re.search(r"[\u3000 ]", sentence[last[1]:clause.end()]):
                columns[-1] = (number, last[1], sentence[last[1]:clause.end()])
            else:
                columns.append((number, clause.start(), clause[0]))
    return len(sentence), columns


def poem_card(tids: list[str], label: str, note: str = "", whole: bool = WHOLE_POEM) -> str:
    """The first sentence large and upright with a vermilion point on every rhyme.  With ``whole`` the poem
    runs on beside it small; the renderer drops what would not fit, stopping at a stanza where it can, and
    then writes 節選 under the label.  Without it the label and the name follow as a two-line note."""
    def run(tid: str, stanza: int, line: int, text: str, start: int = 0) -> str:
        marks = {mark["index"] for mark in RHYMES.get(tid, {}).get("rhymes", []) if (mark["stanza"], mark["line"]) == (stanza, line)}
        return "".join(f'<span class="rh">{E(char)}</span>' if start + k in marks else E(char) for k, char in enumerate(text))

    end, columns = opening(stanzas_of(tids[0])[0])
    size = min(46, int(282 / max(len(text) for _, _, text in columns)))
    large = "".join(f'<p class="ph">{run(tids[0], 0, line, text, start)}</p>' for line, start, text in columns)
    # A poem named by its first line has its name on the card already.
    label = "" if letters("".join(text for _, _, text in columns)).startswith(letters(label)) else label
    rest = ""
    if whole:
        for tid in tids:
            for s, stanza in enumerate(stanzas_of(tid)):
                for n, line in enumerate(stanza):
                    at = (n - columns[-1][0]) if tid == tids[0] and s == 0 else 1
                    start = end if at == 0 else 0
                    if at < 0 or not line[start:].strip():
                        continue
                    kind = "" if n else "gap" if s else "next" if tid != tids[0] else ""
                    rest += f'<p{f" class={kind}" if kind else ""}>{run(tid, s, n, line[start:], start)}</p>'
    else:
        rest = f'<p class="zhu">{f"<span>{E(label)}</span>" if label else ""}<span>李函璞</span></p>'
    under = f'<div class="tune">{f"<span>{E(label)}</span>" if label else ""}{f"<small>{E(note)}</small>" if note else ""}</div>' if whole else ""
    # One part of a poem in parts is an excerpt even where that part fits.
    partial = " data-partial" if LIB.texts[tids[0]]["part"] else ""
    return card("poem", section(FORMS[LIB.work_for_text(tids[0])["form"]], under)
                + f'<div class="v" lang="zh-Hant-HK" style="--b:{size}px"{partial}><div class="big">{large}</div><div class="rest">{rest}</div></div>' + BRAND,
                LIB.work_for_text(tids[0]).get("theme"))


def poem_pages() -> dict[str, tuple[list[str], str, str]]:
    """Route → the texts on its card, the label, and the line under the label.  A sequence is shown by its
    first poem, under that poem's number, or its tune where the poems are not numbered."""
    pages = {work["route"]: ([LIB.first_text(wid)], poem_label(LIB.first_text(wid)), "") for wid, work in LIB.works.items() if wid not in LIB.memberships or work["fragment"] == ""}
    for group in LIB.collections.values():
        first, name = LIB.first_text(group["members"][0]), group["title"]["zh"]
        number = LIB.title(group["members"][0], "zh").split("《")[0]
        pages[group["route"]] = ([first], f"{name}・{number}", "") if number else ([first], name, poem_label(first))
    return pages


def poem_text(route: str) -> str:
    """The poems a card quotes, letter for letter, for the renderer's result to be held against."""
    return letters("".join(LIB.edition(tid, "zh")["body"] for tid in poem_pages()[route][0]))


def cards() -> dict[str, str]:
    pages = {name: (ROOT / name).read_text(encoding="utf-8") for name in
             ("index.html", "about.html", "contexts.html", "photographs.html", "poetry/index.html", "poetry-voucher/index.html", "writing/first-love/index.html")}
    heading = r"<h1\b[^>]*>(.*?)</h1>"
    out = {f"home-{locale}": home_card(locale) for locale in LANGS}
    for essay in json.loads((CONTENT / "essays.json").read_text(encoding="utf-8"))["essays"]:
        source = (CONTENT / essay["source"]).read_text(encoding="utf-8")
        out[essay["slug"]] = page_card("文", first(source, heading), first(source, r'<p class="essay-deck"[^>]*>(.*?)</p>'))
    out["first-love"] = page_card("文", first(pages["index.html"], r'<a href="/writing/first-love/">(.*?)</a></h3>'),
                                  first(pages["writing/first-love/index.html"], r'<div class="first-love-copy"><p>(.*?)</p>'))
    for name, glyph in (("about", "記"), ("contexts", "境")):
        lede = first(pages[f"{name}.html"], r'<p class="z-alede">(.*?)</p>')
        out[name] = page_card(glyph, first(pages[f"{name}.html"], heading), re.match(r".*?\.(?=\s|$)", lede)[0])
    out["poetry"] = page_card("詞", first(pages["poetry/index.html"], heading), first(pages["poetry/index.html"], r'<div class="sub"><p>(.*?)</p>'))
    voucher = pages["poetry-voucher/index.html"]
    out["poetry-voucher"] = page_card("編", first(voucher, heading).replace(" .", ""), first(voucher, r'<p class="pv-subtitle">(.*?)</p>'),
                                      '<img class="paper" src="/poetry-voucher/sample-voucher.png" alt="">')
    out["photographs"] = card("photo", section("影") + f'<p class="say">{first(pages["photographs.html"], heading)}</p><img src="/assets/photos/{PHOTOGRAPH}.jpg" alt="">' + BRAND)
    out.update({f"poetry/{route}": poem_card(*page) for route, page in poem_pages().items()})
    # Addresses that were shared before each page had a card of its own.
    out.update({"site": out["home-en"], "ci": out["poetry"], "shi": out["poetry"]})
    return out


def address(name: str, markup: str) -> str:
    """The file of a card, and as its version a digest of what it shows and how it is set, pictures included:
    a change to any asks for a new rendering.  The card with a colour photograph is a JPEG."""
    parts = [(ROOT / "tools/social-cards.css").read_bytes(), markup.encode("utf-8")]
    if theme := theme_of(markup):
        parts.append(theme_sheet(theme))
    parts += [(ROOT / path).read_bytes() for path in re.findall(r'src="/([^"]+)"', markup)]
    version = hashlib.sha256(b"".join(hashlib.sha256(part).digest() for part in parts)).hexdigest()[:12]
    return f"{name}.{'jpg' if 'class="card photo"' in markup else 'png'}?v={version}"
