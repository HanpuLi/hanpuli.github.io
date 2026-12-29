#!/usr/bin/env node
// Renders the cards build_social_cards.py asks for: node render_social_cards.mjs <cards.html> <output folder>.
// Fonts and photographs are read from the repository; nothing is requested from anywhere else.
// The last line of stdout is JSON: what stands on each poem's card.
//
// 退出码(两字段约定):0 = 全部画好;1 = 意外错误;3 = 有字体没载入;4 = 两分钟内没画完。
// 失败时 stderr 打一行 render_social_cards: ok=0 code=<n> reason=<标识>。
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright';

const [source, folder] = process.argv.slice(2);
const root = fileURLToPath(new URL('..', import.meta.url)), BASE = 'http://cards.invalid';
const stop = (code, reason) => { if (code) console.error(`render_social_cards: ok=0 code=${code} reason=${reason}`); process.exit(code); };
setTimeout(() => stop(4, 'timeout'), 120_000).unref();
process.on('uncaughtException', error => { console.error(error); stop(1, 'unexpected'); });
const browser = await chromium.launch();
const page = await (await browser.newContext({viewport: {width: 640, height: 900}, deviceScaleFactor: 2, colorScheme: 'light'})).newPage();
await page.route('**/*', async route => {
  const {origin, pathname} = new URL(route.request().url());
  if (origin !== BASE) return route.abort();
  if (pathname === '/') return route.fulfill({contentType: 'text/html; charset=utf-8', body: await readFile(source, 'utf8')});
  return route.fulfill({path: root + pathname.slice(1)});
});
await page.goto(BASE, {waitUntil: 'load'});
await page.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(image => image.decode())); });
const missing = await page.evaluate(() => [...document.fonts].filter(face => face.status === 'error').map(face => face.family));
if (missing.length) stop(3, `fonts ${missing.join(' ')}`);
// Columns that would be cut by the edge are left out whole. A poem that loses any stops at the end of
// a stanza where that keeps at least half of what fits, and says 節選 under its label.  A line a little
// longer than the card is tall makes the small text smaller, to fit; a much longer one is left out with
// the columns after it, so no character is cut in half at the foot.
const poems = await page.evaluate(() => {
  const found = {};
  for (const poem of document.querySelectorAll('.v')) {
    const edge = poem.getBoundingClientRect().left + 6, lines = [...poem.querySelectorAll('.rest p')];
    const over = line => line.scrollHeight / poem.clientHeight, longest = Math.max(0, ...lines.map(over));
    if (longest > 1 && longest < 1.12) {
      const rest = poem.querySelector('.rest');
      rest.style.fontSize = `${parseFloat(getComputedStyle(rest).fontSize) / longest}px`;
    }
    const out = lines.findIndex(line => line.getBoundingClientRect().left < edge || over(line) > 1.01);
    let cut = 'partial' in poem.dataset;
    if (out >= 0) {
      const stanza = lines.slice(0, out + 1).findLastIndex(line => /gap|next/.test(line.className));
      lines.slice(stanza >= out / 2 ? stanza : out).forEach(line => line.remove());
      cut = true;
    }
    if (cut && poem.querySelector('.rest p:not(.zhu)')) poem.parentElement.querySelector('.tune').insertAdjacentHTML('beforeend', '<small>節選</small>');
    const letters = [...poem.querySelectorAll('.big, .rest p:not(.zhu)')].map(node => node.textContent).join('').replace(/\s/g, '');
    found[poem.parentElement.dataset.card] = {letters, cut, dropped: out >= 0 ? lines.length - poem.querySelectorAll('.rest p').length : 0};
  }
  return found;
});
for (const name of await page.evaluate(() => [...document.querySelectorAll('[data-card]')].map(node => node.dataset.card))) {
  await page.locator(`[data-card="${name}"]`).screenshot({path: `${folder}/${name.replaceAll('/', '__')}.png`});
}
await browser.close();
console.log(JSON.stringify(poems));
stop(0);
