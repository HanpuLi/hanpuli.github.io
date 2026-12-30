#!/usr/bin/env node
// Text that is present, contrasty and inside the page can still be unreadable: a heading
// squeezed into a column of no width, a photograph a third shorter than its neighbour, a
// table whose last column is cut by its own frame. These are measured here, in Chromium,
// on every language edition.
//
// 退出码(两字段约定):0 = 全部规则成立;1 = 意外错误(浏览器或本地服务起不来);3 = 有规则不成立(逐条列在 stderr);4 = 五分钟内没跑完。
// 失败时 stderr 打一行 layoutcheck: ok=0 code=<n> reason=<标识>。
import {gzipSync} from 'node:zlib';
import {setTimeout as sleep} from 'node:timers/promises';
import {chromium, webkit} from '@playwright/test';
import {ownServer} from './own-server.mjs';

const PORT = Number(process.env.PORT || (28000 + (process.pid % 10000)));
const BASE = `http://127.0.0.1:${PORT}`;
const LOCALES = ['', 'zh/', 'zh-hans/', 'ja/', 'de/', 'fr/', 'ru/'];
const PAGES = ['', 'about.html', 'contexts.html', 'photographs.html', 'poetry/', 'poetry/chronology/', 'poetry/jia-yi/',
  'poetry/feiwu-20261206/', 'poetry/zhegutian-20261017/', 'poetry/roof-splits/', 'poetry/summer-2017/', 'poetry-voucher/',
  'writing/first-love/', 'writing/final-e-history/', 'writing/hogg-auteur/', 'writing/trainspotting/', '404.html'];
const WIDTHS = [1728, 1440, 1280, 1100, 1024, 960, 900, 820, 390];
const NAME_GAP = 14, BESIDE_NAME = 9; // the second with a reading option
const SHOP_FONT_KB = 110, SHOP_SHIFT = 0.02;
const SCROLLBAR = 17; // the widest classic scrollbar; Linux keeps 15 px for one here, macOS nothing
const FIRST_LOVE_KB = 200;
const FOLD = 664; // what Safari shows of an iPhone's 844 before the reader scrolls
const TARGET = 24; // the least side of something to press
const READING = [['the dyslexia typeface', ['dyslexia']], ['the sans typeface, larger and looser', ['sans', 'large', 'spacing']],
  ['every option', ['dyslexia', 'large', 'spacing', 'measure', 'simple', 'motion', 'contrast']]];
const VOUCHER_SCREENS = locale => (/^(ja|de|fr|ru)/.test(locale) ? 12 : 11); // the same sentences run longer there
const HOME_FONT_KB = locale => (/^(zh|ja)/.test(locale) ? 130 : 100); // a Chinese or Japanese home page sets some 550 characters of its own

const failures = new Map();
const fail = (rule, message) => failures.set(rule, [...(failures.get(rule) || []), message]);
const twoFrames = page => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
const settled = async page => { await twoFrames(page); await page.evaluate(() => document.fonts.ready); await twoFrames(page); };

