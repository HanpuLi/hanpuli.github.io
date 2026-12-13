#!/usr/bin/env python3
"""Static integrity checks for the portfolio site.

Uses only the Python standard library so the same command runs locally and in
GitHub Actions. It deliberately checks repository-local references only; remote
links are not fetched.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
HTML_FILES = sorted(
    p for p in ROOT.rglob("*.html")
    if not set(p.relative_to(ROOT).parts).intersection({".git", "node_modules", ".worktrees", ".clb", "templates"})
    and p.name != "card.html"
)
SKIP_SCHEMES = {"http", "https", "mailto", "tel", "data", "javascript"}


class Document(HTMLParser):
    def __init__(self, path: Path) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path
        self.ids: list[str] = []
        self.refs: list[tuple[str, str, int]] = []
        self.errors: list[str] = []
        self.has_title = False
        self.has_viewport = False
        self.html_lang: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k.lower(): v for k, v in attrs}
        line, _ = self.getpos()
        if tag == "html":
            self.html_lang = values.get("lang")
        if tag == "meta" and values.get("name", "").lower() == "viewport":
            self.has_viewport = True
        if tag == "img" and not values.get("alt"):
            self.errors.append(f"{self.path.relative_to(ROOT)}:{line}: image missing non-empty alt text")
        ident = values.get("id")
        if ident:
            self.ids.append(ident)
        for key in ("href", "src"):
            value = values.get(key)
            if value:
                self.refs.append((key, value, line))
        for key in ("srcset", "imagesrcset"):
            value = values.get(key)
            if not value:
                continue
            for candidate in value.split(","):
                ref = candidate.strip().split(maxsplit=1)[0]
                if ref:
                    self.refs.append((key, ref, line))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_data(self, data: str) -> None:
        if getattr(self, "_in_title", False) and data.strip():
            self.has_title = True

    def handle_starttag_with_title(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def unknown_decl(self, data: str) -> None:
        pass

    def handle_decl(self, decl: str) -> None:
        pass

    def feed(self, data: str) -> None:
        self._in_title = False
        # HTMLParser does not expose title contents specially, so track title tags
        # while preserving its ordinary parsing behavior.
        original = self.handle_starttag
        def wrapped(tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag == "title":
                self._in_title = True
            original(tag, attrs)
        self.handle_starttag = wrapped  # type: ignore[method-assign]
        try:
            super().feed(data)
        finally:
            self.handle_starttag = original  # type: ignore[method-assign]


def local_target(source: Path, ref: str) -> tuple[Path, str] | None:
    parsed = urlsplit(ref)
    if parsed.scheme.lower() in SKIP_SCHEMES or parsed.netloc:
        return None
    raw_path = unquote(parsed.path)
    if not raw_path:
        return source, unquote(parsed.fragment)
    if raw_path.startswith("/"):
        target = ROOT / raw_path.lstrip("/")
    else:
        target = source.parent / raw_path
    if raw_path.endswith("/"):
        target = target / "index.html"
    return target.resolve(), unquote(parsed.fragment)


def check_raw_ampersands(path: Path, text: str, errors: list[str]) -> None:
    """Reject unescaped ampersands in HTML markup/text, excluding script/style data."""
    # Parse raw-text elements rather than approximating HTML end tags with a
    # regular expression. Masking preserves line positions in diagnostics.
    class RawTextMasker(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=False)
            self.starts = [0] + [i + 1 for i, char in enumerate(text) if char == "\n"]
            self.open_element: tuple[str, int] | None = None
            self.spans: list[tuple[int, int]] = []

        def position(self) -> int:
            line, column = self.getpos()
            return self.starts[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag in {"script", "style"} and self.open_element is None:
                self.open_element = (tag, self.position())

        def handle_startendtag(self, tag, attrs):
            # HTML raw-text elements are not void elements, even with '/>'.
            self.handle_starttag(tag, attrs)

        def handle_endtag(self, tag):
            if self.open_element and tag == self.open_element[0]:
                end = text.find(">", self.position())
                self.spans.append((self.open_element[1], len(text) if end < 0 else end + 1))
                self.open_element = None

    parser = RawTextMasker()
    parser.feed(text)
    parser.close()
    if parser.open_element:
        parser.spans.append((parser.open_element[1], len(text)))
    masked = list(text)
    for start, end in parser.spans:
        masked[start:end] = ["\n" if char == "\n" else " " for char in text[start:end]]
    inspectable = "".join(masked)
    for match in re.finditer(r"&(?!#\d+;|#x[0-9a-f]+;|[a-z][a-z0-9]+;)", inspectable, re.I):
        line = inspectable.count("\n", 0, match.start()) + 1
        errors.append(f"{path.relative_to(ROOT)}:{line}: raw ampersand must be encoded as &amp;")


def check_json_ld(path: Path, text: str, errors: list[str]) -> None:
    for match in re.finditer(
        r'<script\s+type="application/ld\+json"[^>]*>\s*(.*?)\s*</script>',
        text,
        flags=re.I | re.S,
    ):
        try:
            json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            line = text.count("\n", 0, match.start(1)) + exc.lineno
            errors.append(
                f"{path.relative_to(ROOT)}:{line}: invalid JSON-LD: {exc.msg}"
            )


def check_css(errors: list[str]) -> None:
    url_re = re.compile(r"url\((['\"]?)([^)'\"]+)\1\)")
    for css in ROOT.rglob("*.css"):
        if set(css.relative_to(ROOT).parts).intersection({".git", "node_modules", ".worktrees", ".clb"}):
            continue
        text = css.read_text(encoding="utf-8")
        for match in url_re.finditer(text):
            ref = match.group(2).strip()
            parsed = urlsplit(ref)
            if parsed.scheme or parsed.netloc or ref.startswith("data:"):
                continue
            target = ((ROOT / unquote(parsed.path).lstrip('/')) if parsed.path.startswith('/')
                      else (css.parent / unquote(parsed.path))).resolve()
            if not target.exists():
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{css.relative_to(ROOT)}:{line}: missing CSS asset {ref!r}")


def png_dimensions(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()[:24]
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def check_web_app(errors: list[str]) -> None:
    manifest_path = ROOT / "site.webmanifest"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"site.webmanifest: cannot read valid JSON: {exc}")
        return

    expected_values = {
        "id": "/",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ecf0ef",
        "theme_color": "#ecf0ef",
    }
    for key, expected in expected_values.items():
        if manifest.get(key) != expected:
            errors.append(f"site.webmanifest: {key} must be {expected!r}")

    expected_icons = {
        ("192x192", "any"): (ROOT / "assets/site-icon-192.png", (192, 192)),
        ("512x512", "any"): (ROOT / "assets/site-icon-512.png", (512, 512)),
        ("512x512", "maskable"): (ROOT / "assets/site-icon-maskable-512.png", (512, 512)),
    }
    actual_icons: dict[tuple[str, str], Path] = {}
    for icon in manifest.get("icons", []):
        if not isinstance(icon, dict):
            continue
        src = str(icon.get("src", ""))
        target_info = local_target(manifest_path, src)
        if target_info is None:
            errors.append(f"site.webmanifest: icon must be local: {src!r}")
            continue
        actual_icons[(str(icon.get("sizes", "")), str(icon.get("purpose", "")))] = target_info[0]
    if set(actual_icons) != set(expected_icons):
        errors.append(
            "site.webmanifest: icon size/purpose set does not match the 192, 512 and maskable contract"
        )
    for key, (expected_path, expected_size) in expected_icons.items():
        path = actual_icons.get(key)
        if path != expected_path.resolve():
            errors.append(f"site.webmanifest: {key} points to {path}, expected {expected_path}")
            continue
        if not path.is_file() or png_dimensions(path) != expected_size:
            errors.append(f"site.webmanifest: {path.relative_to(ROOT)} is not a {expected_size[0]} px PNG")

    favicon = ROOT / "favicon.ico"
    if not favicon.is_file() or favicon.read_bytes()[:4] != b"\x00\x00\x01\x00":
        errors.append("favicon.ico: missing or invalid ICO header")

    required_head = (
        '<link rel="icon" href="/favicon.ico?v=20261008a">',
        'assets/site-icon-32.png?v=20261008a',
        'assets/site-icon-64.png?v=20261008a',
        'assets/site-icon-32-dark.png?v=20261008a',
        'assets/site-icon-64-dark.png?v=20261008a',
        'assets/apple-touch-icon.png?v=20261008a',
        '<link rel="manifest" href="/site.webmanifest?v=20261008a">',
        '<meta name="application-name" content="Hanpu Li">',
    )
    for path in HTML_FILES:
        # Embedded, noindex kanbun visual subdocuments are not standalone
        # portfolio pages or installed web-app entry points. All other HTML
        # validation still applies to them, including their local assets.
        if path.is_relative_to(ROOT / 'assets/kanbun-viewer/works'):
            continue
        source = path.read_text(encoding="utf-8")
        for marker in required_head:
            if marker not in source:
                errors.append(f"{path.relative_to(ROOT)}: missing shared app/icon marker {marker!r}")


def check_discovery(errors: list[str]) -> None:
    """Keep indexable routes, search metadata, robots.txt and sitemap.xml aligned."""
    languages = json.loads((ROOT / "content" / "languages.json").read_text(encoding="utf-8"))
    essays = json.loads((ROOT / "content" / "essays.json").read_text(encoding="utf-8"))["essays"]
    identity = json.loads((ROOT / "content" / "identity.json").read_text(encoding="utf-8"))
    base_url = identity["site_url"].rstrip("/")

    verification = str(identity.get("google_site_verification", "")).strip()
    if not verification:
        errors.append("content/identity.json: missing google_site_verification")
    else:
        root_source = (ROOT / "index.html").read_text(encoding="utf-8")
        verification_values = re.findall(
            r'<meta\s+name="google-site-verification"\s+content="([^"]+)"',
            root_source,
            flags=re.I,
        )
        if verification_values != [verification]:
            errors.append(
                "index.html: Google Search Console verification meta must occur exactly once "
                "and match content/identity.json"
            )

    def standard_url(locale_id: str, page: str) -> str:
        prefix = "" if locale_id == "en" else f"/{locale_id}"
        if page == "index":
            return base_url + ("/" if not prefix else f"{prefix}/")
        if page == "poetry-voucher":
            return f"{base_url}{prefix}/poetry-voucher/"
        return f"{base_url}{prefix}/{page}.html"

    def essay_url(locale_id: str, slug: str) -> str:
        prefix = "" if locale_id == "en" else f"/{locale_id}"
        return f"{base_url}{prefix}/writing/{slug}/"

    def first_love_url(locale_id: str) -> str:
        prefix = "" if locale_id == "en" else f"/{locale_id}"
        return f"{base_url}{prefix}/writing/first-love/"

    families: list[dict[str, str]] = []
    for page in ("index", "about", "contexts", "photographs", "poetry-voucher"):
        families.append({language["id"]: standard_url(language["id"], page) for language in languages})
    from poetry_library import Library
    library=Library(ROOT)
    for route in library.routes():
        if route!='summer-2017':
            families.append({language['id']:base_url+library.path(route,language['id']) for language in languages})
    for essay in essays:
        families.append({
            language["id"]: essay_url(language["id"], essay["slug"])
            for language in languages
        })
    families.append({language["id"]: first_love_url(language["id"]) for language in languages})
    families.append({
        language["id"]: f"{base_url}{'' if language['id'] == 'en' else '/' + language['id']}/poetry/summer-2017/"
        for language in languages
    })

    expected_alternates: dict[str, dict[str, str]] = {}
    for family in families:
        alternates = {
            language["html_lang"]: family[language["id"]]
            for language in languages
        }
        alternates["x-default"] = family["en"]
        for location in family.values():
            expected_alternates[location] = alternates

    expected = set(expected_alternates)
    sitemap = ROOT / "sitemap.xml"
    try:
        tree = ET.parse(sitemap)
    except (ET.ParseError, OSError) as exc:
        errors.append(f"sitemap.xml: cannot parse sitemap: {exc}")
        return

    namespace = {
        "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
        "xhtml": "http://www.w3.org/1999/xhtml",
    }
    url_nodes = tree.findall("sm:url", namespace)
    locations: list[str] = []
    for url_node in url_nodes:
        loc_node = url_node.find("sm:loc", namespace)
        location = (loc_node.text or "").strip() if loc_node is not None else ""
        if not location:
            errors.append("sitemap.xml: url entry missing non-empty loc")
            continue
        locations.append(location)

        links = url_node.findall("xhtml:link", namespace)
        pairs = [
            (link.attrib.get("hreflang", ""), link.attrib.get("href", ""))
            for link in links
            if link.attrib.get("rel") == "alternate"
        ]
        hreflangs = [lang for lang, _href in pairs]
        duplicates = sorted({lang for lang in hreflangs if hreflangs.count(lang) > 1})
        for hreflang in duplicates:
            errors.append(
                f"sitemap.xml: {location!r} has duplicate hreflang {hreflang!r}"
            )

        expected_for_url = expected_alternates.get(location)
        if expected_for_url is not None:
            actual_for_url = dict(pairs)
            if actual_for_url != expected_for_url:
                errors.append(
                    f"sitemap.xml: hreflang set for {location!r} does not match "
                    "the complete reciprocal locale family"
                )

    duplicates = sorted({url for url in locations if locations.count(url) > 1})
    for url in duplicates:
        errors.append(f"sitemap.xml: duplicate URL {url!r}")

    actual = set(locations)
    for url in sorted(expected - actual):
        errors.append(f"sitemap.xml: missing generated portfolio URL {url!r}")
    for url in sorted(actual - expected):
        errors.append(f"sitemap.xml: unexpected URL {url!r}")

    def local_file(url: str) -> Path:
        path = unquote(urlsplit(url).path)
        relative = path.lstrip("/")
        if not relative or path.endswith("/"):
            return ROOT / relative / "index.html"
        return ROOT / relative

    for location in sorted(expected & actual):
        target = local_file(location)
        if not target.is_file():
            errors.append(f"sitemap.xml: {location!r} maps to missing {target.relative_to(ROOT)}")
            continue
        source = target.read_text(encoding="utf-8")
        rel = target.relative_to(ROOT)

        canonicals = re.findall(
            r'<link\s+rel="canonical"\s+href="([^"]+)"',
            source,
            flags=re.I,
        )
        if canonicals != [location]:
            errors.append(
                f"{rel}: canonical must be exactly {location!r}, got {canonicals!r}"
            )
        robots_matches = re.findall(
            r'<meta\s+name="robots"\s+content="([^"]*)"',
            source,
            flags=re.I,
        )
        if any("noindex" in value.lower() for value in robots_matches):
            errors.append(f"{rel}: sitemap URL is marked noindex")

        description = re.search(
            r'<meta\s+name="description"\s+content="([^"]+)"',
            source,
            flags=re.I,
        )
        if not description:
            errors.append(f"{rel}: sitemap URL missing meta description")

        required_markers = (
            'property="og:title"',
            'property="og:description"',
            'property="og:image"',
            f'property="og:url" content="{location}"',
            'name="twitter:card" content="summary_large_image"',
            'name="twitter:title"',
            'name="twitter:description"',
            'name="twitter:image"',
            '<script type="application/ld+json">',
            '<link rel="manifest" href="/site.webmanifest?v=20261008a">',
            'assets/site-icon-32.png?v=20261008a',
            'assets/apple-touch-icon.png?v=20261008a',
        )
        for marker in required_markers:
            if marker not in source:
                errors.append(f"{rel}: indexable page missing SEO marker {marker!r}")

        json_ld_blocks = re.findall(
            r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
            source,
            flags=re.I | re.S,
        )
        person_nodes: list[dict] = []
        for block in json_ld_blocks:
            try:
                payload = json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: invalid JSON-LD: {exc}")
                continue
            graph = payload.get("@graph", []) if isinstance(payload, dict) else []
            for node in graph:
                if isinstance(node, dict) and node.get("@type") == "Person":
                    person_nodes.append(node)
        if len(person_nodes) != 1:
            errors.append(
                f"{rel}: expected exactly one Person node in JSON-LD, got {len(person_nodes)}"
            )
        elif person_nodes[0].get("sameAs") != identity.get("same_as"):
            errors.append(
                f"{rel}: Person sameAs must match content/identity.json exactly"
            )

        html_alternates = dict(re.findall(
            r'<link\s+rel="alternate"\s+hreflang="([^"]+)"\s+href="([^"]+)"',
            source,
            flags=re.I,
        ))
        if html_alternates != expected_alternates[location]:
            errors.append(
                f"{rel}: HTML hreflang set does not match sitemap locale family"
            )

    robots = ROOT / "robots.txt"
    try:
        robots_text = robots.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"robots.txt: cannot read file: {exc}")
        return
    expected_sitemap_line = f"Sitemap: {base_url}/sitemap.xml"
    if expected_sitemap_line not in robots_text.splitlines():
        errors.append(
            f"robots.txt: expected exact discovery line {expected_sitemap_line!r}"
        )

    pages_config = ROOT / "_config.yml"
    try:
        config_lines = {
            line.strip()[2:].strip()
            for line in pages_config.read_text(encoding="utf-8").splitlines()
            if line.strip().startswith("- ")
        }
    except OSError as exc:
        errors.append(f"_config.yml: cannot read GitHub Pages config: {exc}")
        return

    expected_excludes = {
        ".github/",
        "AGENTS.md",
        "README.md",
        "SECURITY.md",
        "content/",
        "docs/",
        "templates/",
        "tools/",
        "package.json",
        "package-lock.json",
    }
    for entry in sorted(expected_excludes - config_lines):
        errors.append(
            f"_config.yml: development/source path is not excluded from Pages: {entry!r}"
        )


def main() -> int:
    errors: list[str] = []
    docs: dict[Path, Document] = {}
    for path in HTML_FILES:
        doc = Document(path)
        text = path.read_text(encoding="utf-8")
        check_raw_ampersands(path, text, errors)
        check_json_ld(path, text, errors)
        try:
            doc.feed(text)
        except Exception as exc:
            errors.append(f"{path.relative_to(ROOT)}: parse error: {exc}")
            continue
        docs[path.resolve()] = doc
        errors.extend(doc.errors)
        if not doc.html_lang:
            errors.append(f"{path.relative_to(ROOT)}: missing html lang")
        if not doc.has_title:
            errors.append(f"{path.relative_to(ROOT)}: missing non-empty title")
        if not doc.has_viewport:
            errors.append(f"{path.relative_to(ROOT)}: missing viewport meta")
        duplicates = sorted({x for x in doc.ids if doc.ids.count(x) > 1})
        for ident in duplicates:
            errors.append(f"{path.relative_to(ROOT)}: duplicate id {ident!r}")

    for source, doc in docs.items():
        for _kind, ref, line in doc.refs:
            target_info = local_target(source, ref)
            if target_info is None:
                continue
            target, fragment = target_info
            # Query-only links point at the current document.
            if not urlsplit(ref).path:
                target = source
            if not target.exists():
                errors.append(f"{source.relative_to(ROOT)}:{line}: missing local target {ref!r}")
                continue
            if target.is_dir():
                target = target / "index.html"
            if fragment and target.suffix.lower() == ".html":
                target_doc = docs.get(target.resolve())
                if target_doc is None:
                    errors.append(f"{source.relative_to(ROOT)}:{line}: cannot inspect fragment target {ref!r}")
                elif fragment not in target_doc.ids:
                    errors.append(f"{source.relative_to(ROOT)}:{line}: missing fragment {ref!r}")

    check_css(errors)
    check_web_app(errors)
    check_discovery(errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"sitecheck: {len(HTML_FILES)} HTML documents, local refs, fragments, images, CSS assets, web-app identity and discovery files OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
