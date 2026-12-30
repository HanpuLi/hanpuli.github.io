"""Generate the public First Love overview and legacy-link landing pages."""

from __future__ import annotations

import html
import json
from pathlib import Path

import asset_versions
import page_dates
import zi_layout as ZI

RETIRED_READER_URL = "https://node.tail95239f.ts.net:10000/first-love-reader/v/first-love-v113-2026-08-27/"
PAGES = ("request", "status", "read")
NAV_ITEMS = (("01", "writing", "writing"), ("02", "ci", "ci"), ("03", "work", "work"),
             ("04", "photo", "photo"), ("05", "other", "other-work"), ("06", "profile", "profile"))


def path_for(locale_id: str, page: str) -> str:
    base = "" if locale_id == "en" else f"/{locale_id}"
    tail = "" if page == "request" else f"{page}/"
    return f"{base}/writing/first-love/{tail}"


def _home(locale_id: str) -> str:
    return "/" if locale_id == "en" else f"/{locale_id}/"


def _standard_page(locale_id: str, page: str) -> str:
    return f"/{page}.html" if locale_id == "en" else f"/{locale_id}/{page}.html"


def _language_nav(languages: list[dict], locale_id: str, page: str) -> str:
    rows = []
    for language in languages:
        lid = language["id"]
        short = html.escape(language["short"])
        label = html.escape(language["label"], quote=True)
        lang = html.escape(language["html_lang"], quote=True)
        visible = f'<span class="language-short" aria-hidden="true">{short}</span>'
        if lid == locale_id:
            rows.append(f'<span class="current" lang="{lang}" aria-current="page" title="{label}">{visible}<span class="visually-hidden">{label}</span></span>')
        else:
            rows.append(f'<a href="{html.escape(path_for(lid, page), quote=True)}" hreflang="{lang}" lang="{lang}" aria-label="{ZI.language_name(language)}" title="{label}">{visible}</a>')
    return "\n        ".join(rows)


def _portfolio_nav(locale_id: str, locale: dict) -> str:
    home = _home(locale_id)
    rows = []
    for _number, key, anchor in NAV_ITEMS:
        label = html.escape(locale["common"]["nav"][key])
        href = f"{home}poetry/" if key == "ci" else home + "#" + anchor
        rows.append(ZI.nav_item(key, label, locale_id, href, key == "writing"))
    return "\n      ".join(rows)


def _card(site: str) -> str:
    cards = json.loads((Path(__file__).resolve().parents[1] / "assets/social/cards.json").read_text(encoding="utf-8"))
    return f"{site}/assets/social/{cards.get('first-love', 'first-love.png')}"


def _social_meta(
    site: str,
    languages: list[dict],
    language: dict,
    title: str,
    description: str,
    url: str,
) -> str:
    full_title = f"{title} · Hanpu Li"
    image = _card(site)
    alternate_locales = "\n".join(
        f'<meta property="og:locale:alternate" content="{html.escape(item["og_locale"], quote=True)}">'
        for item in languages
        if item["id"] != language["id"]
    )
    return (
        '<meta property="og:type" content="article">\n'
        '<meta property="og:site_name" content="Hanpu Li">\n'
        f'<meta property="og:title" content="{html.escape(full_title, quote=True)}">\n'
        f'<meta property="og:description" content="{html.escape(description, quote=True)}">\n'
        f'<meta property="og:image" content="{html.escape(image, quote=True)}">\n'
        '<meta property="og:image:type" content="image/png">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        f'<meta property="og:image:alt" content="{html.escape(full_title, quote=True)}">\n'
        f'<meta property="og:url" content="{html.escape(url, quote=True)}">\n'
        f'<meta property="og:locale" content="{html.escape(language["og_locale"], quote=True)}">\n'
        f'{alternate_locales}\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="twitter:title" content="{html.escape(full_title, quote=True)}">\n'
        f'<meta name="twitter:description" content="{html.escape(description, quote=True)}">\n'
        f'<meta name="twitter:image" content="{html.escape(image, quote=True)}">\n'
        f'<meta name="twitter:image:alt" content="{html.escape(full_title, quote=True)}">\n'
        '<link rel="alternate" type="application/atom+xml" title="Hanpu Li" href="/feed.xml">'
    )


