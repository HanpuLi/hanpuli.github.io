#!/usr/bin/env python3
"""Semantic and structural checks for the multilingual portfolio."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
from poetry_library import Library
LIBRARY = Library(ROOT)
CI_IDS = tuple(LIBRARY.data['legacy']['ci_order'])
CI_CYCLE_IDS = tuple(old for old in CI_IDS if LIBRARY.work_for_text(LIBRARY.data['legacy']['ci'][old])['id'] in LIBRARY.collections['jia-yi']['members'])
CI_SEPARATE_IDS = tuple(old for old in CI_IDS if old not in CI_CYCLE_IDS)

def load(path: Path):
    """A source file as the pages show it: works named by the poetry library."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if path.parent.name == "locales":
        return LIBRARY.named(data, path.stem)
    if path.name in {"about-site.json", "contexts.json", "poetry-voucher.json"}:
        return {locale: LIBRARY.named(copy, locale) for locale, copy in data.items()}
    return data


def signature(value, path=""):
    out = {}
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            out[child_path] = type(child).__name__
            out.update(signature(child, child_path))
    elif isinstance(value, list):
        out[f"{path}[]"] = "list"
        for i, child in enumerate(value):
            out.update(signature(child, f"{path}[{i}]"))
    return out


def break_pattern(text: str):
    return tuple(line == "" for line in text.split("\n"))


def nonblank_lines(text: str):
    return tuple(line for line in text.split("\n") if line != "")


def contains_markup(text: str) -> bool:
    return bool(re.search(r"<[^>]+>", text))


