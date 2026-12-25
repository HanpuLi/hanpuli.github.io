#!/usr/bin/env node
// Render the paper-free vector master into browser, Apple and web-app icons.
// Full vector textures stay in docs/, which GitHub Pages excludes from the site.
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const root = new URL('../', import.meta.url);

// The drawing keeps the pigments it was made with. Here each is moved to the site's own ink or red,
// all by the same distance, so the differences between them, which are the brush, stay as they are.
const LIGHT = { paper: '#ecf0ef', dark: '#18201e', red: '#c0391f' };
const NIGHT = { paper: '#0d1210', dark: '#e4e9e6', red: '#ff5f3f' };
const rgb = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
const hex = (colour) => `#${colour.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('')}`;
const moved = (pigments, target) => {
  const mean = [0, 1, 2].map((i) => pigments.reduce((sum, pigment) => sum + rgb(pigment)[i], 0) / pigments.length);
  return (pigment) => hex(rgb(pigment).map((v, i) => v + rgb(target)[i] - mean[i]));
};
function repaint(source) {
  const [, head, style, body] = source.match(/^([\s\S]*?<style[^>]*>)([\s\S]*?)(<\/style>[\s\S]*)$/);
  const strokes = /<(?:path|stop|rect)\b[^>]*class="(?:tone|edge)-(dark|red)-\d+"[^>]*>/g;
  const paint = /((?:fill|stop-color)=")(#[0-9a-f]{6})/gi;
  const rules = /(\.tone-(dark|red)-\d+\{[a-z-]+:)(#[0-9a-f]{6})/gi;
  const day = { dark: [], red: [] }, night = { dark: [], red: [] };
  for (const [stroke, kind] of body.matchAll(strokes)) for (const [, , pigment] of stroke.matchAll(paint)) day[kind].push(pigment);
  for (const [, , kind, pigment] of style.matchAll(rules)) night[kind].push(pigment);
  const byDay = { dark: moved(day.dark, LIGHT.dark), red: moved(day.red, LIGHT.red) };
  const byNight = { dark: moved(night.dark, NIGHT.dark), red: moved(night.red, NIGHT.red) };
  return head + style.replace(rules, (_, rule, kind, pigment) => rule + byNight[kind](pigment))
    + body.replace(strokes, (stroke, kind) => stroke.replace(paint, (_, name, pigment) => name + byDay[kind](pigment)))
      .replace(/(<rect[^>]*fill=")#[0-9a-f]{6}("[^>]*source-underpaint)/i, `$1${LIGHT.dark}$2`);
}

const svg = repaint(await readFile(new URL('docs/site-icon/site-mark-web.svg', root), 'utf8'));
const image = `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`;
const browser = await chromium.launch({ headless: true });
try {
  const rendered = new Map();
  const render = async (size, file, scale = 1, colorScheme = 'light') => {
    const output = fileURLToPath(new URL(`assets/${file}`, root));
    const page = await browser.newPage({
      viewport: { width: size, height: size },
      deviceScaleFactor: 1,
      colorScheme,
    });
    const renderedSize = Math.round(size * scale);
    const inset = Math.round((size - renderedSize) / 2);
    const background = (colorScheme === 'dark' ? NIGHT : LIGHT).paper;
    await page.setContent(`<style>
      html, body { width: ${size}px; height: ${size}px; margin: 0; background: ${background}; }
      img { display: block; position: absolute; inset: ${inset}px; width: ${renderedSize}px; height: ${renderedSize}px; }
    </style><img src="${image}" alt="">`);
    await page.locator('img').evaluate((img) => img.decode());
    await page.screenshot({ path: output });
    await page.close();
    rendered.set(file, await readFile(output));
    console.log(output);
  };

  for (const [size, file] of [
    [16, 'site-icon-16.png'],
    [32, 'site-icon-32.png'],
    [48, 'site-icon-48.png'],
    [64, 'site-icon-64.png'],
    [180, 'apple-touch-icon.png'],
    [192, 'site-icon-192.png'],
    [512, 'site-icon-512.png'],
  ]) {
    await render(size, file);
  }
  for (const size of [32, 64]) {
    await render(size, `site-icon-${size}-dark.png`, 1, 'dark');
  }
  await render(512, 'site-icon-maskable-512.png', 0.7);

  // ICO supports PNG-compressed entries. Keep a root fallback for user agents
  // and crawlers that request /favicon.ico without consulting the document head.
  const icoEntries = [
    [16, rendered.get('site-icon-16.png')],
    [32, rendered.get('site-icon-32.png')],
    [48, rendered.get('site-icon-48.png')],
    [64, rendered.get('site-icon-64.png')],
  ];
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(icoEntries.length, 4);
  const directory = Buffer.alloc(16 * icoEntries.length);
  let offset = header.length + directory.length;
  icoEntries.forEach(([size, png], index) => {
    const start = index * 16;
    directory.writeUInt8(size, start);
    directory.writeUInt8(size, start + 1);
    directory.writeUInt8(0, start + 2);
    directory.writeUInt8(0, start + 3);
    directory.writeUInt16LE(1, start + 4);
    directory.writeUInt16LE(32, start + 6);
    directory.writeUInt32LE(png.length, start + 8);
    directory.writeUInt32LE(offset, start + 12);
    offset += png.length;
  });
  const favicon = fileURLToPath(new URL('favicon.ico', root));
  await writeFile(favicon, Buffer.concat([header, directory, ...icoEntries.map(([, png]) => png)]));
  console.log(favicon);
} finally {
  await browser.close();
}
