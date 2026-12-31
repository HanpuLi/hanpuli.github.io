"""Static catalogue, chronology, collection readers and independent work pages."""
from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from poetry_library import Library, LANGS, SHOP_LANGS, THEMES, read
from poetry_kundoku import Kundoku
from poetry_kunten import Kunten
from poetry_layers import Layers
from poetry_reading_aids import ReadingAids
from poetry_rhymes import Rhymes


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def date_span(value: str) -> str:
    label = value.replace('-', '.')
    return f'<time datetime="{esc(value)}">{label}</time>' if len(value) >= 7 else esc(label)


def date_range(dates: dict[str, str]) -> str:
    start, end = dates['start'], dates['end']
    return date_span(start) + (' – ' + date_span(end) if start != end else '')


CJK_STOPS = '。，、；：！？」』）》'
SENTENCE_END = re.compile(r'[.!?。！？…]+(?:\s?[“”’»」』）)])*(?=\s|$|[^\x00-\u2fff])')


def shorten(text: str, limit: int) -> str:
    """At most ``limit`` characters and an ellipsis, ending on a whole word or phrase.
    Only Chinese or Japanese without a space or stop is cut between two characters."""
    if len(text) <= limit:
        return text
    end = next((i for i in range(limit, 0, -1) if text[i].isspace() or text[i - 1] in CJK_STOPS), limit)
    text = text[:end]
    while text and (text[-1].isspace() or text[-1] in ',;:.、，；：—–-'):
        text = text[:-1]
    return text + '…'


