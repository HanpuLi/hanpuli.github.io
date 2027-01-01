# Poetry catalogue and edition model

The poetry site is organised around works, not around the first collection that happened to be published on it. The existing static Python build remains in use.

## Authoritative records

`content/poetry/library.json` contains:

- **works**: stable semantic identities, literary form, first-date precision, narrator where applicable, related works and their versions; an optional `form_label` is the author’s own word for what a text is, shown in place of the form on its page, in the catalogue and in the chronology (the work stays on the shelf of its `form`). An optional `theme` names a look of the work’s own, listed in `THEMES` in `tools/poetry_library.py`: its own page, the kanbun frames there and its share card take the palette. On the page of its set the work is set like the others, and every other page stays as it is;
- **collections**: an explicit ordered membership list, independent of the members’ narrator and form; an optional `another` names the member that stands in the set as another version. It keeps its place and is counted, carries its label above the poem, and is left out of the recent poems on the home page; an optional `preface`, in every language, stands under the title;
- **versions**: one work’s authored text versions, with their own dates and ordered parts;
- **texts**: one complete text or version-part, with the Chinese original and the translations belonging to that version;
- **offers**: the text parts currently available as paper editions;
- **legacy**: mappings for existing public fragments and catalogue identifiers.

Collection size is derived from membership, never imposed to preserve an old title. The A/B sequence includes A10 in its established final position. The first sixteen entries retain their collective date attribution; A10 has its own July date. The collection’s short title is A and B / 甲乙. A1, B1 and their Chinese forms remain meaningful authorial labels.

Roof is one two-part work with two retained drafts. Four paper options do not make it four independent works. The two 2026 rewritings of the 2022 Manjianghong share a work identity; the independent later response is linked to them without being labelled another draft. The 2017 Summer poem retains its bespoke mirrored layout. Its Chinese scripts and five published translations live in the same version record; each language page renders its own complete text and links to the Chinese original. Translations preserve stanza and line structure, including the repeated refrain and final break; the equal CJK-character counts apply only to the Chinese original. Paper-edition offers are registered separately, not inferred from the presence of translations.

`content/poetry/simplified.json` is a script mirror. Per-original hashes preserve previously reviewed conversions when unrelated metadata changes. `poetry/ui.json` contains seven-locale catalogue and navigation copy. `poetry/translation-guidance.md` records semantic editorial constraints.

Chinese paraphrases and annotations are authored separately in
`content/poetry/reading-aids.json`. Each classical text version has its own reviewed
Chinese-body hash, both script editions and annotation references. The Chinese
reader renders two independent native disclosures, closed by default, following
the original. This layer neither creates an edition in the literary library nor
enters the paper catalogue. The build rejects stale hashes, missing versions,
broken reference keys and changed paraphrase line/stanza structure.

## Routes and reading order

The catalogue is `/poetry/`; `/poetry/chronology/` is a date-based view of the same works. The catalogue shelves works by form: classical forms (collections, then single ci, shi and qu works) and modern poems. Within each shelf single works keep the first-date order; the chronology mixes both shelves, and each entry's form label (現代詩 for a modern poem) tells them apart. Each locale uses the same route slugs. In the catalogue and on their own pages collections keep their reading order. In the chronology a collection whose poems all have a `work-date` is listed poem by poem, each entry naming the collection; one that includes poems with only a `collection-date` stays a single entry, so that the shared date is not given as theirs.

Examples:

```text
/poetry/jia-yi/#jia-10
/poetry/queqiaoxian-20181222/
/poetry/roof-splits/#draft-2-part-1
/poetry/manjianghong-2022/#sewn
/poetry/manjianghong-2022/#echo
/poetry/manjianghong-rereading-202610/
```

Reader pages include original/translation pairs, version navigation, related-work links, collection navigation and the correct paper-edition selection link. Language switching preserves the current member or version fragment. The catalogue, reader links, sitemap and paper source links come from the same model.

`ci.html` and `shi.html` remain noindex recovery pages. Their old fragments map to canonical reading routes. The JavaScript enhancement changes location; named static links remain available when JavaScript is disabled. Existing identifiers are never reassigned to another poem.

