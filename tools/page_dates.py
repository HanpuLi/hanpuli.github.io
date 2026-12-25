#!/usr/bin/env python3
"""When each published page last changed for its reader, and how a date is written.

``content/page-dates.json`` records, for every address in the sitemap, a digest of the
page's reading text and the day that text last changed.  Navigation, reading controls,
layout and the printed build number are left out, so a new stylesheet or a new neighbour
in "previous / next" does not make an old poem look revised.  build_site.py refreshes an entry when the text
changes; ``--check`` therefore fails when a page was edited without its date.

The first ledger was filled from the repository's history:
``python3 tools/page_dates.py --from-history``.
退出码(两字段约定):0 = 台账已写;1 = 意外错误;2 = 用法;3 = 读不到该版本的 git 历史或站点地图。
失败时 stderr 打一行 page_dates: ok=0 code=<n> reason=<标识>。
"""
from __future__ import annotations

import datetime
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "content/page-dates.json"
SITE = "https://hanpuli.github.io"
UNREAD = r"<(nav|script|style|template|button|iframe|svg|noscript)\b.*?</\1>"
BUILD_NUMBER = r"pv-render-[0-9a-f]+"  # the Poetry Voucher page prints which files made it
MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),
}


def long_date(value: str, locale: str = "en") -> str:
    year, month, day = (int(part) for part in value.split("-"))
    if locale in ("zh", "zh-hans", "ja"):
        return f"{year}年{month}月{day}日"
    name = MONTHS[locale][month - 1]
    return {"de": f"{day}. {name} {year}", "fr": f"{'1er' if day == 1 else day} {name} {year}"}.get(locale, f"{day} {name} {year}")


def time_tag(value: str, locale: str = "en") -> str:
    return f'<time datetime="{value}">{long_date(value, locale)}</time>'


def citation(title: str, url: str, published: str, revised: str, kind: str = "") -> str:
    """How to cite a page, in the form of the site's own reference lists. ``title`` and ``kind`` are HTML."""
    def day(value: str) -> str:
        return long_date(value) if value[:4] != published[:4] else long_date(value).rsplit(" ", 1)[0]
    return (f'Li, H. ({published[:4]}), “{title}”, {kind + ", " if kind else ""}<em>hanpuli.github.io</em>, '
            f'{day(published)}, revised {day(revised)}. <a href="{url}">{url}</a>')


def digest(source: str) -> str:
    """A digest of what the page says, not of how it is set."""
    body = re.search(r"<main\b.*?</main>", source, re.S)
    words = re.sub(UNREAD, " ", body[0] if body else source, flags=re.S)
    words = re.sub(BUILD_NUMBER, " ", html.unescape(re.sub(r"<[^>]+>", " ", words)))
    words = " ".join(words.split())
    return hashlib.sha256(words.encode("utf-8")).hexdigest()[:16]


def page_file(url: str) -> str:
    path = url.removeprefix(SITE).lstrip("/")
    return path + "index.html" if not path or path.endswith("/") else path


def refresh(urls: list[str], *, check: bool) -> tuple[dict[str, str], bool]:
    """Dates for these addresses, and whether the ledger on disk is out of date."""
    old = json.loads(LEDGER.read_text(encoding="utf-8"))["pages"] if LEDGER.is_file() else {}
    today = datetime.date.today().isoformat()
    pages = {}
    for url in urls:
        now = digest((ROOT / page_file(url)).read_text(encoding="utf-8"))
        key, kept = url.removeprefix(SITE), old.get(url.removeprefix(SITE))
        pages[key] = kept if kept and kept["text"] == now else {"text": now, "modified": today}
    stale = pages != old
    if stale and not check:
        write(pages)
    return {SITE + key: entry["modified"] for key, entry in pages.items()}, stale


def write(pages: dict[str, dict[str, str]]) -> None:
    rows = ",\n".join(f"    {json.dumps(key, ensure_ascii=False)}: {json.dumps(entry)}" for key, entry in pages.items())
    LEDGER.write_text('{\n  "schema": 1,\n  "pages": {\n' + rows + "\n  }\n}\n", encoding="utf-8")


def from_history(revision: str) -> int:
    """Fill the ledger from first-parent history: the oldest commit that already carried today's text."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    urls = re.findall(r"<loc>([^<]+)</loc>", git("show", f"{revision}:sitemap.xml"))
    pages = {}
    for url in urls:
        name, current, since = page_file(url), None, None
        for line in git("log", "--first-parent", "--format=%H %cs", revision, "--", name).splitlines():
            commit, day = line.split()
            shown = subprocess.run(["git", "show", f"{commit}:{name}"], cwd=ROOT, capture_output=True, text=True)
            if shown.returncode:
                break
            text = digest(shown.stdout)
            current = current or text
            if text != current:
                break
            since = day
        pages[url.removeprefix(SITE)] = {"text": current, "modified": since}
    write(pages)
    print(f"page_dates: {len(pages)} addresses dated from {revision}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] != ["--from-history"] or len(sys.argv) > 3:
        print(f"{__doc__}\npage_dates: ok=0 code=2 reason=usage", file=sys.stderr)
        raise SystemExit(2)
    try:
        raise SystemExit(from_history(sys.argv[2] if len(sys.argv) > 2 else "origin/main"))
    except subprocess.CalledProcessError as error:
        print(f"page_dates: ok=0 code=3 reason=history {error.stderr.strip()[:200]}", file=sys.stderr)
        raise SystemExit(3) from None