class Pages:
    def __init__(self, base: Any):
        self.base = base
        self.lib = Library(base.ROOT)
        self.kundoku = Kundoku(self.lib)
        self.kunten = Kunten(self.lib)
        self.reading_aids = ReadingAids(self.lib)
        self.rhymes = Rhymes(self.lib)
        self.layers = Layers(self.lib)
        self.ui = read(base.CONTENT / 'poetry/ui.json')
        self.template = (base.TEMPLATES / 'poetry.html').read_text(encoding='utf-8')

    def fingerprinted(self, name: str) -> str:
        data = (self.base.ROOT / 'assets' / name).read_bytes()
        return f'/assets/{name}?v={hashlib.sha256(data).hexdigest()[:12]}'

    def languages(self, route: str, locale: str) -> str:
        result = []
        for language in self.base.LANGUAGES:
            lid, label, full, tag = language['id'], language['short'], language['label'], language['html_lang']
            inside = f'<span class="language-short" aria-hidden="true">{esc(label)}</span>'
            if lid == locale:
                result.append(f'<span class="current" lang="{esc(tag)}" aria-current="page" title="{esc(full)}">{inside}<span class="visually-hidden">{esc(full)}</span></span>')
            else:
                result.append(f'<a data-poetry-language href="{self.lib.path(route,lid)}" hreflang="{tag}" lang="{tag}" aria-label="{self.base.ZI.language_name(language)}" title="{esc(full)}">{inside}</a>')
        return '\n'.join(result)

    def alternates(self, route: str) -> str:
        links = [f'<link rel="alternate" hreflang="{l["html_lang"]}" href="{self.base.BASE_URL}{self.lib.path(route,l["id"])}">' for l in self.base.LANGUAGES]
        links.append(f'<link rel="alternate" hreflang="x-default" href="{self.base.BASE_URL}{self.lib.path(route)}">')
        return '\n'.join(links)

    def document_title(self, heading: str, route: str) -> str:
        """The <title> of a page; past 70 characters a heading keeps its tune name and year."""
        author = self.base.IDENTITY['primary_name']
        title = heading + ' · ' + author
        if len(title)>70:
            short=re.split(r'\s+·\s+',heading,maxsplit=1)[0]
            year=re.search(r'20\d{2}',route)
            title=short+(' · '+year[0] if year else '')+' · '+author
        return title

    def work_titles(self, locale: str) -> dict[str, str]:
        """The <title> of every work with a page of its own. Works to one tune that would share a title
        take their first phrase in Chinese, as ci without a preface are cited, and their date elsewhere."""
        lib = self.lib
        routes = {c['route'] for c in lib.collections.values()}
        titles = {w['id']: self.document_title(lib.title(w['id'],locale),w['route'])
                  for w in lib.works.values() if w['route'] not in routes}
        shared = {title for title, n in Counter(titles.values()).items() if n>1}
        for wid in [w for w, title in titles.items() if title in shared]:
            if locale in ('zh','zh-hans'):
                phrase = re.split(r'[，。；：！？\s]', lib.edition(lib.first_text(wid),locale)['body'].lstrip(), maxsplit=1)[0]
                name = f'{lib.short_title(wid,locale)}（{phrase}）'
            else:
                name = lib.short_title(wid,locale) + ' · ' + lib.works[wid]['composed']['start'].replace('-','.')
            titles[wid] = name + ' · ' + self.base.IDENTITY['primary_name']
        return titles

    def opening(self, wid: str, locale: str) -> str:
        """How a work begins, in the page's language and the poem's own words."""
        tid = self.lib.first_text(wid)
        translated = self.lib.edition(tid,locale)
        edition = translated or self.lib.edition(tid,'zh')
        lines = [line.strip() for line in edition['body'].splitlines() if line.strip()]
        return self.beginning(lines[1:] if lines[0]==edition['title'] else lines, locale in ('zh','zh-hans','ja') or not translated)

    @staticmethod
    def beginning(lines: list[str], wide: bool) -> str:
        """The first sentence, and the next while that is very short. A line without a stop counts as a
        sentence and ends in a space."""
        least, most = (12, 75) if wide else (40, 155)
        text, ends = '', []
        for line in lines:
            text += (' ' if text and not (wide and unicodedata.category(text[-1])[0]=='P') else '') + line
            ends += [len(text)-len(line)+match.end() for match in SENTENCE_END.finditer(line)]
            if unicodedata.category(line[-1])[0]!='P':
                ends.append(len(text))
        text = text[:next((end for end in ends if end>=least), len(text))]
        return shorten(text, most - 1) if len(text) > most else text

    def work_record(self, wid: str, locale: str) -> dict[str, Any]:
        """Structured-data fields of a work: its author, first date, and the languages on its page."""
        composed, tags = self.lib.works[wid]['composed'], self.base.LANG_BY_ID
        original = 'zh-hans' if locale=='zh-hans' else 'zh'
        record = {'author':{'@id':self.base.PERSON_ID},
                  'inLanguage':list(dict.fromkeys([tags[locale]['html_lang'], tags[original]['html_lang']]))}
        if composed['basis']!='not-later-than':
            record['dateCreated'] = composed['start']
        return record

    def shell(self, *, route: str, locale: str, copy: dict[str, Any], heading: str,
              content: str, title: str | None = None, description: str | None = None,
              work: str | None = None, intro: str = '', switcher: str = '', breadcrumbs: str = '',
              extra_head: str = '', page_class: str = 'poetry-reader', canonical: str | None = None) -> str:
        b, ui = self.base, self.ui[locale]
        title = title or self.document_title(heading,route)
        description = description or heading + ' · ' + b.IDENTITY['primary_name']
        canonical = canonical or b.BASE_URL + self.lib.path(route,locale)
        card = 'poetry/' + route
        image = b.social_card(card if card in b.SOCIAL_CARDS else 'poetry')
        metadata = b.structured_data_html(locale_id=locale,page_kind='poem' if work else 'ci',title=title,
                    description=description,url=canonical,image_url=image,
                    extra=self.work_record(work,locale) if work else None)
        social = b.social_meta_html(locale_id=locale,title=title,description=description,url=canonical,
                    image_url=image,image_alt=title,og_type='article')
        if locale == 'ja' and 'data-poetry-kanbun-viewer=' in content:
            # Fingerprinted like the frames it drives: an installed iOS web app
            # must not pair a fresh frame with a stale controller.
            extra_head += (f'<link rel="stylesheet" href="{self.fingerprinted("poetry-kunten-host.css")}">'
                           f'<script defer src="{self.fingerprinted("poetry-kunten-host.js")}"></script>')
        layer_ids = self.page_layers(content)
        if layer_ids:
            extra_head += f'<link rel="stylesheet" href="{self.fingerprinted("poetry-layers.css")}">'
        values = {
            'HTML_LANG':b.LANG_BY_ID[locale]['html_lang'], 'LOCALE':locale,
            'POETRY_TITLE':esc(title), 'POETRY_DESCRIPTION':esc(description),
            'POETRY_CANONICAL':esc(canonical), 'POETRY_ALTERNATES':self.alternates(route),
            'SOCIAL_META':social, 'STRUCTURED_DATA':metadata, 'ICON_LINKS':b.icon_links(),
            'FONT_PRELOADS':b.font_preloads(locale,'ci').replace('href="assets/','href="/assets/').replace('href="../assets/','href="/assets/'),
            'POETRY_THEME_COLOR':self.theme_colour(work), 'POETRY_EXTRA_HEAD':extra_head, 'POETRY_PAGE_CLASS':page_class,
            'HOME_HREF':b.page_path(locale,'index'), 'PRIMARY_NAME':esc(b.IDENTITY['primary_name']),
            'CHINESE_NAME':esc(b.IDENTITY['chinese_name']),
            'PORTFOLIO_NAV':b.portfolio_nav_html(locale,copy,current='ci',home_page=False),
            'LANG_SWITCHER':self.languages(route,locale), 'READING_TOOLS':b.reading_tools(copy, locale_id=locale),
            'POETRY_BREADCRUMBS':breadcrumbs, 'POETRY_HEADING':esc(heading),
            'POETRY_INTRO':intro, 'POETRY_SWITCHER':switcher, 'POETRY_CONTENT':content,
            'POETRY_LAYOUT_CONTROL':self.layout_controls(locale, kunten='data-poetry-kanbun-viewer=' in content, layers=layer_ids) if 'data-poetry-classical' in content else self.layer_controls(layer_ids),
            'POETRY_INDEX':self.lib.path('',locale), 'POETRY_BACK':esc(ui['back']),
            'ABOUT_HREF':b.page_path(locale,'about'), 'ABOUT_LINK_LABEL':esc(b.ABOUT_SITE[locale]['footer_link']),
        }
        return b.render_template(self.template,copy,values)

    def theme_colour(self, work: str | None) -> str:
        theme = self.lib.works[work].get('theme') if work else None
        if theme: return f'<meta name="theme-color" content="{THEMES[theme]}">'
        return ('<meta name="theme-color" content="#ecf0ef" media="(prefers-color-scheme: light)">\n'
                '<meta name="theme-color" content="#0d1210" media="(prefers-color-scheme: dark)">')

    @staticmethod
    def page_layers(content: str) -> list[str]:
        """Reading layers with data on this page, in a fixed order."""
        found = set(re.findall(r'data-poetry-layer-block="(\w+)"', content))
        if 'data-poetry-cipu=' in content: found.add('cipu')
        if 'data-poetry-rusheng=' in content or 'data-poetry-pinyin=' in content: found.add('rusheng')
        if 'data-poetry-kanon=' in content: found.add('kanon')
        return [lid for lid in ('cipu', 'rusheng', 'kanon', 'construe', 'interlinear', 'juxtalineaire', 'podstrochnik') if lid in found]

    def layout_controls(self, locale: str, *, kunten: bool = False, layers: list[str] = ()) -> str:
        ui = self.ui[locale]
        return (f'<div class="poetry-layout-controls" role="group" aria-label="{esc(ui["layout_label"])}" '
                f'data-simple-label="{esc(ui["layout_simple"])}" hidden><span>{esc(ui["layout_label"])}</span>'
                + ''.join(f'<button type="button" data-poetry-layout="{mode}"{choice} aria-pressed="false">{esc(label)}</button>'
                          for mode,choice,label in ([('horizontal','',ui['layout_horizontal']),
                                                     ('vertical',' data-poetry-kunten-choice="off"',ui['layout_vertical']),
                                                     ('vertical',' data-poetry-kunten-choice="on"',ui['layout_vertical']+'＋訓点')]
                                                    if locale=='ja' and kunten else
                                                    [('horizontal','',ui['layout_horizontal']),('vertical','',ui['layout_vertical'])]))
                + f'<button type="button" class="poetry-rhyme-toggle" data-poetry-rhymes-toggle aria-pressed="false">{esc(ui["layout_rhymes"])}</button>'
                + self.layers.toggles(list(layers))
                + '</div>' + self.layers.page_notes(list(layers)))

    def layer_controls(self, layers: list[str]) -> str:
        """A modern poem's page: block reading layers only, no layout choice."""
        if not layers:
            return ''
        label = ' · '.join(self.layers.notes['layers'][lid]['label'] for lid in layers)
        return (f'<div class="poetry-layout-controls poetry-layer-controls" role="group" aria-label="{esc(label)}" hidden>'
                + self.layers.toggles(list(layers)) + '</div>' + self.layers.page_notes(list(layers)))

    def presentation_title(self, title: str, code: str | None, locale: str) -> tuple[str, str]:
        """Separate sequence labels for display without changing canonical editions."""
        if not code:
            return '', title
        if locale in ('zh','zh-hans') and '《' in title:
            prefix, rest = title.split('《', 1)
            return prefix.replace('，', ' · '), '《' + rest
        label = Library.label(code, locale)
        recalls = {'en':r'Recalling A[123]: ', 'ja':r'甲[一二三]を回想して。',
                   'de':r'Erinnerung an A[123]: ', 'fr':r'En souvenir de A[123]\u202f: ',
                   'ru':r'Вспоминая A[123]: '}
        match = re.search(recalls.get(locale, r'(?!)'), title)
        if match:
            label += ' · ' + re.sub(r'A(?=\d)', Library.label('A1', locale)[0], match.group().rstrip(' :\u202f。'))
            title = title[:match.start()] + title[match.end():]
        return label, title

    @staticmethod
    def authorial(code: str, locale: str) -> str:
        return Library.label(code, locale)

    def version_label(self, work: dict[str, Any], version: dict[str, Any], locale: str) -> str:
        """A version's own label; an unlabelled first text is named by its work."""
        return (version['label'][locale] or (self.authorial(work['authorial_label'],locale) if work['authorial_label'] else '')
                or version['date'].replace('-','.'))

    def view_switch(self, locale: str, chronology: bool = False) -> str:
        ui = self.ui[locale]
        return '<nav class="poetry-view-nav" aria-label="'+esc(ui['heading'])+'">' + ''.join(
            f'<a href="{self.lib.path(route,locale)}"'+(' aria-current="page"' if selected else '')+f'>{esc(ui[key])}</a>'
            for route,key,selected in [('', 'by_work',not chronology),('chronology','by_date',chronology)]) + '</nav>'

    def breadcrumbs(self, locale: str, wid: str | None = None) -> str:
        ui = self.ui[locale]
        links = [f'<a href="{self.lib.path("",locale)}">{esc(ui["heading"])}</a>']
        if wid and wid in self.lib.memberships:
            group = self.lib.collections[self.lib.memberships[wid]]
            links.append(f'<a href="{self.lib.path(group["route"],locale)}">{esc(group["title"][locale])}</a>')
        return '<nav class="poetry-breadcrumbs" aria-label="'+esc(ui['back'])+'">'+'<span aria-hidden="true"> / </span>'.join(links)+'</nav>'

    def dated(self, dates: dict[str, str], locale: str) -> str:
        """A date range; an undated work shows only the latest date its text is attested by."""
        value = date_range(dates)
        if dates.get('basis') == 'not-later-than':
            value = esc(self.ui[locale]['not_later_than']).replace('{date}', value)
        return value

    def excerpt(self, wid: str, locale: str) -> str:
        tid = self.lib.first_text(wid)
        edition = self.lib.edition(tid,locale) or self.lib.edition(tid,'zh')
        lines=edition['body'].splitlines()
        if lines and lines[0]==edition['title']:
            lines=[line for line in lines[1:] if line.strip()]
        text = '\n'.join(lines[:2])
        if len(text)>210: text = shorten(text,207)
        tag = self.base.LANG_BY_ID[locale]['html_lang'] if self.lib.edition(tid,locale) else 'zh-Hant-HK'
        return f'<p class="poetry-excerpt" lang="{tag}">{esc(text)}</p>'

    def form_label(self, work: dict[str, Any], locale: str) -> str:
        """The author's own word for what a text is, where given, stands in place of its form."""
        return work['form_label'][locale] if 'form_label' in work else self.ui[locale][work['form']]

    def work_entry(self, work: dict[str, Any], locale: str, level: int = 3) -> str:
        ui, wid = self.ui[locale], work['id']
        versions = len(work['versions'])
        # Roof keeps its two-part, two-draft label wherever it is listed.
        badge = (esc(ui['parts_versions']) if wid=='roof-splits' else
                 esc(self.form_label(work,locale)) + (' · '+str(versions)+' '+esc(ui['versions']) if versions>1 else ''))
        return (f'<li class="poetry-catalogue-entry"><div class="poetry-entry-meta">{self.dated(work["composed"],locale)}<span>{badge}</span></div>'
                f'<h{level}><a href="{self.lib.work_url(wid,locale)}">{esc(self.lib.title(wid,locale))}</a></h{level}>'
                + self.excerpt(wid,locale) + '</li>')

    def poem_count(self, n: int, locale: str) -> str:
        """The number of poems. Russian has a second form for 2 to 4, 22 to 24 and so on."""
        ui = self.ui[locale]
        few = 'count_few' in ui and n%10 in (2,3,4) and n%100 not in (12,13,14)
        return ui['count_few' if few else 'count'].replace('{n}',str(n))

    def index(self, locale: str, copy: dict[str, Any]) -> str:
        """Two shelves: classical forms, in two named groups (sequences, single poems), then modern poems."""
        ui = self.ui[locale]
        standalone = self.lib.standalone()
        groups = ['<section class="poetry-index-section" aria-labelledby="poetry-classical"><h2 id="poetry-classical">'+esc(ui['classical'])+'</h2>'
                  '<h3 id="poetry-sequences">'+esc(ui['collections'])+'</h3><ol class="poetry-collection-list" aria-labelledby="poetry-sequences">']
        for collection in self.lib.collections.values():
            count = self.poem_count(len(collection['members']),locale)
            groups.append(f'<li><div class="poetry-entry-meta">{date_range(collection["dates"])}<span>{esc(count)}</span></div><h4><a href="{self.lib.path(collection["route"],locale)}">{esc(collection["title"][locale])}</a></h4>'+self.excerpt(collection['members'][0],locale)+'</li>')
        groups.append('</ol><h3 id="poetry-singles">'+esc(ui['singles'])+'</h3><ol class="poetry-catalogue" aria-labelledby="poetry-singles">')
        groups.extend(self.work_entry(w,locale,4) for w in standalone if w['form']!='modern-poem')
        groups.append('</ol></section>')
        # Same order as single works: first date, then id.
        groups.append('<section class="poetry-index-section" aria-labelledby="poetry-modern"><h2 id="poetry-modern">'+esc(ui['modern'])+'</h2><ol class="poetry-catalogue">')
        groups.extend(self.work_entry(w,locale) for w in standalone if w['form']=='modern-poem')
        groups.append('</ol></section>')
        return self.shell(route='',locale=locale,copy=copy,heading=ui['heading'],description=ui['index_description'],intro='<p>'+esc(ui['intro'])+'</p>',content='\n'.join(groups),switcher=self.view_switch(locale),page_class='poetry-index')

    def chronology(self, locale: str, copy: dict[str, Any]) -> str:
        ui = self.ui[locale]
        # A sequence is listed poem by poem where every poem has its own date. Where some have
        # only the date of the sequence, it stays one entry, so that date is not given as theirs.
        entries = []
        for c in self.lib.collections.values():
            members = [self.lib.works[wid] for wid in c['members']]
            if all(w['composed'].get('basis')=='work-date' for w in members):
                entries += [(w['composed'],self.lib.title(w['id'],locale),self.lib.work_url(w['id'],locale),
                             self.form_label(w,locale)+' · '+c['title'][locale]) for w in members]
            else:
                entries.append((c['dates'],c['title'][locale],self.lib.path(c['route'],locale),self.poem_count(len(members),locale)))
        entries += [(w['composed'],self.lib.title(w['id'],locale),self.lib.work_url(w['id'],locale),
                     ui['parts_versions'] if w['id']=='roof-splits' else self.form_label(w,locale)) for w in self.lib.standalone()]
        rows = ['<ol class="poetry-timeline">']
        # The sort is stable: poems of one day keep the order of their sequence, in every language.
        for dates,title,url,label in sorted(entries,key=lambda x:x[0]['start']):
            rows.append('<li><div class="poetry-entry-meta">'+self.dated(dates,locale)+f'<span>{esc(label)}</span></div><h2><a href="{url}">{esc(title)}</a></h2></li>')
        rows.append('</ol>')
        return self.shell(route='chronology',locale=locale,copy=copy,heading=ui['by_date'],description=ui['chronology_description'],content='\n'.join(rows),intro='<p>'+esc(ui['original_date'])+'</p>',switcher=self.view_switch(locale,True),page_class='poetry-index')

    def metadata(self, work: dict[str, Any], version: dict[str, Any], locale: str) -> str:
        ui = self.ui[locale]
        date_label='collection_date' if work['composed'].get('basis')=='collection-date' else 'original_date'
        value = esc(ui[date_label])+' '+self.dated(work['composed'],locale)
        if version['kind'] in ('revision','draft') and version['date']!=work['composed']['start']:
            value += ' <span aria-hidden="true">·</span> '+esc(ui['revision_date'])+' '+date_span(version['date'])
        return '<p class="poetry-dates">'+value+'</p>'

    def sequence_nav(self, wid: str, locale: str, *, sequence: bool = False) -> str:
        lib, ui = self.lib, self.ui[locale]
        cid = lib.memberships.get(wid)
        ids = lib.collections[cid]['members'] if cid else [w['id'] for w in lib.standalone()]
        links = []
        index = ids.index(wid)
        for i,kind in ((index-1,'previous'),(index+1,'next')):
            if 0<=i<len(ids):
                target = ids[i]
                code = lib.works[target]['authorial_label']
                label = lib.label(code,locale) if code else lib.title(target,locale)
                # On the page of a collection the neighbours are further up and down the same page.
                href = lib.member_url(target,locale) if sequence else lib.work_url(target,locale)
                links.append(f'<a class="poetry-{kind}" href="{href}"><span>{esc(ui[kind])}</span> {esc(label)}</a>')
        if cid:
            group = lib.collections[cid]
            links.insert(1,f'<a href="{lib.path(group["route"],locale)}#contents">{esc(ui["contents"])}</a>')
        code=lib.works[wid]['authorial_label']
        nav_label=ui['by_work']+' · '+(lib.label(code,locale) if code else lib.title(wid,locale))
        return '<nav class="poetry-sequence-nav" aria-label="'+esc(nav_label)+'">'+''.join(links)+'</nav>'

    def paper_link(self, offer_id: str, locale: str) -> str:
        href='/poetry-voucher/shop.html?'+urlencode({'lang':SHOP_LANGS[locale],'work':offer_id})
        return f'<p class="poetry-paper-link"><a href="{esc(href)}">{esc(self.ui[locale]["voucher"])}</a></p>'

    def mirrored_frame(self, wid: str, locale: str) -> dict[str, str]:
        """Shared navigation and paper link for a work whose body keeps its own authored layout."""
        offers = dict.fromkeys(tid for vid in self.lib.works[wid]['versions']
                               for tid in [vid, *self.lib.versions[vid]['parts']] if tid in self.lib.offers)
        # Block reading layers sit after the authored body; the layout itself is untouched.
        texts = dict.fromkeys(tid for vid in self.lib.works[wid]['versions']
                              for tid in [vid, *self.lib.versions[vid]['parts']] if tid in self.lib.texts)
        blocks = ''.join(self.layers.text_parts(tid, locale, classical=False) for tid in texts)
        layer_ids = self.page_layers(blocks)
        head = (f'<script defer src="/assets/poetry-flow.js"></script>'
                f'<script defer src="/assets/poetry-layout.js"></script>'
                f'<link rel="stylesheet" href="/assets/poetry-layout.css">'
                f'<link rel="stylesheet" href="{self.fingerprinted("poetry-layers.css")}">') if layer_ids else ''
        return {'breadcrumbs': self.breadcrumbs(locale, wid), 'sequence': self.sequence_nav(wid, locale),
                'paper': ''.join(self.paper_link(tid, locale) for tid in offers),
                'layer_head': head, 'layers': (self.layer_controls(layer_ids) + blocks) if layer_ids else ''}

    def text_html(self, tid: str, locale: str, *, single: bool = False) -> str:
        lib, ui = self.lib, self.ui[locale]
        text, work = lib.texts[tid], lib.work_for_text(tid)
        version = lib.versions[text['version']]
        original_locale = 'zh-hans' if locale=='zh-hans' else 'zh'
        original = lib.edition(tid,original_locale)
        translation = lib.edition(tid,locale) if locale not in ('zh','zh-hans') else None
        fragment = lib.text_url(tid,locale).partition('#')[2] or work['id']
        tag = 'zh-Hans' if locale=='zh-hans' else 'zh-Hant-HK'
        pair = 'poem-pair' + ('' if translation else ' source-only')
        classical = work['form'] in ('ci','shi','qu')
        label, _ = self.presentation_title((translation or original)['title'],work['authorial_label'],locale)
        if work['authorial_label'] and version['id']!=work['versions'][0] and version['label'][locale]:
            # A further draft of a cycle member is labelled as that member's draft.
            label = self.authorial(work['authorial_label'],locale)+' · '+version['label'][locale]
        _, source_title = self.presentation_title(original['title'],work['authorial_label'],original_locale)
        attrs = (' data-poetry-classical' if classical else '') + (f' data-poetry-label="{esc(label)}"' if label else '')
        rows = [f'<article class="poem reader-poem" id="{esc(fragment)}" data-poetry-text="{esc(tid)}"{attrs}>',self.metadata(work,version,locale),f'<div class="{pair}">',f'<section class="poem-version source" lang="{tag}">']
        title_class = ' class="visually-hidden"' if single and not translation else ''
        with_kunten = locale == 'ja' and classical and tid in self.kunten.texts
        rows.append(f'<h2{title_class} data-poetry-title="{esc(source_title)}">'
                    f'{esc(original["title"])}</h2><div class="body"{(self.rhymes.attribute(tid) + self.layers.body_attributes(tid, locale)) if classical else ""}>{esc(original["body"])}</div>'
                    + ('' if with_kunten else '</section>'))
        if with_kunten:
            digest = self.kunten.texts[tid]['source_body_sha256']
            rows.append(
                f'<div class="poetry-kanbun-stage" lang="ja" hidden data-poetry-kanbun-viewer="{esc(tid)}" '
                f'data-kanbun-sha256="{esc(digest)}">'
                '<div class="poetry-kanbun-display" aria-hidden="true">'
                f'<iframe class="poetry-kanbun-frame" data-kanbun-frame '
                f'title="漢文訓点（{esc(source_title)}）" tabindex="-1" aria-hidden="true" '
                f'sandbox="allow-scripts" loading="eager" src="{esc(self.kunten.href(tid))}">'
                '</iframe></div><div class="poetry-kanbun-tools">'
                '<button type="button" data-kanbun-copy aria-live="polite">原文をコピー</button>'
                '</div></div>'
            )
            rows.append('</section>')
        if translation:
            code = work['authorial_label']
            title = (Library.label(code, locale)+' · ' if code else '') + translation['title']
            _, display_title = self.presentation_title(translation['title'],code,locale)
            rows.append(f'<section class="poem-version translation" lang="{self.base.LANG_BY_ID[locale]["html_lang"]}"><h2 data-poetry-title="{esc(display_title)}">{esc(title)}</h2><div class="body">{esc(translation["body"])}</div></section>')
        rows.append('</div>')
        layer_parts = self.layers.text_parts(tid, locale, classical)
        if layer_parts:
            rows.append(layer_parts)
        if locale in ('zh', 'zh-hans') and classical:
            reading = self.reading_aids.edition(tid, locale)
            labels = self.reading_aids.labels[locale]
            rows.append(f'<div class="poetry-reading-aids" lang="{tag}">'
                        f'<details class="poetry-reading-aid" data-poetry-paraphrase="{esc(tid)}">'
                        f'<summary>{esc(labels["paraphrase"])}</summary>'
                        f'<div class="reading-aid-body">{esc(reading["body"])}</div></details>'
                        f'<details class="poetry-reading-aid" data-poetry-notes="{esc(tid)}">'
                        f'<summary>{esc(labels["notes"])}</summary><dl class="poetry-annotations">')
            for note in reading['notes']:
                sources = []
                for rid in note['refs']:
                    ref = self.reading_aids.references[rid]
                    sources.append(f'<a href="{esc(ref["url"])}">{esc(ref["label"][locale])}</a>')
                links = ('<span class="annotation-sources">' + '；'.join(sources) + '</span>') if sources else ''
                rows.append(f'<dt>{esc(note["lemma"])}</dt><dd>{esc(note["body"])}{links}</dd>')
            rows.append('</dl></details></div>')
        if locale == 'ja' and classical:
            notes = self.kundoku.texts[tid].get('notes', [])
            note_html = ('<ul class="kundoku-notes">' + ''.join(f'<li>{esc(note)}</li>' for note in notes)
                         + '</ul>') if notes else ''
            rows.append(f'<details class="poetry-kundoku" lang="ja" data-poetry-kundoku="{esc(tid)}">'
                        f'<summary>{esc(self.kundoku.label)}</summary>'
                        f'<div class="poem-version kundoku">'
                        f'<p class="kundoku-title">{esc(self.kundoku.title(tid))}</p><div class="body">'
                        f'{esc(self.kundoku.body(tid))}</div>{note_html}</div></details>')
            if tid in self.kunten.texts:
                # Public notes are edited prose, not the much longer
                # internal collation/audit record in kunten.json.
                editorial = self.kunten.reader_notes[tid]
                if editorial:
                    body = ''.join(f'<li>{esc(note)}</li>' for note in editorial)
                    rows.append(f'<details class="poetry-kunten-notes" lang="ja" '
                                f'data-poetry-kunten-notes="{esc(tid)}">'
                                '<summary>訓点校注（編集）</summary>'
                                f'<div class="poem-version kundoku"><ul class="kundoku-notes">{body}</ul>'
                                '</div></details>')
        # A whole-version paper edition is linked once, after its last part.
        offer_id = tid if tid in lib.offers else (
            version['id'] if version['id'] in lib.offers and tid == version['parts'][-1] else None)
        if offer_id:
            rows.append(self.paper_link(offer_id, locale))
        rows.append('</article>')
        return '\n'.join(rows)

    def work_contents(self, wid: str, locale: str, *, sequence: bool = False) -> str:
        lib, ui = self.lib,self.ui[locale]
        work = lib.works[wid]
        rows=[]
        if len(work['versions'])>1:
            # A set can hold several works with versions; each navigation names its own.
            label=ui['versions']+(' · '+lib.title(wid,locale) if sequence else '')
            rows.append('<nav class="poetry-version-nav" aria-label="'+esc(label)+'">')
            for vid in work['versions']:
                v=lib.versions[vid]
                # Among other works a first version without an anchor is reached by its article, not by the top of the page.
                anchor=v['fragment'] or (wid if sequence else '')
                rows.append(f'<a href="#{esc(anchor)}">{esc(self.version_label(work,v,locale))}</a>')
            rows.append('</nav>')
        for vid in work['versions']:
            version=lib.versions[vid]
            if len(version['parts'])>1:
                rows.append(f'<section class="poetry-version" id="{esc(version["fragment"])}"><h2>{esc(version["label"][locale])} · {date_span(version["date"])}</h2>')
            elif (len(work['versions'])>1 or lib.is_another(wid)) and version['label'][locale]:
                rows.append('<p class="poetry-version-label">'+esc(version['label'][locale])+'</p>')
            rows.extend(self.text_html(t,locale,single=not sequence and len(version['parts'])==1 and len(work['versions'])==1) for t in version['parts'])
            if len(version['parts'])>1: rows.append('</section>')
        if work['related']:
            rows.append('<aside class="poetry-related" aria-labelledby="related-'+esc(wid)+'"><h2 id="related-'+esc(wid)+'">'+esc(ui['related'])+'</h2><ul>'+''.join(f'<li><a href="{lib.work_url(r,locale)}">{esc(lib.title(r,locale))}</a></li>' for r in work['related'])+'</ul></aside>')
        if work.get('theme') and sequence:
            # Among other works a theme covers this work alone; on its own page it is the body's.
            rows=[f'<div class="poetry-theme poetry-theme-{esc(work["theme"])}">',*rows,'</div>']
        rows.append(self.sequence_nav(wid,locale,sequence=sequence))
        return '\n'.join(rows)

    def preface(self, ident: str, locale: str) -> str:
        """The preface of a work or a collection, under its title: original, translation, ja reading."""
        preface = self.lib.preface(ident)
        if not preface:
            return ''
        original_locale = 'zh-hans' if locale == 'zh-hans' else 'zh'
        tag = 'zh-Hans' if locale == 'zh-hans' else 'zh-Hant-HK'
        rows = [f'<p class="poetry-work-preface source" lang="{tag}" data-poetry-preface="{esc(ident)}">'
                f'{esc(preface[original_locale])}</p>']
        if locale not in ('zh', 'zh-hans'):
            rows.append(f'<p class="poetry-work-preface translation" lang="{self.base.LANG_BY_ID[locale]["html_lang"]}">'
                        f'{esc(preface[locale])}</p>')
        reading = self.kundoku.preface(ident) if locale == 'ja' else None
        if reading:
            notes = reading.get('notes', [])
            note_html = ('<ul class="kundoku-notes">' + ''.join(f'<li>{esc(n)}</li>' for n in notes)
                         + '</ul>') if notes else ''
            rows.append(f'<details class="poetry-kundoku-preface" lang="ja" data-poetry-kundoku-preface="{esc(ident)}">'
                        f'<summary>{esc(self.kundoku.label)}</summary><div class="poem-version kundoku">'
                        f'<div class="body">{esc(reading["body"])}</div>{note_html}</div></details>')
        return ''.join(rows)

    def work_page(self, wid: str, locale: str, copy: dict[str, Any], title: str) -> str:
        work = self.lib.works[wid]
        intro = self.preface(wid, locale) + '<p>'+esc(self.form_label(work,locale))+'</p>'
        # A work's own overall title is not a repeat of the poem's title, so it stays visible.
        page_class = 'poetry-reader poetry-single' + (' poetry-titled' if 'title' in work else '')
        if work.get('theme'): page_class += ' poetry-theme poetry-theme-' + work['theme']
        return self.shell(route=work['route'],locale=locale,copy=copy,heading=self.lib.title(wid,locale),title=title,work=wid,description=self.opening(wid,locale),content=self.work_contents(wid,locale),intro=intro,breadcrumbs=self.breadcrumbs(locale,wid),page_class=page_class)

    def collection_page(self, cid: str, locale: str, copy: dict[str, Any]) -> str:
        group, ui = self.lib.collections[cid],self.ui[locale]
        rows=['<nav id="contents" class="poetry-member-nav" aria-label="'+esc(ui['contents'])+'"><ol>']
        for wid in group['members']:
            title=self.lib.title(wid,locale)
            code=self.lib.works[wid]['authorial_label']
            label=self.lib.label(code,locale) if code else ''
            rows.append(f'<li><a href="{self.lib.member_url(wid,locale)}" title="{esc(title)}">{esc(label or title)}</a></li>')
        rows.append('</ol></nav>')
        rows.extend(self.work_contents(wid,locale,sequence=True) for wid in group['members'])
        # A collection opens with its author's preface; A and B, which has none, with a line on how it is read.
        preface=self.preface(cid,locale)
        note=self.beginning([group['preface'][locale]],locale in ('zh','zh-hans','ja')) if preface else ui['jia_note']
        intro=(preface or '<p>'+esc(note)+'</p>')+'<p>'+esc(self.poem_count(len(group['members']),locale))+' · '+date_range(group['dates'])+'</p>'
        return self.shell(route=group['route'],locale=locale,copy=copy,heading=group['title'][locale],description=note,intro=intro,content='\n'.join(rows),breadcrumbs=self.breadcrumbs(locale))

    def legacy(self, page: str, locale: str, copy: dict[str, Any]) -> str:
        targets=self.lib.legacy_targets(page,locale)
        default=targets['']
        rows=['<p>'+esc(self.ui[locale]['legacy'])+'</p><ul class="poetry-legacy-links">']
        for old,url in targets.items():
            if not old: continue
            if page=='ci' and old in self.lib.data['legacy']['ci']:
                tid=self.lib.data['legacy']['ci'][old]
                label=(self.lib.edition(tid,locale) or self.lib.edition(tid,'zh'))['title']
            elif old == 'voucher-heading':
                label = 'Poetry Voucher'
            elif page == 'shi' and old in ('summer-2017', 'summer-archive-link-title'):
                label = self.lib.title('summer-2017', locale)
            elif page == 'shi':
                label = self.lib.title('roof-splits', locale)
            else: label=self.ui[locale]['heading']
            rows.append(f'<li id="{esc(old)}"><a href="{url}">{esc(label)}</a></li>')
        rows.append('</ul>')
        payload=json.dumps(targets,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
        rows.append('<script id="poetry-legacy-map" type="application/json">'+payload+'</script>')
        return self.shell(route='' if page=='ci' else 'roof-splits',locale=locale,copy=copy,heading=self.ui[locale]['heading'],description=self.ui[locale]['intro'] if page=='ci' else None,content='\n'.join(rows),extra_head='<meta name="robots" content="noindex,follow">',canonical=self.base.BASE_URL+default,page_class='poetry-legacy')

    def moved(self, ident: str, locale: str, copy: dict[str, Any]) -> str:
        """A former reading address: noindex, canonical to its new page, script and no-script link onward."""
        lib, ui = self.lib, self.ui[locale]
        targets = lib.moved_targets(ident,locale)
        if ident in lib.collections:
            home, names = lib.collections[ident]['route'], [lib.collections[ident]['title'][locale]]
        else:
            version = lib.versions[ident]
            work = lib.works[version['work']]
            home = work['route']
            names = [lib.collections[lib.memberships[work['id']]]['title'][locale]] if work['id'] in lib.memberships else [lib.title(work['id'],locale)]
            if work['authorial_label']: names.append(self.authorial(work['authorial_label'],locale))
            names.append(self.version_label(work,version,locale))
        rows=['<p>'+esc(ui['moved'])+'</p><ul class="poetry-legacy-links">',
              f'<li><a href="{targets[""]}">{esc(" · ".join(names))}</a></li></ul>']
        payload=json.dumps(targets,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
        rows.append('<script id="poetry-legacy-map" type="application/json">'+payload+'</script>')
        return self.shell(route=home,locale=locale,copy=copy,heading=ui['heading'],content='\n'.join(rows),
                          extra_head='<meta name="robots" content="noindex,follow">',
                          canonical=self.base.BASE_URL+lib.path(home,locale),page_class='poetry-legacy')

    def build(self, locales: dict[str,Any], *, check: bool = False) -> list[Path]:
        changed=[]
        collection_routes={c['route']:c['id'] for c in self.lib.collections.values()}
        for locale,copy in locales.items():
            pages=[]
            titles=self.work_titles(locale)
            for route in self.lib.routes():
                if route=='summer-2017': continue  # Keeps the existing author-approved mirrored layout.
                if route=='': rendered=self.index(locale,copy)
                elif route=='chronology': rendered=self.chronology(locale,copy)
                elif route in collection_routes: rendered=self.collection_page(collection_routes[route],locale,copy)
                else:
                    work=next(w for w in self.lib.works.values() if w['route']==route)
                    rendered=self.work_page(work['id'],locale,copy,titles[work['id']])
                pages.append((route,rendered))
            pages += [(route,self.moved(ident,locale,copy)) for route,ident in self.lib.moved().items()]
            for route,rendered in pages:
                path=self.base.ROOT/self.lib.path(route,locale).strip('/')/'index.html'
                if not rendered.endswith('\n'): rendered+='\n'
                if not path.exists() or path.read_text(encoding='utf-8')!=rendered:
                    changed.append(path)
                    if not check:
                        path.parent.mkdir(parents=True,exist_ok=True)
                        path.write_text(rendered,encoding='utf-8')
        return changed