## Poetry Voucher and historical data

The catalogue is generated from `offers`, not maintained as another literary database. Current offer IDs identify works and versions. Cards show titles, version information and collection membership instead of W counters. New paper receipts use descriptive edition codes; A/B labels are retained. Standalone voucher references use the existing receipt reference and unit suffix, not a global literary sequence number.

Receipt codes are permanent. `content/poetry/receipt-codes.json` is an append-only ledger of every code ever issued and the paper edition it belongs to; withdrawn offers keep their entries so a code can never be reused. Collection members use their authorial label (A1, B7). Codes issued before 17 October 2026 keep their original `TUNE YEAR` form. Every new standalone code is the tune or short title followed by the work's composition date in dotted form at its recorded precision (for example `ZHEGUTIAN 2026.10.17`). A later work with the same title and date takes `-2`, `-3` … on the date (`ZHEGUTIAN 2026.10.17-2`), and a version or part word follows only when one work sells several paper editions. A code longer than the receipt's `EDITION` line wraps at a space; every code issued so far fits on one line and prints as before. The build rejects a duplicate code, a code missing from the ledger or issued to another offer, a dated code that does not match its work's date, and a `-N` code whose predecessor was never issued. `poetrycheck.mjs` checks every code against the receipt face and the 30-character receipt line, and `poetryarchitecturecheck.py` pins every issued code. To add an offer: append its ledger entry, add the pin, then rebuild.

Unsettled legacy bag selections resolve through `legacy_ids`, retain quantity, script, translations, font and size, and use the current canonical offer. Unknown selections still fail validation. Previously consented custom text is not discarded or offered as a new authored poem.

Already issued orders are different: they keep their embedded work, title, text, source ID, source URL, price, receipt reference and text-snapshot hash. They are not passed through the current catalogue to relabel them. Existing W-labelled historic orders remain historically W-labelled. Their old source links still work through the recovery pages. A changed renderer is disclosed by the existing publication-build mechanism.

The catalogue is schema 2. Versioned client asset URLs isolate this schema-changing release from older cached scripts. Static documentation specimens may be explicitly regenerated; they are not user-issued orders. Photographs of earlier physical examples remain unchanged.

## Generated compatibility views

The `ci-source.json`, `ci-simplified.json`, `ci-translations/`, `shi-source.json`, `shi-simplified.json`, `shi-translations/` and `summer-poem.json` files under `content/` are generated compatibility views. They are not authoring inputs. The old `voice: separate` category and a hard-coded sixteen-member validator no longer determine publication structure.

The CLI names `update_simplified_literary.py` and `sync_voucher_translations.py` remain available but now read the canonical library. `build_site.py --check` checks the generated projections as well as the pages.

## Editing and verification

After an authorised content or version change:

```sh
uv run --with opencc-python-reimplemented python tools/update_simplified_literary.py
python3 tools/build_site.py
uv run --with fonttools --with brotli python tools/rebuild-fonts.py
uv run --with fonttools --with brotli python tools/rebuild-zh-hans-font.py
python3 tools/build_site.py
npm run build:design
python3 tools/build_site.py --check
python3 tools/i18ncheck.py
python3 tools/poetryarchitecturecheck.py
python3 tools/sitecheck.py
npm run qa
```

Generate pages before scanning them for font subsets. Never replace an old work’s ID to change display order. Add a collection membership, version or work record as appropriate. Do not infer a first composition date from a revision date.

`poetryarchitecturecheck.py` verifies the migration’s existing body hashes, ordered membership, work/version ownership, locale routes, script mirrors, old fragments and paper links. The fixtures pin already published text versions, not a maximum number of future poems. `poetrymigrationcheck.mjs` exercises real browser navigation, no-JavaScript recovery, legacy bag selection, immutable historical orders and a fresh virtual checkout. The normal HTML, accessibility, browser, shop, font, wrapping and privacy checks remain in the test suite. None of these tests contacts a printer or processes a payment.
