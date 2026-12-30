#!/usr/bin/env python3
"""What a reader or a crawler gets from the published pages.

sitecheck.py proves that links resolve and metadata exists.  This check reads the
generated HTML for things that are well-formed and still wrong: an excerpt cut
inside a word, two poems with one title, a link that takes a detour through a
retired address, a stale section number, a date nobody can check.

Standard library only; no network.
退出码(两字段约定):0 = 全部规则成立;1 = 意外错误;3 = 有规则不成立(逐条列在 stderr)。
失败时 stderr 打一行 publishedcheck: ok=0 code=<n> reason=<标识>。
"""
from __future__ import annotations

import collections
import hashlib
import html
import json
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlsplit

import zi_layout as Z
from poetry_library import LANGS, Library
from voucher_publication import PIXEL_META, pixel_characters
import social_cards

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
BASE = "https://hanpuli.github.io"
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ATOM = "{http://www.w3.org/2005/Atom}"
LIB = Library(ROOT)
LANGUAGES = json.loads((CONTENT / "languages.json").read_text(encoding="utf-8"))
HTML_LANG = {item["id"]: item["html_lang"] for item in LANGUAGES}

PAGES = {
    path: path.read_text(encoding="utf-8")
    for path in sorted(ROOT.rglob("*.html"))
    if not set(path.relative_to(ROOT).parts) & {".git", "node_modules", "templates", ".worktrees", ".clb"}
    and path.name != "card.html" and "kanbun-viewer" not in path.parts
}


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def prefix(locale: str) -> str:
    return "" if locale == "en" else locale + "/"


def page(locale: str, tail: str) -> tuple[str, str]:
    """(path relative to the root, source) of one localized page."""
    name = prefix(locale) + tail
    if name == "" or name.endswith("/"):
        name += "index.html"
    return name, PAGES[ROOT / name]


