#!/usr/bin/env python3
"""重建日文所用的 Shippori webfont 子集与合规改名的缺字补丁。

页面文字改动后运行:
    uv run --with fonttools --with brotli python tools/rebuild-fonts.py
仅补全已生成网站的 Shippori 字形（不重建中文缺字补丁）:
    uv run --with fonttools --with brotli python tools/rebuild-fonts.py --shippori-only

全站繁简中文的一点明子集由 tools/rebuild-chinese-fonts.py 维护。
Shippori 保留日文字形，不接管中文主字体。

Shippori Mincho 只含全站实际用字;新增汉字若不重建会回落宋体。
Shippori 缺字由 I.MingCP 补丁兜底——若脚本报告缺字变化,
需同步更新 assets/site.css 中 @font-face "Hanpu CJK Gap" 的 unicode-range。
依赖: pip install fonttools brotli
源字体(均在 ~/Library/Fonts/): ShipporiMincho-Regular.ttf, I.MingCP-8.10.ttf
"""
import glob, os, re, subprocess, sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SP = os.path.expanduser("~/Library/Fonts/ShipporiMincho-Regular.ttf")
IM = os.path.expanduser("~/Library/Fonts/I.MingCP-8.10.ttf")
OUT = os.path.join(ROOT, "assets/fonts/shippori-mincho-subset.woff2")
COMMON_OUT = os.path.join(ROOT, "assets/fonts/shippori-mincho-common.woff2")
# 日文首页用到的字单独一份:首页只取它和 common,不取正文大子集。字表每次从生成好的 ja/index.html 重算。
HOME_OUT = os.path.join(ROOT, "assets/fonts/shippori-mincho-home.woff2")
HOME_CHARS = os.path.join(ROOT, "assets/fonts/shippori-mincho-home-characters.txt")
GAP = os.path.join(ROOT, "assets/fonts/hanpu-cjk-gap.woff2")
# Present on the default English edition: identity, locale controls, 留證 and the favicon glyph.
# Keep this set deliberately CJK-only; punctuation/symbols fall back to the Latin/system faces.
COMMON_CHARS = set("李函璞留證詞繁日")
# 诗券商店「← 返回」用的箭头也装在这份小字体里,省得为一个箭头去取正文大子集。只有 studio.css 认领这两个码位。
ARROWS = "←→"

VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class BodyTextParser(HTMLParser):
    """Collect rendered body text while ignoring non-rendered font sources."""

    def __init__(self, language=None):
        """With a language, text inside an element marked as another language is left out."""
        super().__init__(convert_charrefs=True)
        self.language = language
        self.languages = []
        self.in_body = False
        self.suppressed_element = 0
        self.simplified_templates = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag not in VOID_ELEMENTS:
            self.languages.append((tag, dict(attrs).get("lang") or (self.languages[-1][1] if self.languages else None)))
        if tag == "body":
            self.in_body = True
            return
        if not self.in_body:
            return
        if tag in {"script", "style"}:
            self.suppressed_element += 1
            return
        if tag == "template" and (dict(attrs).get("id") == "notfound-locale-zh-hans" or dict(attrs).get("data-list") == "zh-Hans"):
            self.simplified_templates += 1

    def handle_endtag(self, tag):
        tag = tag.lower()
        while self.languages and self.languages.pop()[0] != tag:
            pass
        if tag in {"script", "style"} and self.suppressed_element:
            self.suppressed_element -= 1
            return
        if tag == "template" and self.simplified_templates:
            self.simplified_templates -= 1
            return
        if tag == "body":
            self.in_body = False

    def handle_data(self, data):
        foreign = self.language and self.languages and self.languages[-1][1] != self.language
        if self.in_body and not self.suppressed_element and not self.simplified_templates and not foreign:
            self.parts.append(data)

chars = set()
for f in glob.glob(os.path.join(ROOT, "**", "*.html"), recursive=True):
    rel = os.path.relpath(f, ROOT).split(os.sep)
    # The shared Chinese subsets own the Simplified-Chinese edition; standalone
    # utility pages have their own typography and must not leak characters into
    # the Traditional/Japanese Shippori subset.
    if (
        "templates" in rel
        or "node_modules" in rel
        or os.path.basename(f) == "card.html"
        or rel[0] in {"zh-hans", "mail-assistant"}
    ):
        continue
    parser = BodyTextParser()
    parser.feed(open(f, encoding="utf-8").read())
    t = "".join(parser.parts)
    chars.update(c for c in t if ord(c) >= 0x2E80 or c in "£²·–—’←→")
