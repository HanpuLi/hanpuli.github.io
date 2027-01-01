#!/usr/bin/env python3
"""Check work/version ownership, preserved text, canonical routes and migration links."""
from __future__ import annotations
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from poetry_library import Library, LANGS, materialize, read
from poetry_kundoku import Kundoku
from poetry_reading_aids import ReadingAids

ROOT=Path(__file__).resolve().parents[1]


# Receipt codes already issued. Receipts and orders keep printing them, so they
# may never change, disappear from the ledger or move to another paper edition.
# Append a new pin when a code is issued; never edit or remove one.
ISSUED_RECEIPT_CODES = (
    ('A1', 'jia-yi-a1-text', 'authorial'),
    ('B1', 'jia-yi-b1-text', 'authorial'),
    ('A2', 'jia-yi-a2-text', 'authorial'),
    ('B2', 'jia-yi-b2-text', 'authorial'),
    ('B3', 'jia-yi-b3-text', 'authorial'),
    ('B4', 'jia-yi-b4-text', 'authorial'),
    ('B5', 'jia-yi-b5-text', 'authorial'),
    ('A3', 'jia-yi-a3-text', 'authorial'),
    ('A4', 'jia-yi-a4-text', 'authorial'),
    ('A5', 'jia-yi-a5-text', 'authorial'),
    ('A6', 'jia-yi-a6-text', 'authorial'),
    ('A7', 'jia-yi-a7-text', 'authorial'),
    ('B6', 'jia-yi-b6-text', 'authorial'),
    ('A8', 'jia-yi-a8-text', 'authorial'),
    ('B7', 'jia-yi-b7-text', 'authorial'),
    ('A9', 'jia-yi-a9-text', 'authorial'),
    ('A10', 'jia-yi-a10-text', 'authorial'),
    ('ZHEGUTIAN 2026', 'zhegutian-20260909-text', 'legacy'),
    ('LINJIANGXIAN 2026', 'linjiangxian-20260909-text', 'legacy'),
    ('LINJIANGXIAN 2018', 'linjiangxian-20180108-revised-202610', 'legacy'),
    ('LINJIANGXIANYIN 2019', 'linjiangxianyin-20191028-revised-202610', 'legacy'),
    ('CHAOZHONGCUO 2018', 'chaozhongcuo-20181023-revised-202610', 'legacy'),
    ('FENGRUSONG 2018', 'fengrusong-20181102-revised-202610', 'legacy'),
    ('MANTINGFANG 2019', 'mantingfang-20191219-revised-202610', 'legacy'),
    ('MANJIANGHONG 2022 SEWN', 'manjianghong-2022-sewn-202610', 'legacy'),
    ('MANJIANGHONG 2022 ECHO', 'manjianghong-2022-echo-202610', 'legacy'),
    ('MANJIANGHONG 2026', 'manjianghong-rereading-202610-text', 'legacy'),
    ('QUEQIAOXIAN 2018', 'queqiaoxian-20181222-revised-202610', 'legacy'),
    ('ROOF 1', 'roof-splits-draft-1', 'legacy'),
    ('ROOF 2', 'roof-splits-draft-2', 'legacy'),
    ('YINGTIANCHANG 2026', 'yingtianchang-20261008-text', 'legacy'),
    ('SUMMER 2017', 'summer-2017-revised-20261008', 'legacy'),
    ('ZHEGUTIAN 2026.10.17', 'zhegutian-20261017-text', 'dated'),
    ('HUANXISHA 2026.10.20', 'huanxisha-20261020-text', 'dated'),
    ('PUSAMAN 2026.10.21', 'pusaman-20261021-text', 'dated'),
    ('FEIWU 2026.12.06 1', 'feiwu-20261206-duoli', 'dated'),
    ('FEIWU 2026.12.06 2', 'feiwu-20261206-fenghuangtai', 'dated'),
    ('FEIWU 2026.12.06 3', 'feiwu-20261206-qishi', 'dated'),
    ('YEYOUGONG 2026.12.25', 'yeyougong-20261225-text', 'dated'),
    ('CHAITOUFENG 2026.12.25', 'chaitoufeng-20261225-text', 'dated'),
)

