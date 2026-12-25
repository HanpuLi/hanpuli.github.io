"""Reading layers (讀解層) tied to reviewed classical originals.

Each layer belongs to one interface language and is off by default:

- cipu (zh): the tonal pattern of the 欽定詞譜 example lyric, drawn beside each
  character, with its 句/讀/韻/叶 notes after the character;
- rusheng (zh-hans): entering-tone characters by 廣韻, and pinyin for characters
  outside the first-level list of 通用規範漢字表;
- construe / interlinear / juxtalineaire / podstrochnik (en / de / fr / ru):
  word-for-word layers set as a horizontal block below the poem.

Every text is tied to the SHA-256 of its Traditional Chinese original; editing
an original fails the build until its layers are reviewed again. Offsets count
code points of that body (the Simplified mirror keeps the same shape).
"""
from __future__ import annotations

import hashlib
import html
import re
from typing import Any
from urllib.parse import quote

from poetry_library import Library, read

HAN = re.compile(r'[㐀-鿿\U00020000-\U0003ffff]')
MARKS = {'P', 'Z', 'PZ', 'ZP', '?'}
KATAKANA = re.compile(r'[ァ-ヺー]+')
GAPS = {'illegible', 'variant', 'absent', 'unlocated'}
ALT_PRINT = 'https://dl.ndl.go.jp/pid/991498'
DIGITS = dict(zip('0123456789', '〇一二三四五六七八九'))
BLOCKS = {'construe': 'en', 'interlinear': 'de', 'juxtalineaire': 'fr', 'podstrochnik': 'ru'}
INTERLINEAR_KEY = {'construe': 'en', 'interlinear': 'de', 'juxtalineaire': 'fr', 'podstrochnik': 'ru'}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def italics(text: str) -> str:
    """Hachette's added words are printed in italics; the data marks them *thus*."""
    return re.sub(r'\*([^*]+)\*', r'<i>\1</i>', esc(text))


def keep(cell: str, punct: str) -> str:
    """Keep punctuation on the same line as the character it follows."""
    return (f'<span class="poetry-il-keep">{cell}'
            f'<span class="poetry-il-punct" lang="zh-Hant-HK">{esc(punct)}</span></span>')


