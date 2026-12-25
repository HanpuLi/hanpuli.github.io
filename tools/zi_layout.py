"""大字小注: one large character with its note, used for every heading on the site.

A unit is a Chinese character set at 2, 4 or 8 times the module ``--u`` with a
note beside it.  The note's top and bottom align to the ink of the character.
Navigation uses 2u (character and section name only), the home page name and
section heads use 8u (narrow IPA reading, heading and description).

Readings are narrow IPA for Standard Chinese with Chao tone letters; 李 is
half-third before the second tone of 函.  They are the standard reading, not a
transcription of the author's own speech.  Sources and what was checked are
noted beside the table below.
"""
from __future__ import annotations

import html
import re
import unicodedata
from typing import Iterable

E = html.escape

# Traditional glyphs everywhere except the Simplified Chinese edition.
GLYPHS = {
    "writing": "文", "ci": "詞", "work": "編", "photo": "影", "other": "雜",
    "profile": "境", "about": "記", "notes": "箋",
}
GLYPHS_HANS = {**GLYPHS, "ci": "词", "work": "编", "other": "杂", "about": "记", "notes": "笺"}

IPA = {
    "李": "liː˨˩", "函": "xa̟n˧˥", "璞": "pʰuː˧˥",
    "文": "wən˧˥", "詞": "tsʰɹ̩ː˧˥", "词": "tsʰɹ̩ː˧˥", "編": "pie̞n˥", "编": "pie̞n˥",
    "影": "iŋ˨˩˦", "雜": "tsa̠ː˧˥", "杂": "tsa̠ː˧˥", "境": "tɕiŋ˥˩",
    "箋": "tɕie̞n˥", "笺": "tɕie̞n˥", "記": "tɕiː˥˩", "记": "tɕiː˥˩",
}
# Sources, and how far each was checked:
# - Segments: Lee & Zee (2003), "Standard Chinese (Beijing)", JIPA 33(1): 109-112,
#   checked against the publisher's PDF, pp. 109-111: [x] for written h; the
#   apical vowel [ɹ̩]; [iŋ]; [ie̞n]; open-syllable [a̠]; [a̟] before a nasal; and
#   affricates written without a tie bar.
# - Vowel length: San Duanmu, entry on Standard Chinese phonology for the
#   Encyclopedia of Language and Linguistics, 2nd edn (2005 manuscript,
#   https://public.websites.umich.edu/~duanmu/ELL05.pdf, p. 2): "In full
#   syllables the vowel is short when the rime is VC or VG and long when the
#   rime is V."  Duanmu (2000), The Phonology of Standard Chinese, p. 42, was
#   not seen.
# - Tones: Chao's five-level values as commonly given (55, 35, 214, 51; half-third
#   21).  Not checked against Chao's own text.  Lee & Zee's third-tone letter
#   could not be read reliably in the rendering of the PDF obtained.

NUMERALS = "一二三四五六七八九十"


def language_name(language: dict[str, str]) -> str:
    """What the link to a language is called: its name, after the letters the link shows where the name has not got them.
    Who asks for "DE" aloud is then given Deutsch."""
    short, name = language["short"], language["label"]
    return html.escape(name if short in name else f"{short} {name}", quote=True)


def glyph(key: str, locale_id: str) -> str:
    return (GLYPHS_HANS if locale_id == "zh-hans" else GLYPHS)[key]


def han_lang(locale_id: str) -> str:
    return "zh-Hans" if locale_id == "zh-hans" else "zh-Hant-HK"


def reading(char: str) -> str:
    """The narrow IPA note for one character (hidden from speech output)."""
    return f'<span class="z-rd" lang="cmn-fonipa" aria-hidden="true">[{IPA[char]}]</span>'


def unit(big: str, note: str, level: int, *, tag: str = "div", cls: str = "",
         href: str | None = None, lang: str = "zh-Hant-HK", big_hidden: bool = True,
         big_cls: str = "", attrs: str = "", inline: bool = False, dot: bool = False) -> str:
    """Render one 大字小注 unit.  ``note`` is trusted HTML."""
    if href is not None:
        tag = "a"
        attrs = f' href="{E(href, quote=True)}"' + attrs
    inner = "span" if inline or tag in {"a", "span"} else "div"
    classes = " ".join(x for x in ("z", f"z{level}", cls) if x)
    lang_attr = f' lang="{lang}"' if lang else ""
    hidden = ' aria-hidden="true"' if big_hidden else ""
    mark = '<span class="z-dot" aria-hidden="true"></span>' if dot else ""
    big_classes = " ".join(x for x in ("z-big", big_cls) if x)
    return (f'<{tag} class="{classes}"{attrs}><span class="{big_classes}"{lang_attr}{hidden}>{E(big)}{mark}</span>'
            f'<{inner} class="z-nt">{note}</{inner}></{tag}>')