# Runtime shop labels do not appear in generated HTML until the locale is selected.
shop_text = subprocess.check_output(["node", "-e", "const fs=require('fs'),vm=require('vm'); const s=fs.readFileSync('content/poetry-voucher-app/shop-copy.js','utf8'); process.stdout.write(vm.runInNewContext(s+';Object.values(SHOP_COPY).map(r=>r[1]+r[3]).join(\"\")'));"], cwd=ROOT, text=True)
chars.update(c for c in shop_text if ord(c) >= 0x2E80)
# Regional profile copy arrives at runtime from the Worker; its glyph probe in
# profile-credit.js lists the CJK characters that copy needs, as backslash-u escapes.
# Only characters Shippori itself carries are taken (see below): the probe also
# lists Simplified forms that the shared Chinese face serves.
profile_js = open(os.path.join(ROOT, "assets/profile-credit.js"), encoding="utf-8").read()
profile_chars = {chr(int(code, 16)) for code in re.findall(r"\\u([0-9a-fA-F]{4})", profile_js)
                 if int(code, 16) >= 0x2E80}
# The Simplified-Chinese locale switch label is rendered by the shared Chinese
# common face, not the Japanese Shippori subsets.
chars.discard("简")

from fontTools.ttLib import TTFont
from font_licensing import rename_ipa_subset

# Some public text is inserted at runtime by the regional profile endpoint and
# therefore is not present in the static HTML scanned above. Preserve CJK
# glyphs already carried by the checked-in subset when adding new page text;
# otherwise a rebuild can silently fix one page while removing coverage from
# the conditional profile copy.
for carried in filter(os.path.exists, (OUT, HOME_OUT)):
    current_font = TTFont(carried)
    try:
        current_cmap = current_font.getBestCmap()
        chars.update(chr(codepoint) for codepoint in current_cmap if codepoint >= 0x2E80)
    finally:
        current_font.close()

cmap = TTFont(SP).getBestCmap()
chars.update(c for c in profile_chars if ord(c) in cmap)
missing = sorted(c for c in chars if ord(c) not in cmap)
common_chars = sorted(c for c in chars & COMMON_CHARS if ord(c) in cmap)
# 日文首页里标了中文的诗和栏目字由中文字体排,不算进来;样式表自己写出来的字(外链后的「外」)要算。
home_parser = BodyTextParser("ja")
home_parser.feed(open(os.path.join(ROOT, "ja/index.html"), encoding="utf-8").read())
css_chars = set("".join(re.findall(r"content:\s*([^;}]*)", open(os.path.join(ROOT, "assets/site.css"), encoding="utf-8").read())))
home_chars = sorted(c for c in (set("".join(home_parser.parts)) | css_chars | profile_chars) - COMMON_CHARS
                    if ord(c) >= 0x2E80 and ord(c) in cmap)
main_chars = sorted(c for c in chars - COMMON_CHARS - set(home_chars) if ord(c) in cmap)

common_txt = os.path.join(ROOT, "tools/.charset-common.txt")
open(common_txt, "w", encoding="utf-8").write("".join(common_chars) + ARROWS)
subprocess.run([sys.executable, "-m", "fontTools.subset", SP,
                f"--text-file={common_txt}", "--flavor=woff2", f"--output-file={COMMON_OUT}",
                "--no-hinting", "--desubroutinize"], check=True)
os.remove(common_txt)
print(f"{len(common_chars)} 常用字 → {COMMON_OUT} ({os.path.getsize(COMMON_OUT)//1024} KB)")

# The CSS unicode-range is part of the font contract. A glyph can be present in
# the subset and still fall through to a system font if this range is stale.
css_path = os.path.join(ROOT, "assets/site.css")
css = open(css_path, encoding="utf-8").read()
common_range = ", ".join(f"U+{ord(c):04X}" for c in common_chars)
common_face = re.search(
    r"@font-face\s*\{(?=[^}]*font-family:\s*[\"\']Shippori Common[\"\'])[^}]*unicode-range:\s*([^;]+);",
    css,
    flags=re.S,
)
actual_common_range = common_face.group(1).strip() if common_face else None
if actual_common_range != common_range:
    print(
        f"Shippori Common unicode-range 不一致: CSS={actual_common_range!r}, 应为={common_range!r}",
        file=sys.stderr,
    )
    raise SystemExit(1)
