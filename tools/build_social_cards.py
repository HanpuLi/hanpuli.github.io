#!/usr/bin/env python3
"""Render the social preview cards: uv run --with pillow python tools/build_social_cards.py [name …]

Without names every card is drawn.  Chromium sets them (render_social_cards.mjs, with the pinned
browser dependency), Pillow reduces each to a palette, and assets/social/cards.json records the
address of each card with a digest of what it was made from.  Run it after build_site.py when a poem, a title or a first line changes;
publishedcheck.py names the cards that have fallen behind.
退出码(两字段约定):0 = 卡片已画好;1 = 意外错误;2 = 用法(没有这张卡);3 = 渲染没有成功;4 = 卡上的诗与作品库不是逐字相同;5 = 有卡片超过 300 KB。
失败时 stderr 打一行 build_social_cards: ok=0 code=<n> reason=<标识>。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

import social_cards as S

FOLDER = S.ROOT / "assets/social"
LIMIT = 300 * 1024  # some chat programs drop a larger preview


def fail(code: int, reason: str) -> int:
    print(f"build_social_cards: ok=0 code={code} reason={reason}", file=sys.stderr)
    return code


def reduced(image: Image.Image, theme: str | None = None) -> Image.Image:
    """The card in 256 colours, the site's own among them unchanged, however much a photograph asks for."""
    colours = S.THEMED[theme] if theme else S.COLOURS
    own = [int(colour[at:at + 2], 16) for colour in colours for at in (0, 2, 4)]
    taken = image.quantize(256 - len(colours), method=Image.Quantize.MEDIANCUT).getpalette()[:3 * (256 - len(colours))]
    palette = Image.new("P", (1, 1))
    palette.putpalette(own + taken)
    return image.quantize(palette=palette, dither=Image.Dither.NONE)


def main(names: list[str]) -> int:
    cards = S.cards()
    if unknown := [name for name in names if name not in cards]:
        return fail(2, "unknown " + " ".join(unknown))
    chosen, weight = names or list(cards), 0
    made = {name: S.address(name, cards[name]) for name in chosen}
    with tempfile.TemporaryDirectory(prefix="hanpuli-cards-") as folder:
        sheet = Path(folder) / "cards.html"
        sheet.write_text('<!doctype html><html lang="en-GB"><meta charset="utf-8"><link rel="stylesheet" href="/assets/site.css"><style>'
                         + (S.ROOT / "tools/social-cards.css").read_text(encoding="utf-8")
                         + "".join(S.theme_sheet(theme).decode("utf-8") for theme in S.THEMED) + "</style>"
                         + "".join(cards[name].replace('<div class="card', f'<div data-card="{name}" class="card', 1) for name in chosen), encoding="utf-8")
        node = "/usr/local/bin/node" if Path("/usr/local/bin/node").exists() else shutil.which("node")
        drawn = subprocess.run([node, "tools/render_social_cards.mjs", str(sheet), folder], cwd=S.ROOT, stdout=subprocess.PIPE, text=True)
        if drawn.returncode:
            return fail(3, "render")
        # What was set, compared letter for letter with the library: the whole poem, or its beginning marked as such.
        for name, poem in json.loads(drawn.stdout.splitlines()[-1]).items():
            whole = S.poem_text(name.removeprefix("poetry/"))
            if not whole.startswith(poem["letters"]) or (S.WHOLE_POEM and not poem["cut"] and poem["letters"] != whole):
                return fail(4, f"text {name}")
            if poem["cut"]:
                print(f"{name}: an excerpt, {poem['dropped']} columns left out")
        for name in chosen:
            image = Image.open(Path(folder) / (name.replace("/", "__") + ".png")).convert("RGB")
            assert image.size == (S.WIDTH, S.HEIGHT), (name, image.size)
            target = FOLDER / made[name].split("?")[0]
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix == ".jpg":
                image.save(target, quality=88, subsampling=0, optimize=True, progressive=True)
            else:
                reduced(image, S.theme_of(cards[name])).save(target, optimize=True)
            weight += target.stat().st_size
            if target.stat().st_size > LIMIT:
                return fail(5, f"size {name} {target.stat().st_size // 1024} KB")
    manifest = S.ROOT / S.MANIFEST
    made = {**(json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}), **made}
    manifest.write_text(json.dumps({name: made[name] for name in cards if name in made}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"build_social_cards: {len(chosen)} cards, {weight // 1024} KB")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except Exception:
        fail(1, "unexpected")
        raise
