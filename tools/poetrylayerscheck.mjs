#!/usr/bin/env node
// Reading layers (讀解層): the data still describes the original as published,
// every character carries its mark, each switch starts off, remembers itself,
// and the marks are really painted in Chromium and WebKit.
//
// 退出码(两字段约定):0 = 全部通过;1 = 意外错误(含断言失败的堆栈);
// 3 = 层数据与原文不符(SHA、逐字、覆盖);4 = 页面上的层行为不符(开关、计数、绘制)。
// 失败时 stderr 打一行 poetrylayerscheck: ok=0 code=<n> reason=<标识>。
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {readFile, readdir} from 'node:fs/promises';
import path from 'node:path';
import {chromium, webkit} from 'playwright';

const root = process.cwd();
const read = async file => JSON.parse(await readFile(path.join(root, 'content/poetry', file), 'utf8'));
const library = await read('library.json');
const simplified = (await read('simplified.json')).texts;
const notes = (await read('layer-notes.json')).layers;
const cipu = (await read('layer-cipu.json')).texts;
const rusheng = (await read('layer-rusheng.json')).texts;
const kanon = (await read('layer-kanon.json')).texts;
const interlinear = (await read('layer-interlinear.json')).layers;
const HAN = /[㐀-鿿\u{20000}-\u{3ffff}]/u;
const texts = new Map(library.texts.map(text => [text.id, text.editions.zh.body]));

function fail(code, reason, detail) {
  console.error(detail);
  console.error(`poetrylayerscheck: ok=0 code=${code} reason=${reason}`);
  process.exit(code);
}
const han = body => [...body].map((c, i) => [c, i]).filter(([c]) => HAN.test(c)).map(([, i]) => i);
const sameList = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

// ---- data against the original --------------------------------------------
function original(tid, entry, layer) {
  const body = texts.get(tid);
  if (body === undefined) fail(3, 'unknown_text', `${layer}: ${tid}`);
  const sha = createHash('sha256').update(body).digest('hex');
  if (entry.source_body_sha256 !== sha) fail(3, 'sha_mismatch', `${layer}: ${tid} ${entry.source_body_sha256} != ${sha}`);
  return body;
}
let dataMarks = 0;
for (const [tid, entry] of Object.entries(cipu)) {
  const body = original(tid, entry, 'cipu');
  if (!sameList(entry.marks.map(m => m.i), han(body))) fail(3, 'cipu_coverage', tid);
  for (const m of entry.marks) {
    if (body[m.i] !== m.char) fail(3, 'cipu_char', `${tid} ${JSON.stringify(m)}`);
    if (m.mark === '?' && !m.note) fail(3, 'cipu_unread_without_note', `${tid} ${m.i}`);
  }
  if (!entry.djvu_pages?.length || !entry.juan || !entry.wikisource_url) fail(3, 'cipu_citation', tid);
  dataMarks += entry.marks.length;
}
for (const [tid, entry] of Object.entries(rusheng)) {
  const body = original(tid, entry, 'rusheng');
  const hans = simplified[tid]?.body;
  if (!hans || hans.length !== body.length) fail(3, 'rusheng_alignment', tid);
  for (const item of [...entry.rusheng, ...entry.pinyin]) {
    if (hans[item.i] !== item.char) fail(3, 'rusheng_char', `${tid} ${JSON.stringify(item)}`);
  }
  for (const item of entry.rusheng) {
    if (body[item.i] !== item.trad || !(item.guangyun || item.basis)) fail(3, 'rusheng_basis', `${tid} ${item.i}`);
  }
  if (entry.pinyin.some(p => !p.pinyin || !p.source)) fail(3, 'pinyin_source', tid);
}
const KATAKANA = /^[\u30a1-\u30fa\u30fc]+$/u;
for (const [tid, entry] of Object.entries(kanon)) {
  const body = original(tid, entry, 'kanon');
  const covered = [...entry.marks, ...entry.blank].map(m => m.i).sort((a, b) => a - b);
  if (!sameList(covered, han(body))) fail(3, 'kanon_coverage', tid);
  for (const m of entry.marks) {
    if (body[m.i] !== m.char || !KATAKANA.test(m.kan + m.go)) fail(3, 'kanon_char', `${tid} ${JSON.stringify(m)}`);
    if (!m.iiif_crop_url?.startsWith('https://dl.ndl.go.jp/')) fail(3, 'kanon_evidence', `${tid} ${m.i}`);
  }
  for (const b of [...entry.blank, ...entry.partial]) if (body[b.i] !== b.char) fail(3, 'kanon_gap', `${tid} ${b.i}`);
}
for (const [lang, layer] of Object.entries(interlinear)) {
  for (const [tid, entry] of Object.entries(layer.texts)) {
    const body = original(tid, entry, `interlinear ${lang}`);
    const seen = entry.segments.flatMap(segment => {
      if (body.slice(segment.start, segment.start + segment.src.length) !== segment.src) {
        fail(3, 'segment_text', `${lang} ${tid} ${segment.src}`);
      }
      return segment.tokens.map(token => token.i);
    }).sort((a, b) => a - b);
    if (!sameList(seen, han(body))) fail(3, 'interlinear_coverage', `${lang} ${tid}`);
  }
}