def _structured_data(
    site: str,
    languages: list[dict],
    identity: dict,
    language: dict,
    title: str,
    description: str,
    url: str,
    data: dict,
    dates: dict,
) -> str:
    person_id = f"{site}/#person"
    website_id = f"{site}/#website"
    payload = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Person",
                "@id": person_id,
                "name": identity["primary_name"],
                "alternateName": [identity["chinese_name"], *identity["alternate_names"]],
                "url": identity["site_url"],
                "image": f"{site}/assets/site-icon-512.png",
                "sameAs": identity["same_as"],
                "knowsAbout": identity["knows_about"],
            },
            {
                "@type": "WebSite",
                "@id": website_id,
                "url": identity["site_url"],
                "name": identity["primary_name"],
                "image": f"{site}/assets/site-icon-512.png",
                "publisher": {"@id": person_id},
                "inLanguage": [item["html_lang"] for item in languages],
            },
            {
                "@type": "Article",
                "@id": f"{url}#article",
                "url": url,
                "name": f"{title} · Hanpu Li",
                "headline": title,
                "description": description,
                "image": _card(site),
                "isPartOf": {"@id": website_id},
                "inLanguage": language["html_lang"],
                "author": {"@id": person_id},
                "datePublished": dates["published"],
                "dateModified": dates["revised"],
            },
            {
                "@type": "SoftwareSourceCode",
                "@id": data["concept_doi_url"],
                "url": data["concept_doi_url"],
                "identifier": data["concept_doi_url"],
                "name": data["title"],
                "version": data["version"],
                "codeRepository": data["repository_url"],
                "license": data["license_url"],
                "author": {"@id": person_id},
                "publisher": {"@type": "Organization", "name": "Zenodo"},
            },
        ],
    }
    return (
        '<script type="application/ld+json">\n'
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + "\n</script>"
    )


def _reading_tools(locale: dict, locale_id: str = "en") -> str:
    reading = locale["common"]["reading"]
    options = (("sans", "sans"), ("dyslexia", "dyslexia"), ("large", "large"), ("spacing", "spacing"),
               ("measure", "measure"), ("simple", "simple"),
               ("motion", "motion"), ("contrast", "contrast"))
    controls = "\n".join(
        '<label class="reading-option">'
        f'<input type="checkbox" data-reading-pref="{name}"><span>{html.escape(reading[key])}</span></label>'
        for name, key in options
    )
    label = html.escape(reading["label"])
    return (
        f'<aside class="reading-tools" aria-label="{html.escape(reading["label"], quote=True)}"><details>'
        f'<summary><span class="reading-tools-mark" lang="{ZI.han_lang(locale_id)}" aria-hidden="true">{"读" if locale_id == "zh-hans" else "讀"}</span>'
        f'<span class="reading-tools-label" aria-hidden="true">{label}</span>'
        f'<span class="visually-hidden">{label}</span></summary>'
        f'<div class="reading-panel"><fieldset><legend>{html.escape(reading["title"])}</legend>'
        f'<p class="reading-description">{html.escape(reading["description"])}</p>{controls}'
        f'</fieldset><button type="button" class="reading-reset" data-reading-reset>{html.escape(reading["reset"])}</button>'
        '</div></details></aside>'
    )


def _data_note(copy: dict, data: dict) -> str:
    note, anchor = copy["data_note"], copy["data_record_anchor"]
    if note.count(anchor) != 1:
        raise RuntimeError("First Love data_record_anchor must occur exactly once in data_note")
    before, after = note.split(anchor)
    link = f'<a href="{html.escape(data["cinemetrics_record_url"], quote=True)}">{html.escape(anchor)}</a>'
    return f"{html.escape(before)}{link}{html.escape(after)}"