const server = await ownServer(PORT);
let browser, measured = 0, tightest = {spare: Infinity};
setTimeout(() => { console.error('layoutcheck: ok=0 code=4 reason=timeout'); server.kill('SIGTERM'); process.exit(4); }, 300_000).unref();
process.on('uncaughtExceptionMonitor', () => console.error('layoutcheck: ok=0 code=1 reason=unexpected'));
try {
  browser = await chromium.launch();

  // One text column, one navigation row, one heading style.
  const queue = LOCALES.flatMap(locale => PAGES.map(name => '/' + locale + name));
  await Promise.all(Array.from({length: 4}, async () => {
    const page = await (await browser.newContext({viewport: {width: 1440, height: 900}, reducedMotion: 'reduce'})).newPage();
    await page.route(/\.(?:webp|jpe?g|png)(?:\?|$)/, route => route.abort());
    await page.route(/workers\.dev/, route => route.abort());
    while (queue.length) {
      const path = queue.shift();
      await page.goto(BASE + path, {waitUntil: 'load'});
      await page.evaluate(() => document.fonts.ready);
      for (const width of WIDTHS) {
        await page.setViewportSize({width, height: 900});
        await twoFrames(page);
        measured += 1;
        const seen = await page.evaluate(() => {
          const collapsed = [];
          for (const el of document.querySelectorAll('main :is(h1,h2,h3,h4,p,li,dt,dd,figcaption,td,th,blockquote), header a, footer a, footer p')) {
            if (el.closest('.visually-hidden, details:not([open]), [hidden], template')) continue;
            const style = getComputedStyle(el);
            if (style.display === 'none' || style.display === 'inline' || style.visibility === 'hidden' || style.position === 'absolute' || style.writingMode.startsWith('vertical')) continue;
            const words = el.textContent.trim();
            const box = el.getBoundingClientRect(), size = parseFloat(style.fontSize);
            const line = parseFloat(style.lineHeight) || size * 1.2;
            if (words.length > 5 && box.width < size * 3 && box.height > line * 6) collapsed.push(`${el.tagName.toLowerCase()} "${words.slice(0, 24)}" ${Math.round(box.width)}x${Math.round(box.height)}`);
          }
          const ink = el => { const range = document.createRange(); range.selectNodeContents(el); return range.getBoundingClientRect(); };
          const label = document.querySelector('.z-bar .z-brand .z-label'), items = [...document.querySelectorAll('.z-bar .z-nav > *')];
          let nav = null;
          if (items.length) {
            const tops = items.map(item => Math.round(item.getBoundingClientRect().top));
            const glyphs = ink(document.querySelector('.z-bar .z-brand .z-big'));
            const shown = label && label.getBoundingClientRect().width > 1 && getComputedStyle(label).visibility !== 'hidden' && getComputedStyle(label.parentElement).position !== 'absolute';
            const bar = document.querySelector('.z-bar .z-nav').getBoundingClientRect();
            nav = {rows: new Set(tops).size, spare: Math.round(bar.right - items.at(-1).getBoundingClientRect().right), shown, gap: ink(items[0]).left - (shown ? ink(label).right : glyphs.right)};
          }
          const about = document.body.classList.contains('about-page') ? [...document.querySelectorAll('main .z-asec')].map(section => {
            const heading = section.querySelector('h2'), copy = section.querySelector('.z-abody'), h = getComputedStyle(heading), c = getComputedStyle(copy);
            return {id: section.id, look: [Math.round(heading.getBoundingClientRect().left), h.fontSize, h.lineHeight, h.letterSpacing, Math.round(copy.getBoundingClientRect().left), Math.round(copy.getBoundingClientRect().width), c.fontSize, c.lineHeight].join(' / ')};
          }) : [];
          const languages = [...document.querySelectorAll(':is(.z-langs, .page-languages) a')].map(link => link.getBoundingClientRect());
          const press = languages.length ? Math.min(...languages.map(box => Math.min(box.width, box.height))) : Infinity;
          let poem = null;
          if (document.body.matches('.poetry-reader, .summer-poem-page')) {
            const here = document.querySelector('.z-nav .is-current')?.getBoundingClientRect();
            poem = {here: Boolean(here && here.left >= 0 && here.right <= innerWidth), title: Math.round(document.querySelector('main h1').getBoundingClientRect().top)};
          }
          return {collapsed, nav, about, press, poem};
        });
        if (seen.press < TARGET) fail('a language is easy to press', `${path} @ ${width}: ${seen.press.toFixed(1)}px`);
        if (seen.poem && width < 600) {
          if (seen.nav.rows > 1) fail('a poem page keeps its navigation to one line on a phone', `${path} @ ${width}: ${seen.nav.rows} rows`);
          else if (!seen.poem.here) fail('a poem page shows where it is in the navigation', `${path} @ ${width}`);
          if (seen.poem.title > 300) fail('a poem page reaches its title early on a phone', `${path} @ ${width}: ${seen.poem.title}px down`);
        }
        for (const item of seen.collapsed) fail('no text column narrower than three characters', `${path} @ ${width}: ${item}`);
        if (seen.nav && width >= 900) {
          if (seen.nav.rows > 1) fail('the navigation keeps one row', `${path} @ ${width}: ${seen.nav.rows} rows`);
          else if (seen.nav.spare < SCROLLBAR) fail('the navigation keeps one row', `${path} @ ${width}: ${seen.nav.spare}px to spare, a scrollbar takes ${SCROLLBAR}`);
          if (seen.nav.rows === 1 && seen.nav.spare < tightest.spare) tightest = {spare: seen.nav.spare, at: `${path} @ ${width}`};
          if (seen.nav.rows === 1 && seen.nav.gap < NAME_GAP) fail('the name stands clear of the navigation', `${path} @ ${width}: ${seen.nav.gap.toFixed(1)}px${seen.nav.shown ? '' : ' (romanised name hidden)'}`);
        }
        const looks = new Set(seen.about.map(item => item.look));
        if (looks.size > 1) fail('the About sections share one heading style', `${path} @ ${width}: ${[...looks].join('  ≠  ')}`);
      }
    }
    await page.context().close();
  }));

  // Photographs: one height per row, held before the images arrive.
  for (const path of ['/photographs.html', '/zh/photographs.html', '/', '/zh/']) {
    const rows = page => page.evaluate(() => [...document.querySelectorAll('.z-dark .z-prow')].map(row => [...row.querySelectorAll('img')].map(img => img.getBoundingClientRect().height)));
    for (const width of [1728, 1440, 1024, 700]) {
      const heights = [];
      for (const blocked of [true, false]) {
        const page = await (await browser.newContext({viewport: {width, height: 900}, reducedMotion: 'reduce'})).newPage();
        await page.route(/workers\.dev/, route => route.abort());
        if (blocked) await page.route(/\.(?:webp|jpe?g|png)(?:\?|$)/, () => { /* never answered: the row as it stands while loading */ });
        await page.goto(BASE + path, {waitUntil: blocked ? 'domcontentloaded' : 'load'});
        if (!blocked) await page.evaluate(async () => {
          const images = [...document.querySelectorAll('.z-dark img')];
          images.forEach(img => { img.loading = 'eager'; });
          await Promise.all(images.map(img => img.decode().catch(() => {})));
        });
        await twoFrames(page);
        heights.push(await rows(page));
        await page.context().close();
      }
      heights[1].forEach((row, i) => {
        const spread = Math.max(...row) - Math.min(...row);
        if (spread > 1) fail('photographs in a row share one height', `${path} @ ${width} row ${i + 1}: ${row.map(h => h.toFixed(1)).join(' / ')}`);
        const before = Math.max(...heights[0][i]), after = Math.max(...row);
        if (Math.abs(before - after) > 1) fail('a photograph row keeps its height while loading', `${path} @ ${width} row ${i + 1}: ${before.toFixed(1)} → ${after.toFixed(1)}`);
      });
    }
  }

  // The reading options change the typeface and its size. No page grows wider than the phone it is read on, and
  // the three texts beside the name on the home page make room for one another.
  const choose = async (page, options) => {
    await page.evaluate(([every, chosen]) => { for (const name of every) document.documentElement.toggleAttribute('data-reading-' + name, chosen.includes(name)); },
      [[...new Set(READING.flatMap(([, names]) => names))], options]);
    await settled(page);
  };
  await Promise.all(LOCALES.map(async locale => {
    const page = await (await browser.newContext({viewport: {width: 1280, height: 844}, reducedMotion: 'reduce'})).newPage();
    await page.route(/workers\.dev/, route => route.abort());
    await page.goto(`${BASE}/${locale}`, {waitUntil: 'load'});
    for (const [label, options] of [['no option', []], ['larger text', ['large']], ...READING]) {
      await choose(page, options);
      for (const width of [900, 1024, 1280, 1440]) {
        await page.setViewportSize({width, height: 844});
        await twoFrames(page);
        const room = await page.evaluate(() => {
          const texts = ['.z-s1', '.z-s2', '.z-s3'].map(name => {
            const words = document.createRange();
            words.selectNodeContents(document.querySelector('.z-hero ' + name));
            const lines = [...words.getClientRects()].filter(box => box.width && box.height);
            return [Math.min(...lines.map(box => box.top)), Math.max(...lines.map(box => box.bottom))];
          });
          return Math.round(Math.min(texts[1][0] - texts[0][1], texts[2][0] - texts[1][1]));
        });
        if (room < 0) fail('the texts beside the name keep apart', `/${locale} @ ${width} with ${label}: ${-room}px over one another`);
      }
    }
    await page.route(/\.(?:webp|jpe?g|png)(?:\?|$)/, route => route.abort());
    for (const path of PAGES.map(name => `/${locale}${name}`)) {
      await page.goto(BASE + path, {waitUntil: 'load'});
      for (const [label, options] of READING) {
        await choose(page, options);
        for (const width of [320, 390, 430, 440, 480, 520]) {
          await page.setViewportSize({width, height: 844});
          await twoFrames(page);
          const wide = await page.evaluate(() => {
            const over = document.documentElement.scrollWidth - innerWidth;
            if (over <= 0) return null;
            const out = [...document.querySelectorAll('body *')].find(el => el.getBoundingClientRect().right > innerWidth + 0.5 && !el.closest('.visually-hidden'));
            return `${over}px, ${out ? `${out.tagName.toLowerCase()}.${out.className} "${out.textContent.trim().slice(0, 24)}"` : ''}`;
          });
          if (wide) fail('a reading option keeps the page inside a phone', `${path} @ ${width} with ${label}: ${wide}`);
        }
      }
    }
    await page.context().close();
  }));

  // With a reading option the name and the first place in the navigation are both wider, and still stand apart.
  await Promise.all(LOCALES.map(async locale => {
    const page = await (await browser.newContext({viewport: {width: 900, height: 700}, reducedMotion: 'reduce'})).newPage();
    await page.route(/\.(?:webp|jpe?g|png)(?:\?|$)|workers\.dev/, route => route.abort());
    await page.goto(`${BASE}/${locale}about.html`, {waitUntil: 'load'});
    for (const [label, options] of [...READING, ['larger and looser text', ['large', 'spacing']]]) {
      await choose(page, options);
      for (let width = 900; width <= 1300; width += 50) {
        await page.setViewportSize({width, height: 700});
        await twoFrames(page);
        const gap = await page.evaluate(() => {
          const lines = el => { const words = document.createRange(); words.selectNodeContents(el); return [...words.getClientRects()].filter(box => box.width > 1); };
          const place = lines(document.querySelector('.z-bar .z-nav .z-big'))[0];
          const beside = lines(document.querySelector('.z-bar .z-brand')).filter(box => Math.min(box.bottom, place.bottom) - Math.max(box.top, place.top) > 2);
          return beside.length ? place.left - Math.max(...beside.map(box => box.right)) : Infinity;
        });
        if (gap < BESIDE_NAME) fail('the name stands clear of the navigation', `/${locale}about.html @ ${width} with ${label}: ${gap.toFixed(1)}px`);
      }
    }
    await page.context().close();
  }));

  // The home page: its first sentence is on a phone's first screen, with four more lines beside the
  // name as well; what opens something is underlined; the voucher takes one laptop screen, and its
  // receipt is cut in the blank paper under CUT HERE. The project page keeps each price on one line.
  await Promise.all(LOCALES.map(async locale => {
    const page = await (await browser.newContext({viewport: {width: 390, height: FOLD}, reducedMotion: 'reduce'})).newPage();
    await page.route(/workers\.dev/, route => route.abort());
    await page.goto(`${BASE}/${locale}`, {waitUntil: 'load'});
    await page.evaluate(() => document.fonts.ready);
    for (const more of [0, 4]) {
      const bottom = await page.evaluate(count => {
        const place = [...document.querySelectorAll('.z-name .z-g')].at(-1);
        for (let i = 0; i < count; i += 1) place.prepend(Object.assign(document.createElement('p'), {textContent: 'One more line'}));
        const words = document.createRange();
        words.selectNodeContents(document.querySelector('.z-hero .z-lede'));
        return words.getClientRects()[0].bottom + scrollY;
      }, more);
      if (bottom > FOLD) fail('the first sentence is on the first screen of a phone', `/${locale}${more ? ` with ${more} more lines` : ''}: ends ${Math.round(bottom)}px down`);
    }
    await page.reload({waitUntil: 'load'});
    for (const width of [1728, 1440, 1280, 1100, 1000, 900, 600, 430, 390, 360, 320]) {
      await page.setViewportSize({width, height: FOLD});
      await settled(page);
      const line = await page.evaluate(() => {
        const texts = document.createTreeWalker(document.querySelector('.z-hero .z-lede'), NodeFilter.SHOW_TEXT), sentences = [];
        while (texts.nextNode()) for (const sentence of texts.currentNode.data.matchAll(/[^\s.。][^.。]*[.。]?/g)) {
          const words = document.createRange();
          words.setStart(texts.currentNode, sentence.index);
          words.setEnd(texts.currentNode, sentence.index + sentence[0].length);
          sentences.push([sentence[0], [...new Set([...words.getClientRects()].map(box => Math.round(box.top)))], words.getBoundingClientRect().width]);
        }
        // A gutter that is kept without a bar in it does not count in clientWidth.
        return {sentences, bar: innerWidth - document.documentElement.getBoundingClientRect().width, column: document.querySelector('.z-hero .z-lede').getBoundingClientRect().width, photograph: document.querySelector('.z-hero .z-cover img').getBoundingClientRect().top};
      });
      const split = line.sentences.length > 1 ? line.sentences.filter(([, lines]) => lines.length > 1) : [];
      // From 900 to 959 px the column beside the photograph is narrower than any sentence.
      if (width !== 900 && split.length) fail('the opening line breaks between its sentences', `/${locale} @ ${width}: ${split.map(([words]) => words).join(' ')}`);
      const fills = Math.max(...line.sentences.map(([, , size]) => size)) / (line.column - Math.max(0, SCROLLBAR - line.bar));
      if (width >= 1000 && line.sentences.length > 1 && fills > 0.96) fail('the opening line has room to spare beside a scrollbar', `/${locale} @ ${width}: it fills ${(fills * 100).toFixed(1)}% of its line`);
      const above = line.photograph - line.sentences[0][1][0];
      if (width >= 900 && Math.abs(above) > 24) fail('the opening line stands level with the photograph', `/${locale} @ ${width}: ${Math.round(above)}px above its top`);
    }
    const plain = await page.evaluate(() => [...document.querySelectorAll('main :is(.z-tt, .z8 :is(h1, h2, h3)) a[href]')]
      .filter(link => !getComputedStyle(link).textDecorationLine.includes('underline')).map(link => link.textContent.trim().slice(0, 28)));
    if (plain.length) fail('a title that opens something is underlined', `/${locale}: ${plain.join(', ')}`);

    await page.setViewportSize({width: 1440, height: 900});
    await twoFrames(page);
    const voucher = await page.evaluate(async () => {
      const img = document.querySelector('.z-rcpt img');
      img.loading = 'eager';
      await img.decode();
      const box = img.getBoundingClientRect(), sheet = Object.assign(document.createElement('canvas'), {width: img.naturalWidth, height: img.naturalHeight});
      const pen = sheet.getContext('2d', {willReadFrequently: true}), cut = Math.round(box.height * img.naturalWidth / box.width);
      pen.drawImage(img, 0, 0);
      const inked = (from, to) => { for (let y = Math.max(0, from); y < Math.min(sheet.height, to); y += 1) if (pen.getImageData(0, y, sheet.width, 1).data.some((value, i) => i % 4 === 0 && value < 128)) return true; return false; };
      return {height: Math.round(img.closest('.z-vrow').getBoundingClientRect().height), cut, clean: !inked(cut - 6, cut + 6) && inked(cut - 40, cut - 6) && inked(cut + 6, sheet.height)};
    });
    if (voucher.height > 900) fail('the voucher takes one screen of the home page', `/${locale}: ${voucher.height}px`);
    if (!voucher.clean) fail('the home receipt is cut under CUT HERE', `/${locale}: cut at row ${voucher.cut}`);

    await page.goto(`${BASE}/${locale}poetry-voucher/`, {waitUntil: 'load'});
    await page.addStyleTag({content: '*{content-visibility:visible!important}'});
    await page.evaluate(() => document.fonts.ready);
    const screens = await page.evaluate(() => document.documentElement.scrollHeight / innerHeight);
    if (screens > VOUCHER_SCREENS(locale)) fail('the voucher project is read in eleven screens', `/${locale}poetry-voucher/: ${screens.toFixed(1)}`);
    for (const width of [1728, 1280, 1100, 900, 390, 320]) {
      await page.setViewportSize({width, height: 900});
      await twoFrames(page);
      const broken = await page.evaluate(() => [...document.querySelectorAll('.pv-price')].filter(price => {
        const words = document.createRange();
        words.selectNode(price.lastChild);
        return words.getClientRects().length > 1 || words.getBoundingClientRect().right > price.parentElement.getBoundingClientRect().right + 1;
      }).length);
      if (broken) fail('a price keeps to one line', `/${locale}poetry-voucher/ @ ${width}`);
    }
    await page.context().close();
  }));

  // The two lines of the opening are as far apart as their line height says. WebKit trims the first line
  // of a block in its own way, so it is asked as well.
  for (const engine of [chromium, webkit]) {
    const other = await engine.launch();
    await Promise.all(LOCALES.map(async locale => {
      const page = await (await other.newContext({viewport: {width: 1440, height: 900}, reducedMotion: 'reduce'})).newPage();
      await page.route(/workers\.dev/, route => route.abort());
      await page.goto(`${BASE}/${locale}`, {waitUntil: 'load'});
      for (const width of [1728, 1440, 1100, 1000, 900, 390, 320]) {
        await page.setViewportSize({width, height: 900});
        await settled(page);
        const [apart, height] = await page.evaluate(() => {
          const line = document.querySelector('.z-hero .z-lede'), texts = document.createTreeWalker(line, NodeFilter.SHOW_TEXT), tops = [];
          while (texts.nextNode()) {
            const words = document.createRange();
            words.selectNodeContents(texts.currentNode);
            for (const box of words.getClientRects()) if (box.width > 1 && !tops.some(top => Math.abs(top - box.top) < 2)) tops.push(box.top);
          }
          tops.sort((a, b) => a - b);
          return [tops.slice(1).map((top, i) => top - tops[i]), parseFloat(getComputedStyle(line).lineHeight)];
        });
        const wrong = apart.filter(gap => Math.abs(gap - height) > 1);
        if (wrong.length) fail('the lines of the opening keep their distance', `/${locale} @ ${width} in ${engine.name()}: ${wrong.map(gap => gap.toFixed(1)).join(', ')}px, set at ${height}`);
      }
    }));
    await other.close();
  }

  // Tables: whole on wide screens; on phones they scroll and show that they do.
  for (const locale of LOCALES) for (const slug of ['hogg-auteur', 'final-e-history']) {
    const path = `/${locale}writing/${slug}/`;
    const page = await (await browser.newContext({reducedMotion: 'reduce'})).newPage();
    await page.route(/workers\.dev/, route => route.abort());
    await page.goto(BASE + path, {waitUntil: 'load'});
    await page.evaluate(() => document.fonts.ready);
    for (const width of [1728, 1440, 1280, 1024, 768, 390, 360]) {
      await page.setViewportSize({width, height: 900});
      await twoFrames(page);
      const table = await page.evaluate(() => {
        const frame = document.querySelector('.essay-table-wrap'), edge = frame.getBoundingClientRect();
        const cells = [...frame.querySelectorAll('thead th')].map(cell => cell.getBoundingClientRect());
        return {over: frame.scrollWidth - frame.clientWidth, page: document.documentElement.scrollWidth - innerWidth,
          cut: cells.some(cell => cell.left < edge.right - 24 && cell.right > edge.right + 24)};
      });
      if (table.page > 1) fail('tables stay inside the page', `${path} @ ${width}: page overflows by ${table.page}px`);
      if (width >= 1024 && table.over > 1) fail('wide screens show the whole table', `${path} @ ${width}: ${table.over}px of the table is cut off`);
      if (width < 600 && table.over > 1 && !table.cut) fail('a scrolling table shows part of the next column', `${path} @ ${width}`);
    }
    await page.context().close();
  }

  // An essay's empty note leaves no gap under its byline; a note with words in it shows.
  for (const locale of LOCALES) {
    const path = `/${locale}writing/trainspotting/`;
    const page = await (await browser.newContext({reducedMotion: 'reduce'})).newPage();
    await page.route(/workers\.dev/, route => route.abort());
    await page.goto(BASE + path, {waitUntil: 'load'});
    await page.evaluate(() => document.fonts.ready);
    for (const width of [1440, 390]) {
      await page.setViewportSize({width, height: 900});
      await twoFrames(page);
      const note = await page.evaluate(() => {
        const slot = document.querySelector('[data-regional-trainspotting-note]'), intro = slot.closest('.essay-intro'), next = slot.nextSibling;
        const height = () => intro.getBoundingClientRect().height, before = height(), words = slot.textContent;
        slot.textContent = 'A sentence that arrives later.';
        const box = slot.getBoundingClientRect(), shown = getComputedStyle(slot).visibility === 'visible' && box.width > 100 && box.height > 10 && height() > before;
        slot.remove();
        const gap = before - height();
        slot.textContent = words;
        intro.insertBefore(slot, next);
        return {gap, shown};
      });
      if (Math.abs(note.gap) > 0.5) fail('an empty note leaves no gap', `${path} @ ${width}: ${note.gap.toFixed(1)}px`);
      if (!note.shown) fail('a note with words shows', `${path} @ ${width}`);
    }
    await page.context().close();
  }

  // The First Love abstract is one screen of text; it must not fetch a whole Chinese face.
  for (const locale of ['', 'de/', 'fr/', 'ru/']) {
    const page = await (await browser.newContext({viewport: {width: 390, height: 844}})).newPage();
    const bodies = [];
    page.on('response', response => bodies.push(response.body().then(body => [new URL(response.url()).pathname.split('/').pop() || 'index.html', /woff2|png|webp|jpe?g/.test(response.url()) ? body.length : gzipSync(body).length]).catch(() => ['', 0])));
    const path = `/${locale}writing/first-love/`;
    await page.goto(BASE + path, {waitUntil: 'load'});
    await page.evaluate(() => document.fonts.ready);
    const sizes = await Promise.all(bodies), kb = sizes.reduce((sum, [, bytes]) => sum + bytes, 0) / 1024;
    if (kb > FIRST_LOVE_KB) fail('the First Love abstract stays light', `${path}: ${Math.round(kb)} KB, largest ${sizes.sort((a, b) => b[1] - a[1]).slice(0, 2).map(([name, bytes]) => `${name} ${Math.round(bytes / 1024)} KB`).join(', ')}`);
    await page.context().close();
  }
  // A home page sets one poem and its own copy; the small home faces carry both. After a new opening
  // poem or new copy, tools/rebuild-fonts.py and tools/rebuild-chinese-fonts.py recount them.
  for (const locale of LOCALES) {
    const page = await (await browser.newContext({viewport: {width: 1280, height: 900}, reducedMotion: 'reduce'})).newPage();
    const fonts = new Map();
    await page.route(/workers\.dev/, route => route.abort());
    page.on('response', response => { const name = new URL(response.url()).pathname.split('/').pop(); if (/^(hanpu-c|shippori|noto).*woff2$/.test(name)) fonts.set(name, response.body().then(body => body.length / 1024)); });
    await page.goto(BASE + '/' + locale, {waitUntil: 'load'});
    await page.evaluate(async () => {
      for (let y = 0; y < document.body.scrollHeight; y += innerHeight) { scrollTo(0, y); await new Promise(done => requestAnimationFrame(done)); }
      await document.fonts.ready;
    });
    let kb = 0;
    for (const size of fonts.values()) kb += await size;
    const whole = ['hanpu-chinese.woff2', 'shippori-mincho-subset.woff2', 'noto-serif-sc-subset.woff2'].filter(name => fonts.has(name));
    if (whole.length || kb > HOME_FONT_KB(locale)) fail('the home page needs only the small Chinese faces', `/${locale}: ${Math.round(kb)} KB${whole.length ? `, with ${whole.join(' and ')}` : ''}; rebuild the font subsets`);
    await page.context().close();
  }
  // The navigation is one row before the type arrives as well as after.
  await Promise.all(LOCALES.map(async locale => {
    const page = await (await browser.newContext({viewport: {width: 1280, height: 800}, reducedMotion: 'reduce'})).newPage();
    await page.route(/\.(?:woff2|webp|jpe?g|png)(?:\?|$)|workers\.dev/, route => route.abort());
    for (const name of ['', 'poetry/feiwu-20261206/', 'writing/first-love/']) {
      await page.goto(`${BASE}/${locale}${name}`, {waitUntil: 'load'});
      for (const width of [1280, 1100, 1024, 930, 917, 900]) {
        await page.setViewportSize({width, height: 800});
        await twoFrames(page);
        const rows = await page.evaluate(() => new Set([...document.querySelectorAll('.z-nav > *')].map(item => Math.round(item.getBoundingClientRect().top))).size);
        if (rows !== 1) fail('the navigation is one row before its type arrives', `/${locale}${name} @ ${width}: ${rows} rows`);
      }
    }
    await page.context().close();
  }));
  // The list is type and needs none of the paper's faces; a product draws its paper in the small ones; and
  // nothing the reader sees moves while the catalogue and the type are on their way: in German, whose labels
  // are the longest, as in Chinese.
  const visits = [];
  for (const locale of ['en', 'de', 'ja', 'zh-Hant']) for (const width of [1440, 820, 390]) visits.push(['shop.html?', locale, width], ['edition.html?work=jia-yi-b3-text&', locale, width]);
  await Promise.all(Array.from({length: 4}, async () => {
    while (visits.length) {
      const [path, locale, width] = visits.shift();
      const page = await (await browser.newContext({viewport: {width, height: 844}, reducedMotion: 'reduce'})).newPage();
      const fonts = new Map(), where = `${path}lang=${locale} @ ${width}`;
      page.on('response', response => { const file = new URL(response.url()).pathname.split('/').pop(); if (/^(hanpu-c|shippori|noto|fusion).*woff2$/.test(file)) fonts.set(file, response.body().then(body => body.length / 1024)); });
      await page.route(/workers\.dev/, route => route.abort());
      await page.route(/editions\.json|woff2/, async route => { await sleep(/json/.test(route.request().url()) ? 900 : 400); await route.continue(); });
      await page.addInitScript(() => {
        window.shifted = 0;
        window.moved = [];
        const place = box => `${Math.round(box.width)}×${Math.round(box.height)} at ${Math.round(box.x)},${Math.round(box.y)}`;
        const called = node => { const part = node?.nodeType === 3 ? node.parentElement : node; return part ? `${part.localName}${part.className && '.' + part.className} “${part.textContent.trim().slice(0, 12)}”` : 'something gone'; };
        new PerformanceObserver(list => {
          for (const entry of list.getEntries()) if (!entry.hadRecentInput) {
            window.shifted += entry.value;
            for (const {node, previousRect, currentRect} of entry.sources) window.moved.push(`${called(node)} ${place(previousRect)} → ${place(currentRect)}, ${Math.round(entry.startTime)} ms`);
          }
        }).observe({type: 'layout-shift', buffered: true});
      });
      await page.goto(`${BASE}/poetry-voucher/${path}lang=${locale}`, {waitUntil: 'load'});
      const listed = path.startsWith('shop');
      await page.waitForFunction(([listed, locale]) => {
        if (listed) return window.poetryShop && document.querySelector('[data-price-list]')?.dataset.priceList === locale;
        const img = document.querySelector('#voucher-hero-image');
        return !img.hidden && img.src.startsWith('data:');
      }, [listed, locale]);
      await page.evaluate(() => document.fonts.ready);
      await sleep(listed ? 700 : 0);
      await twoFrames(page);
      const [shift, moved] = await page.evaluate(() => [window.shifted, window.moved]);
      let kb = 0;
      const whole = [...fonts.keys()].filter(name => listed ? /^fusion/.test(name) : /^fusion-pixel-12px-(latin|ja|zh-hans|zh-hk)\.woff2$/.test(name));
      for (const size of fonts.values()) kb += await size;
      if (whole.length || (locale === 'en' && kb > SHOP_FONT_KB)) fail('the shop loads only the faces it prints with', `${where}: ${Math.round(kb)} KB (${[...fonts.keys()].join(', ')})`);
      if (shift > SHOP_SHIFT) fail('the shop holds still while it loads', `${where}: layout shift ${shift.toFixed(3)}\n        ${moved.slice(0, 8).join('\n        ')}`);
      await page.context().close();
    }
  }));
} finally {
  await browser?.close();
  server.kill('SIGTERM');
}

if (failures.size) {
  for (const [rule, messages] of failures) {
    console.error(`✗ ${rule}: ${messages.length}`);
    for (const message of messages.slice(0, 12)) console.error(`    ${message}`);
    if (messages.length > 12) console.error(`    … and ${messages.length - 12} more`);
  }
  console.error(`layoutcheck: ok=0 code=3 reason=rules ${failures.size} fail`);
  process.exit(3);
}
console.log(`layoutcheck: ${measured} page widths without a collapsed column, photograph rows, the reading options on phones, the home page's opening line, first screen and receipt, essay tables, the First Love page weight, the home page fonts, the navigation without them and the shop passed; the navigation has at least ${tightest.spare}px to spare (${tightest.at})`);