def text(source: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", source))).strip()


def plain(source: str) -> str:
    """Text of a short inline fragment: tags add no space."""
    return html.unescape(re.sub(r"<[^>]+>", "", source)).strip()


def main_html(source: str) -> str:
    found = re.search(r"<main\b.*?</main>", source, re.S)
    return found[0] if found else source


def noindex(source: str) -> bool:
    return bool(re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', source))


INDEXABLE = {path: source for path, source in PAGES.items() if not noindex(source)}


# ── excerpts ──
def excerpts_end_between_words() -> list[str]:
    errors = []
    for locale in LANGS:
        name, source = page(locale, "poetry/")
        bodies = [LIB.edition(tid, lid)["body"] for tid in LIB.texts for lid in {locale, "zh"} if LIB.edition(tid, lid)]
        for raw in re.findall(r'<p class="poetry-excerpt"[^>]*>(.*?)</p>', source, re.S):
            shown = html.unescape(raw)
            if not shown.endswith("…"):
                continue
            kept = shown[:-1].rstrip()
            origin = next((b for b in bodies if kept in b), None)
            if origin is None:
                errors.append(f"{name}: excerpt is not a passage of the poem: {kept[-40:]!r}")
                continue
            after = origin[origin.index(kept) + len(kept):][:1]
            if kept[-1:].isalnum() and after.isalnum() and unicodedata.east_asian_width(after) not in "WF":
                errors.append(f"{name}: excerpt stops inside a word: {kept[-24:]!r} + {after!r}")
    return errors


# ── titles and descriptions ──
def titles_and_descriptions_are_distinct() -> list[str]:
    errors = []
    seen: dict[str, dict] = {"title": collections.defaultdict(list), "description": collections.defaultdict(list)}
    for path, source in INDEXABLE.items():
        lang = re.search(r'<html\b[^>]*\blang="([^"]+)"', source)[1]
        found = {"title": re.search(r"<title>(.*?)</title>", source, re.S),
                 "description": re.search(r'<meta name="description" content="([^"]*)"', source)}
        for kind, match in found.items():
            if match and match[1].strip():
                seen[kind][lang, html.unescape(match[1]).strip()].append(rel(path))
    for kind, values in seen.items():
        for (lang, value), names in values.items():
            if len(names) > 1:
                errors.append(f"{lang}: {len(names)} pages share the {kind} {value[:70]!r}: {', '.join(names)}")
    return errors


def poem_descriptions_quote_the_poem() -> list[str]:
    """A poem page describes itself in the poem's own words, in the page's language."""
    errors = []
    for work in LIB.works.values():
        if work["route"] in {c["route"] for c in LIB.collections.values()} or work["id"] == "summer-2017":
            continue
        for locale in LANGS:
            name, source = page(locale, f'poetry/{work["route"]}/')
            shown = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', source)[1])
            tid = LIB.first_text(work["id"])
            body = (LIB.edition(tid, locale) or LIB.edition(tid, "zh"))["body"]
            flat, quoted = (re.sub(r"\s+", "", part) for part in (body, shown.removesuffix("…")))
            if len(quoted) < 5 or quoted not in flat:
                errors.append(f"{name}: description is not a passage of the poem: {shown[:60]!r}")
    return errors


# ── retired addresses ──
def live_pages_skip_retired_addresses() -> list[str]:
    retired = {f"{prefix(l)}{page_name}" for l in LANGS for page_name in ("ci.html", "shi.html")}
    retired |= {"poetry-voucher/make.html"}
    retired |= {f"{prefix(l)}poetry/{route}/index.html" for l in LANGS for route in LIB.moved()}
    retired |= {f"{prefix(l)}writing/first-love/{part}/index.html" for l in LANGS for part in ("status", "read")}
    errors = []
    for path, source in PAGES.items():
        if rel(path) in retired:
            continue
        for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', source):
            parts = urlsplit(html.unescape(href))
            if parts.scheme and parts.netloc != "hanpuli.github.io":
                continue
            if not parts.path:
                continue
            target = (ROOT / unquote(parts.path).lstrip("/")) if parts.path.startswith("/") else path.parent / unquote(parts.path)
            if parts.path.endswith("/"):
                target /= "index.html"
            target = target.resolve()
            if target.is_relative_to(ROOT) and rel(target) in retired:
                errors.append(f"{rel(path)}: links to the retired address {href}")
    return errors


# ── numbering ──
def sections_are_numbered_one_way() -> list[str]:
    """Sections are 一, 二, 三 …; 01 /, 02.3 / or B3 / 01 never stands beside them."""
    errors = []
    for locale in LANGS:
        for tail in ("poetry-voucher/", "about.html", "contexts.html"):
            name, source = page(locale, tail)
            body = re.sub(r'<(details|svg|code)\b.*?</\1>', " ", main_html(source) + source[source.rfind("<footer"):], flags=re.S)
            for found in re.findall(r"(?<![\w/])(?:0\d(?:\.\d)?\s*/\s*[^\s<]+|B\d\s*/\s*0\d)", text(body)):
                errors.append(f"{name}: second numbering {found!r}")
            for block, inner in re.findall(r'<(nav|ol)\b[^>]*class="(?:pv-contents|plate-key|z-atoc)[^"]*"[^>]*>(.*?)</\1>', source, re.S):
                if re.search(r"<span>0\d</span>", inner):
                    errors.append(f"{name}: a contents list or figure key counts 01, 02")
        name, source = page(locale, "about.html")
        intro = re.search(r'<h2 id="references-heading">.*?</h2><p>(.*?)</p>', source, re.S)[1]
        cited = {m[0] for m in re.findall(
            r'<section class="[^"]*editorial-section[^"]*" id="([^"]+)"(.*?)</section>', source, re.S) if "editorial-citation" in m[1]}
        ids = re.findall(r'<section class="[^"]*z-asec[^"]*" id="([^"]+)"', source)
        wanted = [Z.numeral(f"{ids.index(i) + 1:02d}") for i in ids if i in cited]
        if re.findall(r"[一二三四五六七八九]", plain(intro)) != wanted or re.search(r"\d", plain(intro)):
            errors.append(f"{name}: references are cited in {wanted}, the page says {plain(intro)!r}")
    return errors


# ── recent poems ──
def home_names_the_latest_ci() -> list[str]:
    works = sorted((w for w in LIB.works.values() if w["form"] == "ci" and not LIB.is_another(w["id"])),
                   key=lambda w: (w["composed"]["start"], w["id"]), reverse=True)[:2]
    errors = []
    for locale in LANGS:
        name, source = page(locale, "")
        row = re.search(r'<p class="z-ci-idx"><span>(.*?</a>)</span><a ', source, re.S)
        links = re.findall(r'<a href="([^"]+)"', row[1]) if row else []
        wanted = [LIB.work_url(w["id"], locale) for w in works]
        if links != wanted:
            errors.append(f"{name}: recent ci are {links}, the library's latest are {wanted}")
        label = plain(row[1].split("<a ", 1)[0]) if row else ""
        if locale in ("zh", "zh-hans", "ja") and label.endswith(":"):
            errors.append(f"{name}: {label!r} needs a full-width colon")
    return errors


# ── one title for one essay ──
def essays_keep_one_title() -> list[str]:
    errors = []
    registry = json.loads((CONTENT / "essays.json").read_text(encoding="utf-8"))["essays"]
    for essay in registry:
        slug, title = essay["slug"], essay["title"]
        for locale in LANGS:
            name, source = page(locale, f"writing/{slug}/")
            heading = plain(re.search(r"<h1[^>]*>(.*?)</h1>", source, re.S)[1])
            if heading != title:
                errors.append(f"{name}: heading {heading!r} is not the registered title {title!r}")
            href = f"/{prefix(locale)}writing/{slug}/"
            cname, contexts = page(locale, "contexts.html")
            record = next((r for r in re.findall(r'<article class="contexts-record".*?</article>', contexts, re.S)
                           if f'href="{href}"' in r), "")
            shown = plain(re.search(r"<h3[^>]*>(.*?)</h3>", record, re.S)[1]) if record else ""
            if shown != title:
                errors.append(f"{cname}: calls the essay {shown!r}, not {title!r}")
            hname, home = page(locale, "")
            card = plain(re.search(rf'<a href="{re.escape(href)}">(.*?)</a>', home, re.S)[1])
            if (locale == "en" or slug == "trainspotting") and not card.startswith(title):
                errors.append(f"{hname}: calls the essay {card!r}, not {title!r}")
    return errors


# ── navigation labels ──
def navigation_labels_agree() -> list[str]:
    errors = []
    for locale in LANGS:
        copy = json.loads((CONTENT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
        labels = list(copy["common"]["nav"].values())
        cases = {label[0].isupper() for label in labels if label[0].lower() != label[0].upper()}
        if len(cases) > 1:
            errors.append(f"{locale}: navigation mixes capitals and lower case: {labels}")
        if locale in ("zh", "zh-hans") and copy["common"]["nav"]["other"] != copy["home"]["other"]["title"]:
            errors.append(f'{locale}: the 雜 section is {copy["home"]["other"]["title"]!r} but its link says '
                          f'{copy["common"]["nav"]["other"]!r}')
    return errors


# ── credits ──
def credits_say_a_name_once() -> list[str]:
    errors = []
    for locale in LANGS:
        name, source = page(locale, "contexts.html")
        names = [plain(re.sub(r"<span>.*?</span>", "", c, count=1, flags=re.S))
                 for c in re.findall(r'<p class="contexts-credit">(.*?)</p>', source, re.S)]
        if "Hanpu Li" in names:
            errors.append(f'{name}: repeats the credit "Hanpu Li" {names.count("Hanpu Li")} times')
        for section in re.findall(r'<section class="[^"]*contexts-section.*?</section>', source, re.S):
            shown = re.findall(r'<p class="contexts-date[^"]*">(.*?)</p>', section, re.S)
            visible = [plain(re.sub(r'<span class="visually-hidden">.*?</span>', "", d, flags=re.S)) for d in shown]
            repeats = sum(1 for a, b in zip(visible, visible[1:]) if a and a == b)
            if repeats:
                errors.append(f"{name}: a year is printed again under itself {repeats} times")
            if any(not plain(d) for d in shown):
                errors.append(f"{name}: a record has no date for screen readers")
    return errors


# ── settled wording ──
# Each phrase on the left would misstate the English or Chinese it translates; the note gives the settled term.
WORDING = {
    "de": {"des Autors": "the author is a woman: der Autorin", "moralische Ordnung": "moral economy: moralische Ökonomie",
           "moralischen Ordnung": "moral economy: moralische Ökonomie"},
    "fr": {"ligne non vide de ponctuation": "a line made of punctuation only", "selon l'auteur": "l'autrice",
           "de l'auteur": "the author is a woman: l'autrice", "boutique d'auteur": "boutique d'autrice"},
    "ru": {"ни одна из сторон": "neither concept, not neither party", "Наличная сцена": "Сцена оплаты наличными",
           "моральный порядок": "moral economy: моральная экономика", "моральном порядке": "moral economy: моральная экономика",
           "морального порядка": "moral economy: моральная экономика"},
}


def translations_keep_the_settled_wording() -> list[str]:
    """In every translated page, and in the two files that hold all languages at once: shop copy and word glosses."""
    shared = {path: path.read_text(encoding="utf-8")
              for path in (ROOT / "poetry-voucher/shop-copy.js", CONTENT / "poetry/layer-interlinear.json")}
    errors = []
    for locale, phrases in WORDING.items():
        sources = {path: source for path, source in PAGES.items() if rel(path).startswith(locale + "/")}
        for path, source in {**sources, **shared}.items():
            seen = html.unescape(source).replace("’", "'")
            errors += [f"{rel(path)}: {phrase!r} ({why})" for phrase, why in phrases.items() if phrase in seen]
    return errors


# ── dates, citations and data types ──
def essays_are_dated_and_citable() -> list[str]:
    errors = []
    registry = json.loads((CONTENT / "essays.json").read_text(encoding="utf-8"))["essays"]
    slugs = [(e["slug"], e.get("published"), e.get("revised")) for e in registry]
    first_love = json.loads((CONTENT / "shared.json").read_text(encoding="utf-8"))["writing"].get("first_love_dates", {})
    slugs.append(("first-love", first_love.get("published"), first_love.get("revised")))
    for slug, published, revised in slugs:
        for locale in LANGS:
            name, source = page(locale, f"writing/{slug}/")
            if not published or not revised:
                errors.append(f"{name}: no first-published and revised dates on record")
                continue
            times = re.findall(r'<time datetime="([^"]+)">', main_html(source))
            if published not in times or revised not in times:
                errors.append(f"{name}: does not show {published} and {revised}")
            if f'"datePublished":"{published}"' not in source or f'"dateModified":"{revised}"' not in source:
                errors.append(f"{name}: structured data has no publication dates")
            cite = re.search(r'<p class="(?:[^"]* )?essay-cite(?: [^"]*)?"[^>]*>(.*?)</p>', source, re.S)
            if not cite or f"{BASE}/writing/{slug}/" not in html.unescape(cite[1]):
                errors.append(f"{name}: no citation line")
    for locale in LANGS:
        name, source = page(locale, "writing/trainspotting/")
        if '<p class="essay-note" data-regional-trainspotting-note></p>' not in source:
            errors.append(f"{name}: the note under the byline is not an empty element; a space in it would keep its line")
    return errors


def poem_pages_describe_a_work() -> list[str]:
    errors = []
    for work in LIB.works.values():
        if work["id"] in LIB.memberships:
            continue
        for locale in LANGS:
            name, source = page(locale, f'poetry/{work["route"]}/')
            graph = json.loads(re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', source, re.S)[1])["@graph"]
            node = next(n for n in graph if n.get("@id", "").endswith("#page"))
            missing = [k for k in ("author", "dateCreated", "inLanguage") if not node.get(k)]
            if node["@type"] != "CreativeWork" or missing:
                errors.append(f'{name}: structured data is {node["@type"]}, missing {missing}')
            elif node["dateCreated"] != work["composed"]["start"]:
                errors.append(f'{name}: dateCreated {node["dateCreated"]} is not {work["composed"]["start"]}')
    return errors


# ── sitemaps ──
def sitemaps_agree_and_carry_dates() -> list[str]:
    def entries(path: Path) -> dict[str, str]:
        return {u.findtext(SM + "loc"): u.findtext(SM + "lastmod") or "" for u in ET.parse(path).getroot().iter(SM + "url")}
    errors, whole = [], entries(ROOT / "sitemap.xml")
    undated = [u for u, d in whole.items() if not re.fullmatch(r"20\d\d-\d\d-\d\d", d)]
    if undated:
        errors.append(f"sitemap.xml: {len(undated)} of {len(whole)} addresses have no lastmod")
    index = ROOT / "sitemap-index.xml"
    if not index.is_file():
        return errors + ["sitemap-index.xml: missing"]
    parts = [n.findtext(SM + "loc") for n in ET.parse(index).getroot().iter(SM + "sitemap")]
    if parts != [f"{BASE}/sitemap-{l}.xml" for l in LANGS]:
        errors.append(f"sitemap-index.xml: lists {parts}")
    union: dict[str, str] = {}
    for locale in LANGS:
        part = entries(ROOT / f"sitemap-{locale}.xml")
        stray = [u for u in part if not urlsplit(u).path.startswith("/" + prefix(locale))]
        if stray or set(part) & set(union):
            errors.append(f"sitemap-{locale}.xml: addresses of another language")
        union.update(part)
    if union != whole:
        errors.append("the seven language sitemaps and sitemap.xml differ")
    return errors


# ── browser translation ──
def only_english_essays_can_be_translated() -> list[str]:
    errors = []
    essays = {e["slug"] for e in json.loads((CONTENT / "essays.json").read_text(encoding="utf-8"))["essays"]}
    for path, source in INDEXABLE.items():
        name = rel(path)
        if name.startswith("mail-assistant/"):
            continue
        locked = 'translate="no"' in re.search(r"<html\b[^>]*>", source)[0]
        is_essay = any(name.endswith(f"writing/{slug}/index.html") for slug in essays)
        if not is_essay:
            if not locked:
                errors.append(f"{name}: page lost translate=\"no\"")
            continue
        if locked or 'content="notranslate"' in source:
            errors.append(f"{name}: an essay with English text only blocks browser translation")
            continue
        body = main_html(source)
        article = body[body.index('<article class="essay">'):]
        if "translate=" in article[:200].split("</header>")[0].split("<h1")[0]:
            errors.append(f"{name}: the essay itself is locked")
        open_terms = [t for t in re.findall(r"<(?:h1|em|code)\b[^>]*>", article) if 'translate="no"' not in t]
        if open_terms:
            errors.append(f"{name}: {len(open_terms)} titles or example words are open to translation")
        for part in ('<header class="z-top"', '<footer class="page-footer essay-footer"'):
            if part + ' translate="no"' not in source:
                errors.append(f"{name}: {part} is open to translation")
    return errors


# ── small facts ──
def first_photograph_loads_at_once() -> list[str]:
    errors = []
    for locale in LANGS:
        name, source = page(locale, "photographs.html")
        images = re.findall(r"<img\b[^>]*>", main_html(source))
        if 'loading="lazy"' in images[0] or 'fetchpriority="high"' not in images[0]:
            errors.append(f"{name}: the first photograph waits for lazy loading")
        if any('loading="lazy"' not in tag for tag in images[1:]):
            errors.append(f"{name}: a later photograph loads at once")
    return errors


def privacy_page_has_a_contact() -> list[str]:
    source = PAGES[ROOT / "mail-assistant/privacy.html"]
    sentence = re.search(r"<p>Questions about this policy.*?</p>", source, re.S)
    if not sentence or not re.search(r'<a href="https://github\.com/HanpuLi/[^"]+/issues', sentence[0]):
        return ["mail-assistant/privacy.html: the contact sentence gives no way to ask"]
    return []


def repository_holds_no_local_paths() -> list[str]:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    errors = []
    marker = "/" + "Users/"
    for name in filter(None, files):
        target = ROOT / name
        if target.suffix not in {".md", ".py", ".mjs", ".js", ".json", ".html", ".css", ".txt", ".yml", ".inc", ".svg", ".xml"} or not target.is_file():
            continue
        count = target.read_text(encoding="utf-8", errors="replace").count(marker)
        if count:
            errors.append(f"{name}: {count} absolute paths of a private machine")
    return errors


def unused_originals_are_not_published() -> list[str]:
    return ["assets/site-mark.svg: a bitmap original no page uses is published"] if (ROOT / "assets/site-mark.svg").exists() else []


# ── feed ──
def feed_carries_every_essay_and_poem() -> list[str]:
    """One entry a page, newest first, with the page's own title and description; every page points to the feed."""
    path = ROOT / "feed.xml"
    if not path.is_file():
        return ["feed.xml: missing"]
    errors, entries = [], list(ET.parse(path).getroot().iter(ATOM + "entry"))
    listed = [entry.find(ATOM + "link").get("href") for entry in entries]
    wanted = {f"{BASE}/{rel(page).removesuffix('index.html')}": source for page, source in INDEXABLE.items()
              if re.fullmatch(r"(poetry|writing)/(?!chronology/)[^/]+/index\.html", rel(page))}
    errors += [f"feed.xml: {url} is missing" for url in sorted(set(wanted) - set(listed))]
    errors += [f"feed.xml: {url} is not an indexable essay or poem page" for url in sorted(set(listed) - set(wanted))]
    errors += [f"feed.xml: {url} appears {count} times" for url, count in collections.Counter(listed).items() if count > 1]
    stamps = [node.text for node in ET.parse(path).getroot().iter() if node.tag in (ATOM + "published", ATOM + "updated")]
    errors += [f"feed.xml: {stamp!r} is not a full date" for stamp in stamps if not re.fullmatch(r"\d{4}-\d\d-\d\dT00:00:00Z", stamp)]
    days = [entry.findtext(ATOM + "published") for entry in entries if entry.find(ATOM + "published") is not None]
    if days != sorted(days, reverse=True):
        errors.append("feed.xml: the newest entry does not come first")
    for url, entry in zip(listed, entries):
        source = wanted.get(url, "")
        title = html.unescape((re.search(r"<title>(.*?)</title>", source, re.S) or ["", ""])[1]).removesuffix(" · Hanpu Li")
        described = html.unescape((re.search(r'<meta name="description" content="([^"]*)"', source) or ["", ""])[1])
        if source and (entry.findtext(ATOM + "title"), entry.findtext(ATOM + "summary")) != (title, described):
            errors.append(f"feed.xml: {url} is not titled and described as its page is")
        if entry.findtext(ATOM + "updated") < (entry.findtext(ATOM + "published") or ""):
            errors.append(f"feed.xml: {url} was updated before it was published")
    link = '<link rel="alternate" type="application/atom+xml" title="Hanpu Li" href="/feed.xml">'
    unlinked = [rel(page) for page, source in INDEXABLE.items() if 'property="og:site_name"' in source and link not in source]
    return errors + [f"{name}: does not point to the feed" for name in unlinked]


# ── social cards ──
def every_page_has_its_own_card() -> list[str]:
    """A card for each home page, essay, section and poem, drawn from the words and pictures that stand there now."""
    recorded, wanted = json.loads((ROOT / social_cards.MANIFEST).read_text(encoding="utf-8")), social_cards.cards()
    again = "; run tools/build_social_cards.py"
    errors = [f"{name}: the card is not drawn from the present page{again} {name}" for name, markup in wanted.items() if recorded.get(name) != social_cards.address(name, markup)]
    folder = ROOT / "assets/social"
    files = {path.relative_to(folder).as_posix() for path in folder.rglob("*.*") if path.suffix != ".json"}
    listed = {address.split("?")[0] for address in recorded.values()}
    errors += [f"assets/social/{name}: missing{again}" for name in sorted(listed - files)] + [f"assets/social/{name}: belongs to no page" for name in sorted(files - listed)]
    errors += [f"assets/social/{name}: is larger than 300 KB" for name in sorted(listed & files) if (folder / name).stat().st_size > 300 * 1024]
    for route in social_cards.poem_pages():
        quoted = re.search(r'<div class="big">(.*)</div></div><div class="brand">', wanted[f"poetry/{route}"], re.S)[1]
        if social_cards.WHOLE_POEM and social_cards.letters(re.sub(r"<[^>]+>", "", quoted)) != social_cards.poem_text(route):
            errors.append(f"poetry/{route}: the card does not quote the poem letter for letter")
    errors += [f"{name}: shows photograph 08, which is licensed for the photographs page alone" for name, markup in wanted.items() if "photos/08" in markup]
    for page, source in INDEXABLE.items():
        found = re.search(r'<meta property="og:image" content="([^"]*)"', source)
        if not found:
            continue
        parts = rel(page).split("/")
        locale = parts.pop(0) if parts[0] in LANGS else "en"
        name = {"index.html": f"home-{locale}", "poetry": "poetry", "writing": parts[1] if len(parts) > 2 else ""}.get(parts[0], parts[0].removesuffix(".html"))
        if parts[0] == "poetry" and len(parts) > 2 and f"poetry/{parts[1]}" in wanted:
            name = f"poetry/{parts[1]}"
        if found[1] != f"{BASE}/assets/social/{recorded.get(name)}":
            errors.append(f"{rel(page)}: shows {found[1].removeprefix(BASE)}, not the card {name}")
    return errors


# ── what the shop prints ──
def small_pixel_faces_carry_the_catalogue() -> list[str]:
    meta = ROOT / PIXEL_META
    if not meta.is_file():
        return [f"{PIXEL_META}: missing"]
    errors, faces = [], json.loads(meta.read_text(encoding="utf-8"))["faces"]
    printed = pixel_characters(json.loads((CONTENT / "poetry-voucher-app/editions.json").read_text(encoding="utf-8")))
    for name, characters in printed.items():
        face = faces[name]
        lacking = characters - set(face["characters"]) - set(face["absent"])
        if lacking:
            errors.append(f"{face['file']}: the catalogue prints {''.join(sorted(lacking))}; run tools/rebuild-pixel-fonts.py")
        if hashlib.sha256((ROOT / "assets/fonts" / face["file"]).read_bytes()).hexdigest() != face["sha256"]:
            errors.append(f"{face['file']}: is not the file {PIXEL_META} describes")
    return errors


# ── the price list ──
SHOP_LANG = {"en": "en", "zh": "zh-Hant", "zh-hans": "zh-Hans", "ja": "ja", "de": "de", "fr": "fr", "ru": "ru"}


def price_lists() -> dict[str, str]:
    source = PAGES.get(ROOT / "poetry-voucher/shop.html", "")
    found = dict(re.findall(r'<div class="rl [^"]*" data-price-list="([^"]+)">(.*?)</div>(?=</main>|</template>)', source, re.S))
    return {locale: found[lang] for locale, lang in SHOP_LANG.items() if lang in found}


def further_drafts() -> dict[str, set[str]]:
    """What a further draft, 又稿, is called in each language, without its number."""
    labels = [version["label"] for version in LIB.versions.values() if (version.get("label") or {}).get("zh", "").startswith("又稿")]
    return {locale: {re.sub(r"\s?[\d一二三四五]*$", "", label[locale]).lower() for label in labels} for locale in SHOP_LANG}


def a_further_draft_goes_by_one_name() -> list[str]:
    return [f"{locale}: a further draft has {len(words)} names: {', '.join(sorted(words))}" for locale, words in further_drafts().items() if len(words) != 1]


def every_poem_has_its_line_in_the_price_list() -> list[str]:
    """In seven languages, with rates over every row of the sheet, and no two lines that read the same."""
    errors, lists = [], price_lists()
    works = json.loads((CONTENT / "poetry-voucher-app/editions.json").read_text(encoding="utf-8"))["works"]
    poem_of = {work["id"]: work["work_id"] for work in works}
    text = lambda markup: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()
    cell = lambda name, markup: re.search(rf'<span class="{name}">(.*?)</span>', markup, re.S)[1]
    further = {locale: min(words, default="") for locale, words in further_drafts().items()}
    for locale, lang in SHOP_LANG.items():
        lines = re.findall(r'<li><a class="shop-line" href="edition\.html\?lang=([\w-]+)&amp;work=([\w-]+)" data-work="([\w-]+)">(.*?)</a></li>', lists.get(locale, ""), re.S)
        if [work for _lang, _href, work, _markup in lines] != list(poem_of):
            errors.append(f"{lang}: {len(lines)} lines for {len(works)} editions, or out of order")
            continue
        errors += [f"{lang} {work}: the line leads to {href} in {to}" for to, href, work, _markup in lines if (to, href) != (lang, work)]
        called = {work: text(cell("rl-t", markup)) for _lang, _href, work, markup in lines}
        named = {work: text(re.search(r"<b>(.*?)</b>", markup, re.S)[1]) for _lang, _href, work, markup in lines}
        read = collections.Counter(text(cell("rl-no", markup)) + " " + called[work] for _lang, _href, work, markup in lines)
        errors += [f"{lang}: {times} lines read “{line}”" for line, times in read.items() if times > 1]
        for work, poem in poem_of.items():  # drafts sold under names of their own say which poem they are drafts of
            if len({named[other] for other in named if poem_of[other] == poem}) > 1 and LIB.title(poem, locale) not in called[work]:
                errors.append(f"{lang} {work}: “{called[work]}” does not say it is a draft of {LIB.title(poem, locale)}")
        for work in works:
            if work["form"] == "qu" and " · " not in named[work["id"]]:
                errors.append(f"{lang} {work['id']}: “{named[work['id']]}” is the tune of a qu without its mode")
            label = LIB.versions[work["version_id"]]["label"]
            if label["zh"].startswith("又稿") and further[locale] not in called[work["id"]].lower():
                errors.append(f"{lang} {work['id']}: “{called[work['id']]}” is not called {further[locale]}")
        for sheet in re.findall(r"<ol\b[^>]*>(.*?)</ol>", lists[locale], re.S):
            rates = re.match(r'<li class="rl-key">(.*?)</li>', sheet, re.S)
            if not rates or sum(bool(text(rate)) for rate in re.findall(r'<span class="rl-[np]">(.*?)</span>', rates[1], re.S)) != 4:
                errors.append(f"{lang}: a row of the sheet begins without its rates")
    return errors


def the_shop_stands_under_the_site_header() -> list[str]:
    """The same six words to the same places, the languages and the reading options."""
    entries = lambda source: re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.search(r'<nav class="z-nav".*?</nav>', source, re.S)[0], re.S)
    errors, site = [], entries(PAGES[ROOT / "zh/about.html"])
    for name in ("shop", "edition", "order"):
        source = PAGES[ROOT / f"poetry-voucher/{name}.html"]
        header = re.search(r'<header class="z-top">.*?</header>', source, re.S)
        if not header or len(site) != 6 or entries(header[0]) != site:
            errors.append(f"{name}.html: the navigation is not the site's")
        elif 'class="reading-tools' not in header[0] or header[0].count('data-locale="') != 7:
            errors.append(f"{name}.html: the header lacks the reading options or a language")
        if re.search(r'\sstyle="', source):
            errors.append(f"{name}.html: an inline style, which its own security policy refuses")
    return errors


def the_next_99_stays_with_its_word() -> list[str]:
    """“.99” alone on a line is not a price: a no-break space holds it to the word before."""
    sources = {f"price list, {locale}": source for locale, source in price_lists().items()}
    sources["shop-copy.js"] = (CONTENT / "poetry-voucher-app/shop-copy.js").read_text(encoding="utf-8")
    return [f"{name}: “{found}” can break before the pence" for name, source in sources.items() for found in re.findall(r"\w+ [.,]99", source)]


def the_shop_keeps_no_idle_copy() -> list[str]:
    app = CONTENT / "poetry-voucher-app"
    keys = re.findall(r"(?<![\w'\"])([A-Za-z]\w*):\[['\"]", (app / "shop-copy.js").read_text(encoding="utf-8"))
    used = "".join((app / name).read_text(encoding="utf-8") for name in ("shop.js", "order-reading.js", "h10-print.js", "gallery.js", "i18n.js"))
    used += (ROOT / "templates/poetry-voucher-shop.html").read_text(encoding="utf-8")
    composed = {"translation" + code for code in ("En", "Ja", "De", "Fr", "Ru")}
    if len(keys) < 40:
        return [f"shop-copy.js: only {len(keys)} lines read"]
    return [f"shop-copy.js: nothing shows {key}" for key in keys if key not in composed and not re.search("['\"]" + key + "['\"]", used)]


def handwritten(locale: str) -> list[tuple[str, str, str]]:
    """(file, key, text) of the copy written by hand in one language, before the library names the works."""
    files = [f"locales/{locale}.json", f"design/{locale}.json"] + ["about-site.json", "contexts.json", "poetry-voucher.json", "first-love-public.json"]
    lines: list[tuple[str, str, str]] = []

    def walk(name: str, value: object, key: str) -> None:
        if isinstance(value, dict):
            for part, item in value.items():
                walk(name, item, f"{key}.{part}" if key else part)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(name, item, f"{key}.{index}")
        elif isinstance(value, str) and value:
            lines.append((name, key, value))

    for name in files:
        data = json.loads((CONTENT / name).read_text(encoding="utf-8"))
        walk(name, data if "/" in name else data[locale], "")
    return lines


# A number such as B3 or A10. Kana and Chinese characters are word characters too, so a word boundary misses B3 beside them.
POEM_NUMBER = r"(?<![A-Za-zА-Яа-яЁё0-9%/#=_.-])[{letters}]\d{{1,2}}(?![0-9A-Za-z%-])"


def works_are_named_by_the_library() -> list[str]:
    """Copy writes {jia-yi-b3}; the library says B3, 乙三 or Б3, and the title of a poem as its own page has it."""
    errors = []
    for path, source in PAGES.items():
        locale = path.relative_to(ROOT).parts[0]
        if locale not in {"zh", "zh-hans", "ja", "ru"}:
            continue
        body = re.sub(r"<(script|style)\b.*?</\1>", "", source, flags=re.S)
        words = html.unescape(" | ".join([re.sub(r"<[^>]+>", "|", body)] + re.findall(r'\b(?:aria-label|title|alt)="([^"]*)"', body)))
        # A translated title may quote a number as its poem does.
        for quoted in {found for tid in LIB.texts for found in re.findall(r"\w+ [AB]\d{1,2}", (LIB.edition(tid, locale) or {"title": ""})["title"])}:
            words = words.replace(quoted, "")
        for found in re.finditer(POEM_NUMBER.format(letters="AB"), words):
            errors.append(f"{rel(path)}: “{words[max(0, found.start() - 14):found.end() + 14].strip()}” has a number in Latin letters")
    for locale in HTML_LANG:
        written = [re.escape(LIB.collections["jia-yi"]["title"][locale]), re.escape(LIB.data["roof_title"][locale]),
                   "The Roof Splits Open", "Poetry Voucher", POEM_NUMBER.format(letters="ABАБ"), "[甲乙][一二三四五六七八九十]"]
        if locale == "ja":
            written += ["甲と乙", "詩の券", "First Love(?! \\(Miike)"]
        for name, key, text in handwritten(locale):
            found = re.search("|".join(written), text)
            if found and not key.endswith(("href", "id")) and (name, key) != ("poetry-voucher.json", "title"):
                errors.append(f"{name} {locale} {key}: writes “{found[0]}” by hand")
    for name in ("i18n.js", "shop-copy.js"):
        if "詩の券" in (CONTENT / "poetry-voucher-app" / name).read_text(encoding="utf-8"):
            errors.append(f"{name}: the voucher is called 詩の券, 詩券 everywhere else")
    return errors


# Shown only when a measured page has a rule, padding or lines set too tight for a sample, or a record another credit.
SHOWN_ON_CONDITION = {"rule_label", "padding_label", "sample_leading", "credit_label"}


def every_line_of_copy_is_shown() -> list[str]:
    letters = lambda text: re.sub(r"[\W_]+", "", text)
    errors = []
    for locale in HTML_LANG:
        sources = [source for path, source in PAGES.items() if (path.relative_to(ROOT).parts[0] == locale if locale != "en" else path.relative_to(ROOT).parts[0] not in HTML_LANG)]
        sources.append(price_lists().get(locale, ""))  # the shop has every language at one address
        shown = letters(html.unescape(" ".join(re.sub(r"<[^>]+>", "", source) + " ".join(re.findall(r'="([^"]*)"', source)) for source in sources)))
        for name, key, text in handwritten(locale):
            last = key.rsplit(".", 1)[-1]
            if last in {"id", "href", "number", "feature"} | SHOWN_ON_CONDITION:
                continue
            for part in re.split(r"\[\[[a-z-]+\]\]|\{[a-z]+\}", re.sub(r"</?em>|^\d\d / ", "", str(LIB.named(text, locale)))):
                if letters(html.unescape(part)) not in shown:
                    errors.append(f"{name} {locale} {key}: no page shows “{part.strip()[:50]}”")
    return errors


FULL_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def numbers_and_dates_follow_the_language() -> list[str]:
    """A decimal comma in German, French and Russian; one way of writing a day in the prose of each language."""
    odd = {"en": rf"\b\d{{1,2}} (?!{FULL_MONTHS})[A-Z][a-z]+ \d{{4}}\b", "de": r"\b\d{1,2}\.\d{1,2}\.\d{4}\b", "ru": r"\b\d{1,2}\.\d{1,2}\.\d{4}\b",
           "fr": r"\b\d{1,2}/\d{1,2}/\d{4}\b", "zh": r"\d{4} 年|年 \d", "zh-hans": r"\d{4} 年|年 \d", "ja": r"\d{4} 年|年 \d"}
    errors = []
    for path, source in PAGES.items():
        parts = path.relative_to(ROOT).parts
        locale = parts[0] if parts[0] in HTML_LANG else "en"
        if "writing" in parts and "first-love" not in parts or parts[0] in {"docs", "mail-assistant"}:
            continue
        text = html.unescape(re.sub(r"<[^>]+>", "|", re.sub(r"<svg.*?</svg>", "", main_html(source), flags=re.S)))
        pattern = odd[locale] + (r"|(?<![\w£.])[+−-]?\d{1,3}\.\d+(?![\w./])" if locale in {"de", "fr", "ru"} else "")
        for found in re.finditer(pattern, text):
            if text[max(0, found.start() - 6):found.start()] != "OAuth ":
                errors.append(f"{rel(path)}: “{text[max(0, found.start() - 12):found.end() + 8].strip()}”")
    return errors


def traditional_copy_writes_a_word_one_way() -> list[str]:
    """Hong Kong forms in the Traditional Chinese copy; poems, their notes and the essays are left alone."""
    other = {"閱": "閲", "什麼": "甚麼", "結帳": "結賬", "數位": "數碼", "字級": "字號", "說": "説", "公開記錄": "公開紀錄", "Cinemetrics 記錄": "Cinemetrics 紀錄"}
    lines = handwritten("zh") + [("poetry/ui.json", key, text) for key, text in json.loads((CONTENT / "poetry/ui.json").read_text(encoding="utf-8"))["zh"].items()]
    lines += [(path.name, key, str(text)) for path in sorted(CONTENT.glob("essay-*.json"))
              for key, text in json.loads(path.read_text(encoding="utf-8"))["zh"].items()]
    lines += [(name, "", (ROOT / name).read_text(encoding="utf-8")) for name in (
        "content/poetry-voucher-app/i18n.js", "content/poetry-voucher-app/shop-copy.js", "templates/poetry-voucher-shop.html", "templates/poetry-voucher-studio.html")]
    return [f"{name} {key}: {word}, elsewhere {settled}" for name, key, text in lines for word, settled in other.items() if word in text]


def a_thing_has_one_name_on_every_page() -> list[str]:
    """The shop's reading options are the site's, First Love is introduced by one line, and Chinese and Japanese
    headings repeat the word in the navigation."""
    order = ("zh", "en", "zh-hans", "ja", "de", "fr", "ru")
    copy = {locale: json.loads((CONTENT / "locales" / f"{locale}.json").read_text(encoding="utf-8")) for locale in order}
    shop = (CONTENT / "poetry-voucher-app/i18n.js").read_text(encoding="utf-8")
    errors = []
    for key in copy["en"]["common"]["reading"]:
        row = [copy[locale]["common"]["reading"][key] for locale in order]
        if json.dumps(row, ensure_ascii=False, separators=(",", ":")) not in shop:
            errors.append(f"i18n.js: the shop does not translate the reading option “{row[1]}” as the site does")
        for name in ("poetry-voucher/shop.html", "templates/poetry-voucher-studio.html"):
            if f">{row[0]}<" not in (ROOT / name).read_text(encoding="utf-8"):
                errors.append(f"{name}: the reading option “{row[0]}” is worded differently")
    study = json.loads((CONTENT / "first-love-public.json").read_text(encoding="utf-8"))
    for locale in order:
        if copy[locale]["home"]["writing"]["first_love_meta"] != study[locale]["eyebrow"]:
            errors.append(f"{locale}: First Love is “{copy[locale]['home']['writing']['first_love_meta']}” on the home page, “{study[locale]['eyebrow']}” on its own")
    for locale in ("zh", "zh-hans", "ja"):
        home, nav = copy[locale]["home"], copy[locale]["common"]["nav"]
        for key in ("photo", "writing", "ci", "other"):
            title = home["other"]["title"] if key == "other" else home["sections"][key]["title"]
            if nav[key] != title:
                errors.append(f"{locale}: “{nav[key]}” in the navigation, “{title}” over the section")
    return errors


# ── the study of the studios: its numbers stand under its plates, where they say what they measure ──
def the_study_keeps_its_numbers_in_the_captions() -> list[str]:
    errors = []
    for locale in LANGS:
        name, source = page(locale, "")
        article = re.search(r'<article class="[^"]*z-feature.*?</article>', source, re.S).group()
        captions = " ".join(re.findall(r"<figcaption>(.*?)</figcaption>", article, re.S)).replace(",", ".")
        errors += [f"{name}: {number} is not in a caption" for number in ("39", "0.365", "0.72", "0.0062") if number not in captions]
        if "z-datum" in article:
            errors.append(f"{name}: a row of bare numbers")
    return errors


def drafts_cost_the_same_everywhere() -> list[str]:
    """On the home page, on the project page and in the shop's English price list."""
    errors, listed = [], re.findall(r'data-work="roof-splits-draft-[12]">.*?<span class="rl-p">(.*?)</span>', price_lists().get("en", ""), re.S)
    for locale in LANGS:
        (home, front), (project, notes) = page(locale, ""), page(locale, "poetry-voucher/")
        block = re.search(r'<div class="z-two">.*?</div>', front, re.S)
        asked = re.findall(r"<b>(£[\d.]+)</b>", block.group()) if block else []
        priced = re.findall(r'<p class="pv-price">.*?(£[\d.]+)</p>', notes)
        if len(asked) != 2 or asked != priced or asked != listed:
            errors.append(f"{home} asks {asked}, {project} {priced}, the shop {listed}")
    return errors


RULES = (
    excerpts_end_between_words,
    titles_and_descriptions_are_distinct,
    poem_descriptions_quote_the_poem,
    live_pages_skip_retired_addresses,
    sections_are_numbered_one_way,
    home_names_the_latest_ci,
    essays_keep_one_title,
    navigation_labels_agree,
    credits_say_a_name_once,
    translations_keep_the_settled_wording,
    essays_are_dated_and_citable,
    poem_pages_describe_a_work,
    sitemaps_agree_and_carry_dates,
    only_english_essays_can_be_translated,
    first_photograph_loads_at_once,
    privacy_page_has_a_contact,
    repository_holds_no_local_paths,
    unused_originals_are_not_published,
    feed_carries_every_essay_and_poem,
    every_page_has_its_own_card,
    small_pixel_faces_carry_the_catalogue,
    works_are_named_by_the_library,
    every_line_of_copy_is_shown,
    numbers_and_dates_follow_the_language,
    traditional_copy_writes_a_word_one_way,
    a_thing_has_one_name_on_every_page,
    the_study_keeps_its_numbers_in_the_captions,
    drafts_cost_the_same_everywhere,
    a_further_draft_goes_by_one_name,
    every_poem_has_its_line_in_the_price_list,
    the_shop_stands_under_the_site_header,
    the_next_99_stays_with_its_word,
    the_shop_keeps_no_idle_copy,
)


def main() -> int:
    failed = 0
    for rule in RULES:
        errors = rule()
        if errors:
            failed += 1
            print(f"✗ {rule.__name__}: {len(errors)}", file=sys.stderr)
            for error in errors[:12]:
                print(f"    {error}", file=sys.stderr)
            if len(errors) > 12:
                print(f"    … and {len(errors) - 12} more", file=sys.stderr)
    if failed:
        print(f"publishedcheck: ok=0 code=3 reason=rules {failed} of {len(RULES)} fail", file=sys.stderr)
        return 3
    print(f"publishedcheck: {len(RULES)} rules hold over {len(PAGES)} pages, {len(INDEXABLE)} of them indexable")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        print("publishedcheck: ok=0 code=1 reason=unexpected", file=sys.stderr)
        raise
    raise SystemExit(code)