def string_leaves(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            yield from string_leaves(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from string_leaves(child, f"{path}[{index}]")
    elif isinstance(value, str):
        yield path, value


def accidental_cjk_spaces(value):
    pattern = re.compile(r"[\u3400-\u9fff] [\u3400-\u9fff]")
    for path, text in string_leaves(value):
        if pattern.search(text):
            yield path, text


def simplified_font_characters(text: str) -> str:
    def wanted(char: str) -> bool:
        code = ord(char)
        return (
            0x3000 <= code <= 0x303F
            or 0x3400 <= code <= 0x9FFF
            or 0xF900 <= code <= 0xFAFF
            or 0xFF00 <= code <= 0xFFEF
        )

    return "".join(sorted({char for char in text if wanted(char)}))


def main() -> int:
    errors = []
    from summerpoemcheck import check as check_summer_poem
    errors.extend(check_summer_poem())
    languages = load(CONTENT / "languages.json")
    locales = tuple(item["id"] for item in languages)
    chinese_locales = {"zh", "zh-hans"}
    translation_locales = tuple(locale for locale in locales if locale not in {"en", *chinese_locales})
    shi_locales = tuple(locale for locale in locales if locale not in chinese_locales)
    expected_alternates = len(locales) + 1

    en = load(CONTENT / "locales" / "en.json")
    sig = signature(en)
    about_site = load(CONTENT / "about-site.json")
    contexts = load(CONTENT / "contexts.json")
    if set(contexts) != set(locales):
        errors.append(
            "contexts locale mismatch: "
            f"missing={sorted(set(locales) - set(contexts))} "
            f"extra={sorted(set(contexts) - set(locales))}"
        )
    elif "en" in contexts:
        contexts_sig = signature(contexts["en"])
        for locale in locales:
            if locale in contexts and signature(contexts[locale]) != contexts_sig:
                errors.append(f"{locale} contexts schema mismatch")
    if set(about_site) != set(locales):
        errors.append(
            "about-site locale mismatch: "
            f"missing={sorted(set(locales) - set(about_site))} "
            f"extra={sorted(set(about_site) - set(locales))}"
        )
    about_sig = signature(about_site["en"]) if "en" in about_site else {}
    expected_about_ids = ["architecture", "layout", "languages", "media", "accessibility", "quality"]
    expected_about_numbers = ["01", "02", "03", "04", "05", "06"]
    for locale in locales:
        if locale not in about_site:
            continue
        current_about_sig = signature(about_site[locale])
        if current_about_sig != about_sig:
            errors.append(f"{locale} about-site schema mismatch")
            continue
        sections = about_site[locale].get("sections", [])
        if [item.get("id") for item in sections] != expected_about_ids:
            errors.append(f"{locale} about-site section ids/order changed")
        if [item.get("number") for item in sections] != expected_about_numbers:
            errors.append(f"{locale} about-site section numbers changed")
        if any(contains_markup(value) for item in sections for value in item.get("body", [])):
            errors.append(f"{locale} about-site body must not contain HTML markup")
        if locale in chinese_locales:
            for path, text in accidental_cjk_spaces(about_site[locale]):
                errors.append(
                    f"{locale} about-site has an accidental ASCII space between CJK characters "
                    f"at {path}: {text!r}"
                )

    for locale in locales:
        path = CONTENT / "locales" / f"{locale}.json"
        if not path.exists():
            errors.append(f"missing {path.relative_to(ROOT)}")
            continue
        data = load(path)
        current = signature(data)
        missing = sorted(set(sig) - set(current))
        extra = sorted(set(current) - set(sig))
        wrong = sorted(k for k in set(sig) & set(current) if sig[k] != current[k])
        if missing or extra or wrong:
            errors.append(f"{locale} locale schema mismatch: missing={missing} extra={extra} type={wrong}")
        if data.get("home", {}).get("education") != "":
            errors.append(
                f"{locale} home.education must remain empty in the fail-closed public source: "
                f"{data.get('home', {}).get('education')!r}"
            )
        if locale in chinese_locales:
            for leaf_path, text in accidental_cjk_spaces(data):
                errors.append(
                    f"{locale} locale copy has an accidental ASCII space between CJK characters "
                    f"at {leaf_path}: {text!r}"
                )
        if locale != "en":
            chronology_text = "\n".join(
                item.get("text", "") for item in data.get("home", {}).get("chronology", [])
            )
            leaked_english = (
                "Young Presenter Competition",
                "Script Supervisor",
                "University of York",
                "Zhengding County Television",
                "Hebei Traffic Radio",
            )
            for phrase in leaked_english:
                if phrase in chronology_text:
                    errors.append(
                        f"{locale} chronology still contains an unlocalised English label: {phrase}"
                    )
            radio_brand = '<span lang="en-GB">University Radio York 88.3FM</span>'
            if "University Radio York 88.3FM" in chronology_text and radio_brand not in chronology_text:
                errors.append(
                    f"{locale} chronology must mark the retained University Radio York brand as English"
                )

    essay_registry = load(CONTENT / "essays.json").get("essays", [])
    essay_slugs = [item.get("slug") for item in essay_registry]
    if len(essay_slugs) != len(set(essay_slugs)):
        errors.append("essay registry contains duplicate slugs")
    essay_metadata = {}
    for essay in essay_registry:
        slug = essay.get("slug", "<missing>")
        metadata_path = CONTENT / essay.get("metadata", "")
        if not metadata_path.is_file():
            errors.append(f"{slug} essay metadata is missing: {metadata_path.relative_to(ROOT)}")
            continue
        essay_locales = load(metadata_path)
        essay_metadata[slug] = essay_locales
        if set(essay_locales) != set(locales):
            errors.append(
                f"{slug} essay locale mismatch: "
                f"missing={sorted(set(locales) - set(essay_locales))} "
                f"extra={sorted(set(essay_locales) - set(locales))}"
            )
            continue
        for locale in locales:
            item = essay_locales[locale]
            for key in ("meta_description", "language_note"):
                if not isinstance(item.get(key), str):
                    errors.append(f"{locale} {slug} essay: {key} must be a string")
            if locale != "en" and not item.get("language_note", "").strip():
                errors.append(f"{locale} {slug} essay: missing English-body notice")

    ja_literary_text = (
        (CONTENT / "locales" / "ja.json").read_text(encoding="utf-8")
        + "\n"
        + (CONTENT / "ci-translations" / "ja.json").read_text(encoding="utf-8")
    )
    for romanized in ("Linjiangxian", "Zhegutian", "Tasuoxing", "Dujiangyun", "Shiliuziling", "Shanpoyang"):
        if romanized in ja_literary_text:
            errors.append(f"ja literary copy uses pinyin/transliteration instead of the available kanji form: {romanized}")
    if re.search(r"[\u3400-\u9fff] の調べ", ja_literary_text):
        errors.append("ja literary copy has an unnatural ASCII space before the particle in a tune-name label")

    ci = load(CONTENT / "ci-source.json")
    poems = {item["id"]: item for item in ci["poems"]}
    if tuple(poems) != CI_IDS:
        errors.append(f"ci-source ids/order changed: {tuple(poems)}")

    if ci.get('outside_dates'):
        errors.append('legacy projection must not invent an appendix outside the A/B cycle')
    if 'a10' not in CI_CYCLE_IDS:
        errors.append('A10 must remain a member of the author-confirmed A/B sequence')
    if ci.get('generated_from') != 'poetry/library.json':
        errors.append('legacy ci file must be generated from the canonical poetry library')
    for pid in CI_SEPARATE_IDS:
        if poems[pid]["source_title"].startswith("集外"):
            errors.append(f"ci-source {pid}: separate poem must not be labelled 集外")
        if poems[pid]["en"]["title"].startswith("Outside the cycle"):
            errors.append(f"ci-source {pid}: separate translation must not be labelled outside the cycle")

    ci_simplified = load(CONTENT / "ci-simplified.json")
    ci_source_hash = hashlib.sha256((CONTENT / "ci-source.json").read_bytes()).hexdigest()
    if ci_simplified.get("source_sha256") != ci_source_hash:
        errors.append("ci-simplified.json is stale relative to ci-source.json")
    if ci_simplified.get("outside_dates") != ci.get("outside_dates"):
        errors.append("ci-simplified outside_dates drifted from canonical grouping")
    if ci_simplified.get("separate_groups") != ci.get("separate_groups"):
        errors.append("ci-simplified separate_groups drifted from canonical grouping")
    if ci_simplified.get("reading_order") != ci.get("reading_order"):
        errors.append("ci-simplified reading_order drifted from canonical grouping")
    simplified_poems = {item["id"]: item for item in ci_simplified.get("poems", [])}
    if tuple(simplified_poems) != CI_IDS:
        errors.append(f"ci-simplified ids/order changed: {tuple(simplified_poems)}")
    else:
        for pid in CI_IDS:
            source_title = poems[pid]["source_title"]
            simplified_title = simplified_poems[pid].get("source_title", "")
            source_body = poems[pid]["source_body"]
            simplified_body = simplified_poems[pid].get("source_body", "")
            if len(simplified_title) != len(source_title) or len(simplified_body) != len(source_body):
                errors.append(f"zh-hans ci {pid}: script conversion changed source length")
            if len(nonblank_lines(simplified_body)) != len(nonblank_lines(source_body)):
                errors.append(f"zh-hans ci {pid}: line count differs from Traditional source")
            if break_pattern(simplified_body) != break_pattern(source_body):
                errors.append(f"zh-hans ci {pid}: stanza/line-break pattern differs from Traditional source")

    en_patterns = {
        pid: (len(nonblank_lines(poems[pid]["en"]["body"])), break_pattern(poems[pid]["en"]["body"]))
        for pid in CI_IDS
    }
    for locale in translation_locales:
        path = CONTENT / "ci-translations" / f"{locale}.json"
        if not path.exists():
            errors.append(f"missing {path.relative_to(ROOT)}")
            continue
        data = load(path)
        items = data.get("poems", {})
        if set(items) != set(CI_IDS):
            errors.append(f"{locale} ci ids mismatch: missing={sorted(set(CI_IDS)-set(items))} extra={sorted(set(items)-set(CI_IDS))}")
            continue
        for pid in CI_IDS:
            item = items[pid]
            if pid in CI_SEPARATE_IDS:
                false_prefixes = {
                    "ja": "集外",
                    "de": "Außerhalb des Zyklus",
                    "fr": "Hors cycle",
                    "ru": "Вне цикла",
                }
                if item.get("title", "").startswith(false_prefixes[locale]):
                    errors.append(
                        f"{locale} ci {pid}: separate poem must not be labelled outside the cycle"
                    )
            if not isinstance(item.get("title"), str) or not item["title"].strip():
                errors.append(f"{locale} ci {pid}: missing title")
            elif contains_markup(item["title"]):
                errors.append(f"{locale} ci {pid}: literary title must not contain HTML markup")
            body = item.get("body")
            if not isinstance(body, str) or not body.strip():
                errors.append(f"{locale} ci {pid}: missing body")
                continue
            if contains_markup(body):
                errors.append(f"{locale} ci {pid}: literary body must not contain HTML markup")
            expected_count, expected_breaks = en_patterns[pid]
            if len(nonblank_lines(body)) != expected_count:
                errors.append(f"{locale} ci {pid}: line count {len(nonblank_lines(body))} != {expected_count}")
            if break_pattern(body) != expected_breaks:
                errors.append(f"{locale} ci {pid}: stanza/line-break pattern differs from English reference")

    b2_quotes = {
        "zh": nonblank_lines(poems["b2"]["source_body"])[4],
        "zh-hans": nonblank_lines(simplified_poems["b2"]["source_body"])[4],
        "en": nonblank_lines(poems["b2"]["en"]["body"])[5],
    }
    for locale in translation_locales:
        translated_b2 = load(CONTENT / "ci-translations" / f"{locale}.json")["poems"]["b2"]["body"]
        b2_quotes[locale] = nonblank_lines(translated_b2)[5]

    expected_404_sources = {
        "en": "Hanpu Li, A and B, B2, Tasuoxing",
        "zh": "李函璞《甲乙》·乙二〈踏莎行〉",
        "zh-hans": "李函璞《甲乙》·乙二〈踏莎行〉",
        "ja": "Hanpu Li『甲乙』・乙二「踏莎行」",
        "de": "Hanpu Li, A und B, B2, Tasuoxing",
        "fr": "Hanpu Li, A et B, B2, Tasuoxing",
        "ru": "Hanpu Li, А и Б, Б2, Tasuoxing",
    }

    shi = load(CONTENT / "shi-source.json")
    source_patterns = [
        [
            (len(nonblank_lines(part["body"])), break_pattern(part["body"]))
            for part in draft["parts"]
        ]
        for draft in shi["drafts"]
    ]

    shi_simplified = load(CONTENT / "shi-simplified.json")
    shi_source_hash = hashlib.sha256((CONTENT / "shi-source.json").read_bytes()).hexdigest()
    if shi_simplified.get("source_sha256") != shi_source_hash:
        errors.append("shi-simplified.json is stale relative to shi-source.json")
    simplified_drafts = shi_simplified.get("drafts", [])
    if len(simplified_drafts) != len(shi["drafts"]):
        errors.append(
            f"zh-hans shi: expected {len(shi['drafts'])} drafts, got {len(simplified_drafts)}"
        )
    else:
        for di, draft in enumerate(simplified_drafts):
            parts = draft.get("parts", [])
            if len(parts) != len(shi["drafts"][di]["parts"]):
                errors.append(f"zh-hans shi draft {di+1}: part count differs from Traditional source")
                continue
            for pi, part in enumerate(parts):
                body = part.get("body", "")
                source_body = shi["drafts"][di]["parts"][pi]["body"]
                expected_count, expected_breaks = source_patterns[di][pi]
                if len(body) != len(source_body):
                    errors.append(f"zh-hans shi draft {di+1} part {pi+1}: script conversion changed source length")
                if len(nonblank_lines(body)) != expected_count:
                    errors.append(f"zh-hans shi draft {di+1} part {pi+1}: line count differs from Traditional source")
                if break_pattern(body) != expected_breaks:
                    errors.append(f"zh-hans shi draft {di+1} part {pi+1}: stanza/line-break pattern differs from Traditional source")

    for locale in shi_locales:
        path = CONTENT / "shi-translations" / f"{locale}.json"
        if not path.exists():
            errors.append(f"missing {path.relative_to(ROOT)}")
            continue
        data = load(path)
        drafts = data.get("drafts", [])
        if len(drafts) != 2:
            errors.append(f"{locale} shi: expected 2 drafts, got {len(drafts)}")
            continue
        for di, draft in enumerate(drafts):
            parts = draft.get("parts", [])
            if len(parts) != 2:
                errors.append(f"{locale} shi draft {di+1}: expected 2 parts, got {len(parts)}")
                continue
            for pi, part in enumerate(parts):
                body = part.get("body")
                if not isinstance(body, str) or not body.strip():
                    errors.append(f"{locale} shi draft {di+1} part {pi+1}: missing body")
                    continue
                if contains_markup(body):
                    errors.append(f"{locale} shi draft {di+1} part {pi+1}: literary body must not contain HTML markup")
                expected_count, expected_breaks = source_patterns[di][pi]
                if len(nonblank_lines(body)) != expected_count:
                    errors.append(
                        f"{locale} shi draft {di+1} part {pi+1}: line count "
                        f"{len(nonblank_lines(body))} != {expected_count}"
                    )
                if break_pattern(body) != expected_breaks:
                    errors.append(f"{locale} shi draft {di+1} part {pi+1}: stanza/line-break pattern differs from source")

    # Every other modern poem: each translation and the Simplified mirror keep the
    # Chinese original's lines and blank lines (Summer has its own mirrored check).
    for tid, text in LIBRARY.texts.items():
        work = LIBRARY.work_for_text(tid)
        if work["form"] != "modern-poem" or work.get("layout") == "summer-mirror":
            continue
        source = text["editions"]["zh"]["body"]
        for locale in ("zh-hans", "en", "ja", "de", "fr", "ru"):
            edition = LIBRARY.edition(tid, locale)
            if edition is None:
                continue
            if contains_markup(edition["title"]) or contains_markup(edition["body"]):
                errors.append(f"{locale} {tid}: literary text must not contain HTML markup")
            if (len(nonblank_lines(edition["body"])) != len(nonblank_lines(source))
                    or break_pattern(edition["body"]) != break_pattern(source)):
                errors.append(f"{locale} {tid}: line/stanza structure differs from the Chinese original")

    zh_hans_text = "\n".join(
        [
            (CONTENT / "locales" / "zh-hans.json").read_text(encoding="utf-8"),
            (CONTENT / "ci-simplified.json").read_text(encoding="utf-8"),
            json.dumps(load(CONTENT / "poetry/ui.json")["zh-hans"],ensure_ascii=False),
            json.dumps(load(CONTENT / "poetry/simplified.json")["texts"],ensure_ascii=False),
            (CONTENT / "shi-simplified.json").read_text(encoding="utf-8"),
            *(json.dumps(metadata["zh-hans"], ensure_ascii=False) for metadata in essay_metadata.values()),
            json.dumps(about_site["zh-hans"], ensure_ascii=False),
            (CONTENT / "design" / "zh-hans.json").read_text(encoding="utf-8"),
            json.dumps(load(CONTENT / "poetry-voucher.json")["zh-hans"], ensure_ascii=False),
            json.dumps(load(CONTENT / "contexts.json")["zh-hans"], ensure_ascii=False),
            json.dumps(load(CONTENT / "first-love-public.json")["zh-hans"], ensure_ascii=False),
            load(CONTENT / "summer-poem.json")["texts"]["zh-hans"],
            json.dumps(load(CONTENT / "summer-poem.json")["locales"]["zh-hans"], ensure_ascii=False),
            subprocess.check_output([
                "node", "-e",
                "const fs=require('node:fs'),vm=require('node:vm');"
                "const s=fs.readFileSync('content/poetry-voucher-app/i18n.js','utf8');"
                "process.stdout.write(vm.runInNewContext(s.split('const traditionalOverrides')[0]"
                "+ ';localeRows.map(row=>row[2]).join(\"\")'));"
            ], cwd=ROOT, text=True),
            subprocess.check_output([
                "node", "-e",
                "const fs=require('fs'),vm=require('vm');"
                "const s=fs.readFileSync('content/poetry-voucher-app/shop-copy.js','utf8');"
                "process.stdout.write(vm.runInNewContext(s+';Object.values(SHOP_COPY).map(r=>r[2]).join(\"\")'));"
            ], cwd=ROOT, text=True),
        ]
    )
    forbidden_traditional = set("體語攝寫詞詩電郵證據閱讀顯儲裝襯線縮欄寬簡動對虛擬製遙經濟擴綠轉換檔錄劇膠發義聲幀長評論會這兩倫學麗後無題頂頁別處")
    leaked = sorted(char for char in forbidden_traditional if char in zh_hans_text)
    if leaked:
        errors.append("zh-hans contains Traditional-only glyphs that should be simplified: " + " ".join(leaked))

    font_dir = ROOT / "assets" / "fonts"
    font_meta_path = font_dir / "hanpu-chinese.meta.json"
    if not font_meta_path.exists():
        errors.append("Shared Chinese font metadata is missing")
    else:
        font_meta = load(font_meta_path)
        covered = set()
        faces = {face["file"]: face for face in font_meta.get("faces", [])}
        # The optional gap face holds characters missing from I.MingCP 8.10
        # (built by rebuild-chinese-fonts.py from a pinned second source).
        partitions = ("hanpu-chinese-common.woff2", "hanpu-chinese-home.woff2", "hanpu-chinese-home-shared.woff2",
                      "hanpu-chinese-home-hant.woff2", "hanpu-chinese-home-hans.woff2", "hanpu-chinese.woff2")
        if "hanpu-chinese-gap.woff2" in faces:
            partitions += ("hanpu-chinese-gap.woff2",)
        for filename in partitions:
            font_path = font_dir / filename
            chars_path = font_dir / (filename.removesuffix(".woff2") + "-characters.txt")
            face = faces.get(filename)
            if not face or not font_path.exists() or not chars_path.exists():
                errors.append(f"Shared Chinese font or character list is missing: {filename}")
                continue
            chars = chars_path.read_text(encoding="utf-8")
            if covered.intersection(chars):
                errors.append("Shared Chinese font partitions overlap")
            covered.update(chars)
            if face.get("character_count") != len(chars):
                errors.append(f"Shared Chinese font character count is stale: {filename}")
            if face.get("sha256") != hashlib.sha256(font_path.read_bytes()).hexdigest():
                errors.append(f"Shared Chinese font hash differs from metadata: {filename}")
        chars = "".join(sorted(covered))
        if font_meta.get("character_count") != len(chars) or font_meta.get("character_set_sha256") != hashlib.sha256(chars.encode("utf-8")).hexdigest():
            errors.append("Shared Chinese font character metadata is stale")
        missing = set(simplified_font_characters(zh_hans_text)) - covered
        if missing:
            errors.append("Shared Chinese font misses Simplified-Chinese copy: " + "".join(sorted(missing)))

    for locale in locales:
        folder = ROOT if locale == "en" else ROOT / locale
        locale_data = load(CONTENT / "locales" / f"{locale}.json")
        expected_lang = next(item["html_lang"] for item in languages if item["id"] == locale)
        for essay in essay_registry:
            slug = essay["slug"]
            essay_path = folder / "writing" / slug / "index.html"
            if not essay_path.exists():
                errors.append(f"missing generated {essay_path.relative_to(ROOT)}")
                continue
            essay_text = essay_path.read_text(encoding="utf-8")
            if re.search(r"{{[A-Za-z0-9_.]+}}", essay_text):
                errors.append(f"{essay_path.relative_to(ROOT)}: unresolved template token")
            if not re.search(rf'<html\b[^>]*\blang="{re.escape(expected_lang)}"', essay_text):
                errors.append(f"{essay_path.relative_to(ROOT)}: wrong html lang")
            if '<div lang="en-GB">' not in essay_text:
                errors.append(f"{essay_path.relative_to(ROOT)}: essay body is not explicitly marked as English")
            if essay_text.count('class="current"') != 1:
                errors.append(f"{essay_path.relative_to(ROOT)}: expected one current essay language")
            essay_alternates = len(re.findall(r'<link rel="alternate" hreflang=', essay_text))
            if essay_alternates != expected_alternates:
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: expected {expected_alternates} essay hreflang links, got {essay_alternates}"
                )
            for contract in (
                '<meta property="og:image"',
                '<meta name="twitter:card" content="summary_large_image">',
                '<script type="application/ld+json">',
                'rel="manifest" href="/site.webmanifest?v=20261225a"',
                'assets/site-icon-32.png',
                'assets/site-icon-64.png',
                'assets/apple-touch-icon.png',
                '<meta name="application-name" content="Hanpu Li">',
            ):
                if contract not in essay_text:
                    errors.append(
                        f"{essay_path.relative_to(ROOT)}: missing head contract {contract}"
                    )
            scholarly_note_slugs = {
                "hogg-auteur",
                "film-carbon-boundaries",
                "accent-profile",
                "final-e-history",
            }
            if slug in scholarly_note_slugs:
                for contract in (
                    'class="essay-note essay-provenance"',
                    'role="doc-noteref"',
                    'role="doc-endnotes"',
                ):
                    if contract not in essay_text:
                        errors.append(
                            f"{essay_path.relative_to(ROOT)}: missing scholarly note contract {contract}"
                        )
            note_refs = re.findall(
                r'<a\b(?=[^>]*\bid="([^"]+)")(?=[^>]*\bhref="#([^"]+)")'
                r'(?=[^>]*\brole="doc-noteref")[^>]*>(\d+)</a>',
                essay_text,
            )
            note_ids = set(
                re.findall(
                    r'<li\b(?=[^>]*\bid="([^"]+)")[^>]*>',
                    essay_text,
                )
            )
            for index, (ref_id, note_id, label) in enumerate(note_refs, 1):
                if label != str(index):
                    errors.append(
                        f"{essay_path.relative_to(ROOT)}: note label {label} is out of sequence at position {index}"
                    )
                if note_id not in note_ids:
                    errors.append(
                        f"{essay_path.relative_to(ROOT)}: note reference {ref_id} targets missing #{note_id}"
                    )
                if f'href="#{ref_id}"' not in essay_text:
                    errors.append(
                        f"{essay_path.relative_to(ROOT)}: note #{note_id} has no backlink to #{ref_id}"
                    )
            if note_ids and len(note_refs) != len(note_ids):
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: {len(note_refs)} note references for {len(note_ids)} endnotes"
                )
            if slug == "hogg-auteur":
                if 'class="essay-appendix"' not in essay_text:
                    errors.append(f"{essay_path.relative_to(ROOT)}: missing Hogg corpus appendix")
                if '<caption>Texts analysed and their role in the argument</caption>' not in essay_text:
                    errors.append(f"{essay_path.relative_to(ROOT)}: missing Hogg corpus caption")
            essay_home_href = "/" if locale == "en" else f"/{locale}/"
            if '<footer class="page-footer essay-footer" translate="no">' not in essay_text:
                errors.append(f"{essay_path.relative_to(ROOT)}: missing shared page footer")
            elif not re.search(
                rf'<footer class="page-footer essay-footer" translate="no">.*?<a href="{re.escape(essay_home_href)}">',
                essay_text,
                flags=re.S,
            ):
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: essay footer must return to the current-locale home"
                )
            essay_about_href = "/about.html" if locale == "en" else f"/{locale}/about.html"
            if not re.search(
                rf'<footer class="page-footer essay-footer" translate="no">.*?<a href="{re.escape(essay_about_href)}">',
                essay_text,
                flags=re.S,
            ):
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: essay footer is missing localized about link"
                )
            essay_nav_numbers = re.findall(r'data-nav="([a-z]+)"', essay_text)
            if essay_nav_numbers != ["writing", "ci", "work", "photo", "other", "profile"]:
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: portfolio nav order is {essay_nav_numbers}, expected 01–06"
                )
            if not re.search(
                r'<span\b[^>]*aria-current="page"[^>]*data-nav="writing"',
                essay_text,
            ):
                errors.append(
                    f"{essay_path.relative_to(ROOT)}: essay must mark 01 writing as current"
                )
            for language in languages:
                lid = language["id"]
                if lid == locale:
                    continue
                href = f"/writing/{slug}/" if lid == "en" else f"/{lid}/writing/{slug}/"
                if f'href="{href}"' not in essay_text:
                    errors.append(
                        f"{essay_path.relative_to(ROOT)}: missing essay language link {href}"
                    )

        for name in ("index.html", "ci.html", "shi.html", "about.html", "contexts.html", "photographs.html", "404.html"):
            path = folder / name
            if not path.exists():
                errors.append(f"missing generated {path.relative_to(ROOT)}")
                continue
            text = path.read_text(encoding="utf-8")
            if re.search(r"{{[A-Za-z0-9_.]+}}", text):
                errors.append(f"{path.relative_to(ROOT)}: unresolved template token")
            expected = next(item["html_lang"] for item in languages if item["id"] == locale)
            if not re.search(rf'<html\b[^>]*\blang="{re.escape(expected)}"', text):
                errors.append(f"{path.relative_to(ROOT)}: wrong html lang")
            has_chinese_font = "hanpu-chinese.woff2" in text
            chinese = locale in {"zh", "zh-hans"}
            if chinese and "hanpu-chinese-home-shared.woff2" not in text:
                errors.append(f"{path.relative_to(ROOT)}: Chinese page is missing the shared font subset")
            if chinese and has_chinese_font == (name == "index.html"):
                errors.append(f"{path.relative_to(ROOT)}: the full Chinese subset is preloaded on every Chinese page except the home page")
            if locale not in {"zh", "zh-hans"} and has_chinese_font:
                errors.append(f"{path.relative_to(ROOT)}: non-Chinese page must not preload the full Chinese subset")
            if name != "404.html":
                alternates = len(re.findall(r'<link rel="alternate" hreflang=', text))
                if alternates != expected_alternates:
                    errors.append(
                        f"{path.relative_to(ROOT)}: expected {expected_alternates} hreflang links, got {alternates}"
                    )
                for contract in (
                    '<meta property="og:image"',
                    '<meta name="twitter:card" content="summary_large_image">',
                    '<script type="application/ld+json">',
                ):
                    if contract not in text:
                        errors.append(
                            f"{path.relative_to(ROOT)}: missing head contract {contract}"
                        )
            for icon in (
                "assets/site-icon-32.png",
                "assets/site-icon-64.png",
                "assets/apple-touch-icon.png",
                'rel="manifest" href="/site.webmanifest?v=20261225a"',
                '<meta name="application-name" content="Hanpu Li">',
            ):
                if icon not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing shared icon {icon}")
            visible_text = re.sub(
                r"<template\b[^>]*>.*?</template>",
                "",
                text,
                flags=re.S,
            )
            nav_numbers = re.findall(r'data-nav="([a-z]+)"', visible_text)
            if nav_numbers != ["writing", "ci", "work", "photo", "other", "profile"]:
                errors.append(
                    f"{path.relative_to(ROOT)}: portfolio nav order is {nav_numbers}, expected 01–06"
                )
            expected_current = {"ci.html": "ci", "shi.html": "ci", "photographs.html": "photo"}.get(name)
            if expected_current and not re.search(
                rf'<span\b[^>]*aria-current="page"[^>]*data-nav="{expected_current}"',
                text,
            ):
                errors.append(
                    f"{path.relative_to(ROOT)}: expected nav item {expected_current} to be current"
                )
            if name == "about.html":
                about = about_site[locale]
                if about["title"] not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing localized about title")
                if sum('about-section' in classes.split() for classes in re.findall(r'<section\b[^>]*class="([^"]*)"', text)) != 8:
                    errors.append(f"{path.relative_to(ROOT)}: expected seven editorial sections and the plates")
                if 'z-atoc-row' not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing about table of contents")
                if 'id="principles"' not in text or 'href="#principles"' not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing About principles anchor")
                if "/mail-assistant/" in text:
                    errors.append(f"{path.relative_to(ROOT)}: About must describe the personal site only")
                for section_id in expected_about_ids:
                    if f'id="{section_id}"' not in text:
                        errors.append(
                            f"{path.relative_to(ROOT)}: missing about section #{section_id}"
                        )
                outside_languages = re.sub(
                    r'<nav class="(?:page-languages|z-langs)".*?</nav>', "", text, flags=re.S
                )
                if 'aria-current="page"' in outside_languages:
                    errors.append(
                        f"{path.relative_to(ROOT)}: about page must not mark a numbered portfolio section current"
                    )
            if name == "contexts.html":
                context_copy = contexts[locale]
                if context_copy["title"] not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing localized contexts title")
                if len(re.findall(r'class="about-section contexts-section\b', text)) != 3:
                    errors.append(f"{path.relative_to(ROOT)}: expected three contexts sections")
                for section in context_copy["sections"]:
                    if f'id="{section["id"]}"' not in text:
                        errors.append(
                            f"{path.relative_to(ROOT)}: missing contexts section #{section['id']}"
                        )
                outside_languages = re.sub(
                    r'<nav class="(?:page-languages|z-langs)".*?</nav>', "", text, flags=re.S
                )
                if 'aria-current="page"' in outside_languages:
                    errors.append(
                        f"{path.relative_to(ROOT)}: contexts page must not mark a numbered portfolio section current"
                    )
            if name in {"ci.html", "shi.html"}:
                home_href = "/" if locale == "en" else f"/{locale}/"
                if '<footer class="page-footer">' not in text:
                    errors.append(f"{path.relative_to(ROOT)}: missing shared page footer")
                elif not re.search(
                    rf'<footer class="page-footer">.*?<a href="{re.escape(home_href)}">',
                    text,
                    flags=re.S,
                ):
                    errors.append(
                        f"{path.relative_to(ROOT)}: page footer must return to the current-locale home"
                    )
            if name == "404.html" and 'aria-current="page"' in re.sub(
                r'<nav class="(?:page-languages|z-langs)".*?</nav>', "", visible_text, flags=re.S
            ):
                errors.append(f"{path.relative_to(ROOT)}: 404 portfolio nav must not mark a current section")
            if name == "index.html":
                about_href = "/about.html" if locale == "en" else f"/{locale}/about.html"
                if not re.search(
                    rf'<footer class="z-foot">.*?<a href="{re.escape(about_href)}">',
                    text,
                    flags=re.S,
                ):
                    errors.append(
                        f"{path.relative_to(ROOT)}: site footer is missing localized about link"
                    )
                section_order = re.findall(r'<(?:section|aside) id="([a-z-]+)"', text)
                expected_order = ["writing", "ci", "work", "photo", "other-work", "profile"]
                if [s for s in section_order if s in expected_order] != expected_order:
                    errors.append(
                        f"{path.relative_to(ROOT)}: home sections are {section_order}, expected {expected_order}"
                    )
            if name in {'ci.html','shi.html'}:
                if 'id="poetry-legacy-map"' not in text or 'content="noindex,follow"' not in text:
                    errors.append(f'{path.relative_to(ROOT)}: missing progressive legacy-link bridge')
                expected_targets=LIBRARY.legacy_targets(name[:-5],locale)
                for old,target in expected_targets.items():
                    if old and f'id="{old}"' not in text:
                        errors.append(f'{path.relative_to(ROOT)}: lost legacy anchor {old}')
                    if old and f'href="{target}"' not in text:
                        errors.append(f'{path.relative_to(ROOT)}: missing static recovery link {target}')
            if name == "index.html":
                shi_href = "#other-work"
                if not re.search(
                    rf'<a\b[^>]*href="{re.escape(shi_href)}"[^>]*data-nav="other"',
                    text,
                ):
                    errors.append(
                        f"{path.relative_to(ROOT)}: home navigation is missing the other-work section link"
                    )
                shi_label = locale_data["common"]["nav"]["other"]
                if shi_label not in text:
                    errors.append(f"{path.relative_to(ROOT)}: home navigation is missing localized poem label {shi_label!r}")
                essay_href = "/writing/trainspotting/" if locale == "en" else f"/{locale}/writing/trainspotting/"
                if text.count(f'href="{essay_href}"') < 1:
                    errors.append(
                        f"{path.relative_to(ROOT)}: Trainspotting links do not stay in the current locale"
                    )
            if name == "404.html":
                if locale_data["notfound"]["line"] != b2_quotes[locale]:
                    errors.append(
                        f"{locale} 404 quote no longer matches the established B2 · Tasuoxing translation"
                    )
                if locale_data["notfound"]["source"] != expected_404_sources[locale]:
                    errors.append(
                        f"{locale} 404 source must attribute the line to Hanpu Li’s own B2 in the cycle"
                    )
                ci_href = LIBRARY.work_url("jia-yi-b2",locale)
                if f'href="{ci_href}"' not in text:
                    errors.append(f"{path.relative_to(ROOT)}: 404 source citation does not link to B2")
                for key in ("line", "description", "source", "home"):
                    if locale_data["notfound"][key] not in text:
                        errors.append(f"{path.relative_to(ROOT)}: missing localized notfound.{key}")
                if 'href="/assets/site.css?v=' not in text or 'src="/assets/accessibility.js"' not in text:
                    errors.append(
                        f"{path.relative_to(ROOT)}: 404 assets must be root-relative so real nested misses stay styled"
                    )
                if locale == "en":
                    if 'data-real-404-router' not in text:
                        errors.append("root 404 must include the real-miss locale router")
                    for routed_locale in locales:
                        if f'id="notfound-locale-{routed_locale}"' not in text:
                            errors.append(
                                f"root 404 locale router is missing inert template {routed_locale}"
                            )
                    if ".innerHTML" in text or ".outerHTML" in text:
                        errors.append("root 404 locale router must not parse locale strings as HTML")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("i18ncheck: locale schemas, literary line structure, generated pages and hreflang OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
