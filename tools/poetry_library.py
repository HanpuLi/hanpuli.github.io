"""Canonical poetry library: works, ordered collections, versions and text parts.

Legacy ci/shi files and the shop catalogue are generated projections, never input
for new publication decisions. Rendering, discovery and shop links share this model.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

# A work named in the copy: {jia-yi}, {jia-yi-b3}, {roof-splits}, {roof-splits-draft-1}, {poetry-voucher}.
NAMED = re.compile(r'\{([a-z]+(?:-[a-z0-9]+)+)\}')

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / 'content'
LANGS = ('en', 'zh', 'zh-hans', 'ja', 'de', 'fr', 'ru')
SHOP_LANGS = {'en':'en', 'zh':'zh-Hant', 'zh-hans':'zh-Hans', 'ja':'ja', 'de':'de', 'fr':'fr', 'ru':'ru'}


# A work may carry a colour theme for its own page; each one is defined in assets/poetry.css and assets/kanbun-viewer/viewer.css.
THEMES = {'night-river': '#131a2d'}


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def encode(value: Any, compact: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, indent=None if compact else 2,
                      separators=(',', ':') if compact else None) + '\n'


class Library:
    def __init__(self, root: Path = ROOT):
        self.root = root
        self.content = root / 'content'
        path = self.content / 'poetry/library.json'
        self.data = read(path)
        self.simplified = read(self.content / 'poetry/simplified.json')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if self.simplified['source_sha256'] != digest:
            raise ValueError('Poetry script mirror is stale; run tools/update_simplified_literary.py')
        self.works = self._index('works')
        self.versions = self._index('versions')
        self.texts = self._index('texts')
        self.collections = self._index('collections')
        self.offers = self._index('offers')
        # Append-only ledger of every receipt code ever issued (see validate_receipt_codes).
        self.receipt_codes = read(self.content / 'poetry/receipt-codes.json')
        self.memberships = {}
        for collection in self.collections.values():
            for wid in collection['members']:
                if wid in self.memberships:
                    raise ValueError('Ambiguous primary collection for ' + wid)
                self.memberships[wid] = collection['id']
        self.validate()

    def is_another(self, wid: str) -> bool:
        """Whether a work stands in its collection as another version, under the author's label."""
        return wid in self.memberships and self.collections[self.memberships[wid]].get('another') == wid

    def _index(self, key: str) -> dict[str, Any]:
        values = self.data[key]
        result = {item['id']: item for item in values}
        if len(result) != len(values):
            raise ValueError('Duplicate poetry ' + key + ' ID')
        return result

    def validate(self) -> None:
        if self.data.get('schema') != 1:
            raise ValueError('Unsupported poetry schema')
        used_versions, used_texts = [], []
        for work in self.works.values():
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', work['id']):
                raise ValueError('Invalid work slug: ' + work['id'])
            if work['composed'].get('basis') not in ('work-date', 'collection-date', 'not-later-than'):
                raise ValueError('Unknown composition-date basis: ' + work['id'])
            if work['composed'].get('basis') == 'not-later-than' and work['composed']['start'] != work['composed']['end']:
                raise ValueError('A not-later-than date is a single attested date: ' + work['id'])
            if work['voice'] not in (None, 'jia', 'yi'):
                raise ValueError('Voice is a narrator, not collection membership')
            if not work['versions']:
                raise ValueError('Work without a published version: ' + work['id'])
            if work.get('theme') not in (None, *THEMES):
                raise ValueError('Unknown colour theme: ' + work['id'])
            for vid in work['versions']:
                if self.versions[vid]['work'] != work['id']:
                    raise ValueError('Version belongs to another work: ' + vid)
                used_versions.append(vid)
            for related in work['related']:
                if related not in self.works or related == work['id']:
                    raise ValueError('Invalid related work: ' + related)
            # A work may carry its own overall title and preface above several
            # texts (each text then keeps only its tune name). Both are full
            # seven-language records; a preface needs an overall title. A form label is
            # the author's own word for what the text is, shown where the form is named.
            for key in ('title', 'preface', 'form_label'):
                if key in work and (not isinstance(work[key], dict) or set(work[key]) != set(LANGS)
                                    or any(not isinstance(v, str) or not v.strip() or '\n' in v
                                           for v in work[key].values())):
                    raise ValueError(f'Work {key} must be a non-empty one-line value in every language: ' + work['id'])
            if 'preface' in work and 'title' not in work:
                raise ValueError('A work preface needs a work title: ' + work['id'])
        for version in self.versions.values():
            if not version['parts']:
                raise ValueError('Version without text: ' + version['id'])
            for tid in version['parts']:
                if self.texts[tid]['version'] != version['id']:
                    raise ValueError('Text belongs to another version: ' + tid)
                used_texts.append(tid)
        if sorted(used_versions) != sorted(self.versions) or sorted(used_texts) != sorted(self.texts):
            raise ValueError('Orphaned or multiply-owned poetry text/version')
        for collection in self.collections.values():
            if 'preface' in collection and (set(collection['preface']) != set(LANGS) or any(
                    not isinstance(v, str) or not v.strip() or '\n' in v for v in collection['preface'].values())):
                raise ValueError('Collection preface must be a non-empty one-line value in every language: ' + collection['id'])
            if len(collection['members']) != len(set(collection['members'])):
                raise ValueError('Duplicate collection member')
            if any(wid not in self.works for wid in collection['members']):
                raise ValueError('Unknown collection member')
            if 'another' in collection and (collection['another'] not in collection['members'] or any(
                    not self.versions[vid]['label'][locale] for vid in self.works[collection['another']]['versions'] for locale in LANGS)):
                raise ValueError('Another version in a collection is a labelled member: ' + collection['id'])
        if set(self.simplified['texts']) != set(self.texts):
            raise ValueError('Simplified text parts differ from canonical library')
        for tid, text in self.texts.items():
            if 'zh' not in text['editions']:
                raise ValueError('Missing original: ' + tid)
            for locale, edition in text['editions'].items():
                if locale not in LANGS or not edition['title'].strip() or not edition['body'].strip():
                    raise ValueError('Invalid literary edition: ' + tid)
        for offer in self.offers.values():
            # An offer sells either one text part or a whole version (all parts on one receipt).
            if ('text' in offer) == ('version' in offer):
                raise ValueError('Shop edition must name exactly one text or version: ' + offer['id'])
            if 'text' in offer and offer['text'] not in self.texts:
                raise ValueError('Shop edition without text')
            if 'version' in offer and offer['version'] not in self.versions:
                raise ValueError('Shop edition without version')
        for alias, tid in self.data['legacy']['catalogue'].items():
            if tid not in self.offers or alias not in self.offers[tid]['legacy_ids']:
                raise ValueError('Invalid shop alias: ' + alias)
        current = {w['route'] for w in self.works.values()} | {c['route'] for c in self.collections.values()}
        for route, ident in self.moved().items():
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', route) or route in current or route in ('', 'chronology'):
                raise ValueError('A moved reading address must not shadow a current route: ' + route)
            if (ident in self.versions) == (ident in self.collections):
                raise ValueError('A moved reading address leads to exactly one version or collection: ' + route)
        self.validate_receipt_codes()

    def offer_work(self, offer: dict[str, Any]) -> dict[str, Any]:
        vid = self.texts[offer['text']]['version'] if 'text' in offer else offer['version']
        return self.works[self.versions[vid]['work']]

    def validate_receipt_codes(self) -> None:
        """Receipt codes are permanent identifiers printed on issued receipts.

        Every offer's code must be in the append-only ledger, issued to that
        offer, unique, and follow its scheme. Withdrawn offers keep their ledger
        entries, so a code can never be reused for another poem.
        """
        ledger = self.receipt_codes
        if ledger.get('schema') != 1:
            raise ValueError('Unsupported receipt-code ledger schema')
        issued: dict[str, dict[str, Any]] = {}
        owners: set[str] = set()
        for entry in ledger['codes']:
            code = entry['code']
            if not code or code != ' '.join(code.split()).upper():
                raise ValueError('Receipt code is not in canonical form: ' + repr(code))
            if entry.get('scheme') not in ledger['schemes']:
                raise ValueError('Unknown receipt-code scheme for ' + code)
            if code in issued:
                raise ValueError('Receipt code issued twice: ' + code)
            if entry['offer'] in owners:
                raise ValueError('Paper edition has more than one receipt code: ' + entry['offer'])
            issued[code] = entry
            owners.add(entry['offer'])
        for offer in self.offers.values():
            code = offer['receipt_code']
            entry = issued.get(code)
            if entry is None:
                raise ValueError('Receipt code missing from content/poetry/receipt-codes.json: ' + code)
            if entry['offer'] != offer['id']:
                raise ValueError(f"Receipt code {code} was issued to {entry['offer']}, not {offer['id']}")
            work = self.offer_work(offer)
            if entry['scheme'] == 'authorial' and code != work['authorial_label']:
                raise ValueError('Authorial receipt code must equal the authorial label: ' + code)
            if entry['scheme'] == 'dated':
                self.validate_dated_code(code, work['composed']['start'].replace('-', '.'), issued)

    @staticmethod
    def validate_dated_code(code: str, date: str, issued: dict[str, dict[str, Any]]) -> None:
        """TITLE DATE[-N][ VERSION]: -N (2, 3 …) separates later works sharing a title and date."""
        match = re.fullmatch(r'([A-Z]+(?: [A-Z]+)*) (' + re.escape(date) + r')(?:-([1-9][0-9]*))?( [A-Z0-9]+)?', code)
        if match is None:
            raise ValueError('Dated receipt code must be TITLE DATE[-N][ VERSION] with its composition date: ' + code)
        title, day, n, version = match.groups()
        if n is not None:
            earlier = f"{title} {day}{'' if n == '2' else '-' + str(int(n) - 1)}{version or ''}"
            if n == '1' or earlier not in issued:
                raise ValueError(f'Receipt code {code} needs {earlier} issued first; -N only follows an earlier work with the same title and date')

    def edition(self, tid: str, locale: str) -> dict[str, str] | None:
        if locale == 'zh-hans':
            return self.simplified['texts'][tid]
        return self.texts[tid]['editions'].get(locale)

    @staticmethod
    def label(code: str, locale: str) -> str:
        """The number of a poem in its sequence, A1 or B3, as the reader's language writes it."""
        if locale in ('zh', 'zh-hans', 'ja'):
            return ('甲' if code[0] == 'A' else '乙') + dict(zip(range(1, 11), '一二三四五六七八九十'))[int(code[1:])]
        if locale == 'ru':
            return ('А' if code[0] == 'A' else 'Б') + code[1:]
        return code

    def name(self, ident: str, locale: str) -> str:
        """What the copy calls a work: a sequence or a poem by its title, a numbered poem by its number, a draft by its label."""
        if ident == 'poetry-voucher':
            return json.loads((self.content / 'poetry-voucher.json').read_text(encoding='utf-8'))[locale]['title']
        if ident in self.collections:
            return self.collections[ident]['title'][locale]
        if ident in self.works:
            code = self.works[ident]['authorial_label']
            return self.label(code, locale) if code else self.title(ident, locale)
        if ident in self.versions and self.versions[ident]['label'][locale]:
            return self.versions[ident]['label'][locale]
        raise ValueError(f'{{{ident}}} is not a sequence, a poem or a labelled draft')

    def named(self, value: Any, locale: str) -> Any:
        """The copy with every {id} replaced by the name of that work in the reader's language."""
        if isinstance(value, dict):
            return {key: self.named(item, locale) for key, item in value.items()}
        if isinstance(value, list):
            return [self.named(item, locale) for item in value]
        return NAMED.sub(lambda match: self.name(match[1], locale), value) if isinstance(value, str) else value

    def work_for_text(self, tid: str) -> dict[str, Any]:
        return self.works[self.versions[self.texts[tid]['version']]['work']]

    def first_text(self, wid: str) -> str:
        return self.versions[self.works[wid]['versions'][0]]['parts'][0]

    def title(self, wid: str, locale: str) -> str:
        if wid == 'roof-splits':
            return self.data['roof_title'][locale]
        if 'title' in self.works[wid]:
            return self.works[wid]['title'][locale]
        tid = self.first_text(wid)
        return (self.edition(tid, locale) or self.edition(tid, 'zh'))['title']

    def short_title(self, wid: str, locale: str) -> str:
        """The title without its occasion: the tune name, or the work's own title. Chinese sets it in 《》."""
        name = re.split(r'\s*·\s*', self.title(wid, locale).strip('《》'), maxsplit=1)[0]
        return f'《{name}》' if locale in ('zh', 'zh-hans') else name

    @staticmethod
    def path(route: str, locale: str = 'en') -> str:
        prefix = '/' if locale == 'en' else '/' + locale + '/'
        return prefix + 'poetry/' + (route.rstrip('/') + '/' if route else '')

    def work_url(self, wid: str, locale: str = 'en') -> str:
        work = self.works[wid]
        return self.path(work['route'], locale) + ('#' + work['fragment'] if work['fragment'] else '')

    def anchor(self, wid: str) -> str:
        """The place of a work on a page it shares with others."""
        return self.works[wid]['fragment'] or wid

    def member_url(self, wid: str, locale: str = 'en') -> str:
        """A work on the page of its collection, where it may also have a page of its own."""
        return self.path(self.collections[self.memberships[wid]]['route'], locale) + '#' + self.anchor(wid)

    def text_url(self, tid: str, locale: str = 'en') -> str:
        text = self.texts[tid]
        version = self.versions[text['version']]
        work = self.works[version['work']]
        fragment = version['fragment']
        if text['part'] is not None:
            fragment += '-part-' + text['part']
        return self.path(work['route'], locale) + ('#' + fragment if fragment else '')

    def version_url(self, vid: str, locale: str = 'en') -> str:
        version = self.versions[vid]
        fragment = version['fragment']
        return self.path(self.works[version['work']]['route'], locale) + ('#' + fragment if fragment else '')

    def offered_edition(self, parts: list[str], locale: str) -> dict[str, str] | None:
        """One receipt text: a single part as published, or every part of a version in order."""
        editions = [self.edition(tid, locale) for tid in parts]
        if any(e is None for e in editions):
            return None
        if len(editions) == 1:
            return editions[0]
        # Multipart titles read "Title · N"; the whole version keeps the title and numbers each part.
        heads = [e['title'].rsplit(' · ', 1) for e in editions]
        if any(len(h) != 2 or h[0] != heads[0][0] for h in heads):
            raise ValueError('Multipart version without a shared "Title · N" heading: ' + parts[0])
        return {'title': heads[0][0],
                'body': '\n\n'.join(number + '\n\n' + e['body'].strip('\n') for (_, number), e in zip(heads, editions))}

    def standalone(self) -> list[dict[str, Any]]:
        return sorted((w for w in self.works.values() if w['id'] not in self.memberships),
                      key=lambda w:(w['composed']['start'], w['id']))

    def routes(self) -> list[str]:
        return list(dict.fromkeys(['', 'chronology'] + [c['route'] for c in self.collections.values()]
                                 + [w['route'] for w in self.works.values()]))

    def preface(self, ident: str) -> dict[str, str] | None:
        """The author's preface to a work or to a whole collection, in every language."""
        return (self.works.get(ident) or self.collections[ident]).get('preface')

    def moved(self) -> dict[str, str]:
        """Former reading routes, kept as redirects to the version or collection that now holds their text."""
        return self.data['legacy'].get('moved', {})

    def moved_targets(self, ident: str, locale: str) -> dict[str, str]:
        """Where a former address leads. A collection also answers for each poem that had an anchor on the old page."""
        if ident in self.versions:
            return {'': self.version_url(ident, locale)}
        collection = self.collections[ident]
        return {'': self.path(collection['route'], locale),
                **{self.anchor(wid): self.member_url(wid, locale) for wid in collection['members']}}

    def legacy_targets(self, page: str, locale: str) -> dict[str, str]:
        prefix = '/' if locale == 'en' else '/' + locale + '/'
        paper_url = prefix + 'poetry-voucher/'
        if page == 'ci':
            result = {key:self.text_url(tid,locale) for key,tid in self.data['legacy']['ci'].items()}
            result.update({'':self.path('',locale), 'poems':self.path('',locale),
                           'ci-cycle-heading':self.path('jia-yi',locale),
                           'ci-separate-heading':self.path('geshanyin',locale),
                           'ci-revisions-2026-10-heading':self.path('chronology',locale),
                           'ci-response-2026-10-heading':self.work_url('manjianghong-rereading-202610',locale),
                           'voucher-heading':paper_url})
            return result
        return {'':self.path('roof-splits',locale), 'drafts':self.path('roof-splits',locale),
                'draft-1':self.path('roof-splits',locale)+'#draft-1',
                'draft-2':self.path('roof-splits',locale)+'#draft-2',
                'summer-2017':self.path('summer-2017',locale),
                'summer-archive-link-title':self.path('summer-2017',locale),
                'voucher-heading':paper_url}

    def shop_catalogue(self) -> dict[str, Any]:
        # Artwork encoding tables are a renderer asset, not a second literary source.
        data = read(self.content / 'poetry/voucher-encoding.json')
        data['version'] = 2
        data['aliases'] = copy.deepcopy(self.data['legacy']['catalogue'])
        data['works'] = []
        groups = list(self.collections.values())
        ordered = [wid for group in groups for wid in group['members']]
        ordered += [w['id'] for w in self.standalone()]
        for wid in ordered:
            work = self.works[wid]
            for vid in work['versions']:
                version = self.versions[vid]
                if vid in self.offers:
                    sold = [(vid, self.offers[vid], None)]
                else:
                    sold = [(tid, self.offers[tid], self.texts[tid]) for tid in version['parts'] if tid in self.offers]
                for oid, offer, text in sold:
                    parts = version['parts'] if text is None else [oid]
                    original = self.offered_edition(parts, 'zh')
                    cid = self.memberships.get(wid)
                    shelf = cid or ('roof-splits' if wid=='roof-splits' else 'individual')
                    shelf_labels = self.collections[cid]['title'] if cid else (
                        self.data['roof_title'] if wid=='roof-splits' else
                        dict(zip(LANGS, ['Individual poems','單篇','单篇','単篇','Einzelgedichte','Poèmes individuels','Отдельные стихи'])))
                    labels = {}
                    for locale in LANGS:
                        label = version['label'][locale]
                        if text is not None and text['part']:
                            label += ' · ' + text['part']
                        if not label:
                            label = work['composed']['start'].replace('-', '.')
                        labels[SHOP_LANGS[locale]] = label
                    translations = {'en':self.offered_edition(parts,'en'), 'zh-Hans':self.offered_edition(parts,'zh-hans')}
                    translations.update({l:self.offered_edition(parts,l) for l in ('ja','de','fr','ru')})
                    if any(value is None for value in translations.values()):
                        raise ValueError('Offered edition has unpublished translation: ' + oid)
                    source_date = self.texts[parts[0]]['source_date']
                    data['works'].append({
                        'id':offer['id'], 'work_id':wid, 'version_id':vid, 'part_id':None if text is None else text['part'],
                        'source_id':offer['receipt_code'], 'authorial_label':work['authorial_label'],
                        'title':original['title'], 'poem':original['body'], 'author':'李函璞 / Hanpu Li',
                        'collection':shelf_labels['zh'], 'shelf':shelf,
                        'shelf_labels':{SHOP_LANGS[l]:shelf_labels[l] for l in LANGS},
                        'edition':source_date or version['date'], 'edition_labels':labels,
                        'kind':'POEM', 'form':work['form'],
                        'source_url':'https://hanpuli.github.io' + (self.text_url(oid) if text is not None else self.version_url(vid)),
                        'legacy_ids':offer['legacy_ids'], 'translations':translations,
                    })
        return data

    def legacy_projections(self) -> dict[Path, Any]:
        """Publish read-only compatibility JSON for existing downstream links."""
        ci = {'generated_from':'poetry/library.json', 'title':'詩歌', 'cycle_date':'2026-06-09',
              'outside_dates':{}, 'poems':[]}
        simple = {'generated_from':'poetry/library.json', 'title':'诗歌','outside_dates':{},'poems':[]}
        translations = {l:{'language':l, 'poems':{}} for l in ('ja','de','fr','ru')}
        for old in self.data['legacy']['ci_order']:
            tid = self.data['legacy']['ci'][old]
            text, work = self.texts[tid], self.work_for_text(tid)
            date = text['source_date']
            if old == 'a10': date = '二〇二六年七月一日'
            ci['poems'].append({'id':old,'work_id':work['id'],'voice':work['voice'],
                               'source_title':text['editions']['zh']['title'],
                               'source_body':text['editions']['zh']['body'], 'date':date,
                               'en':text['editions']['en']})
            se = self.edition(tid,'zh-hans')
            simple['poems'].append({'id':old,'source_title':se['title'],'source_body':se['body'],
                                    'date':date.translate(str.maketrans('訂寫縫補','订写缝补')) if date else None})
            for l in translations: translations[l]['poems'][old] = text['editions'][l]
        simple['source_sha256'] = hashlib.sha256(encode(ci).encode()).hexdigest()
        files = {self.content/'ci-source.json':ci, self.content/'ci-simplified.json':simple}
        files.update({self.content/f'ci-translations/{l}.json':value for l,value in translations.items()})
        for locale in LANGS:
            roof = {'title':self.data['roof_title'][locale], 'drafts':[]}
            for vid in self.works['roof-splits']['versions']:
                version = self.versions[vid]
                # Version labels and their dates stay attached to the two-part work.
                zh_date = self.texts[version['parts'][0]]['source_date']
                title = zh_date if locale=='zh' else zh_date.replace('二〇二五','二〇二五') if locale=='zh-hans' else version['label'][locale]+' · '+version['date']
                roof['drafts'].append({'title':title, 'parts':[{'number':('一' if self.texts[t]['part']=='1' else '二') if locale in ('zh','zh-hans') else self.texts[t]['part'], 'body':self.edition(t,locale)['body']} for t in version['parts']]})
            if locale=='zh': files[self.content/'shi-source.json'] = roof
            elif locale=='zh-hans': files[self.content/'shi-simplified.json'] = roof
            else: files[self.content/f'shi-translations/{locale}.json'] = {'language':locale,**roof}
        sc = files[self.content/'shi-simplified.json']
        sc['source_sha256'] = hashlib.sha256(encode(files[self.content/'shi-source.json']).encode()).hexdigest()
        summer = self.texts['summer-2017-revised-20261008']
        files[self.content/'summer-poem.json'] = {'id':'summer-2017',**self.data['summer_metadata'],
          'texts':{**{lid:edition['body'] for lid,edition in summer['editions'].items()},
                   'zh-hans':self.edition(summer['id'],'zh-hans')['body']}}
        files[self.content/'poetry-voucher-app/editions.json'] = self.shop_catalogue()
        return files


def materialize(*, check: bool = False, root: Path = ROOT) -> list[Path]:
    library = Library(root)
    changed = []
    for path, value in library.legacy_projections().items():
        body = encode(value, compact=path.name=='editions.json')
        if not path.exists() or path.read_text(encoding='utf-8') != body:
            changed.append(path)
            if not check:
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(body,encoding='utf-8')
    return changed
