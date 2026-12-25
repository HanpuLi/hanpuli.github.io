"""The shop front: a 潤例, the price list a writer or a painter posted.

One work is one entry: its number, its name, its occasion, what the till counts
in it, and the price that count comes to.  Traditional and Simplified Chinese
set an entry as a column, right to left, with Chinese numerals; the other
languages set it as a line.  Every price is worked out here from the tariff in
gallery.js, and pv-configuratorcheck compares each with the till's own.

Where the form comes from, and what is this shop's own, is in content/README.md.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

import zi_layout as ZI
from editorial_notes import quote, tariff_values

ROOT = Path(__file__).resolve().parents[1]
E = html.escape

SHOP_LANGS = {"en": "en", "zh": "zh-Hant", "zh-hans": "zh-Hans", "ja": "ja", "de": "de", "fr": "fr", "ru": "ru"}
VERTICAL = ("zh", "zh-hans")
# Poems counted in 節; ci and qu are counted in 闋.
VERSES = ("shi", "modern-poem")

DIGITS = "〇一二三四五六七八九"


def han(number: int) -> str:
    """60 → 六十, 105 → 一百零五, 380 → 三百八十."""
    if number < 10:
        return DIGITS[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        return ("" if tens == 1 else DIGITS[tens]) + "十" + (DIGITS[ones] if ones else "")
    hundreds, rest = divmod(number, 100)
    if not rest:
        return DIGITS[hundreds] + "百"
    return DIGITS[hundreds] + "百" + ("零" + DIGITS[rest] if rest < 10 else ("一" if rest < 20 else "") + han(rest))


def money(pence: int, locale_id: str) -> str:
    """An amount as the shop writes it: 二鎊九九, £2.99, 2,99 £."""
    if locale_id in VERTICAL:
        if pence < 100:
            return han(pence) + "便士"
        return han(pence // 100) + ("镑" if locale_id == "zh-hans" else "鎊") + (DIGITS[pence % 100 // 10] + DIGITS[pence % 10] if pence % 100 else "")
    if locale_id in ("de", "fr", "ru"):
        return f"{pence // 100},{pence % 100:02}\u00a0£" if pence % 100 else f"{pence // 100}\u00a0£"
    return f"£{pence // 100}.{pence % 100:02}" if pence % 100 else f"£{pence // 100}"


def rate(pence: int, locale_id: str) -> str:
    return han(pence) + "便士" if locale_id in VERTICAL else f"{pence}ペンス" if locale_id == "ja" else f"{pence}p"


def counted(forms: str, number: int, locale_id: str) -> str:
    """'{n} line|{n} lines' for a number: one, few and many where the language has them."""
    parts = forms.split("|")
    if len(parts) == 1:
        chosen = parts[0]
    elif locale_id == "ru":
        few = number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14)
        chosen = parts[0] if number % 10 == 1 and number % 100 != 11 else parts[1] if few else parts[2]
    else:
        chosen = parts[0] if number == 1 else parts[1]
    return chosen.replace("{n}", han(number) if locale_id in VERTICAL else str(number))


# ── what an entry is called ──
TUNE = {"en": r"To the tune of (.+)", "ja": r"(.+)の調べ", "de": r"Nach der Melodie (.+)", "fr": r"Sur l’air de (.+)", "ru": r"На мелодию (.+)"}
NUMBERED = re.compile(r"^[甲乙][一二三四五六七八九十]+(?:，([憶忆][甲乙][一二三四五六七八九十]+))?")


def entry(library: Any, work: dict[str, Any], again: str, locale_id: str) -> dict[str, str]:
    """A work's number, its name (the tune, or the poem's own title) and the note beside it (the occasion, or which
    draft). A further draft, 又稿, goes by one word in each language, the one the title of 滿江紅 has: `again`."""
    title = work["title"] if locale_id == "zh" else work["translations"][SHOP_LANGS[locale_id]]["title"]
    chinese = locale_id in VERTICAL
    notes: list[str] = []
    if chinese:
        found = NUMBERED.match(title)
        if found:
            title = title[found.end():]
            if found[1]:
                notes.append(found[1] + "。")
        title = title.strip("《》").replace("·", " · ")
    parts = [part.strip() for part in re.split(r"\s+·\s+", title)]
    tuned = re.compile(TUNE[locale_id] + "$") if locale_id in TUNE else None
    mode = parts.pop(0) + " · " if len(parts) == 3 and work["form"] == "qu" else ""  # 中呂 · 山坡羊
    if tuned and len(parts) > 1 and not tuned.match(parts[0]) and tuned.match(parts[1]):  # Untitled · To the tune of …
        parts = [parts[1], parts[0]]
    elif parts[0] in ("無題", "无题"):
        parts = [parts[1], parts[0]]
    name = mode + (tuned.match(parts[0])[1] if tuned and tuned.match(parts[0]) else parts[0])
    comma = "，" if chinese else "、" if locale_id == "ja" else ", "
    note = "".join(notes) + comma.join(parts[1:])
    # Drafts sold under titles of their own say which work they are; drafts under one title, which draft.
    versions = library.works[work["work_id"]]["versions"]
    if len(versions) > 1:
        whole, labels = library.title(work["work_id"], locale_id), library.versions[work["version_id"]]["label"]
        label = again + re.search(r"\s?[\d一二三四五]*$", labels[locale_id])[0] if labels["zh"].startswith("又稿") else labels[locale_id]
        if name == whole:
            note = label
        elif name not in whole:
            colon = "，" if chinese else "、" if locale_id == "ja" else ZI.label_colon(locale_id)
            note = whole + (colon + label[0].lower() + label[1:] if label else "")
    code = work["authorial_label"]
    return {"number": library.label(code, locale_id) if code else "", "name": name, "note": note}


def entries(library: Any, works: list[dict[str, Any]], again: str, locale_id: str) -> list[dict[str, str]]:
    """Every entry of the list. Two that would read the same take the year they were written."""
    rows = [entry(library, work, again, locale_id) for work in works]
    names = [(row["name"], row["note"]) for row in rows]
    for row, work in zip(rows, works):
        if not row["number"] and names.count((row["name"], row["note"])) > 1:
            year = library.works[work["work_id"]]["composed"]["start"][:4]
            row["note"] = "".join(DIGITS[int(digit)] for digit in year) + "年" if locale_id in VERTICAL else year + ("年" if locale_id == "ja" else "")
    return rows


def about(copy: dict[str, Any]) -> str:
    """The way to the work's own page, by the work's name."""
    return copy["price_list"]["about"].replace("{title}", copy["title"])


# ── the list ──
def small(note: str) -> str:
    """雙行夾註: two short lines as wide as the name beside them, three for a long occasion."""
    if not note:
        return ""
    rows = 2 if len(note) <= 30 else 3
    length = max(2, -(-len(note) // rows) + (len(note) > 8))
    return f'<small class="rl-k{length}{" rl-3" if rows == 3 else ""}">{E(note)}</small>'


def count_cells(copy: dict[str, str], work: dict[str, Any], locale_id: str) -> tuple[str, int]:
    asked = quote(work["poem"])
    verses = locale_id in VERTICAL and work["form"] in VERSES
    cells = []
    for part, key in (("characters", "unit_characters"), ("lines", "unit_lines"), ("stanzas", "unit_verses" if verses else "unit_stanzas")):
        text = E(counted(copy[key], asked[part], locale_id))
        number = han(asked[part]) if locale_id in VERTICAL else str(asked[part])
        before, after = text.split(number, 1)
        # The unit is read out and shown on a narrow screen; a wide one has it over the column.
        # 節 is always shown, for the column says 闋.
        wrap = lambda words: f'<i{" class=\"rl-own\"" if verses and part == "stanzas" else ""}>{words}</i>' if words else ""
        cells.append(f'<span class="rl-n">{wrap(before)}{number}{wrap(after)}</span>')
    return "".join(cells), asked["price"]


def rates(copy: dict[str, str], locale_id: str) -> str:
    tariff = tariff_values()
    cell = lambda key, value: E(copy[key].replace("{rate}", value))
    return ('<li class="rl-key"><span class="rl-no"></span><span class="rl-t"></span>'
            + "".join(f'<span class="rl-n">{cell("rate_" + part, rate(int(tariff[unit]), locale_id))}</span>'
                      for part, unit in (("characters", "character"), ("lines", "line"), ("stanzas", "stanza")))
            + f'<span class="rl-p">{cell("rate_base", money(int(tariff["base"]), locale_id))}</span></li>')


def price_list(library: Any, works: list[dict[str, Any]], copy: dict[str, Any], locale_id: str, about_href: str) -> str:
    """The whole front in one language, ready to stand in <main>."""
    text = copy["price_list"]
    extra = money(int(tariff_values()["addOn"]), locale_id)
    vertical = locale_id in VERTICAL
    lang = SHOP_LANGS[locale_id]
    title = "润例" if locale_id == "zh-hans" else "潤例"
    glyphs = "".join(f"<span>{char}</span>" for char in title)
    heading = (f'<h1>{glyphs}</h1>' if vertical else
               f'<h1><span class="rl-big" lang="zh-Hant-HK" aria-hidden="true">{title}</span> <span class="rl-name">{E(text["title"])}</span></h1>')
    say = "".join(f"<p>{E(text[key]).replace('{extra}', f'<span>{extra}</span>')}</p>" for key in ("rule", "extras", "till"))
    head = (f'<div class="rl-h">{heading}<div class="rl-say">{say}'
            f'<p><a href="{E(about_href, quote=True)}">{E(about(copy))}</a></p></div></div>')
    rows = []
    for work, row in zip(works, entries(library, works, text["another"], locale_id)):
        cells, price = count_cells(text, work, locale_id)
        note = small(row["note"]) if vertical else f' <small>{E(row["note"])}</small>' if row["note"] else ""
        rows.append((work["shelf"], f'<li><a class="shop-line" href="edition.html?lang={lang}&amp;work={work["id"]}" data-work="{work["id"]}">'
                     f'<span class="rl-no">{row["number"]}</span><span class="rl-t"><b>{E(row["name"])}</b>{note}</span>'
                     f'{cells}<span class="rl-p">{money(price, locale_id)}</span></a></li>'))
    key = rates(text, locale_id)
    signed = f'<li class="rl-sign">{E(text["signed"])}</li>'
    if vertical:
        first = "".join(row for shelf, row in rows if shelf == "jia-yi")
        rest = "".join(row for shelf, row in rows if shelf != "jia-yi")
        body = f'<ol class="rl-band">{key}{first}</ol><ol class="rl-band">{key}{rest}{signed}</ol>'
    else:
        body = f'<ol class="rl-rows">{key}{"".join(row for _, row in rows)}{signed}</ol>'
    return f'<div class="rl {"rl-v" if vertical else "rl-r"}" data-price-list="{lang}">{head}{body}</div>'


def front(library: Any, works: list[dict[str, Any]], copies: dict[str, Any], about: dict[str, str]) -> str:
    """The Traditional Chinese list in the page, the other six ready beside it: the page is written in Chinese
    and i18n.js puts the reader's language in its place."""
    lists = {locale_id: price_list(library, works, copies[locale_id], locale_id, about[locale_id]) for locale_id in SHOP_LANGS}
    return (lists["zh"], "\n".join(f'<template data-list="{SHOP_LANGS[locale_id]}">{lists[locale_id]}</template>' for locale_id in SHOP_LANGS if locale_id != "zh"))


