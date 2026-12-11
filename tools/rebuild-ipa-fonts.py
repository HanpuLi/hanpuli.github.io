#!/usr/bin/env python3
"""Build the two small faces behind the narrow IPA readings (大字小注).

hanpu-ipa.woff2       EB Garamond (OFL 1.1) instanced at wght 400 and subset to
                      the characters of tools/zi_layout.IPA. EB Garamond has
                      no anchors for the combining marks below (U+031E, U+031F,
                      U+0320, U+0329), so a mark feature centres each mark under
                      its base. Renamed "Hanpu IPA"; copyright and licence kept.
hanpu-ipa-tone.woff2  Chao tone letters drawn here (EB Garamond has none): stem
                      56, contour 44 units, height 0-650 so they stay inside
                      the square brackets; ccmp joins ˨˩˦ ˨˩ ˧˥ ˥˩ into one contour.

Run: uv run --with fonttools --with brotli python tools/rebuild-ipa-fonts.py [--check]

退出码(两字段约定): 0 ok; 1 意外; 2 用法; 3 源文件哈希不符; 4 子集缺字; 5 --check 发现产物与重建结果不一致
"""
from __future__ import annotations

import hashlib
import io
import math
import sys
import tempfile
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import zi_layout  # noqa: E402
from font_licensing import rename_ofl_subset  # noqa: E402

FONTS = ROOT / "assets/fonts"
COMMIT = "23e54b51ddffbc7713c583748e3bd86f62b1fa4a"
SOURCE = f"https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl/ebgaramond/EBGaramond%5Bwght%5D.ttf"
SOURCE_SHA = "ef9512f92f6d579e5dc75af59a5a4b1b8b47d2eda89e00b954d44520e5369027"
TONES = "˥˦˧˨˩"
MARKS_BELOW = ["uni031E", "uni031F", "uni0320", "uni0329"]


def fail(code: int, reason: str, detail: str = "") -> None:
    print(f"rebuild-ipa-fonts: ok=0 code={code} reason={reason} {detail}".rstrip(), file=sys.stderr)
    raise SystemExit(code)


def ipa_text() -> str:
    chars = set("[] ")
    for value in zi_layout.IPA.values():
        chars.update(value)
    return "".join(sorted(c for c in chars if c not in TONES))


