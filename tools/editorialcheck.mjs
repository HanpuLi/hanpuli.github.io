#!/usr/bin/env node
// Browser geometry alone cannot catch a punctuation mark or two words stranded on a line.
import { spawn } from 'node:child_process';
import { setTimeout as sleep } from 'node:timers/promises';
import { chromium } from '@playwright/test';

const port = 19000 + (process.pid % 10000);
const base = `http://127.0.0.1:${port}`;
const server = spawn('python3', ['-m', 'http.server', String(port), '--bind', '127.0.0.1'], { stdio: 'ignore' });
const failures = [];
let browser;

async function open(page, path, width) {
  await page.setViewportSize({ width, height: 900 });
  await page.goto(base + path, { waitUntil: 'load' });
  await page.evaluate(async () => {
    // content-visibility:auto intentionally defers distant sections. Make their
    // actual type measurable without depending on screenshot scroll timing.
    document.querySelectorAll('section').forEach((section) => { section.style.contentVisibility = 'visible'; });
    await document.fonts.ready;
  });
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

async function lines(page, selector) {
  return page.locator(selector).last().evaluate((element) => {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const result = [];
    let node;
    let previousY = null;
    while ((node = walker.nextNode())) {
      for (let index = 0; index < node.textContent.length; index += 1) {
        const range = document.createRange();
        range.setStart(node, index);
        range.setEnd(node, index + 1);
        const rect = range.getBoundingClientRect();
        if (!rect.width) continue;
        if (previousY === null || Math.abs(rect.y - previousY) > 2) {
          result.push('');
          previousY = rect.y;
        }
        result[result.length - 1] += node.textContent[index];
      }
    }
    return result.map((line) => line.replaceAll('\u200b', '').trim());
  });
}

async function platformFonts(page, selector) {
  const client = await page.context().newCDPSession(page);
  await client.send('DOM.enable');
  await client.send('CSS.enable');
  const { root } = await client.send('DOM.getDocument');
  const { nodeId } = await client.send('DOM.querySelector', { nodeId: root.nodeId, selector });
  if (!nodeId) {
    await client.detach();
    return [];
  }
  const { fonts } = await client.send('CSS.getPlatformFontsForNode', { nodeId });
  await client.detach();
  return fonts;
}

async function waitForAnchor(page, id) {
  // The header is not sticky: a section should land at its own scroll margin,
  // with its heading inside the viewport.
  try {
    await page.waitForFunction((targetId) => {
      const target = document.getElementById(targetId);
      if (!target) return false;
      const margin = parseFloat(getComputedStyle(target).scrollMarginTop) || 0;
      const title = target.querySelector('h2');
      return Math.abs(target.getBoundingClientRect().top - margin) < 2 &&
        title && title.getBoundingClientRect().top >= 0 &&
        title.getBoundingClientRect().bottom <= innerHeight;
    }, id, { timeout: 1800 });
  } catch {
    // Return geometry below so one bad destination is reported with context.
  }
  return page.locator(`#${id}`).evaluate((target) => {
    const margin = parseFloat(getComputedStyle(target).scrollMarginTop) || 0;
    const rect = target.getBoundingClientRect();
    return { top: rect.top, margin, delta: rect.top - margin };
  });
}

try {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try { if ((await fetch(base)).ok) break; } catch { /* server starting */ }
    await sleep(100);
  }
  browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();

  for (const width of [320, 390, 520, 1024]) {
    await open(page, '/', width);
    const note = await lines(page, '#photo .z-desc');
    if (note.at(-1) === 'a take.') failures.push(`EN photo note @ ${width}: orphaned “a take.”`);
    if (!note.some((line) => line.includes('instant film')) ||
        note.some((line) => line.endsWith('35') || line.startsWith('mm '))) {
      failures.push(`EN photo note @ ${width}: split media phrase or 35 mm unit: ${note.join(' | ')}`);
    }
  }

  for (const [path, phrases] of [
    ['/zh/', ['35 mm', '即影即有']],
    ['/zh-hans/', ['35 mm', '拍立得']],
    ['/ja/', ['35 mmフィルム', 'インスタントフィルム']],
    ['/de/', ['35-mm-Film', 'Sofortbildfilm']],
    ['/fr/', ['35 mm', 'film instantané']],
    ['/ru/', ['35 мм', 'моментальная плёнка']],
  ]) {
    for (const width of [320, 390]) {
      await open(page, path, width);
      const note = await lines(page, '#photo .z-desc');
      for (const phrase of phrases) {
        if (!note.some((line) => line.includes(phrase))) {
          failures.push(`${path} photo note @ ${width}: protected “${phrase}” is broken: ${note.join(' | ')}`);
        }
      }
    }
  }

  await open(page, '/fr/', 520);
  const place = await lines(page, '.z-name .z-g > p:last-child');
  if (place.length !== 1) {
    failures.push(`FR location line @ 520: ${place.join(' | ')}`);
  }

  for (const width of [320, 390]) {
    await open(page, '/ja/', width);
    const heading = await lines(page, '.z-feature .z-tt');
    const headingLeading = await page.locator('.z-feature .z-tt').evaluate((element) => {
      const style = getComputedStyle(element);
      return parseFloat(style.lineHeight) / parseFloat(style.fontSize);
    });
    if (!heading.some((line) => line.includes('バーチャルプロダクション')) ||
        !heading.some((line) => line.includes('フットプリント')) || headingLeading < 1.12) {
      failures.push(`JA research heading @ ${width}: ${heading.join(' | ')}; leading=${headingLeading}`);
    }
  }

  await open(page, '/fr/poetry/jia-yi/', 320);
  const ciTitle = await lines(page, '#jia-2 .translation h2');
  if (ciTitle.some((line) => /^[;:!?]/u.test(line))) {
    failures.push(`FR A2 title @ 320: ${ciTitle.join(' | ')}`);
  }

  for (const width of [768, 1440, 1728]) {
    await open(page, '/contexts.html', width);
    const contextTitle = await lines(page, '#public-records h2');
    if ((width >= 1440 && contextTitle.length > 2) ||
        contextTitle.some((line) => line.endsWith('first-'))) {
      failures.push(`EN contexts heading @ ${width}: ${contextTitle.join(' | ')}`);
    }
  }

  const photoPage = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await photoPage.goto(base + '/', { waitUntil: 'load' });
  await photoPage.locator('.z-nav a[href="#photo"]').click();
  const firstPhoto = await waitForAnchor(photoPage, 'photo');
  await photoPage.keyboard.press('Home');
  await photoPage.waitForFunction(() => window.scrollY < 2);
  await photoPage.locator('.z-nav a[href="#photo"]').click();
  const secondPhoto = await waitForAnchor(photoPage, 'photo');
  if (Math.abs(firstPhoto.top - secondPhoto.top) > 2 || Math.abs(firstPhoto.delta) > 2 || Math.abs(secondPhoto.delta) > 2) {
    failures.push(`EN #photo repeat click: first=${JSON.stringify(firstPhoto)}, second=${JSON.stringify(secondPhoto)}`);
  }
  await photoPage.close();

  for (const width of [768, 1024, 1440, 1728]) {
    const navPage = await browser.newPage({ viewport: { width, height: 900 } });
    await navPage.goto(base + '/', { waitUntil: 'load' });
    for (const [id, headingId] of [['writing', 'writing-heading'], ['ci', 'ci-heading'], ['work', 'work-heading'], ['photo', 'photo-heading']]) {
      await navPage.locator(`.z-nav a[href="#${id}"]`).click();
      const anchor = await waitForAnchor(navPage, id);
      const visible = await navPage.locator(`#${headingId}`).evaluate((heading) => {
        const title = heading.getBoundingClientRect();
        return title.top >= 0 && title.bottom <= innerHeight;
      });
      if (!visible || Math.abs(anchor.delta) > 2) {
        failures.push(`EN #${id} @ ${width}: heading is obscured, outside the viewport or misplaced: ${JSON.stringify({ anchor, visible })}`);
      }
    }
    await navPage.close();
  }

  await open(page, '/ru/', 520);
  const navHeight = await page.locator('.z-nav').evaluate((nav) => nav.getBoundingClientRect().height);
  if (navHeight > 120) failures.push(`RU nav @ 520: ${navHeight}px high`);
  const ruNameFonts = await platformFonts(page, '.z-brand .z-big');
  if (!ruNameFonts.some((font) => font.familyName.startsWith('Hanpu Chinese') && font.glyphCount >= 3)) {
    failures.push(`RU Chinese name: ${ruNameFonts.map((font) => `${font.familyName} (${font.glyphCount})`).join(', ')}`);
  }

  await open(page, '/ja/', 520);
  const jaNameFonts = await platformFonts(page, '.z-brand .z-big');
  const jaCopyFonts = await platformFonts(page, '.z-hero .z-s2 p');
  if (!jaNameFonts.some((font) => font.familyName.startsWith('Hanpu Chinese') && font.glyphCount >= 3)) {
    failures.push(`JA Chinese name: ${jaNameFonts.map((font) => font.familyName).join(', ')}`);
  }
  if (!jaCopyFonts.some((font) => font.familyName.startsWith('Shippori')) ||
      jaCopyFonts.some((font) => font.familyName.startsWith('Hanpu Chinese'))) {
    failures.push(`JA copy lost its Japanese face: ${jaCopyFonts.map((font) => font.familyName).join(', ')}`);
  }

  // Test the preference in a clean context and inspect the fonts Chromium
  // actually painted, not only the checkbox or data attribute.
  const cleanContext = await browser.newContext({ viewport: { width: 390, height: 900 } });
  const sansPage = await cleanContext.newPage();
  await sansPage.goto(base + '/zh-hans/', { waitUntil: 'load' });
  await sansPage.evaluate(() => document.fonts.ready);
  const serifFonts = await platformFonts(sansPage, '.z-hero .z-s2 p');
  await sansPage.locator('.reading-tools summary').click();
  await sansPage.locator('[data-reading-pref="sans"]').check();
  await sansPage.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const sansFonts = await platformFonts(sansPage, '.z-hero .z-s2 p');
  const sansStack = await sansPage.locator('.z-hero .z-s2 p').evaluate((element) => getComputedStyle(element).fontFamily);
  if (sansStack !== 'var(--readable-sans)' && !sansStack.includes('system-ui')) {
    failures.push(`ZH-Hans sans preference: unexpected computed stack ${sansStack}`);
  }
  if (!serifFonts.some((font) => font.familyName.startsWith('Hanpu Chinese')) ||
      !sansFonts.length || sansFonts.some((font) => font.familyName.startsWith('Hanpu Chinese'))) {
    failures.push(`ZH-Hans sans preference did not replace painted serif fonts: before=${serifFonts.map((font) => font.familyName).join(', ')}, after=${sansFonts.map((font) => font.familyName).join(', ')}`);
  }
  await sansPage.goto(base + '/ru/', { waitUntil: 'load' });
  await sansPage.evaluate(() => document.fonts.ready);
  await sansPage.locator('.reading-tools summary').click();
  await sansPage.locator('[data-reading-pref="sans"]').check();
  await sansPage.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const ruSansFonts = await platformFonts(sansPage, '.z-brand .z-big');
  if (!ruSansFonts.length || ruSansFonts.some((font) => font.familyName.startsWith('Hanpu Chinese'))) {
    failures.push(`RU Chinese name remained in the Chinese serif under sans preference: ${ruSansFonts.map((font) => font.familyName).join(', ')}`);
  }
  await cleanContext.close();

  for (const [path, locale] of [['/', 'EN'], ['/zh/', 'ZH-Hant'], ['/zh-hans/', 'ZH-Hans'], ['/ja/', 'JA'], ['/de/', 'DE'], ['/fr/', 'FR'], ['/ru/', 'RU']]) {
    await open(page, path, 1440);
    const home = await page.evaluate(() => ({
      nested: !!document.querySelector('#work #poetry-voucher'),
      nav: document.querySelector('.z-nav a[href="#work"] .z-big')?.textContent.trim(),
      head: document.querySelector('#work .z-head .z-big')?.textContent.trim(),
    }));
    await page.goto(base + (path === '/' ? '/poetry-voucher/' : `${path}poetry-voucher/`), { waitUntil: 'load' });
    const back = await page.locator('.pv-context a').getAttribute('href');
    if (!home.nested || !home.nav || home.nav !== home.head || !back?.endsWith('#work')) {
      failures.push(`${locale} Work section identity mismatch: ${JSON.stringify({ home, back })}`);
    }
  }

  for (const width of [390, 1440]) {
    await open(page, '/', width);
    const baselines = await page.evaluate(() => {
      // The genre note and the voucher title start on the same cap line.
      const note = document.querySelector('#poetry-voucher > .z-mg').getBoundingClientRect();
      const title = document.querySelector('#poetry-voucher .z-tt').getBoundingClientRect();
      return { noteTop: note.top, titleTop: title.top, narrow: innerWidth < 900 };
    });
    if (!baselines.narrow && Math.abs(baselines.noteTop - baselines.titleTop) > 1) {
      failures.push(`Voucher note/title first-line alignment @ ${width}: ${JSON.stringify(baselines)}`);
    }
    await page.goto(base + '/poetry-voucher/', { waitUntil: 'load' });
    const italicCorrection = await page.locator('.pv-heading h1 em').evaluate((element) => ({
      offset: getComputedStyle(element).insetInlineStart,
      size: parseFloat(getComputedStyle(element).fontSize),
    }));
    if (Math.abs(parseFloat(italicCorrection.offset) / italicCorrection.size + .137) > .002) {
      failures.push(`Voucher italic optical correction @ ${width}: ${JSON.stringify(italicCorrection)}`);
    }
  }

  await open(page, '/', 1440);
  const languageGeometry = await page.evaluate(() => {
    const current = document.querySelector('.z-langs .current');
    const adjacent = document.querySelector('.z-langs a[lang="de"]');
    const currentLabel = current.querySelector('.language-short').getBoundingClientRect();
    const adjacentLabel = adjacent.querySelector('.language-short').getBoundingClientRect();
    return {
      currentTop: currentLabel.top,
      adjacentTop: adjacentLabel.top,
      currentHeight: current.getBoundingClientRect().height,
      adjacentHeight: adjacent.getBoundingClientRect().height,
      currentUnderline: current.getBoundingClientRect().bottom,
    };
  });
  if (Math.abs(languageGeometry.currentTop - languageGeometry.adjacentTop) > .25 ||
      Math.abs(languageGeometry.currentHeight - languageGeometry.adjacentHeight) > .25) {
    failures.push(`Selected language shifts navigation geometry: ${JSON.stringify(languageGeometry)}`);
  }
  await open(page, '/zh-hans/', 1440);
  const hansGlyph = await page.locator('.z-langs [lang="zh-Hans"] .language-short').evaluate((element) => ({
    top: getComputedStyle(element).top,
    linkHeight: element.closest('a, .current').getBoundingClientRect().height,
  }));
  if (hansGlyph.top !== '-1px' || hansGlyph.linkHeight < 44) {
    failures.push(`ZH-Hans language glyph/click target: ${JSON.stringify(hansGlyph)}`);
  }

  const ciContext = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const ciPage = await ciContext.newPage();
  await ciPage.goto(base + '/', { waitUntil: 'load' });
  // The large Latin "Ci" heading and its optical correction are gone: 詞 carries the section.
  await ciPage.locator('.reading-tools summary').click();
  await ciPage.locator('[data-reading-pref="sans"]').check();
  await ciPage.goto(base + '/poetry-voucher/', { waitUntil: 'load' });
  const overviewSansCorrection = await ciPage.locator('.pv-heading h1 em').evaluate((element) => getComputedStyle(element).insetInlineStart);
  await ciPage.goto(base + '/poetry-voucher/shop.html?lang=en', { waitUntil: 'load' });
  const shopSansCorrection = await ciPage.locator('.shop-title-italic').evaluate((element) => new DOMMatrixReadOnly(getComputedStyle(element).transform).m41);
  if (parseFloat(overviewSansCorrection) !== 0 || shopSansCorrection !== 0) {
    failures.push(`Voucher optical correction should switch off in sans mode: overview=${overviewSansCorrection}, shop=${shopSansCorrection}px`);
  }
  await ciContext.close();

  await open(page, '/poetry-voucher/shop.html?lang=en', 1440);
  const shopItalicCorrection = await page.locator('.shop-title-italic').evaluate((element) => ({
    transformX: new DOMMatrixReadOnly(getComputedStyle(element).transform).m41,
    size: parseFloat(getComputedStyle(element).fontSize),
  }));
  if (Math.abs(shopItalicCorrection.transformX / shopItalicCorrection.size + .137) > .002) {
    failures.push(`Shop Voucher italic optical correction: ${JSON.stringify(shopItalicCorrection)}`);
  }

  for (const path of ['/poetry-voucher/', '/poetry-voucher/shop.html?lang=en']) {
    await open(page, path, 1440);
    for (const selector of ['.pv-cta', '.pv-text-link', '.shop-enter']) {
      const link = page.locator(selector).first();
      if (await link.count()) {
        const decoration = await link.evaluate((element) => getComputedStyle(element).textDecorationLine);
        if (decoration.includes('underline')) failures.push(`${path} ${selector}: duplicated text underline (${decoration})`);
      }
    }
  }

  for (const path of ['/', '/poetry/', '/poetry-voucher/', '/poetry-voucher/shop.html?lang=en', '/poetry-voucher/make.html?lang=en']) {
    for (const width of [320, 390]) {
      await open(page, path, width);
      const tools = await page.locator('.reading-tools').evaluate((element) => ({
        position: getComputedStyle(element).position,
        height: element.querySelector('summary').getBoundingClientRect().height,
        insideHeader: Boolean(element.closest('header')),
      }));
      if (tools.position !== 'relative' || tools.height < 44 || !tools.insideHeader) {
        failures.push(`${path} @ ${width}: reading control position=${tools.position}, target=${tools.height}px`);
      }
      await page.locator('.reading-tools summary').click();
      const expanded = await page.locator('.reading-tools').evaluate((element) => ({
        panel: element.querySelector('.reading-panel').getBoundingClientRect().toJSON(),
        header: element.closest('header').getBoundingClientRect().toJSON(),
        paddingLeft: parseFloat(getComputedStyle(element.closest('header')).paddingLeft),
        paddingRight: parseFloat(getComputedStyle(element.closest('header')).paddingRight),
        overflow: document.documentElement.scrollWidth > innerWidth + 1,
      }));
      if (expanded.panel.bottom > expanded.header.bottom + 1 ||
          expanded.panel.left < expanded.header.left + expanded.paddingLeft - 1 ||
          expanded.panel.right > expanded.header.right - expanded.paddingRight + 1 || expanded.overflow) {
        failures.push(`${path} @ ${width}: expanded reading panel leaves the header content width or causes overflow: ${JSON.stringify(expanded)}`);
      }
    }
  }

  for (const path of ['/', '/poetry/', '/poetry-voucher/']) {
    await open(page, path, 1440);
    const alignment = await page.locator('.reading-tools summary').evaluate((summary) => {
      const header = summary.closest('header');
      const style = getComputedStyle(header);
      const edge = header.getBoundingClientRect().right - parseFloat(style.paddingRight) - parseFloat(style.borderRightWidth);
      return { right: summary.getBoundingClientRect().right, edge };
    });
    if (Math.abs(alignment.right - alignment.edge) > 1) {
      failures.push(`${path} @ 1440: reading control is detached from header alignment: ${JSON.stringify(alignment)}`);
    }
  }
  await page.close();
} finally {
  if (browser) await browser.close();
  server.kill('SIGTERM');
}

if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
console.log('editorialcheck: click navigation, line breaks, locale numbering, painted fonts, typography alignment and reading-control flow passed');