def section_head(key: str, locale_id: str, heading_id: str, title_html: str,
                 desc_html: str = "", *, href: str | None = None, level_tag: str = "h2",
                 big: str | None = None) -> str:
    ch = big or glyph(key, locale_id)
    title = f'<a href="{E(href, quote=True)}">{title_html}</a>' if href else title_html
    desc = f'<p class="z-desc">{desc_html}</p>' if desc_html else ""
    note = (reading(ch) + f'<div class="z-g"><{level_tag} id="{E(heading_id, quote=True)}">{title}</{level_tag}>'
            + desc + '</div>')
    # A description longer than about two short lines moves under the glyph on phones.
    long = text_width(re.sub(r"<[^>]+>", "", desc_html)) > 50
    return unit(ch, note, 8, tag="header", cls="z-head z-head-long" if long else "z-head",
                lang=han_lang(locale_id))


def text_width(text: str) -> int:
    """Display width: CJK full-width characters count two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def numeral(number: str) -> str:
    """'01' → '一' … '10' → '十'; anything else is returned as given."""
    try:
        n = int(number)
    except ValueError:
        return number
    return NUMERALS[n - 1] if 1 <= n <= len(NUMERALS) else number


def plates_glyph(locale_id: str) -> str:
    """圖 stands where the numbered sections have their numeral."""
    return "图" if locale_id == "zh-hans" else "圖"


def numbered_head(number: str, heading_id: str, title_html: str, desc_html: str = "",
                  locale_id: str = "en") -> str:
    """A numbered section inside a page: the numeral at 8u, heading and description beside it.
    The numeral is the section's place in the contents, so speech output reads only the heading.
    ``number`` may also be a character, for the plates at the end."""
    desc = f'<p class="z-desc">{desc_html}</p>' if desc_html else ""
    note = f'<div class="z-g"><h2 id="{E(heading_id, quote=True)}">{title_html}</h2>{desc}</div>'
    return unit(numeral(number) if number.isdigit() else number, note, 8, tag="header", cls="z-head z-ahead", lang=han_lang(locale_id))


def contents_item(number: str, href: str, title_html: str, dek_html: str = "",
                  locale_id: str = "en") -> str:
    dek = f'<span class="z-dk">{dek_html}</span>' if dek_html else ""
    note = f'<span class="z-label">{title_html}</span>{dek}'
    return "<li>" + unit(numeral(number) if number.isdigit() else number, note, 2, href=href, lang=han_lang(locale_id)) + "</li>"


def kicker_text(kicker: str, locale_id: str) -> str:
    """'film / criticism / research' → 'film, criticism, research' (authored words kept)."""
    sep = "、" if locale_id in {"zh", "zh-hans", "ja"} else ", "
    return sep.join(part.strip() for part in kicker.split(" / "))


def caption_body(caption: str) -> str:
    """'02 / digital · production context' → 'digital · production context'."""
    return re.sub(r"^\d{2}\s*/\s*", "", caption)


def brand(home_href: str, primary: str, chinese: str) -> str:
    """Site wordmark: the name at 2u, the romanised name as its note."""
    note = f'<span class="z-label">{E(primary)}</span>'
    return unit(chinese, note, 2, cls="z-brand", href=home_href, big_hidden=False,
                attrs=f' aria-label="{E(chinese, quote=True)} {E(primary, quote=True)}"')


def nav_item(key: str, label: str, locale_id: str, href: str | None, current: bool) -> str:
    note = f'<span class="z-label">{label}</span>'
    if current:
        return unit(glyph(key, locale_id), note, 2, tag="span", cls="is-current",
                    lang=han_lang(locale_id), attrs=f' aria-current="page" data-nav="{key}"')
    return unit(glyph(key, locale_id), note, 2, href=href, lang=han_lang(locale_id), attrs=f' data-nav="{key}"')


def split_sentences(text: str) -> list[str]:
    """Split authored prose at sentence ends without rewriting it."""
    parts = re.split(r"(?<=[.。．!?！？])\s*", text.strip())
    return [p for p in parts if p]


def vertical_poem(title: str, body: str, rhymes: Iterable[dict], lang: str) -> str:
    """Classical original in vertical columns, one phrase per column.

    Punctuation is the reader's aid in the horizontal edition; the vertical
    preview sets phrases as columns instead.  Prescribed rhyme slots carry a
    vermilion point (positions from content/poetry/rhymes.json).
    """
    marks = {(r["stanza"], r["line"], r["index"]) for r in rhymes}
    cols: list[str] = []
    for s, stanza in enumerate(body.split("\n\n")):
        for li, line in enumerate(stanza.split("\n")):
            phrase = ""
            short: str | None = None
            for idx, ch in enumerate(line):
                if ch in "，。、；：！？":
                    if len(phrase) < 4 and short is None:
                        short = phrase
                    else:
                        cols.append((short + "　" if short else "") + phrase)
                        short = None
                    phrase = ""
                    continue
                char = E(ch)
                phrase += f'<span class="z-y">{char}</span>' if (s, li, idx) in marks else char
            if phrase:
                cols.append((short + "　" if short else "") + phrase)
    tune, _, sub = title.strip("《》").partition(" · ")
    sub = re.sub(r"[，。、]", "", sub)
    head = f'<p class="z-vt">{E(tune)}<span class="z-wari">{E(sub)}</span></p>' if sub else f'<p class="z-vt">{E(tune)}</p>'
    # Column count and the longest column let narrow screens size the type to fit.
    longest = max(len(re.sub(r"<[^>]+>", "", c)) for c in cols) if cols else 7
    return (f'<div class="z-vp z-vc{len(cols) + 1} z-vr{longest}" lang="{lang}" aria-hidden="true">' + head
            + "".join(f"<p>{c}</p>" for c in cols) + "</div>")

def ext_link(href: str, inner_html: str, tail_html: str | None = None) -> str:
    """A link that leaves the site. Its text may wrap, but the CSS "external" note
    after it stays on the line of its last word: that word is set unbreakable
    (.z-nw), and Chromium takes the break rule from the text before the note."""
    if tail_html is None and "<" not in inner_html:
        m = re.match(r"^(.*\s)(\S+)$", inner_html, re.S)
        if m:
            inner_html, tail_html = m.group(1), m.group(2)
        elif len(inner_html) > 2:
            inner_html, tail_html = inner_html[:-2], inner_html[-2:]
    tail = f'<span class="z-nw">{tail_html}</span>' if tail_html else ""
    return f'<a class="z-x" href="{href}"><span class="z-lt">{inner_html}</span>{tail}</a>'


def stop(locale_id: str) -> str:
    """Sentence-final stop."""
    return "。" if locale_id in {"zh", "zh-hans", "ja"} else "."


def decimals(text: str, locale_id: str) -> str:
    """Measured values as the language writes them: a decimal comma in German, French and Russian."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", text) if locale_id in {"de", "fr", "ru"} else text


TITLE_MARKS = {"zh": "《》", "zh-hans": "《》", "ja": "「」", "de": "„“", "fr": ("«\u202f", "\u202f»"), "ru": "«»"}


def poem_title(title_html: str, locale_id: str) -> str:
    """A poem's title as each language marks one: 《…》, 「…」, „…“, « … », «…», and italics in English."""
    if locale_id == "en":
        return f"<em>{title_html}</em>"
    left, right = TITLE_MARKS[locale_id]
    return left + title_html + right


def poem_draft(title_html: str, draft_html: str, locale_id: str) -> str:
    """'《屋頂裂開》稿一', '<em>The Roof Splits Open</em>, Draft 1'."""
    return poem_title(title_html, locale_id) + ("" if locale_id in {"zh", "zh-hans", "ja"} else ", ") + draft_html


def label_colon(locale_id: str) -> str:
    """Colon after a lead-in label inside running text."""
    if locale_id in {"zh", "zh-hans", "ja"}:
        return "："
    return "\u00a0: " if locale_id == "fr" else ": "
