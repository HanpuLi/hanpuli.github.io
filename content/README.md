# Portfolio content and localisation

This directory is the source of truth for all user-facing portfolio copy.

## Files

- `identity.json` — canonical public identity data. `Hanpu Li` is the primary public name; `李函璞` is the Chinese name.
- `shared.json` — language-independent project URLs, evidence values, technical stacks and site metadata.
- `languages.json` — supported locales and standards metadata.
- `locales/<locale>.json` — navigation, metadata, project copy, captions, accessibility text and profile copy.
- `poetry/library.json` — canonical works, ordered collections, versions, text parts, language editions, paper-edition offers and legacy aliases. No work is classified merely as outside the A/B sequence.
- `poetry/simplified.json` — script-only mirrors keyed to text parts, with source and per-original hashes.
- `poetry/ui.json` — seven-language catalogue, reader and navigation copy.
- `poetry/translation-guidance.md` — semantic constraints for literary translation.
- `poetry/kundoku.json` — Japanese classical-text reading aids, separately authored
  from modern translations and pinned to each Chinese body by SHA-256.
- `poetry/kunten-manuscripts.json` — hand-edited, source-preserving
  manuscript of character readings and return points; the compiler verifies
  that stripping editorial marks yields the complete Chinese original.
- `poetry/kunten.json` — compiled, character-indexed Japanese 返り点・
  送り仮名・振り仮名 anchored by the original-text SHA-256; all 44
  classical versions have experimental source-aligned pilot readings.
  This is a technical representation, not a philologically certified edition.
- `poetry/kunten-reader-notes.json` — short, independently edited Japanese
  reader-facing lexical and interpretative glosses for all 44; technical
  audit notes remain in `kunten.json` and are not reproduced in the page.
  See `docs/poetry-kunten-renderer.md` for sandbox, licences and release gate.
- `poetry/reading-aids.json` — Traditional and Simplified Chinese plain-language
  paraphrases and annotations, pinned to each classical Chinese body by SHA-256;
  reference titles and original-source links are kept with this editorial layer.
- `poetry/voucher-encoding.json` — non-literary artwork and barcode tables.
- `poetry/receipt-codes.json` — append-only ledger of every Poetry Voucher receipt
  code ever issued, with its paper edition and naming scheme. Codes are never edited,
  removed or reused; see `docs/poetry-architecture.md`.
- `ci-source.json`, `ci-simplified.json`, `ci-translations/`, `shi-source.json`, `shi-simplified.json`, `shi-translations/` and `summer-poem.json` — generated compatibility views. Do not author in them.
- `essays.json` — registry of public essays: source fragments, metadata files, and the `published` and `revised` dates shown under each byline and in its citation. Change `revised` when an argument changes, not for a typo.
- `page-dates.json` — generated ledger of the day each page's text last changed; it supplies `lastmod` in the sitemaps. Do not edit it by hand.
- `essays/<slug>.inc` — English source fragments for the public essays.
- `essay-<name>.json` — per-locale discovery titles, metadata and the notice used by each language shell; the essay bodies and their canonical publication titles remain English. `display_title` may contain unnested `<em>` only and is used on locale home cards, never as the essay's citation title.
- `about-site.json` — the seven editorial essays for About this site: selection, visual authority, translation, versions, reader adaptation, authorship and maintenance.
- `contexts.json` — localised catalogue back matter for credit-name mapping, selected professional contexts and public records.

Reader layout controls use the `layout_*` keys in `poetry/ui.json`, the shared
`templates/poetry.html` shell and `assets/poetry-layout.{css,js}` /
`assets/poetry-flow.js`. Presentation labels and titles are derived by
`tools/poetry_pages.py`; keep authorial labels, title text and original line/stanza
boundaries in the canonical library. Layout and label changes do not require
rewriting the poems. The complete no-script HTML remains the horizontal reading
fallback.