// ---- pages -----------------------------------------------------------------
const mime = {'.html':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript',
  '.woff2':'font/woff2', '.json':'application/json', '.png':'image/png', '.webp':'image/webp', '.svg':'image/svg+xml'};
const server = createServer(async (req, res) => {
  try {
    let pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (pathname.endsWith('/')) pathname += 'index.html';
    const file = path.resolve(root, '.' + pathname);
    if (!file.startsWith(root + path.sep)) throw Error('outside repository');
    const data = await readFile(file);
    res.writeHead(200, {'Content-Type':mime[path.extname(file)] || 'application/octet-stream'});
    res.end(data);
  } catch { res.writeHead(404); res.end('Not found'); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const prefix = {zh:'/zh', 'zh-hans':'/zh-hans', ja:'/ja', en:'', de:'/de', fr:'/fr', ru:'/ru'};
const BLOCK = {construe:'en', interlinear:'de', juxtalineaire:'fr', podstrochnik:'ru'};
// Every generated poetry page that offers a layer is checked for counts and
// text; the full behaviour (no-JS, both layouts, painting, memory) runs on the
// 《飛烏》 page and on one other page per layer.
const FULL = '/poetry/feiwu-20261206/';
// summer-2017 keeps its author-approved mirrored page, which carries no layers.
const UNRENDERED = new Set(['summer-2017-revised-20261008']);
const pagesFor = {};
for (const [id, note] of Object.entries(notes)) {
  const dir = path.join(root, prefix[note.locale].slice(1), 'poetry');
  const routes = [];
  for (const name of (await readdir(dir, {withFileTypes:true})).filter(d => d.isDirectory()).map(d => d.name).sort()) {
    const html = await readFile(path.join(dir, name, 'index.html'), 'utf8').catch(() => '');
    if (!html.includes(`data-poetry-layer-toggle="${id}"`)) continue;
    const tids = [...html.matchAll(/data-poetry-text="([^"]+)"/g)].map(m => m[1]);
    routes.push({route:`/poetry/${name}/`, tids});
  }
  const data = id === 'cipu' ? cipu : id === 'rusheng' ? rusheng : id === 'kanon' ? kanon : interlinear[BLOCK[id]].texts;
  const shown = new Set(routes.flatMap(r => r.tids));
  const missing = Object.keys(data).filter(t => !shown.has(t) && !UNRENDERED.has(t));
  if (missing.length) fail(4, 'layer_without_page', `${id}: ${missing.join(' ')}`);
  const other = routes.find(r => r.route !== FULL && !r.route.includes('feiwu'));
  pagesFor[id] = routes.map(r => ({...r, full:r.route === FULL || r === other}));
}

async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
}
// Ink in the padding strip where a mark is drawn (the glyph never reaches it).
async function inked(page, selector, limit = 12, whole = false) {
  const boxes = await page.evaluate(([selector, limit, whole]) => [...document.querySelectorAll(selector)].slice(0, limit).map(el => {
    el.scrollIntoView({block:'center'});
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (whole) return {x:r.left, y:r.top + scrollY, width:r.width, height:r.height};
    const vertical = document.documentElement.dataset.poetryLayout === 'vertical' && el.closest('.poetry-stanza');
    const pb = parseFloat(s.paddingBottom), pr = parseFloat(s.paddingRight);
    return vertical ? {x:r.right - pr, y:r.top + scrollY, width:pr, height:r.height}
      : {x:r.left, y:r.bottom - pb + scrollY, width:r.width, height:pb};
  }), [selector, limit, whole]);
  let painted = 0;
  for (const clip of boxes) {
    if (clip.width < 1 || clip.height < 1) continue;
    const png = await page.screenshot({clip, fullPage:true});
    const ink = await page.evaluate(async src => {
      const image = new Image(); image.src = src; await image.decode();
      const canvas = Object.assign(document.createElement('canvas'), {width:image.width, height:image.height});
      const g = canvas.getContext('2d'); g.drawImage(image, 0, 0);
      const d = g.getImageData(0, 0, image.width, image.height).data;
      const paper = [d[0], d[1], d[2]]; let n = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (Math.abs(d[i] - paper[0]) + Math.abs(d[i + 1] - paper[1]) + Math.abs(d[i + 2] - paper[2]) > 90) n++;
      }
      return n;
    }, 'data:image/png;base64,' + png.toString('base64'));
    if (ink > 0) painted++;
  }
  return [painted, boxes.length];
}

let failures = [];
const check = (ok, message) => { if (!ok) failures.push(message); };
const engines = process.env.POETRY_LAYERS_ENGINE ? [process.env.POETRY_LAYERS_ENGINE] : ['chromium', 'webkit'];
for (const engineName of engines) {
  const browser = await (engineName === 'webkit' ? webkit : chromium).launch();
  for (const [id, note] of Object.entries(notes)) for (const {route, full} of pagesFor[id]) {
    const url = base + prefix[note.locale] + route;
    const label = `${engineName} ${id} ${route}`;
    // Without JavaScript nothing of the layer is shown.
    if (full) {
    const bare = await browser.newContext({javaScriptEnabled:false, viewport:{width:1280, height:900}});
    const barePage = await bare.newPage();
    await barePage.goto(url);
    check(await barePage.locator(`[data-poetry-layer-toggle="${id}"]`).isVisible() === false, `${label}: switch visible without JS`);
    check(await barePage.locator(`[data-poetry-layer-block="${id}"]:visible, [data-poetry-layer-note="${id}"]:visible`).count() === 0,
      `${label}: layer content visible without JS`);
    await bare.close();
    }

    for (const layout of id in BLOCK || !full ? ['vertical'] : ['vertical', 'horizontal']) {
      const context = await browser.newContext({viewport:{width:1280, height:900}});
      const page = await context.newPage();
      const errors = []; page.on('pageerror', e => errors.push(String(e)));
      await page.goto(url + (layout === 'horizontal' ? '?layout=horizontal' : ''));
      await settle(page);
      const toggle = page.locator(`[data-poetry-layer-toggle="${id}"]`);
      check(await toggle.getAttribute('aria-pressed') === 'false', `${label}: switch not off by default`);
      check(await page.locator('.poetry-cipu, .poetry-rusheng, .poetry-pinyin, .poetry-kanon-kan, .poetry-kanon-go').count() === 0,
        `${label}: marks drawn while off`);
      await toggle.click();
      await settle(page);
      check(await toggle.getAttribute('aria-pressed') === 'true', `${label}: switch does not turn on`);
      check(await page.locator(`[data-poetry-layer-note="${id}"]`).isVisible(), `${label}: note hidden when on`);
      const tids = await page.$$eval('article[data-poetry-text]', list => list.map(a => a.dataset.poetryText));
      if (id === 'cipu') {
        for (const tid of tids.filter(t => cipu[t])) {
          const a = `article[data-poetry-text="${tid}"] .poem-version.source`;
          check(await page.locator(`${a} .poetry-cipu`).count() === cipu[tid].marks.length, `${label} ${layout}: ${tid} circle count`);
          check(await page.locator(`${a} .poetry-cipu-after`).count() === cipu[tid].marks.filter(m => m.after).length,
            `${label} ${layout}: ${tid} 句讀韻叶 count`);
          const kinds = await page.$$eval(`${a} .poetry-cipu`, list => list.map(el => el.dataset.cipu).join(','));
          check(kinds === cipu[tid].marks.map(m => m.mark).join(','), `${label} ${layout}: ${tid} circle kinds`);
          check(await page.locator(`[data-poetry-layer-source="cipu"]`).first().isVisible(), `${label}: citation hidden`);
          const text = await page.$eval(`${a} .body`, el => el.textContent);
          const chars = [...text].filter(c => HAN.test(c)).join('');
          check(chars === [...texts.get(tid)].filter(c => HAN.test(c)).join(''), `${label} ${layout}: ${tid} text altered`);
        }
        const [painted, total] = full ? await inked(page, '.poem-version.source .poetry-cipu') : [1, 1];
        check(total > 0 && painted === total, `${label} ${layout}: ${painted}/${total} circles painted`);
      } else if (id === 'rusheng') {
        for (const tid of tids.filter(t => rusheng[t])) {
          const a = `article[data-poetry-text="${tid}"] .poem-version.source`;
          check(await page.locator(`${a} .poetry-rusheng`).count() === rusheng[tid].rusheng.length, `${label} ${layout}: ${tid} 入聲 count`);
          check(await page.locator(`${a} ruby.poetry-pinyin`).count() === rusheng[tid].pinyin.length, `${label} ${layout}: ${tid} pinyin count`);
          const rt = await page.$$eval(`${a} ruby.poetry-pinyin rt`, list => list.map(el => el.textContent).join(','));
          check(rt === rusheng[tid].pinyin.map(p => p.pinyin).join(','), `${label} ${layout}: ${tid} pinyin readings`);
          const chars = await page.$eval(`${a} .body`, el => {
            const copy = el.cloneNode(true); copy.querySelectorAll('rt').forEach(rt => rt.remove()); return copy.textContent;
          });
          check([...chars].filter(c => HAN.test(c)).join('') === [...simplified[tid].body].filter(c => HAN.test(c)).join(''),
            `${label} ${layout}: ${tid} text altered`);
        }
        const [painted, total] = full ? await inked(page, '.poem-version.source .poetry-rusheng') : [1, 1];
        check(total > 0 && painted === total, `${label} ${layout}: ${painted}/${total} rings painted`);
      } else if (id === 'kanon') {
        if (layout === 'vertical') {
          check(await page.evaluate(() => document.documentElement.dataset.poetryKuntenMarks) !== 'on',
            `${label}: kunten still on with 漢音・呉音`);
        }
        for (const tid of tids.filter(t => kanon[t])) {
          const a = `article[data-poetry-text="${tid}"] .poem-version.source`;
          const marks = kanon[tid].marks;
          const kan = await page.$$eval(`${a} ruby.poetry-kanon-kan > rt`, list => list.map(rt => rt.textContent));
          const go = await page.$$eval(`${a} ruby.poetry-kanon-go > rt`, list => list.map(rt => rt.textContent));
          check(kan.join(',') === marks.filter(m => m.kan).map(m => m.kan).join(','), `${label} ${layout}: ${tid} 漢音`);
          check(go.join(',') === marks.filter(m => m.go && !m.common).map(m => m.go).join(','), `${label} ${layout}: ${tid} 呉音`);
          check(await page.locator(`${a} rt.poetry-kanon-common`).count() === marks.filter(m => m.common).length,
            `${label} ${layout}: ${tid} 漢呉共通 marks`);
          const chars = await page.$eval(`${a} .body`, el => {
            const copy = el.cloneNode(true); copy.querySelectorAll('rt').forEach(rt => rt.remove()); return copy.textContent;
          });
          check([...chars].filter(c => HAN.test(c)).join('') === [...texts.get(tid)].filter(c => HAN.test(c)).join(''),
            `${label} ${layout}: ${tid} text altered`);
          // 漢音 on the right (above) and 呉音 on the left (below) of their character, with ink.
          const sides = await page.$$eval(`${a} ruby.poetry-kanon-kan`, (list, vertical) => list.slice(0, 24).map(ruby => {
            const base = document.createRange();
            const walker = document.createTreeWalker(ruby, NodeFilter.SHOW_TEXT,
              {acceptNode:n => n.parentElement.closest('rt') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
            const text = walker.nextNode();
            base.selectNodeContents(text);
            const c = base.getBoundingClientRect(), k = ruby.querySelector(':scope > rt').getBoundingClientRect();
            const g = ruby.querySelector('ruby.poetry-kanon-go > rt')?.getBoundingClientRect();
            // Centres: the text range's box includes the line's half-leading.
            const mid = box => vertical ? (box.left + box.right) / 2 : -(box.top + box.bottom) / 2;
            const kanOk = mid(k) > mid(c) + 2;
            const goOk = !g || mid(g) < mid(c) - 2;
            return kanOk && goOk && k.width > 0 && k.height > 0;
          }), layout === 'vertical');
          check(sides.length > 0 && sides.every(Boolean), `${label} ${layout}: ${tid} readings on the wrong side`);
        }
        const [painted, total] = full ? await inked(page, '.poem-version.source ruby.poetry-kanon-kan > rt', 12, true) : [1, 1];
        check(total > 0 && painted === total, `${label} ${layout}: ${painted}/${total} readings painted`);
      } else {
        const lang = BLOCK[id];
        for (const tid of tids.filter(t => interlinear[lang].texts[t])) {
          const block = page.locator(`article[data-poetry-text="${tid}"] [data-poetry-layer-block="${id}"]`);
          check(await block.isVisible(), `${label}: ${tid} block hidden when on`);
          const box = await block.boundingBox();
          check(box && box.height > 100, `${label}: ${tid} block has no height`);
          check(await block.evaluate(el => getComputedStyle(el).writingMode) === 'horizontal-tb', `${label}: ${tid} block not horizontal`);
          const segments = interlinear[lang].texts[tid].segments.length;
          check(await block.locator('.poetry-il-seg').count() === segments, `${label}: ${tid} segment count`);
        }
      }
      // Remembered across a reload, then off again.
      if (full) { await page.reload(); await settle(page); }
      check(await toggle.getAttribute('aria-pressed') === 'true', `${label} ${layout}: switch not remembered`);
      await toggle.click(); await settle(page);
      check(await toggle.getAttribute('aria-pressed') === 'false', `${label} ${layout}: switch does not turn off`);
      check(await page.locator('.poem-version.source :is(.poetry-cipu, .poetry-rusheng, .poetry-kanon-kan, .poetry-kanon-go)').count() === 0
        && await page.locator(`[data-poetry-layer-block="${id}"]:visible`).count() === 0, `${label} ${layout}: layer remains after off`);
      check(errors.length === 0, `${label} ${layout}: page errors ${errors.join(' | ')}`);
      await context.close();
    }
  }
  // 漢音・呉音 and kunten exclude each other, in both directions.
  {
    const context = await browser.newContext({viewport:{width:1280, height:900}});
    const page = await context.newPage();
    await page.goto(base + '/ja' + FULL + '?layout=vertical&kunten=on');
    await settle(page);
    const kanonToggle = page.locator('[data-poetry-layer-toggle="kanon"]');
    const kunten = page.locator('[data-poetry-layout="vertical"][data-poetry-kunten-choice="on"]');
    check(await kunten.getAttribute('aria-pressed') === 'true', `${engineName} kanon: kunten not on at start`);
    await kanonToggle.click(); await settle(page);
    check(await kunten.getAttribute('aria-pressed') === 'false', `${engineName} kanon: kunten stays on with 漢音・呉音`);
    check(await page.locator('ruby.poetry-kanon-kan').count() > 0, `${engineName} kanon: no readings after leaving kunten`);
    await kunten.click(); await settle(page);
    check(await kanonToggle.getAttribute('aria-pressed') === 'false', `${engineName} kanon: stays on after choosing kunten`);
    check(await page.locator('ruby.poetry-kanon-kan').count() === 0, `${engineName} kanon: readings remain under kunten`);
    await context.close();
  }
  await browser.close();
}
server.close();
failures = failures.filter(Boolean);
if (failures.length) fail(4, 'page_behaviour', failures.join('\n'));
console.log(`Reading layers OK on ${Object.values(pagesFor).reduce((n, p) => n + p.length, 0)} layer pages: ${dataMarks} 標律 marks, ${Object.keys(rusheng).length} 入聲 texts, ` +
  `${Object.values(kanon).reduce((n, t) => n + t.marks.length, 0)} 漢音・呉音 readings, ` +
  `${Object.keys(interlinear).length} interlinear layers; ${engines.join(' + ')}.`);
