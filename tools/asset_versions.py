"""Addresses of the site's type, versioned by content.

GitHub Pages lets a browser keep a file for ten minutes, and the font scripts move characters
between the font files with every new poem. A font kept from before a publication, beside the new
stylesheet, left the characters that had moved or arrived to a system face. Each address therefore
ends in the start of its file's hash: a page names the stylesheets it was built with, and a
stylesheet names its fonts.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The stylesheets in which the font scripts keep the @font-face rules.
STYLESHEETS = ("assets/site.css", "assets/kanbun-viewer/viewer.css", "content/poetry-voucher-app/studio.css")
FONT = re.compile(r"""(?<=fonts/)([a-z0-9-]+\.woff2)(?:\?v=[0-9a-f]+)?(?=["'])""")
STYLESHEET = re.compile(r'(?<=assets/)([a-z-]+\.css)(?:\?v=[0-9a-f]+)?(?=")')


@lru_cache(maxsize=None)
def version(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:12]


def fonts(text: str) -> str:
    """The text with a version on each font address."""
    return FONT.sub(lambda match: f"{match[1]}?v={version('assets/fonts/' + match[1])}", text)


def page(html: str) -> str:
    """A page with a version on its stylesheets and on its font preloads."""
    return fonts(STYLESHEET.sub(lambda match: f"{match[1]}?v={version('assets/' + match[1])}", html))