def _record(copy: dict, english: dict, url: str, dates: dict, locale_id: str) -> str:
    """When the abstract appeared, and how to cite it: always by its English title and address."""
    shown = html.escape(copy["dates"])
    for key, value in dates.items():
        shown = shown.replace("{" + key + "}", page_dates.time_tag(value, locale_id))
    label = html.escape(copy["cite_label"]) + (" " if locale_id == "en" else ZI.label_colon(locale_id))
    cited = page_dates.citation(html.escape(english["title"]), url, dates["published"], dates["revised"],
                                "abstract of a working manuscript")
    return (f'<p class="data-note essay-dates">{shown}</p>'
            f'<p class="data-note essay-cite">{label}<span lang="en-GB">{cited}</span></p>')


def render(
    site: str,
    languages: list[dict],
    locales: dict[str, dict],
    about: dict[str, dict],
    identity: dict,
    locale_id: str,
    page: str,
    copies: dict[str, dict],
    writing: dict,
) -> str:
    language = next(item for item in languages if item["id"] == locale_id)
    locale, copy = locales[locale_id], copies[locale_id]
    data, dates = writing["first_love_data"], writing["first_love_dates"]
    legacy = page != "request"
    title = copy["legacy_title"] if legacy else copy["title"]
    intro = copy["legacy_intro"] if legacy else copy["intro"]
    url = site + path_for(locale_id, page)
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{html.escape(item["html_lang"], quote=True)}" href="{html.escape(site + path_for(item["id"], page), quote=True)}">'
        for item in languages
    )
    alternates += f'\n<link rel="alternate" hreflang="x-default" href="{html.escape(site + path_for("en", page), quote=True)}">'
    if legacy:
        panel = (
            f'<section class="access-panel"><p><a class="access-action" '
            f'href="{html.escape(path_for(locale_id, "request"), quote=True)}">{html.escape(copy["read"])}</a></p></section>'
        )
    else:
        panel = (
            f'<section class="access-panel" aria-labelledby="abstract-heading">'
            f'<h2 id="abstract-heading">{html.escape(copy["abstract_label"])}</h2>'
            f'<p class="abstract-copy">{html.escape(copy["abstract"])}</p>'
            f'<p class="access-companion"><a href="https://github.com/HanpuLi/first-love-verification">'
            f'{html.escape(copy["verification"])}</a></p>'
            f'<p class="access-companion access-data">{html.escape(copy["data_label"])}'
            f'{"" if copy["data_label"].endswith("：") else " "}<a href="{html.escape(data["concept_doi_url"], quote=True)}">{html.escape(data["concept_doi_url"])}</a></p>'
            f'<p class="data-note">{_data_note(copy, data)}</p>'
            f'{_record(copy, copies["en"], site + path_for("en", page), dates, locale_id)}</section>'
        )
    robots = '<meta name="robots" content="noindex,noarchive,nosnippet">' if legacy else ""
    seo_meta = ""
    if not legacy:
        social_meta = _social_meta(
            site,
            languages,
            language,
            title,
            copy["description"],
            url,
        )
        structured_data = _structured_data(
            site,
            languages,
            identity,
            language,
            title,
            copy["description"],
            url,
            data,
            dates,
        )
        seo_meta = "\n" + social_meta + "\n" + structured_data
    home = _home(locale_id)
    about_href = _standard_page(locale_id, "about")
    return f'''<!DOCTYPE html>
<html lang="{html.escape(language["html_lang"], quote=True)}" translate="no">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="google" content="notranslate">
{robots}
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>{html.escape(title)} · Hanpu Li</title>
<meta name="description" content="{html.escape(copy["description"], quote=True)}">
<link rel="canonical" href="{html.escape(url, quote=True)}">
{alternates}{seo_meta}
<meta name="theme-color" content="#ecf0ef" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d1210" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/favicon.ico?v=20261225a">
<link rel="icon" href="/assets/site-icon-32.png?v=20261225a" type="image/png" sizes="32x32">
<link rel="icon" href="/assets/site-icon-64.png?v=20261225a" type="image/png" sizes="64x64">
<link rel="icon" href="/assets/site-icon-32-dark.png?v=20261225a" type="image/png" sizes="32x32" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/assets/site-icon-64-dark.png?v=20261225a" type="image/png" sizes="64x64" media="(prefers-color-scheme: dark)">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png?v=20261225a" sizes="180x180">
<link rel="manifest" href="/site.webmanifest?v=20261225a">
<meta name="application-name" content="Hanpu Li">
<meta name="apple-mobile-web-app-title" content="Hanpu Li">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<script src="/assets/accessibility.js"></script>
<link rel="stylesheet" href="/assets/site.css">
<link rel="stylesheet" href="/assets/first-love-public.css">
</head>
<body class="first-love-page locale-{html.escape(locale_id, quote=True)}">
<a class="skip-link" href="#main">{html.escape(locale["common"]["skip_content"])}</a>
<div class="wrap">
  <header class="z-top">
    <div class="z-strip"><nav class="z-langs" aria-label="{html.escape(locale["common"]["language_nav_label"], quote=True)}">{_language_nav(languages, locale_id, page)}</nav>
    {_reading_tools(locale, locale_id)}</div>
    <div class="z-bar">{ZI.brand(_home(locale_id), "Hanpu Li", "李函璞")}
    <nav class="z-nav" aria-label="{html.escape(locale["common"]["site_nav_label"], quote=True)}">{_portfolio_nav(locale_id, locale)}</nav></div>
  </header>
  <main id="main" tabindex="-1">
    <header class="first-love-hero"><div><p class="first-love-eyebrow">{html.escape(copy["eyebrow"].replace(" · ", "、" if locale_id in {"zh", "zh-hans", "ja"} else ", "))}</p><h1>{html.escape(title)}</h1></div><div class="first-love-copy"><p>{html.escape(intro)}</p></div></header>
    {panel}
  </main>
  <footer class="page-footer essay-footer"><p><a href="{html.escape(home, quote=True)}">Hanpu Li</a></p><p class="page-footer-context"><a href="{html.escape(home + "#writing", quote=True)}">{html.escape(locale["common"]["nav"]["writing"])}</a> <span aria-hidden="true">·</span> <a href="{html.escape(about_href, quote=True)}">{html.escape(about[locale_id]["footer_link"])}</a></p></footer>
</div>
</body>
</html>
'''