Japanese classical readers also offer a native, initially closed
`訓読・書き下し文` disclosure after the modern translation. It works without
JavaScript and keeps the source's line and stanza boundaries. These readings
are interpretive aids, not additional paper editions. If a Chinese body changes,
review the corresponding reading before updating its source hash; the build
rejects stale or incomplete readings. Modern poems have no kundoku layer.

Chinese classical readers offer two separate native, initially closed disclosures,
`白話譯文` / `白话译文` and `箋注` / `笺注`, below the original. They work without
JavaScript; paraphrases keep the original's line and stanza boundaries and stay
horizontal when the original is vertical. Annotations explain local senses,
allusions and links within the sequence without filling in unidentified actors or
private biography. They are editorial reading aids, not authorial revisions,
foreign-language editions or new paper editions. Both Chinese scripts live in
`reading-aids.json`. Review both whenever an original changes before updating its
body hash. Modern poems do not acquire this layer.

Write annotations as direct lexical, allusive and contextual explanations. Do not
introduce hypothetical misreadings merely to disclaim them (for example, “does
not claim”, “cannot infer” or “does not turn the poem into”); state a limit only
when it resolves a genuine ambiguity in the source wording. Source references
must support the claim actually made in the note.

English is the default site at `/`. Traditional Chinese (Hong Kong), Simplified Chinese, Japanese, German, French and Russian are emitted at
`/zh/`, `/zh-hans/`, `/ja/`, `/de/`, `/fr/` and `/ru/`. Ordinary language switching is static navigation. Two interactive exceptions select already-authored copy at runtime: the root custom 404 router (preserving the 404 response), and the Poetry Voucher shop (preserving the visitor's selection while changing interface language).

## Editing

Do not hand-edit generated locale pages. Change the structured source, then run:

```sh
python3 tools/build_site.py
python3 tools/i18ncheck.py
python3 tools/a11ycheck.py
python3 tools/sitecheck.py
```

`tools/build_site.py --check` fails if generated HTML or the sitemap is stale. CI runs this
check on every push. The generated head contract also includes locale alternates, Open Graph/Twitter metadata, shared icons and JSON-LD; the localisation and site checks guard those outputs.

### Names of works

Copy does not spell out the name of a work. It writes the library id in braces, and the generator
puts in the title, draft name or number that the work's own page carries in that language:

| In the copy | English | 繁體 | Русский |
| --- | --- | --- | --- |
| `{jia-yi}` | A and B | 甲乙 | А и Б |
| `{jia-yi-b3}` | B3 | 乙三 | Б3 |
| `{roof-splits}` | The Roof Splits Open | 屋頂裂開 | Крыша раскалывается |
| `{poetry-voucher}` | Poetry Voucher | 詩券 | Poetry Voucher |

A name does not decline. Where the grammar of a sentence would change it, put a noun in front
(`редакции стихотворения «{roof-splits}»`). An unknown id stops the build.

`tools/publishedcheck.py` holds the copy to this and to four more rules: every line of copy
appears on a page of its language, so an unused key is deleted in all seven files; German, French
and Russian write a decimal comma, with receipt prices kept as the till prints them; each language
writes a date in one way; and the Traditional Chinese copy keeps one form of a word (閲讀, 甚麼,
紀錄 for the noun, 結賬, 數碼, 字號). Poems, their notes and the essays are outside these rules.

Public essays developed from assessed or earlier research identify that provenance in the
article header. Evidence-bearing notes use numbered `doc-noteref` links, stable endnote IDs
and return links, while the reference list retains the full bibliographic record. Appendices are
subject-led rather than a house requirement: add one when a corpus, dataset or method needs
an inspectable map, but do not give every essay matching apparatus merely for visual symmetry.
The Hogg essay therefore carries a six-text corpus appendix; the other essays keep the
evidence structures their arguments actually require.

For browser-level geometry, HTML and accessibility QA, install the pinned development dependencies with `npm ci` and run `npm run qa`. Social preview cards and the browser, Apple and installable-web-app icons are rebuilt separately with:

```sh
node tools/build_site_icon.mjs
uv run --with pillow python tools/build_social_cards.py
```

Literary translations are structurally constrained: the checker verifies the complete poem
set and preserves the source/reference line and stanza structure. Traditional Chinese remains
the canonical literary source. After changing it, regenerate only the script mirrors with:

```sh
uv run --with opencc-python-reimplemented python tools/update_simplified_literary.py
```

Editorial Simplified Chinese in `locales/zh-hans.json` is maintained independently; the helper
never overwrites it.

After changing CJK copy, first run `python3 tools/build_site.py`: the
Chinese subset helper reads public HTML and structured/runtime copy. Traditional
and Simplified Chinese share I.MingCP-derived faces; Japanese keeps Shippori.
The home pages draw on small faces of their own, whose characters are read from
the built home pages: after a new opening poem or new home copy, rebuild both
sets, or `qa:layout` reports a home page that fetches a full face. Rebuild with:

```sh
uv run --with fonttools --with brotli python tools/rebuild-fonts.py
uv run --with fonttools --with brotli python tools/rebuild-chinese-fonts.py
uv run --with fonttools --with brotli python tools/rebuild-chinese-fonts.py --check
```

Run `python3 tools/build_site.py` again after the fonts change: it writes the
version in each font address (`tools/asset_versions.py`), so that no browser sets
a new page with a font it kept from before, and refreshes the public render
identity. If `tools/designcheck.py` reports stale specimen font
hashes, run `node tools/build_design_specimens.mjs`, then build the site again.

Never add Garamond Premier Pro or another licensed local font to the repository.

## Poetry Voucher

The public project has seven static `/poetry-voucher/` overview editions, a
browser-only `/poetry-voucher/shop.html?lang=…` shop, and an order page. The former
`/poetry-voucher/make.html?lang=…` Studio redirects to the same-language shop.
Edit overview copy in `poetry-voucher.json`, the shop template in
`../templates/poetry-voucher-shop.html`, and its JavaScript, data and CSS in
`poetry-voucher-app/`. Run `python3 tools/build_site.py` to publish those sources
to the generated routes. Do not edit the generated copies independently.

The shop offers the five published literary translations (English, Japanese,
German, French and Russian) and a choice of original Chinese script,
independently of its interface language. The Simplified edition mirrors the
canonical text rather than translating it. Their authoritative text and version relationships are in
`poetry/library.json` and the script-only `poetry/simplified.json` mirror.
Run `python3 tools/sync_voucher_translations.py` after editing those sources;
`node tools/poetrycheck.mjs` verifies the offline catalogue is in sync.

Renderer policy and artwork constants have one source in `gallery.js`: `TARIFF`,
`PAYMENT_SCENE`, `RECEIPT_CONFIG`, `PAPER_CONFIG`, `TYPE_CONFIG` and
`SKU_DEFINITIONS`. Do not duplicate their numeric values in the studio template
or translated copy; dynamic pricing/type/payment notes are formatted from those
objects. The stable documentation fixtures are named separately as
`BASIC_SPECIMEN` in `tools/vouchertypecheck.mjs` and `EDITORIAL_SPECIMEN` in
`tools/build_poetry_voucher_editorial.mjs`. Both are frozen documentation
scenes, not two views of one transaction. The homepage shows the editorial
specimen (B3 with the published English translation, a simulated card payment)
down to CUT HERE: `RECEIPT_CUT` in `tools/home_zi.py` is a row of blank paper
under that line, and `tools/layoutcheck.mjs` looks for it. The overview shows
scans of the printed B3 and B4, and its plates measure a B3 order of the current
shop. The two drafts it prices, their counts and the prices on the homepage come
from `tools/editorial_notes.py`, which reads the constants in `gallery.js`. The
CUSTOM prefix remains only for frozen historical reader editions and internal tests;
the public shop cannot issue new custom or edited-author texts.

The shop reuses `/assets/fonts/`; run both font-subsetting helpers after CJK
copy changes, and after a change to the catalogue also
`uv run --with fonttools --with brotli python tools/rebuild-pixel-fonts.py`. `node tools/poetrycheck.mjs` checks pricing, payment denominations,
line breaking, translation completeness and the public-data boundary. The
same check compares the voucher catalogue's original text and paired
language editions with those literary sources so the copies cannot silently drift. The ordinary
site checks cover links, metadata, HTML and overview accessibility.
The GitHub browser suite includes all seven overview routes. After renderer or
specimen changes, refresh the public documentation assets explicitly with
`npm run qa:voucher -- --write-samples` and
`npm run build:voucher-editorial`; ordinary QA never rewrites those images.

The default voucher typefaces are language-specific Fusion Pixel 12px Mono
builds fetched from the upstream live preview on 2026-09-22 and pinned locally
by SHA-256 (see `assets/fonts/LICENSES.md`). The shop loads a small subset of each,
cut to what the catalogue prints; the whole files join only for an order saved in
the tab before the catalogue changed:
`zh_hk` for Traditional Chinese (Hong Kong), `zh_hans` for Simplified Chinese,
`ja` for Japanese, and `latin` for English, German, French and Russian.
Catalogue works keep their source language (Hong Kong Traditional Chinese)
regardless of the studio UI locale; paired editions use their own language's
pixel build. Historical custom text follows its recorded locale. The 12-dot native grid
uses 24/36-dot body sizes; small metadata stays at 12 dots. The optional
website typeface edition adds £1.99 regardless of script: EB Garamond for Latin
and Cyrillic alongside the site's CJK fonts, with 22/24/26-dot body sizes. This
is not a Mincho-only surcharge. The Latin author masthead follows the selected edition typeface; it is not a
separately charged option. Switching fonts keeps a compatible
size or resets to 24 and invalidates stale downloads. The generated pixel
webfonts and their upstream OFL notices are bundled under assets/fonts; catalogue
works do not depend on system fonts.

There is no payment service, text upload or physical printer API in this public
app. The shop persists validated catalogue selections locally. Previously consented
custom selections are moved to the retained `retiredCustom` storage field, not
deleted or added to new orders. Do not copy private device configuration,
identifiers, credentials or print-service code into it. The receipt deliberately
uses a plausible UK POS information hierarchy (store/till/transaction fields,
item tax codes, subtotal/total, VAT analysis and cash/card detail), but every
transaction and tax classification is fictional display data: the receipt says
that no payment was processed, is not proof of purchase and is not a VAT invoice.
The specimen models every displayed SKU at an illustrative 20% VAT-inclusive
rate; this is not a determination of the VAT treatment of an actual supply.
The item-level `RSP` and `AMT` columns show VAT-inclusive prices; `NET` in the
VAT summary is the pre-tax amount derived from those displayed prices.
Each distinct add-on is its own receipt line. `QTY` counts units of that line,
`RSP` is its unit price, and `AMT` is `QTY × RSP`; the subtotal and VAT summary
use those calculated line amounts. `NUMBER OF ITEMS` sums unit quantities across
all lines. Selecting several different add-ons therefore increases the item
count while each one-unit line correctly has the same `RSP` and `AMT`.
Public store, till and terminal values are stable display aliases, not hardware
or merchant identifiers. Operator number, fictional card ending, entry mode and
authorization code are derived deterministically from the local receipt reference;
they never come from a user, card or payment service. Each generated specimen gets
a local 12-digit receipt reference made from the London calendar date (`YYMMDD`)
plus six digits of browser-generated entropy; the voucher and barcode reuse that
reference, but it is not a server-backed or sequential transaction ID.
Custom glyphs missing from the bundled fonts fall back to device fonts. Physical
print calibration is separate from digital proofing.

### Shop authoring and order boundaries

Edit the shop shell in `templates/poetry-voucher-shop.html`, authored interface
translations in `poetry-voucher-app/shop-copy.js`, and behaviour/styles in
`shop.js` / `shop.css`. The build copies an explicit allowlist of app files.
One template makes the three pages: a block between `{{#shop order}}` and
`{{/shop order}}` is kept on the pages it names. The pages use `assets/site.css`, so
`shop.css` holds only what is particular to the shop.

`tools/shop_pages.py` writes the price list in seven languages from the catalogue, the
library and `price_list` in `poetry-voucher.json`. An entry is called by its tune (a *qu*
by its mode and tune) or its own title; the occasion, or which draft it is, stands beside
the name in small type; two entries that would read alike take their year, and drafts sold
under names of their own say which poem they are drafts of. Counts and prices are worked out from `TARIFF` in
`gallery.js`, never typed. The same module writes `site-labels.js` (header, footer, rates
and names for the script that changes the language) and `paper-fonts.css` (the faces of
`studio.css` that the paper is drawn with). `npm run qa:pv-configurator` compares every
line with the till in the browser and measures the list and the product page from 320 to
1728 px with the reading options on; `tools/publishedcheck.py` reads the built page.

The list is a 潤例, the price list a writer or painter posted. What it takes from old ones:

- 《申報》, 26 August 1886, 江村社詩詞書畵助賑: poems priced by kind and length, the name
  before the price, the numbers in Chinese; the fee is sent with the order and a receipt
  given for it.
- 《申報》, 3 May 1931, 程愷周書文潤例: extras stated after the prices, the fee before the
  work, and the names of those who set the prices.
- 吳昌碩's lists at 71, 73 and 77, in 雷皓天's article in 《故宮文物月刊》 453 (December 2020),
  table 2, p. 106: seals priced by the character, the extras listed last.

These were read as transcriptions. No picture of an original list was seen, so nothing here
copies the layout of one. Setting the counts level with each other and the rates in a column
of their own is this shop's; the occasion in two small lines beside the name comes from
printed collections of *ci*.

The shop reuses the studio's catalogue, tariff, receipt math, type policy and
`renderVoucherBody()`; it does not maintain a second literary corpus.

A new cart line holds an unchanged catalogue work, original-script locale, any
selected published translations, font, size and quantity. Catalogue originals
can use Traditional or Simplified Chinese at the same base price; English,
Japanese, German, French and Russian translations are independent add-ons and
can be combined. Exact configurations merge. Editing is transactional;
cancel leaves the original intact. Restored lines are validated and repriced.
Orders freeze their texts, quantities, tariff, total and one payment scene.
Each voucher gets an order-linked suffix; receipt SKU counts and voucher counts
are separate. No order is cleared from the bag until its downloads are ready.
A failed export leaves the bag and the pending payment scene intact for retry.
Earlier orders remain available for the life of the tab.

Orders support up to 24 vouchers. Long receipts and poems paginate, using the
same 58 mm paper geometry and lossless one-bit PDF encoding. There is no claim
of stock scarcity, fulfilment by post, live merchant authorization or actual
payment. The catalogue, editor, bag and checkout retain seven-language keyboard
and screen-reader support. Run `npm run qa:shop` for the complete browser flow.

### Publication completeness and historic compatibility

`order-reading.js` builds the complete on-screen and offline HTML counterpart from
the frozen order. Its receipt transcription is captured from the same receipt
rendering calls, not a second pricing calculation. The HTML includes all issued
poems, translations, quantities, identities and fictional transaction fields. It
uses no external resources or scripts. The PDF remains a one-bit image document.

`tools/voucher_publication.py` generates `publication-build.js` from an explicit
list of public renderer sources and their referenced fonts. New orders record this
build and a text-snapshot hash. Old orders without this metadata remain readable;
never backfill a supposed original renderer. Changed renderers are disclosed. A
build fingerprint does not promise identical rasterisation across browsers.

`PagedPaper` adds document identity on continuation pages and page counts to all
pages of a multipage document. Single-page objects remain unchanged in this respect.

The retired Studio template is an internal optical-regression fixture only.
`tools/studio-test-fixture.mjs` serves it only by intercepting local test requests;
`make.html` in the public build is always the retirement redirect. Preserve the
old renderer coverage without reintroducing a public custom-text interface.

## Editorial About pages

The site essay is in `about-site.json`; the Poetry Voucher essay is the `notes`
array in `poetry-voucher.json`. Both are rendered by `tools/editorial_notes.py`,
using `[[reference-id]]` citations from `editorial-references.json`. Copy remains
plain text; unknown reference IDs fail the build. Reference scope notes distinguish
the full Drucker text, the accessible Espeland/Stevens abstract and primary
material/comparison descriptions. They do not establish prior artistic influence.

The exact tariff disclosure reads `TARIFF` in the public renderer rather than
maintaining separate numeric prices in HTML. `tools/aboutcheck.mjs` also exercises
the real quote function for the published Roof and non-literary threshold examples.
Run `npm run qa:about` for fourteen pages, responsive geometry, citation targets,
axe, no-JavaScript reading and combined reading-style stress. These checks are not
human-reader or physical-print research. The site retains its previous section
fragment identifiers, with an editorial reading order rather than a technology list.

`assets/editorial-notes.css` styles only these editorial surfaces. It must not
change the shop's purchase journey, the literary sources or the historical digital
specimen. After CJK copy changes, regenerate both font subsets and the site.

## Measured About illustrations

The two About essays use `design/<locale>.json` for explanatory copy and
`tools/design_plates.py` for accessible HTML/SVG annotation. The type specimens
are generated into `assets/design/specimen-type.css`; never hand-edit them.
`assets/design/measurements.json` records DOM rectangles, computed styles, the
font faces actually painted by Chromium, the real shop specimen and source
fingerprints. The images are captured/generated output, not drawn substitutes.

After changing home-page layout, relevant fonts, or the shop renderer, run
`npm run build:design`. The capture helper serves the current build locally,
measures the same research entry at 1440 and 390 CSS px in every language,
and calls the current shop's production renderer through a local, temporary
instrumentation route. No hook is added to the public shop. The B3 scene is
fixed to 24 September 2026, one Traditional-Chinese base-font copy, no
translation, cash £5.00 against £2.99. The comparison uses the same text with
the website-font option. Image crops preserve the full raster width so glyph
bearings are not clipped. The strip concatenates the actual output segments
in order; it does not claim they are one PDF page or a physical print.

Run `npm run qa:about` after rebuilding. Its provenance check rejects stale
inputs and inconsistent measured geometry before testing browser layout.
New CJK explanatory text needs the normal font-subset rebuild, followed by a
site build and specimen refresh. The explanatory font CSS changes with the
measurements. Reflowed samples use unitless leading of at least 1.3; when this
differs from the source, both source and sample line heights are listed.
Reading preferences can override the samples for accessibility.

## Summer translation editions

The `summer-2017-revised-20261008` text record contains the R8 Chinese original and five literary translations. Its Simplified mirror remains a script conversion. Each language page renders that language's complete poem, keeping the two halves, repeated refrain and final two-line question. Foreign editions link directly to the Chinese original. Chinese character-count symmetry is checked only for the original scripts, not imposed on the translations.

`tools/summerpoemcheck.py` compares all seven actual rendered bodies to their canonical editions; `npm run qa:summer-translations` also checks browser reading, no-JavaScript availability, native language tags and inter-edition links. A missing translation must not fall back to Chinese under a translated interface.