class Layers:
    def __init__(self, library: Library):
        self.library = library
        content = library.content / 'poetry'
        self.notes = read(content / 'layer-notes.json')
        self.cipu = read(content / 'layer-cipu.json')['texts']
        self.rusheng = read(content / 'layer-rusheng.json')['texts']
        self.interlinear = read(content / 'layer-interlinear.json')['layers']
        kanon = read(content / 'layer-kanon.json')
        self.kanon, self.kanon_source = kanon['texts'], kanon['source']
        self.simplified = read(content / 'simplified.json')['texts']
        if set(self.notes['layers']) != {'cipu', 'rusheng', 'kanon', *BLOCKS}:
            raise ValueError('Reading-layer notes must describe exactly the known layers')
        for layer_id, note in self.notes['layers'].items():
            expected = {'cipu': 'zh', 'rusheng': 'zh-hans', 'kanon': 'ja', **BLOCKS}[layer_id]
            if note['locale'] != expected or not note['label'].strip() or not note['note']:
                raise ValueError('Bad reading-layer note: ' + layer_id)
            for part in note['note']:
                if isinstance(part, dict) and 'href' in part and not part['href'].startswith('https://'):
                    raise ValueError('Reading-layer sources require HTTPS: ' + layer_id)
        for tid, entry in self.cipu.items():
            body = self._body(tid, entry)
            positions = [i for i, c in enumerate(body) if HAN.match(c)]
            if [m['i'] for m in entry['marks']] != positions:
                raise ValueError('標律 must mark every character exactly once: ' + tid)
            for mark in entry['marks']:
                if body[mark['i']] != mark['char'] or mark['mark'] not in MARKS:
                    raise ValueError(f'標律 mark does not match the original: {tid} {mark}')
                if mark['mark'] == '?' and not mark.get('note'):
                    raise ValueError(f'Unread 標律 circle needs a note: {tid} {mark}')
        for tid, entry in self.rusheng.items():
            body = self._body(tid, entry)
            simplified = self.simplified[tid]['body']
            if len(simplified) != len(body):
                raise ValueError('Simplified original no longer aligns with 入聲 marks: ' + tid)
            for kind in ('rusheng', 'pinyin', 'liangdu'):
                offsets = [item['i'] for item in entry[kind]]
                if offsets != sorted(set(offsets)):
                    raise ValueError(f'入聲 {kind} offsets must be ordered and distinct: {tid}')
                for item in entry[kind]:
                    if simplified[item['i']] != item['char']:
                        raise ValueError(f'入聲 {kind} does not match the original: {tid} {item}')
            if {i['i'] for i in entry['rusheng']} & {i['i'] for i in entry['liangdu']}:
                raise ValueError('A 兩讀 character is not also marked 入聲: ' + tid)
            if any(not item['pinyin'].strip() or not item['source'] for item in entry['pinyin']):
                raise ValueError('Pinyin requires a reading and its dictionary source: ' + tid)
        for tid, entry in self.kanon.items():
            body = self._body(tid, entry)
            marked = [m['i'] for m in entry['marks']]
            blank = [b['i'] for b in entry['blank']]
            if sorted(marked + blank) != [i for i, c in enumerate(body) if HAN.match(c)] or set(marked) & set(blank):
                raise ValueError('漢音・呉音 must account for every character exactly once: ' + tid)
            for mark in entry['marks']:
                kana = mark['kan'] + mark['go']
                if body[mark['i']] != mark['char'] or not kana or not KATAKANA.fullmatch(kana):
                    raise ValueError(f'漢音・呉音 mark does not match the original: {tid} {mark}')
                if mark['common'] and mark['go'] and mark['go'] != mark['kan']:
                    raise ValueError(f'A common 漢呉音 reading has one form: {tid} {mark}')
            if any(b['reason'] not in GAPS for b in entry['blank']):
                raise ValueError('Unknown 漢音・呉音 gap reason: ' + tid)
            for item in entry['blank'] + entry['partial']:
                if body[item['i']] != item['char']:
                    raise ValueError(f'漢音・呉音 gap does not match the original: {tid} {item}')
        for layer_id, lang in INTERLINEAR_KEY.items():
            for tid, entry in self.interlinear[lang]['texts'].items():
                body = self._body(tid, entry)
                seen, position = [], 0
                for segment in entry['segments']:
                    start = segment['start']
                    if start < position or body[start:start + len(segment['src'])] != segment['src']:
                        raise ValueError(f'{layer_id} segment does not match the original: {tid}')
                    position = start + len(segment['src'])
                    for token in segment['tokens']:
                        if not start <= token['i'] < position or not str(token['gloss']).strip():
                            raise ValueError(f'{layer_id} token outside its segment or unglossed: {tid}')
                        seen.append(token['i'])
                    if lang == 'en':
                        order = [t['order'] for t in segment['tokens'] if t['order'] is not None]
                        if sorted(order) != list(range(1, len(order) + 1)) or not segment['construe']:
                            raise ValueError(f'Construe order must run 1…n: {tid} {segment["src"]}')
                    if lang == 'fr':
                        rows = sorted(i for row in segment['rows'] for i in row['i'])
                        if rows != sorted(t['i'] for t in segment['tokens']) or any(
                                ''.join(body[i] for i in row['i']) != row['src'] for row in segment['rows']):
                            raise ValueError(f'Juxtalinear rows must reorder the segment exactly: {tid}')
                    if lang == 'ru' and not segment['podstrochnik'].strip():
                        raise ValueError(f'Missing podstrochnik: {tid} {segment["src"]}')
                if sorted(seen) != [i for i, c in enumerate(body) if HAN.match(c)]:
                    raise ValueError(f'{layer_id} must gloss every character exactly once: {tid}')

    def _body(self, tid: str, entry: dict[str, Any]) -> str:
        if tid not in self.library.texts:
            raise ValueError('Reading layer for an unknown text: ' + tid)
        body = self.library.edition(tid, 'zh')['body']
        if entry.get('source_body_sha256') != hashlib.sha256(body.encode()).hexdigest():
            raise ValueError('Review reading layers after an original-text change: ' + tid)
        return body

    # ---- page parts -------------------------------------------------------
    def for_locale(self, locale: str) -> list[str]:
        return [lid for lid, note in self.notes['layers'].items() if note['locale'] == locale]

    def present(self, tid: str, locale: str, classical: bool = True) -> list[str]:
        """Layers with data for this text; a modern poem takes only the block layers."""
        result = []
        for lid in self.for_locale(locale):
            if not classical and lid not in BLOCKS:
                continue
            if lid == 'cipu' and tid in self.cipu or lid == 'rusheng' and tid in self.rusheng \
                    or lid == 'kanon' and tid in self.kanon \
                    or lid in BLOCKS and tid in self.interlinear[BLOCKS[lid]]['texts']:
                result.append(lid)
        return result

    def body_attributes(self, tid: str, locale: str) -> str:
        """In-text layers: data read by poetry-layout.js when the layer is on."""
        attrs = []
        if locale == 'zh' and tid in self.cipu:
            marks = ','.join(f'{m["i"]}:{m["mark"]}' + (':' + m['after'] if m.get('after') else '')
                             for m in self.cipu[tid]['marks'])
            attrs.append(f' data-poetry-cipu="{esc(marks)}"')
        if locale == 'zh-hans' and tid in self.rusheng:
            entry = self.rusheng[tid]
            rings = ','.join(str(i['i']) for i in entry['rusheng'])
            pinyin = ','.join(f'{item["i"]}:{item["pinyin"]}' for item in entry['pinyin'])
            # An empty list is left out, not written as an empty attribute.
            if rings:
                attrs.append(f' data-poetry-rusheng="{rings}"')
            if pinyin:
                attrs.append(f' data-poetry-pinyin="{esc(pinyin)}"')
        if locale == 'ja' and tid in self.kanon:
            # i:漢音:呉音[:c]; c = one reading common to both (only the 漢音 side is written).
            kanon = ','.join(f'{m["i"]}:{m["kan"]}:{"" if m["common"] else m["go"]}' + (':c' if m['common'] else '')
                             for m in self.kanon[tid]['marks'])
            attrs.append(f' data-poetry-kanon="{esc(kanon)}"')
        return ''.join(attrs)

    def _note_html(self, parts: list[Any]) -> str:
        out = []
        for part in parts:
            if isinstance(part, str):
                out.append(esc(part))
            elif 'href' in part:
                out.append(f'<a href="{esc(part["href"])}">{esc(part["text"])}</a>')
            else:
                out.append(f'<cite>{esc(part["cite"])}</cite>')
        return ''.join(out)

    def toggles(self, layer_ids: list[str]) -> str:
        return ''.join(
            f'<button type="button" class="poetry-layer-toggle" data-poetry-layer-toggle="{lid}" '
            f'data-poetry-layer-mode="{self.notes["layers"][lid]["mode"]}"'
            + (' data-poetry-layer-exclusive="kunten"' if lid == 'kanon' else '') + ' aria-pressed="false">'
            f'{esc(self.notes["layers"][lid]["label"])}</button>' for lid in layer_ids)

    def page_notes(self, layer_ids: list[str]) -> str:
        return ''.join(f'<p class="poetry-layer-note" data-poetry-layer-note="{lid}" hidden>'
                       f'{self._note_html(self.notes["layers"][lid]["note"])}</p>' for lid in layer_ids)

    def text_parts(self, tid: str, locale: str, classical: bool = True) -> str:
        """Per-text sources and blocks, placed after the original/translation pair."""
        rows = []
        for lid in self.present(tid, locale, classical):
            if lid == 'cipu':
                rows.append(self._cipu_source(tid))
            elif lid == 'rusheng':
                rows.append(self._rusheng_source(tid))
            elif lid == 'kanon':
                rows.append(self._kanon_source(tid))
            else:
                rows.append(self._block(lid, tid))
        return ''.join(rows)

    def _cipu_source(self, tid: str) -> str:
        e = self.cipu[tid]
        pages = e['djvu_pages']
        page_label = f'{pages[0]}' if len(pages) == 1 else f'{pages[0]}–{pages[-1]}'
        label = e['ti_label'] if e['ti_label'].startswith('又一體') else ''
        notes = [m for m in e['marks'] if m.get('note')]
        body = self.library.edition(tid, 'zh')['body']
        detail = ''
        if notes:
            detail = '<ul class="poetry-layer-points">' + ''.join(
                f'<li>第{sum(1 for c in body[:m["i"] + 1] if HAN.match(c))}字「{esc(m["char"])}」：{esc(m["note"])}</li>'
                for m in notes) + '</ul>'
        volume = re.search(r'(\d+)冊', e['djvu_file']).group(1)
        commons = ('https://commons.wikimedia.org/w/index.php?title=File:'
                   + quote(e['djvu_file'].replace(' ', '_')) + f'&page={pages[-1]}')
        return (f'<div class="poetry-layer-source" data-poetry-layer-source="cipu" hidden>'
                f'<p>據《欽定詞譜》{esc(e["juan"])}〈{esc(e["tune"])}〉{esc(label)}，'
                f'{esc(e["author"])}詞「{esc(e["first_line"])}」{esc(e["ti_desc"])}；'
                f'<a href="{esc(commons)}">四庫本第{"".join(DIGITS[d] for d in volume)}冊 djvu 第{page_label}頁</a>'
                f'（<a href="{esc(e["wikisource_url"])}">維基文庫錄文</a>）。</p>{detail}</div>')

    def _kanon_source(self, tid: str) -> str:
        e, src = self.kanon[tid], self.kanon_source
        dot = '・'.join
        points = []
        gaps = {
            'illegible': '同書の当該条は印刷が不鮮明で仮名を読み取れないため、記さない。',
            'variant': '同書はこの字の条に他字に通ずることのみを記して音を載せないため、記さない。',
            'absent': '同書に収めないため、記さない。',
            'unlocated': '同書に当該条を見出せなかったため、記さない。',
        }
        for reason, sentence in gaps.items():
            chars = [b['char'] for b in e['blank'] if b['reason'] == reason]
            if chars:
                points.append(f'{esc(dot(dict.fromkeys(chars)))}：{sentence}')
        sides = {'kan': '漢音', 'go': '呉音'}
        for item in e['partial']:
            points.append(f'{esc(item["char"])}：{sides[item["side"]]}の仮名が不鮮明なため、その側は記さない。')
        alt = [m['char'] for m in e['marks'] if m.get('alt_print')]
        if alt:
            points.append(f'{esc(dot(dict.fromkeys(alt)))}：同書の当該条の仮名が不鮮明なため、'
                          f'<a href="{ALT_PRINT}">同版の1909年印本</a>によって補い読む。')
        borrowed = dict.fromkeys((m['char'], m['kanwa_form']) for m in e['marks'] if m['kanwa_form'])
        if borrowed:
            points.append('・'.join(esc(c) for c, _ in borrowed) + '：同書は' + ''.join(f'「{esc(f)}」' for _, f in borrowed)
                          + 'の字頭のもとに音を載せる。それによって記す。')
        detail = ('<ul class="poetry-layer-points">' + ''.join(f'<li>{p}</li>' for p in points) + '</ul>') if points else ''
        return (f'<div class="poetry-layer-source" data-poetry-layer-source="kanon" hidden>'
                f'<p>漢音・呉音は<a href="{esc(src["ndl_url"])}">『{esc(src["title"])}』</a>'
                f'（{esc(src["publisher"])}、{src["year"]}年）による。</p>{detail}</div>')

    def _rusheng_source(self, tid: str) -> str:
        e = self.rusheng[tid]
        if not e['liangdu']:
            return ''
        items = '；'.join(f'{esc(i["char"])}（{esc(i["guangyun"])}）' for i in e['liangdu'])
        return (f'<div class="poetry-layer-source" data-poetry-layer-source="rusheng" hidden>'
                f'<p>两读不标：{items}。</p></div>')

    def _block(self, lid: str, tid: str) -> str:
        lang = BLOCKS[lid]
        entry = self.interlinear[lang]['texts'][tid]
        body = self.library.edition(tid, 'zh')['body']
        # Each block is a landmark; the poem's title keeps the names unique on the page.
        code = self.library.work_for_text(tid)['authorial_label']
        label = f"{self.notes['layers'][lid]['label']}: " + (f'{self.library.label(code, lang)} · ' if code else '') + self.library.edition(tid, lang)['title']
        # Drafts of one work share their titles; the draft's own label tells them apart.
        version = self.library.versions[self.library.texts[tid]['version']]
        if len(self.library.work_for_text(tid)['versions']) > 1 and version['label'].get(lang):
            label += f" · {version['label'][lang]}"
        rows, stanza = [], 0
        for segment in entry['segments']:
            here = body[:segment['start']].count('\n\n')
            if here != stanza:
                rows.append('<hr class="poetry-il-stanza">')
                stanza = here
            rows.append(getattr(self, '_seg_' + lang)(segment, body))
        return (f'<section class="poetry-layer-block poetry-il-{lang}" data-poetry-layer-block="{lid}" '
                f'lang="{lang}" aria-label="{esc(label)}" hidden>{"".join(rows)}</section>')

    @staticmethod
    def _tail(segment: dict[str, Any], body: str) -> str:
        end = segment['start'] + len(segment['src'])
        last = max(t['i'] for t in segment['tokens'])
        return body[last + 1:end]

    def _seg_en(self, segment: dict[str, Any], body: str) -> str:
        cells = []
        for k, token in enumerate(segment['tokens']):
            letter = 'abcdefghijklmnopqrstuvwxyz'[k]
            order = token['order']
            dots = ('<span class="poetry-il-dots" aria-hidden="true">' + '•' * order + '</span>'
                    f'<span class="visually-hidden">{order}</span>') if order else \
                '<span class="poetry-il-dots" aria-hidden="true"></span>'
            cells.append(f'<span class="poetry-il-cell"><span class="poetry-il-gloss">'
                         f'<span class="poetry-il-letter" aria-hidden="true">{letter}</span> {esc(token["gloss"])}</span>'
                         f'<span class="poetry-il-char" lang="zh-Hant-HK">{esc(body[token["i"]])}</span>{dots}</span>')
        tail = self._tail(segment, body)
        if tail:
            cells.append(keep(cells.pop(), tail))
        return (f'<div class="poetry-il-seg"><p class="poetry-il-cells">{"".join(cells)}</p>'
                f'<p class="poetry-il-construe">{esc(segment["construe"])}</p></div>')

    def _seg_de(self, segment: dict[str, Any], body: str) -> str:
        cells = []
        for token in segment['tokens']:
            cells.append(f'<span class="poetry-il-cell"><span class="poetry-il-gloss">{esc(token["gloss"])}</span>'
                         f'<span class="poetry-il-char" lang="zh-Hant-HK">{esc(body[token["i"]])}</span></span>')
            nxt = token['i'] + 1
            if nxt < len(body) and not HAN.match(body[nxt]) and body[nxt] != '\n':
                cells.append(keep(cells.pop(), body[nxt]))
        return f'<div class="poetry-il-seg"><p class="poetry-il-cells">{"".join(cells)}</p></div>'

    def _seg_fr(self, segment: dict[str, Any], body: str) -> str:
        rows = ''.join(f'<span class="poetry-il-src" lang="zh-Hant-HK">{esc(row["src"])}</span>'
                       f'<span class="poetry-il-fr">{italics(row["fr"])}</span>' for row in segment['rows'])
        return f'<div class="poetry-il-seg poetry-il-columns">{rows}</div>'

    def _seg_ru(self, segment: dict[str, Any], body: str) -> str:
        return (f'<div class="poetry-il-seg"><p class="poetry-il-line" lang="zh-Hant-HK">{esc(segment["src"])}</p>'
                f'<p class="poetry-il-trot">{esc(segment["podstrochnik"])}</p></div>')
