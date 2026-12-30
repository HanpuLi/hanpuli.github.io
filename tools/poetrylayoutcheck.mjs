#!/usr/bin/env node
// Exercise the published reader, including authored line preservation on resize.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {chromium, webkit} from 'playwright';

const root = process.cwd();
const library = JSON.parse(await readFile(path.join(root, 'content/poetry/library.json'), 'utf8'));
// One article per text part: a cycle member may carry a further draft (A4).
const cycleTexts = library.collections.find(c => c.id === 'jia-yi').members
  .flatMap(id => library.works.find(w => w.id === id).versions)
  .flatMap(id => library.versions.find(v => v.id === id).parts).length;
const kundoku = JSON.parse(await readFile(path.join(root, 'content/poetry/kundoku.json'), 'utf8'));
const readingAids = JSON.parse(await readFile(path.join(root, 'content/poetry/reading-aids.json'), 'utf8'));
const classicalRoutes = [...new Set(library.works.filter(work => ['ci', 'shi', 'qu'].includes(work.form))
  .map(work => `/zh/poetry/${work.route}/`))];
classicalRoutes.push('/zh/poetry/geshanyin/');
const mime = {'.html':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript',
  '.woff2':'font/woff2', '.json':'application/json', '.png':'image/png', '.webp':'image/webp'};