# ── the words these pages share with the rest of the site ──
def labels(library: Any, works: list[dict[str, Any]], locales: dict[str, Any], copies: dict[str, Any], places: dict[str, dict[str, str]]) -> str:
    data = {}
    for locale_id, lang in SHOP_LANGS.items():
        common, text = locales[locale_id]["common"], copies[locale_id]["price_list"]
        tariff = tariff_values()
        data[lang] = {
            "skip": common["skip_content"], "languages": common["language_nav_label"], "sections": common["site_nav_label"],
            "nav": {key: [ZI.glyph(key, locale_id), common["nav"][key], places[locale_id][key]] for key in ("writing", "ci", "work", "photo", "other", "profile")},
            **{key: places[locale_id][key] for key in ("home", "project", "title")},
            "foot": [[html.unescape(label), href] for label, href in places[locale_id]["foot"]],
            "list": text["title"], "about": about(copies[locale_id]),
            "extra": money(int(tariff["addOn"]), locale_id),
            "rates": [text["rate_" + part].replace("{rate}", rate(int(tariff[unit]), locale_id))
                      for part, unit in (("characters", "character"), ("lines", "line"), ("stanzas", "stanza"))],
            "names": {work["id"]: [row["number"], row["name"], row["note"]] for work, row in zip(works, entries(library, works, text["another"], locale_id))},
        }
    drafts: dict[str, list[str]] = {}
    for work in works:
        drafts.setdefault(work["work_id"], []).append(work["id"])
    return ("'use strict';\n// Written by tools/build_site.py from content/: the words the shop shares with the rest of the site.\n"
            "const SITE_LABELS=Object.freeze(" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ");\n"
            "// The editions that are drafts of one poem.\n"
            "const SHOP_DRAFTS=Object.freeze(" + json.dumps([group for group in drafts.values() if len(group) > 1], separators=(",", ":")) + ");\n")


# ── the type the paper is printed in ──
def paper_fonts() -> str:
    """The faces gallery.js draws with, taken from studio.css where the font scripts keep them."""
    source = (ROOT / "content/poetry-voucher-app/studio.css").read_text(encoding="utf-8")
    faces = re.findall(r"@font-face\s*\{.*?\}", source, re.S)
    if len(faces) < 20:
        raise ValueError("studio.css no longer holds the faces the paper is printed in")
    return "/* Written by tools/build_site.py from studio.css: the faces the paper is printed in. */\n" + "\n".join(faces) + "\n"