def build(root: Path, check: bool = False) -> list[Path]:
    languages = json.loads((root / "content/languages.json").read_text(encoding="utf-8"))
    copy = json.loads((root / "content/first-love-public.json").read_text(encoding="utf-8"))
    about = json.loads((root / "content/about-site.json").read_text(encoding="utf-8"))
    identity = json.loads((root / "content/identity.json").read_text(encoding="utf-8"))
    writing = json.loads((root / "content/shared.json").read_text(encoding="utf-8"))["writing"]
    locales = {item["id"]: json.loads((root / "content/locales" / f'{item["id"]}.json').read_text(encoding="utf-8")) for item in languages}
    expected = {item["id"] for item in languages}
    if set(copy) != expected:
        raise RuntimeError("First Love locale mismatch")
    keys = set(copy["en"])
    if any(set(values) != keys for values in copy.values()):
        raise RuntimeError("First Love copy schema mismatch")
    changed = []
    for language in languages:
        lid = language["id"]
        for page in PAGES:
            target = root / path_for(lid, page).lstrip("/") / "index.html"
            rendered = render(
                "https://hanpuli.github.io",
                languages,
                locales,
                about,
                identity,
                lid,
                page,
                copy,
                writing,
            )
            rendered = asset_versions.page("\n".join(line.rstrip() for line in rendered.splitlines()) + "\n")
            old = target.read_text(encoding="utf-8") if target.exists() else None
            if old != rendered:
                changed.append(target)
                if not check:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(rendered, encoding="utf-8")
    return changed