const server = createServer(async (req, res) => {
  try {
    let pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (pathname.endsWith('/')) pathname += 'index.html';
    const file = path.resolve(root, '.' + pathname);
    if (!file.startsWith(root + path.sep)) throw Error('outside repository');
    res.writeHead(200, {'Content-Type':mime[path.extname(file)] || 'application/octet-stream'});
    res.end(await readFile(file));
  } catch { res.writeHead(404); res.end('Not found'); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const engineName = process.env.POETRY_LAYOUT_ENGINE === 'webkit' ? 'webkit' : 'chromium';
let browser;
let layouts = 0;
const errors = [];
async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
}
async function inspect(page, expected, layout) {
  await settle(page);
  const result = await page.evaluate(() => {
    const articles = [...document.querySelectorAll('.reader-poem[data-poetry-classical]')];
    return {
      layout:document.documentElement.dataset.poetryLayout,
      width:innerWidth, scroll:document.documentElement.scrollWidth,
      articles:articles.map(article => {
        const body = article.querySelector('.source .body');
        const chunks = [...body.querySelectorAll('.poetry-stanza')];
        const stanzas = new Map();
        for (const chunk of chunks) {
          const id = chunk.dataset.poetryStanza;
          stanzas.set(id, [...(stanzas.get(id) || []), chunk.textContent]);
        }
        const text = chunks.length ? [...stanzas.values()].map(parts => parts.join('\n')).join('\n\n') : body.textContent;
        const title = article.querySelector('.source h2');
        const frame = article.querySelector('.source').getBoundingClientRect();
        const heading = title.getBoundingClientRect();
        const titleWithinSource = heading.left >= frame.left - 1 && heading.right <= frame.right + 1;
        const rectangles = [...article.querySelectorAll('.poetry-composition, .flow-row, .poetry-stanza, .source h2')]
          .filter(el => !el.classList.contains('visually-hidden'))
          .map(el => ({tag:el.className, left:el.getBoundingClientRect().left, right:el.getBoundingClientRect().right}));
        return {id:article.dataset.poetryText, text, raw:body.textContent, rectangles,
          titleWithinSource, title:title.textContent, columns:title.querySelectorAll('.flow-title-column').length,
          label:article.querySelector('.poetry-authorial-label')?.textContent,
          mode:getComputedStyle(chunks[0] || body).writingMode};
      }),
      translations:[...document.querySelectorAll('.translation .body')].map(el => ({text:el.textContent, mode:getComputedStyle(el).writingMode})),
    };
  });
  assert.equal(result.layout, layout);
  assert.ok(result.scroll <= result.width + 1, `${engineName} ${result.width}: page overflow ${JSON.stringify(result)}`);
  for (const article of result.articles) {
    assert.equal(article.text, expected.sources[article.id], `${article.id}: authored lines or stanza boundaries changed`);
    assert.equal(article.raw, expected.sources[article.id], `${article.id}: DOM copy must preserve the complete original`);
    assert.equal(article.mode, layout === 'vertical' ? 'vertical-rl' : 'horizontal-tb');
    assert.ok(article.titleWithinSource, `${article.id}: title escapes its reading column`);
    for (const rect of article.rectangles) {
      assert.ok(rect.left >= -1 && rect.right <= result.width + 1, `${article.id} ${result.width}: clipped ${JSON.stringify(rect)}`);
    }
  }
  assert.deepEqual(result.translations.map(item => item.text), expected.translations);
  assert.ok(result.translations.every(item => item.mode === 'horizontal-tb'));
  layouts++;
  return result;
}
async function original(page, route) {
  await page.goto(base + route, {waitUntil:'load'});
  return page.evaluate(() => ({
    sources:Object.fromEntries([...document.querySelectorAll('.reader-poem[data-poetry-classical]')]
      .map(article => [article.dataset.poetryText, article.querySelector('.source .body').textContent])),
    translations:[...document.querySelectorAll('.translation .body')].map(el => el.textContent),
  }));
}
try {
  browser = await (engineName === 'webkit' ? webkit : chromium).launch();
  const context = await browser.newContext({viewport:{width:390, height:844}});
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  const plain = await browser.newPage({javaScriptEnabled:false, viewport:{width:390, height:844}});
  const sources = new Map();
  for (const locale of ['zh', 'zh-hans', '', 'ja', 'de', 'fr', 'ru']) {
    const prefix = locale ? '/' + locale : '';
    const route = `${prefix}/poetry/jia-yi/`;
    const expected = await original(plain, route);
    sources.set(locale, expected);
    assert.equal(Object.keys(expected.sources).length, cycleTexts);
    await page.goto(base + route, {waitUntil:'load'});
    assert.equal(await page.locator('.poetry-kundoku').count(), locale === 'ja' ? cycleTexts : 0);
    assert.equal(await page.locator('[data-poetry-paraphrase]').count(), ['zh', 'zh-hans'].includes(locale) ? cycleTexts : 0);
    assert.equal(await page.locator('[data-poetry-notes]').count(), ['zh', 'zh-hans'].includes(locale) ? cycleTexts : 0);
    const initial = locale === 'zh-hans' ? 'horizontal' : 'vertical';
    await inspect(page, expected, initial);
    await page.locator(locale === 'ja' ? '[data-poetry-kunten-choice="on"]' : 'button[data-poetry-layout="vertical"]').click();
    const vertical = await inspect(page, expected, 'vertical');
    const a10 = vertical.articles.find(article => article.id === 'jia-yi-a10-text');
    if (locale === 'ja') {
      // A10 now has an annotated vertical reading, so its canonical heading
      // is intentionally clipped rather than split into flow-title columns.
      // The title is typeset, with its own marks, inside the kanbun frame.
      assert.equal(a10.columns, 0, 'marked A10 has a visually clipped source heading');
      const frame=page.frameLocator('[data-poetry-text="jia-yi-a10-text"] [data-kanbun-frame]');
      await frame.locator('.kanbun-title').first().waitFor({state:'visible'});
      // 中呂 · 山坡羊 · 又過舊廬 is short and unpunctuated: one column.
      assert.equal(await frame.locator('.kanbun-title').count(), 1, 'A10 title shares one column');
      assert.equal(await frame.locator('.kanbun-title .kaeriten').count(), 2, 'A10 preface 又過舊廬 carries 二・一');
      // It is the first column at the top; the body begins in the next one.
      assert.deepEqual(await frame.locator('.kanbun-column').evaluateAll(cols =>
        cols.slice(0, 2).map(c => c.dataset.kanbunColumn + ':' + c.firstElementChild.textContent.slice(0, 1))),
        ['title:中', 'body:風'], 'A10 title column, then the body in a fresh column');
    } else {
      assert.equal(a10.columns, 1, 'short unmarked A10 title should occupy one column');
    }
    assert.ok(a10.label);
    assert.ok(!a10.title.startsWith(a10.label));
    await page.locator('button[data-poetry-layout="horizontal"]').click();
    await inspect(page, expected, 'horizontal');
    await page.evaluate(() => localStorage.removeItem('hanpuli.poetryLayout.v1'));
  }
  for (const route of classicalRoutes) {
    const expected = await original(plain, route);
    await page.goto(base + route, {waitUntil:'load'});
    for (const width of [320, 345, 390, 768, 1280]) {
      await page.setViewportSize({width, height:844});
      await inspect(page, expected, 'vertical');
      await page.evaluate(() => {
        for (const name of ['large', 'spacing', 'measure']) document.documentElement.setAttribute('data-reading-' + name, '');
      });
      await inspect(page, expected, 'vertical');
      await page.evaluate(() => {
        for (const name of ['large', 'spacing', 'measure']) document.documentElement.removeAttribute('data-reading-' + name);
      });
      if (width === 320) {
        // Text-only zoom does not change the viewport. Long authored titles
        // still need to remain within the source column at 200% font size.
        await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
        await inspect(page, expected, 'vertical');
        await page.evaluate(() => { document.documentElement.style.removeProperty('font-size'); });
        await inspect(page, expected, 'vertical');
      }
    }
  }
  await page.goto(base + '/zh/poetry/jia-yi/#jia-10', {waitUntil:'load'});
  await page.locator('button[data-poetry-layout="horizontal"]').click();
  assert.equal(new URL(page.url()).searchParams.get('layout'), 'horizontal');
  assert.equal(new URL(page.url()).hash, '#jia-10');
  assert.equal(await page.locator('button[data-poetry-layout="horizontal"]').getAttribute('aria-pressed'), 'true');
  await page.goto(base + '/zh/poetry/yingtianchang-20261008/', {waitUntil:'load'});
  assert.equal(await page.evaluate(() => document.documentElement.dataset.poetryLayout), 'horizontal');
  await page.reload({waitUntil:'load'});
  assert.equal(await page.evaluate(() => document.documentElement.dataset.poetryLayout), 'horizontal');
  await page.goto(base + '/ja/poetry/jia-yi/', {waitUntil:'load'});
  await inspect(page, sources.get('ja'), 'horizontal');
  await page.goto(base + '/zh/poetry/jia-yi/?layout=vertical', {waitUntil:'load'});
  await inspect(page, sources.get('zh'), 'vertical');
  await page.evaluate(() => document.documentElement.setAttribute('data-reading-simple', ''));
  await inspect(page, sources.get('zh'), 'horizontal');
  assert.ok(await page.locator('button[data-poetry-layout="vertical"]').isDisabled());
  await page.evaluate(() => document.documentElement.removeAttribute('data-reading-simple'));
  await inspect(page, sources.get('zh'), 'vertical');

  await page.goto(base + '/zh/poetry/roof-splits/', {waitUntil:'load'});
  assert.equal(await page.locator('.poetry-layout-controls').count(), 0, 'modern authored lines remain horizontal');
  assert.equal(await page.locator('.poetry-stanza').count(), 0);
  assert.equal(await page.evaluate(() => document.documentElement.dataset.poetryLayout), undefined);
  const blocked = await context.newPage();
  await blocked.addInitScript(() => Object.defineProperty(window, 'localStorage', {get() {throw Error('storage unavailable');}}));
  await blocked.goto(base + '/zh/poetry/jia-yi/', {waitUntil:'load'});
  await inspect(blocked, sources.get('zh'), 'vertical');
  await blocked.locator('button[data-poetry-layout="horizontal"]').click();
  await inspect(blocked, sources.get('zh'), 'horizontal');
  await blocked.goto(base + '/ja/poetry/jia-yi/', {waitUntil:'load'});
  await inspect(blocked, sources.get('ja'), 'vertical');
  const cold = await browser.newContext({viewport:{width:390, height:844}});
  const linked = await cold.newPage();
  await linked.goto(base + '/zh/poetry/jia-yi/#jia-10', {waitUntil:'load'});
  await settle(linked);
  const anchor = await linked.locator('#jia-10').boundingBox();
  assert.ok(anchor.y < 844 && anchor.y + anchor.height > 0, `vertical deep link must remain visible: ${JSON.stringify(anchor)}`);
  const coveredReadings = new Set();
  const readingPage = await cold.newPage();
  for (const route of classicalRoutes.map(route => route.replace('/zh/', '/ja/'))) {
    const expected = await original(plain, route);
    await readingPage.goto(base + route, {waitUntil:'load'});
    const disclosures = readingPage.locator('.poetry-kundoku');
    assert.equal(await disclosures.count(), Object.keys(expected.sources).length);
    assert.equal(await readingPage.locator('.poetry-kundoku[open]').count(), 0);
    for (const tid of Object.keys(expected.sources)) {
      const disclosure = readingPage.locator(`[data-poetry-kundoku="${tid}"]`);
      await disclosure.locator('summary').click();
      assert.ok(await disclosure.locator('.body').isVisible());
      assert.equal(await disclosure.locator('.body').textContent(), kundoku.texts[tid].body);
      assert.equal(await disclosure.locator('.kundoku-title').textContent(), kundoku.texts[tid].title.join(' · '));
      coveredReadings.add(tid);
    }
    for (const width of [320, 1280]) {
      await readingPage.setViewportSize({width, height:844});
      await inspect(readingPage, expected, 'vertical');
    }
  }
  assert.deepEqual([...coveredReadings].sort(), Object.keys(kundoku.texts).sort());
  // A work's own overall title (飛烏) is visible above its preface in every
  // locale and layout; only a repeat of a single poem's title may be hidden.
  for (const work of library.works.filter(work => work.title)) {
    for (const locale of Object.keys(work.title)) {
      for (const layout of ['horizontal', 'vertical']) {
        const prefix = locale === 'en' ? '' : '/' + locale;
        await readingPage.goto(`${base}${prefix}/poetry/${work.route}/?layout=${layout}`, {waitUntil:'load'});
        await settle(readingPage);
        const heading = readingPage.locator('.poetry-intro > h1');
        assert.equal(await heading.textContent(), work.title[locale]);
        const box = await heading.boundingBox();
        assert.ok(box && box.width > 20 && box.height > 20, `overall title hidden: ${locale} ${layout} ${JSON.stringify(box)}`);
        assert.ok(await heading.evaluate(h1 => getComputedStyle(h1).clipPath === 'none' && getComputedStyle(h1).position !== 'absolute'), `overall title clipped: ${locale} ${layout}`);
        if (work.preface) {
          const preface = await readingPage.locator('.poetry-work-preface').first().boundingBox();
          assert.ok(preface && preface.y >= box.y + box.height - 1, `overall title must stand above the preface: ${locale} ${layout}`);
        }
      }
    }
  }
  await plain.goto(base + '/ja/poetry/yingtianchang-20261008/', {waitUntil:'load'});
  await plain.locator('.poetry-kundoku > summary').press('Enter');
  assert.ok(await plain.locator('.kundoku .body').isVisible(), 'native disclosure works by keyboard without JavaScript');
  assert.equal(await plain.locator('.kundoku .body').textContent(), kundoku.texts['yingtianchang-20261008-text'].body);
  assert.ok(await plain.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await readingPage.goto(base + '/ja/poetry/roof-splits/', {waitUntil:'load'});
  assert.equal(await readingPage.locator('.poetry-kundoku').count(), 0);
  await readingPage.goto(base + '/ja/poetry/summer-2017/', {waitUntil:'load'});
  assert.equal(await readingPage.locator('.poetry-kundoku').count(), 0);
  const coveredChinese = new Set();
  for (const locale of ['zh', 'zh-hans']) {
    for (const route of classicalRoutes.map(route => route.replace('/zh/', `/${locale}/`))) {
      await readingPage.goto(base + route, {waitUntil:'load'});
      assert.equal(await readingPage.locator('.poetry-reading-aid[open]').count(), 0);
      for (const aid of await readingPage.locator('[data-poetry-paraphrase]').all()) {
        const tid = await aid.getAttribute('data-poetry-paraphrase');
        const notes = readingPage.locator(`[data-poetry-notes="${tid}"]`);
        const edition = readingAids.texts[tid][locale];
        await aid.locator('summary').press('Enter');
        assert.ok(await aid.locator('.reading-aid-body').isVisible());
        assert.equal(await aid.locator('.reading-aid-body').textContent(), edition.body);
        assert.equal(await notes.getAttribute('open'), null, 'paraphrase must not open annotations');
        await notes.locator('summary').press('Space');
        assert.ok(await notes.locator('dl').isVisible());
        assert.deepEqual(await notes.locator('dt').allTextContents(), edition.notes.map(note => note.lemma));
        assert.deepEqual(await notes.locator('.annotation-sources a').evaluateAll(links => links.map(link => link.getAttribute('href'))),
          edition.notes.flatMap(note => note.refs.map(rid => readingAids.references[rid].url)));
        assert.equal(await aid.locator('.reading-aid-body').evaluate(el => getComputedStyle(el).writingMode), 'horizontal-tb');
        assert.equal(await notes.locator('dl').evaluate(el => getComputedStyle(el).writingMode), 'horizontal-tb');
        coveredChinese.add(`${locale}/${tid}`);
      }
      for (const width of [320, 390, 1280]) {
        await readingPage.setViewportSize({width, height:844});
        await settle(readingPage);
        assert.ok(await readingPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${route} ${width}: expanded Chinese aid overflow`);
      }
    }
    await plain.goto(base + `/${locale}/poetry/yingtianchang-20261008/`, {waitUntil:'load'});
    await plain.locator('[data-poetry-paraphrase] > summary').press('Enter');
    assert.ok(await plain.locator('.reading-aid-body').isVisible());
    assert.equal(await plain.locator('[data-poetry-notes]').getAttribute('open'), null);
    await plain.locator('[data-poetry-notes] > summary').press('Space');
    assert.ok(await plain.locator('.poetry-annotations').isVisible(), 'Chinese native disclosures work without JavaScript');
    await plain.locator('[data-poetry-paraphrase] > summary').press('Enter');
    assert.ok(!(await plain.locator('.reading-aid-body').isVisible()));
    assert.ok(await plain.locator('.poetry-annotations').isVisible(), 'closing paraphrase must not close notes');
    for (const modern of ['roof-splits', 'summer-2017']) {
      await plain.goto(base + `/${locale}/poetry/${modern}/`, {waitUntil:'load'});
      assert.equal(await plain.locator('.poetry-reading-aid').count(), 0);
    }
  }
  assert.equal(coveredChinese.size, Object.keys(readingAids.texts).length * 2);
  await cold.close();
  // The notes of a Chinese poem take the column a translation has in the other languages, so the poem keeps one place;
  // on a narrower page the poem and its notes share the centred column.
  const desk = await browser.newPage({viewport:{width:1440, height:900}});
  const places = async route => {
    await desk.goto(base + route, {waitUntil:'load'});
    await settle(desk);
    return desk.evaluate(() => [...document.querySelectorAll('.reader-poem')].map(article => {
      const box = selector => { const b = article.querySelector(selector)?.getBoundingClientRect(); return b && {left:b.left, right:b.right, top:b.top}; };
      return {id:article.id, poem:box('.source .poetry-composition'), source:box('.source'), notes:box(':scope > .poetry-reading-aids')};
    }));
  };
  const english = await places('/poetry/geshanyin/');
  for (const [i, {id, poem, source, notes}] of (await places('/zh/poetry/geshanyin/')).entries()) {
    assert.ok(Math.abs(poem.left - english[i].poem.left) <= 1, `${id}: the poem moves when the language changes`);
    assert.ok(notes.left >= source.right && Math.abs(notes.top - source.top) <= 1, `${id}: the notes are not beside the poem`);
  }
  await desk.setViewportSize({width:820, height:900});
  for (const {id, source, notes} of await places('/zh/poetry/geshanyin/')) {
    assert.ok(Math.abs(source.left + source.right - notes.left - notes.right) <= 2, `${id}: the poem and its notes are not on one axis`);
  }
  await desk.close();
  assert.deepEqual(errors, []);
  console.log(`poetrylayoutcheck: ${engineName}, ${layouts} layouts; ${classicalRoutes.length} classical routes; seven locales; 320–1280 px; ${coveredReadings.size} kundoku readings and ${coveredChinese.size} Chinese readings/annotations; independent native keyboard disclosures without JavaScript; authored lines, titles, labels, translations, preference memory, simple reading and blocked storage OK`);
} finally { await browser?.close(); await new Promise(resolve => server.close(resolve)); }