print(f"Shippori Common unicode-range 已核对: {common_range}")

txt = os.path.join(ROOT, "tools/.charset.txt")
open(txt, "w", encoding="utf-8").write("".join(main_chars))
subprocess.run([sys.executable, "-m", "fontTools.subset", SP,
                f"--text-file={txt}", "--flavor=woff2", f"--output-file={OUT}",
                "--no-hinting", "--desubroutinize"], check=True)
os.remove(txt)
print(f"{len(main_chars)} 正文字 → {OUT} ({os.path.getsize(OUT)//1024} KB)")
with open(HOME_CHARS, "w", encoding="utf-8") as home_list:
    home_list.write("".join(home_chars))
subprocess.run([sys.executable, "-m", "fontTools.subset", SP,
                f"--text-file={HOME_CHARS}", "--flavor=woff2", f"--output-file={HOME_OUT}",
                "--no-hinting", "--desubroutinize"], check=True)
print(f"{len(home_chars)} 日文首页字 → {HOME_OUT} ({os.path.getsize(HOME_OUT)//1024} KB)")
# 三份样式表各自声明这份字体;它排在大子集之后,重叠的码位以它为准。
home_range = ", ".join(f"U+{ord(c):04X}" for c in home_chars)
for name in ("assets/site.css", "content/poetry-voucher-app/studio.css", "assets/kanbun-viewer/viewer.css"):
    path = os.path.join(ROOT, name)
    source = open(path, encoding="utf-8").read()
    updated, found = re.subn(r"(@font-face\s*\{[^}]*shippori-mincho-home\.woff2[^}]*unicode-range:\s*)[^;]+;",
                             lambda m: m[1] + home_range + ";", source)
    if found != 1:
        raise SystemExit(f"{name}: 应有一处 shippori-mincho-home 字体声明,找到 {found} 处")
    if updated != source:
        open(path, "w", encoding="utf-8").write(updated)

# A kanbun-only typography change requires the Shippori subset but must not
# silently mutate unrelated Chinese fallback fonts. The default full rebuild
# retains the original strict gap-font unicode-range verification.
if "--shippori-only" in sys.argv[1:]:
    print("Shippori-only rebuild: Chinese fallback fonts left untouched")
    raise SystemExit(0)

def carries(path, wanted):
    """字体文件里正好是这些字:字没变就不重写,免得每次重建都多出一处改动。"""
    if not os.path.exists(path):
        return False
    with TTFont(path) as font:
        return {chr(c) for c in font.getBestCmap()} == set(wanted)


if missing and carries(GAP, missing):
    print("Shippori 缺字未变,I.MingCP 补丁不重写")
elif missing:
    subprocess.run([sys.executable, "-m", "fontTools.subset", IM,
                    f"--text={''.join(missing)}", "--flavor=woff2",
                    f"--output-file={GAP}", "--no-hinting"], check=True)
    gap_font = TTFont(GAP)
    rename_ipa_subset(gap_font, TTFont(IM), 'Hanpu CJK Gap', 'HanpuCJKGap-Regular')
    gap_font.save(GAP)
    with open(os.path.join(ROOT, 'assets/fonts/hanpu-cjk-gap-characters.txt'), 'w', encoding='utf-8') as gap_chars:
        gap_chars.write(''.join(missing))
    print(f"Shippori 缺字 {''.join(missing)} → I.MingCP 补丁已重建")

if missing:
    rng = ", ".join(f"U+{ord(c):04X}" for c in missing)
    face = re.search(
        r'@font-face\s*\{(?=[^}]*font-family:\s*["\']Hanpu CJK Gap["\'])[^}]*unicode-range:\s*([^;]+);',
        css,
        flags=re.S,
    )
    actual_range = face.group(1).strip() if face else None
    if actual_range != rng:
        print(
            f"Hanpu CJK Gap unicode-range 不一致: CSS={actual_range!r}, 应为={rng!r}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(f"Hanpu CJK Gap unicode-range 已核对: {rng}")
else:
    print("Shippori 无缺字;hanpu-cjk-gap.woff2 可按需移除。")