def build_letters(source: Path) -> bytes:
    original = TTFont(source)
    font = TTFont(source)
    font = instancer.instantiateVariableFont(font, {"wght": 400})
    text = ipa_text()
    options = subset.Options()
    options.layout_features = ["*"]
    options.hinting = False
    options.name_IDs = ["*"]
    sub = subset.Subsetter(options=options)
    sub.populate(text=text)
    sub.subset(font)
    cmap = font.getBestCmap()
    missing = [c for c in text if ord(c) not in cmap]
    if missing:
        fail(4, "missing-glyphs", repr(missing))
    glyf = font["glyf"]
    marks = [g for g in MARKS_BELOW if g in font.getGlyphOrder()]

    def centre(name: str) -> int:
        g = glyf[name]
        g.recalcBounds(glyf)
        return round((g.xMin + g.xMax) / 2)

    bases = sorted({cmap[ord(c)] for c in text if c.isalpha() and ord(c) < 0x02B0 or c in "ɹəŋɕ"})
    fea = "".join(f"markClass {m} <anchor {centre(m)} 0> @BELOW;\n" for m in marks)
    fea += "feature mark {\n" + "".join(f"  pos base {b} <anchor {centre(b)} 0> mark @BELOW;\n" for b in bases) + "} mark;\n"
    addOpenTypeFeaturesFromString(font, fea, tables=["GPOS"])
    rename_ofl_subset(font, original, "Hanpu IPA", "HanpuIPA-Regular")
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def build_tones() -> bytes:
    upm, top, bar, line, lsb, width, rsb = 1000, 650, 56, 44, 30, 300, 40
    stem_x = lsb + width

    def level(n: int) -> float:
        return (n - 1) * top / 4

    def poly(pen, pts):
        area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        if area > 0:
            pts = pts[::-1]
        pen.moveTo(tuple(round(v) for v in pts[0]))
        for p in pts[1:]:
            pen.lineTo(tuple(round(v) for v in p))
        pen.closePath()

    def seg(pen, p, q, h):
        dx, dy = q[0] - p[0], q[1] - p[1]
        length = math.hypot(dx, dy)
        nx, ny = -dy / length * h, dx / length * h
        poly(pen, [(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)])

    def joint(pen, c, h):
        poly(pen, [(c[0] + h * math.cos(math.pi * 2 * k / 12), c[1] + h * math.sin(math.pi * 2 * k / 12)) for k in range(12)])

    def glyph(levels):
        pen = TTGlyphPen(None)
        poly(pen, [(stem_x, -line / 2), (stem_x + bar, -line / 2), (stem_x + bar, top + line / 2), (stem_x, top + line / 2)])
        if len(levels) == 1:
            levels = levels * 2
        xs = [lsb + width * i / (len(levels) - 1) for i in range(len(levels))]
        xs[-1] = stem_x + bar / 2
        pts = [(x, level(n)) for x, n in zip(xs, levels)]
        for p, q in zip(pts, pts[1:]):
            seg(pen, p, q, line / 2)
        for p in pts[1:-1]:
            joint(pen, p, line / 2)
        return pen.glyph()

    shapes = {"uni02E5": [5], "uni02E6": [4], "uni02E7": [3], "uni02E8": [2], "uni02E9": [1],
              "t21": [2, 1], "t35": [3, 5], "t51": [5, 1], "t214": [2, 1, 4]}
    order = [".notdef", "space", *shapes]
    fb = FontBuilder(upm, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({0x20: "space", 0x2E5: "uni02E5", 0x2E6: "uni02E6", 0x2E7: "uni02E7", 0x2E8: "uni02E8", 0x2E9: "uni02E9"})
    glyphs = {".notdef": TTGlyphPen(None).glyph(), "space": TTGlyphPen(None).glyph()}
    glyphs.update({n: glyph(levels) for n, levels in shapes.items()})
    fb.setupGlyf(glyphs)
    advance = stem_x + bar + rsb
    fb.setupHorizontalMetrics({n: (250 if n in (".notdef", "space") else advance, 0) for n in order})
    fb.setupHorizontalHeader(ascent=1007, descent=-298)
    fb.setupNameTable({"familyName": "Hanpu IPA Tone", "styleName": "Regular",
                       "copyright": "Tone letters drawn for hanpuli.github.io (tools/rebuild-ipa-fonts.py)",
                       "licenseDescription": "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
                       "licenseInfoURL": "https://openfontlicense.org",
                       "uniqueFontIdentifier": "Hanpu IPA Tone Regular", "fullName": "Hanpu IPA Tone Regular",
                       "psName": "HanpuIPATone-Regular", "version": "Version 1.000"})
    fb.setupOS2(sTypoAscender=1007, sTypoDescender=-298, usWinAscent=1007, usWinDescent=298)
    fb.setupPost()
    font = fb.font
    for n in shapes:
        g = font["glyf"][n]
        g.recalcBounds(font["glyf"])
        font["hmtx"][n] = (advance, g.xMin)
    addOpenTypeFeaturesFromString(font, """feature ccmp {
 sub uni02E8 uni02E9 uni02E6 by t214;
 sub uni02E8 uni02E9 by t21;
 sub uni02E7 uni02E5 by t35;
 sub uni02E5 uni02E9 by t51;
} ccmp;""")
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def main(argv: list[str]) -> int:
    if any(a not in ("--check",) for a in argv):
        fail(2, "usage", "only --check is accepted")
    check = "--check" in argv
    with tempfile.TemporaryDirectory() as td:
        source = Path(td) / "source.ttf"
        urllib.request.urlretrieve(SOURCE, source)
        got = hashlib.sha256(source.read_bytes()).hexdigest()
        if got != SOURCE_SHA:
            fail(3, "source-hash-mismatch", got)
        outputs = {"hanpu-ipa.woff2": build_letters(source), "hanpu-ipa-tone.woff2": build_tones()}
    for name, data in outputs.items():
        target = FONTS / name
        if check:
            if not target.exists() or TTFont(io.BytesIO(target.read_bytes())).getBestCmap() != TTFont(io.BytesIO(data)).getBestCmap():
                fail(5, "stale-output", name)
        else:
            target.write_bytes(data)
        print(name, hashlib.sha256(data).hexdigest(), len(data))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"rebuild-ipa-fonts: ok=0 code=1 reason=unexpected {exc!r}", file=sys.stderr)
        raise SystemExit(1)
