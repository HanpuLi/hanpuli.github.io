#!/usr/bin/env python3
"""Cut the four Fusion Pixel faces down to what the Poetry Voucher shop can print.

The upstream files carry 36,980 characters each, some 650 KB apiece; the catalogue prints between
two hundred and twelve hundred of them.  Each small face holds every character the catalogue sets
in that face, plus the Latin of receipts and edition labels.  The whole files stay published: an
order saved in a tab before the catalogue changed can hold a character the small face no longer
has, and gallery.js then adds the whole face to the family.

Run after build_site.py whenever the catalogue changes:
    uv run --with fonttools --with brotli python tools/rebuild-pixel-fonts.py
publishedcheck.py fails while a character of the catalogue is missing from the small faces.
退出码(两字段约定):0 = 四份小字体已是最新;1 = 意外错误;3 = 上游字体与登记的 SHA-256 不符。
失败时 stderr 打一行 rebuild-pixel-fonts: ok=0 code=<n> reason=<标识>。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

from voucher_publication import PIXEL_META, pixel_characters

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets/fonts"
SOURCES = {
    "latin": "095cfda45b63eedc1e985da815ef73c1c910e698b5632098076af83738f109e1",
    "zh-hans": "01559eceaa1bda8d59bf4a44ab95674c346ffd3a25582eea201947324e707a2a",
    "zh-hk": "573425df4584b6b6d03be5177273d8d5eeb3261aaf7b1aca9a41576b6299344c",
    "ja": "1ddc7d7112d8deb626c1ab1714b180983d637c590a4c516dcb0277a100db573b",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    wanted = pixel_characters(json.loads((ROOT / "content/poetry-voucher-app/editions.json").read_text(encoding="utf-8")))
    old = json.loads((ROOT / PIXEL_META).read_text(encoding="utf-8"))["faces"] if (ROOT / PIXEL_META).is_file() else {}
    faces = {}
    for name, digest in SOURCES.items():
        source, target = FONTS / f"fusion-pixel-12px-{name}.woff2", FONTS / f"fusion-pixel-12px-{name}-catalogue.woff2"
        if sha256(source) != digest:
            print(f"rebuild-pixel-fonts: ok=0 code=3 reason=source {source.name}", file=sys.stderr)
            return 3
        font = TTFont(source)
        carried = font.getBestCmap()
        kept = "".join(sorted(c for c in wanted[name] if ord(c) in carried))
        absent = "".join(sorted(c for c in wanted[name] if ord(c) not in carried))
        if old.get(name, {}).get("characters") != kept or not target.is_file() or sha256(target) != old[name]["sha256"]:
            options = subset.Options()
            options.layout_features = ["*"]
            options.name_IDs = ["*"]  # copyright and licence travel with the subset
            cutter = subset.Subsetter(options=options)
            cutter.populate(text=kept)
            cutter.subset(font)
            font.flavor = "woff2"
            font.save(target)
        # "absent" characters are in no upstream face either; the paper sets them in the system face.
        faces[name] = {"file": target.name, "sha256": sha256(target), "source_sha256": digest, "absent": absent, "characters": kept}
        print(f"{target.name}: {len(kept)} characters, {target.stat().st_size} bytes" + (f"; not in the upstream face: {absent}" if absent else ""))
    (ROOT / PIXEL_META).write_text(json.dumps({"schema": 1, "faces": faces}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print("rebuild-pixel-fonts: ok=0 code=1 reason=unexpected", file=sys.stderr)
        raise