def main() -> None:
    library=Library(ROOT)
    kundoku=Kundoku(library)
    aids=ReadingAids(library)
    fixture=read(ROOT/'tools/fixtures/poetry-before-refactor.json')
    errors=[]
    for key,expected in fixture['body_sha256'].items():
        tid,locale=key.rsplit('/',1)
        edition=library.edition(tid,locale)
        if edition is None or hashlib.sha256(edition['body'].encode()).hexdigest()!=expected:
            errors.append('Migration altered an existing literary text: '+key)
    if materialize(check=True):
        errors.append('Generated compatibility/catalogue data differs from the library')
    ordered=['jia-yi-'+p for p in ['a1','b1','a2','b2','b3','b4','b5','a3','a4','a5','a6','a7','b6','a8','b7','a9','a10']]
    # This is the author's existing order, not a hard upper bound on future membership.
    current=library.collections['jia-yi']['members']
    if [wid for wid in current if wid in ordered] != ordered:
        errors.append('Existing A/B members or their authorial order were lost')
    if library.works['jia-yi-a10']['form']!='qu':
        errors.append('The cycle must preserve the qu form of A10')
    if library.works['queqiaoxian-20181222']['composed']['start']!='2018-12-22':
        errors.append('The confirmed Queqiaoxian date was lost')
    if len(library.works['roof-splits']['versions'])!=2 or any(len(library.versions[v]['parts'])!=2 for v in library.works['roof-splits']['versions']):
        errors.append('Roof is a two-part work in two retained drafts')
    if library.works['feiwu-20261206'].get('title',{}).get('zh')!='飛烏' or len(library.works['feiwu-20261206']['versions'])!=3:
        errors.append('飛烏 is one titled work in three drafts (多麗, 鳳凰臺上憶吹簫, 戚氏)')
    if library.versions['manjianghong-2022-sewn-202610']['work']!=library.versions['manjianghong-2022-echo-202610']['work']:
        errors.append('Two rewritings of Manjianghong lost their common work')
    if library.versions['manjianghong-rereading-202610-text']['work']=='manjianghong-2022':
        errors.append('The independent later response was collapsed into a draft')
    if library.works['jia-yi-a4']['versions']!=['jia-yi-a4-text','linjiangxian-chongzuo-revised-202611']:
        errors.append('The Chongzuo lyric is another draft of A4, after the A4 text, not a separate work')
    # Edition order belongs to version metadata. The unnumbered Chinese title
    # must not silently acquire “I”/“一” in any translated literary title.
    for lid in ('en','ja','de','fr','ru'):
        first_title = library.edition('manjianghong-2022-sewn-202610', lid)['title']
        other_title = library.edition('manjianghong-2022-echo-202610', lid)['title']
        if re.search(r'(?:\s*[—–-]\s*(?:I|1)|\s*·\s*一)\s*$', first_title):
            errors.append(f'{lid} Manjianghong first rewriting: extraneous ordinal in title')
        if first_title == other_title:
            errors.append(f'{lid} Manjianghong rewritings: indistinguishable translated titles')
    routes_checked=0
    body_checks=0
    for locale in LANGS:
        for route in library.routes():
            path=ROOT/library.path(route,locale).strip('/')/'index.html'
            if not path.is_file():
                errors.append('Missing canonical reading route: '+str(path.relative_to(ROOT)));continue
            document=path.read_text(encoding='utf-8')
            canonical='https://hanpuli.github.io'+library.path(route,locale)
            if f'rel="canonical" href="{canonical}"' not in document:
                errors.append('Wrong canonical: '+str(path.relative_to(ROOT)))
            if len(re.findall(r'<link rel="alternate" hreflang=',document))!=len(LANGS)+1:
                errors.append('Incomplete language family: '+str(path.relative_to(ROOT)))
            if re.search(r'{{[A-Za-z0-9_.]+}}',document):
                errors.append('Unresolved template: '+str(path.relative_to(ROOT)))
            if route!='summer-2017':
                for tid,body in re.findall(r'<article\b[^>]*data-poetry-text="([^"]+)"[^>]*>(.*?)</article>',document,re.S):
                    actual=[html.unescape(s) for s in re.findall(r'<div class="body"(?: data-poetry-(?:rhymes|cipu|rusheng|pinyin|kanon)="[^"]+")*>(.*?)</div>',body,re.S)]
                    expected=[library.edition(tid,'zh-hans' if locale=='zh-hans' else 'zh')['body']]
                    if locale not in ('zh','zh-hans') and library.edition(tid,locale):
                        expected.append(library.edition(tid,locale)['body'])
                    classical=library.work_for_text(tid)['form'] in ('ci','shi','qu')
                    if locale=='ja' and classical:
                        expected.append(kundoku.body(tid))
                    reading=re.search(r'<details\b[^>]*data-poetry-kundoku="([^"]+)"',body)
                    if bool(reading)!=(locale=='ja' and classical) or (reading and reading[1]!=tid):
                        errors.append(f'Wrong kundoku ownership: {path.relative_to(ROOT)} / {tid}')
                    paraphrases=re.findall(r'<details\b([^>]*data-poetry-paraphrase="([^"]+)"[^>]*)>(.*?)</details>',body,re.S)
                    annotations=re.findall(r'<details\b([^>]*data-poetry-notes="([^"]+)"[^>]*)>(.*?)</details>',body,re.S)
                    has_aids=locale in ('zh','zh-hans') and classical
                    if len(paraphrases)!=int(has_aids) or len(annotations)!=int(has_aids):
                        errors.append(f'Wrong Chinese reading-aid coverage: {path.relative_to(ROOT)} / {tid}')
                    elif has_aids:
                        edition=aids.edition(tid,locale)
                        for disclosure,label in ((paraphrases[0],'paraphrase'),(annotations[0],'notes')):
                            attrs,owner,inner=disclosure
                            if owner!=tid or re.search(r'\bopen(?:\s|=|$)',attrs):
                                errors.append(f'Wrong or initially open Chinese disclosure: {path.relative_to(ROOT)} / {tid}')
                            if f'<summary>{html.escape(aids.labels[locale][label])}</summary>' not in inner:
                                errors.append(f'Wrong Chinese disclosure label: {path.relative_to(ROOT)} / {tid}')
                        rendered=re.search(r'<div class="reading-aid-body">(.*?)</div>',paraphrases[0][2],re.S)
                        if not rendered or html.unescape(rendered[1])!=edition['body']:
                            errors.append(f'Wrong Chinese paraphrase: {path.relative_to(ROOT)} / {tid}')
                        rendered_notes=re.findall(r'<dt>(.*?)</dt><dd>(.*?)</dd>',annotations[0][2],re.S)
                        expected_notes=[]
                        for note in edition['notes']:
                            links=[f'<a href="{html.escape(aids.references[rid]["url"])}">{html.escape(aids.references[rid]["label"][locale])}</a>' for rid in note['refs']]
                            sources=('<span class="annotation-sources">'+'；'.join(links)+'</span>') if links else ''
                            expected_notes.append((html.escape(note['lemma']),html.escape(note['body'])+sources))
                        if rendered_notes!=expected_notes:
                            errors.append(f'Wrong Chinese annotations/references: {path.relative_to(ROOT)} / {tid}')
                    if actual!=expected:
                        errors.append(f'Wrong rendered text/translation: {path.relative_to(ROOT)} / {tid}')
                    body_checks+=len(expected)
            routes_checked+=1
        for page in ('ci','shi'):
            legacy=ROOT/(f'{page}.html' if locale=='en' else f'{locale}/{page}.html')
            document=legacy.read_text(encoding='utf-8')
            match=re.search(r'<script id="poetry-legacy-map" type="application/json">(.*?)</script>',document,re.S)
            targets=library.legacy_targets(page,locale)
            if not match or json.loads(match[1])!=targets:
                errors.append('Wrong legacy map: '+str(legacy.relative_to(ROOT)))
            if 'content="noindex,follow"' not in document:
                errors.append('Legacy index still competes with canonical works')
            for old,target in targets.items():
                if old and (f'id="{old}"' not in document or f'href="{target}"' not in document):
                    errors.append('No-script recovery missing: '+old)
        for route,ident in library.moved().items():
            # A former reading address stays a noindex bridge to where its text now lives.
            moved=ROOT/library.path(route,locale).strip('/')/'index.html'
            document=moved.read_text(encoding='utf-8') if moved.is_file() else ''
            targets=library.moved_targets(ident,locale)
            match=re.search(r'<script id="poetry-legacy-map" type="application/json">(.*?)</script>',document,re.S)
            if not match or json.loads(match[1])!=targets or 'content="noindex,follow"' not in document \
               or f'href="{targets[""]}"' not in document:
                errors.append('Moved reading address lost its bridge: '+str(moved.relative_to(ROOT)))
            if ident in library.collections:
                places=[(library.member_url(wid,locale),library.anchor(wid),library.first_text(wid)) for wid in library.collections[ident]['members']]
            else:
                version=library.versions[ident]
                places=[(targets[''],targets[''].partition('#')[2] or version['work'],version['parts'][0])]
            for target,anchor,tid in places:
                page=(ROOT/target.partition('#')[0].strip('/')/'index.html').read_text(encoding='utf-8')
                if target not in targets.values() or f'id="{anchor}" data-poetry-text="{tid}"' not in page:
                    errors.append('Moved reading address points nowhere: '+target)
        # A work with its own overall title (2026-12-06, 飛烏): the title is the
        # page heading, and each text keeps only its tune name.
        for work in library.works.values():
            if 'title' not in work:
                continue
            page=ROOT/library.path(work['route'],locale).strip('/')/'index.html'
            document=page.read_text(encoding='utf-8') if page.is_file() else ''
            if f'>{html.escape(work["title"][locale])}</h1>' not in document:
                errors.append('Work title is not the page heading: '+str(page.relative_to(ROOT)))
            if not re.search(r'<body class="[^"]*\bpoetry-titled\b',document):
                errors.append('Overall work title must not be hidden like a repeated poem title: '+str(page.relative_to(ROOT)))
            for vid in work['versions']:
                for tid in library.versions[vid]['parts']:
                    if '·' in library.edition(tid,'zh')['title']:
                        errors.append('A text under a work title keeps only its tune name: '+tid)
        # A preface, to a work or to a whole collection, stands under the title in
        # every language, with its 書き下し on ja.
        for holder in [*library.works.values(),*library.collections.values()]:
            if 'preface' not in holder:
                continue
            page=ROOT/library.path(holder['route'],locale).strip('/')/'index.html'
            document=page.read_text(encoding='utf-8') if page.is_file() else ''
            original=holder['preface']['zh-hans' if locale=='zh-hans' else 'zh']
            if f'data-poetry-preface="{holder["id"]}">{html.escape(original)}</p>' not in document:
                errors.append('Preface missing under the title: '+str(page.relative_to(ROOT)))
            if locale not in ('zh','zh-hans') and f'>{html.escape(holder["preface"][locale])}</p>' not in document:
                errors.append('Preface translation missing: '+str(page.relative_to(ROOT)))
            if locale=='ja' and kundoku.preface(holder['id']) and f'data-poetry-kundoku-preface="{holder["id"]}"' not in document:
                errors.append('Preface reading missing: '+str(page.relative_to(ROOT)))
        index=(ROOT/library.path('',locale).strip('/')/'index.html').read_text()
        for group in library.collections.values():
            if f'href="{library.path(group["route"],locale)}"' not in index:
                errors.append('Collection missing from catalogue: '+group['id'])
        for group in library.collections.values():
            # Every poem stands on the page of its set, in order; another version among them is named as one.
            page=(ROOT/library.path(group['route'],locale).strip('/')/'index.html').read_text(encoding='utf-8')
            places=[page.find(f'id="{library.anchor(wid)}" data-poetry-text="{library.first_text(wid)}"') for wid in group['members']]
            if -1 in places or places!=sorted(places):
                errors.append('A set does not read its poems in order: '+group['id']+' '+locale)
            elif 'another' in group:
                start=places[group['members'].index(group['another'])]
                label=library.versions[library.works[group['another']]['versions'][0]]['label'][locale]
                if f'<p class="poetry-version-label">{html.escape(label)}</p>' not in page[page.rfind('</article>',0,start):start]:
                    errors.append('Another version stands in its set without its label: '+group['id']+' '+locale)
            # A work's own colours stay on its own page, in its kanbun frames too.
            if re.search(r'\bpoetry-theme\b|&amp;theme=',page):
                errors.append('A set takes the colours of one of its works: '+group['id']+' '+locale)
        for work in library.works.values():
            if work.get('theme'):
                page=(ROOT/library.path(work['route'],locale).strip('/')/'index.html').read_text(encoding='utf-8')
                if (not re.search(rf'<body class="[^"]*\bpoetry-theme-{work["theme"]}\b',page)
                        or page.count('data-kanbun-frame ')!=page.count(f'&amp;theme={work["theme"]}')):
                    errors.append('A work does not wear its own colours on its own page: '+work['id']+' '+locale)
        for work in library.standalone():
            if f'href="{library.work_url(work["id"],locale)}"' not in index:
                errors.append('Independent/multipart work missing from catalogue: '+work['id'])
    ledger=read(ROOT/'content/poetry/receipt-codes.json')
    entries={entry['code']:entry for entry in ledger['codes']}
    for code,offer,scheme in ISSUED_RECEIPT_CODES:
        entry=entries.get(code)
        if entry is None or entry['offer']!=offer or entry['scheme']!=scheme:
            errors.append('Issued receipt code changed or removed: '+code)
    pinned={code for code,_,_ in ISSUED_RECEIPT_CODES}
    for entry in ledger['codes']:
        if entry['code'] not in pinned:
            errors.append('Receipt code issued without a pin in poetryarchitecturecheck: '+entry['code'])
        elif entry['scheme']=='legacy' and entry['code'] not in {c for c,_,s in ISSUED_RECEIPT_CODES if s=='legacy'}:
            errors.append('No new receipt code may use the legacy scheme: '+entry['code'])
    catalogue=read(ROOT/'poetry-voucher/editions.json')
    generated=library.shop_catalogue()
    if catalogue!=generated:
        errors.append('Public shop catalogue is not the current library projection')
    for offer in catalogue['works']:
        if re.fullmatch(r'W\d+|D\d+\.\d+',offer['source_id']):
            errors.append('Counter escaped into current paper edition: '+offer['source_id'])
        if offer['id'].startswith(('ci-','shi-d')):
            errors.append('Legacy catalogue key is still a primary edition ID')
        url=urlsplit(offer['source_url'])
        path=ROOT/url.path.strip('/')/'index.html'
        if url.scheme!='https' or url.netloc!='hanpuli.github.io' or not path.is_file():
            errors.append('Broken current paper source URL: '+offer['source_url']);continue
        if url.fragment and f'id="{url.fragment}"' not in path.read_text():
            errors.append('Broken paper source fragment: '+offer['source_url'])
        if offer['shelf']=='jia-yi' and not offer['authorial_label']:
            errors.append('Narrator label missing from A/B edition')
    # Authored translations may be added without changing the pinned Chinese text.
    # Validate what each actual locale page renders rather than freezing absence.
    from summerpoemcheck import check as check_summer
    errors.extend(check_summer())
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'poetryarchitecturecheck: {routes_checked} canonical locale routes; {body_checks} rendered text checks; '
          f'{len(fixture["body_sha256"])} immutable body hashes; collection, version, alias and paper-link contracts OK')

if __name__=='__main__': main()
