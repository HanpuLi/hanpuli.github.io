#!/usr/bin/env node
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {chromium} from '@playwright/test';
import {withFlat} from './flat-face.mjs';
import AxeBuilder from '@axe-core/playwright';
const copy=vm.runInNewContext(await readFile(new URL('../content/poetry-voucher-app/shop-copy.js',import.meta.url),'utf8')+';({SHOP_LANGS,SHOP_COPY})');
for(const [key,row] of Object.entries(copy.SHOP_COPY)){assert.equal(row.length,7,key);assert(row.every(value=>typeof value==='string'&&value.trim()),key);}
const html=await readFile(new URL('../templates/poetry-voucher-shop.html',import.meta.url),'utf8');
for(const match of html.matchAll(/data-shop(?:-placeholder)?="([^"]+)"/g))assert(copy.SHOP_COPY[match[1]],match[1]);
const catalogueSize=JSON.parse(await readFile(new URL('../content/poetry-voucher-app/editions.json',import.meta.url),'utf8')).works.length;
const base=process.env.SHOP_BASE||'http://127.0.0.1:19852';
const server=process.env.SHOP_BASE?null:spawn('python3',['-m','http.server','19852','--bind','127.0.0.1'],{stdio:'ignore'});
for(let i=0;i<50;i++){try{if((await fetch(base)).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
const READS={en:'/','zh-Hant':'/zh/','zh-Hans':'/zh-hans/',ja:'/ja/',de:'/de/',fr:'/fr/',ru:'/ru/'};
const browser=await chromium.launch(),errors=[];
try{
 for(const [index,lang] of copy.SHOP_LANGS.entries()){
  const context=await browser.newContext({viewport:{width:390,height:844},locale:lang==='zh-Hant'?'zh-TW':lang==='zh-Hans'?'zh-CN':lang});const page=await context.newPage();page.on('pageerror',e=>errors.push(lang+': '+e.message));
  const failures=[];page.on('requestfailed',req=>failures.push(req.url()+' '+req.failure()?.errorText));
  let loaded=false;
  for(let attempt=0;attempt<3;attempt++){
   const before=errors.length;failures.length=0;
   await page.goto(base+'/poetry-voucher/shop.html?lang='+lang);
   try{await page.waitForFunction(count=>window.poetryShop&&document.querySelectorAll('.shop-line').length===count,catalogueSize,{timeout:8000});loaded=true;break;}
   catch(error){
    if(!failures.some(value=>value.startsWith(base+'/')))throw error;
    console.warn(lang+': retrying after failed localhost resource ('+failures.slice(0,2).join(', ')+')');
    errors.splice(before);
    if(attempt===2)throw new Error(lang+' shop failed to load after 3 attempts: '+failures.join('; '));
   }
  }
  assert(loaded,'shop scripts loaded');
  const expected=await page.evaluate(()=>{const w=works[0];const simple=uiLocale==='zh-Hans'?w.translations['zh-Hans']:null;return {name:SITE_LABELS[uiLocale].names[w.id][1],body:w.translations?.[uiLocale]?.body||w.poem,original:{title:simple?.title||w.title,body:simple?.body||w.poem}};});
  // The dialogs open on their headings, which no ring is drawn round; the next stop is the button that closes them.
  const opened=async(id,where)=>{
   assert.deepEqual(await page.evaluate(()=>[document.activeElement.id,getComputedStyle(document.activeElement).outlineStyle]),[id,'none'],`${lang} ${where} opens on its heading`);
   await page.keyboard.press('Tab');assert(await page.evaluate(()=>document.activeElement.matches('dialog[open] .dialog-heading [data-close]')&&getComputedStyle(document.activeElement).outlineStyle!=='none'),`${lang} ${where}: Tab goes on to the button that closes it`);
  };
  await page.locator('.shop-line').first().click();await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);await page.locator('#voucher-hero-image').waitFor({state:'visible',timeout:30000});
  // The original can be read on the product page, and the poem in the reader's own language is one link away.
  await page.locator('[data-view="text"]').click();assert.equal(await page.locator('#reading-title').textContent(),expected.original.title);assert.equal(await page.locator('#reading-poem').textContent(),expected.original.body);
  const poemPage=await page.locator('#edition-read').getAttribute('href');assert.match(poemPage,new RegExp('^'+READS[lang]+'poetry/[a-z0-9-]+/'),lang+' reads the poem in its own language: '+poemPage);
  assert((await (await fetch(base+poemPage)).text()).includes(expected.body.split('\n')[0].replaceAll('&','&amp;').replaceAll("'",'&#x27;')),lang+': the linked page has the poem');
  await page.locator('#font').selectOption('site');await page.locator('#original-script').selectOption(lang==='zh-Hans'?'zh-Hans':'zh-Hant');
  if(['en','ja','de','fr','ru'].includes(lang))await page.locator(`#translation-options input[value="${lang}"]`).check();
  await page.locator('#save-line').click();await page.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});
  assert.equal(await page.locator('#bag-dialog #shop-status').textContent(),copy.SHOP_COPY.added[index]);await opened('bag-heading','bag');
  await page.locator('.bag-line input[type=number]').fill('2');await page.locator('.bag-line input[type=number]').press('Tab');
  await page.locator('#to-checkout').click();assert.equal(await page.locator('#shop-status').textContent(),'',lang+': what was said about the bag is not said again at the till');await opened('checkout-heading','till');assert((await page.locator('#checkout-summary').textContent()).includes(expected.name),lang+': the till calls it by its name in the list');assert.equal(await page.locator('#place-order').textContent(),copy.SHOP_COPY.place[index]);
  const a11y=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']).analyze();assert.deepEqual(a11y.violations.map(v=>({id:v.id,target:v.nodes.map(n=>n.target)})),[],lang+' checkout axe');
  await page.locator('#place-order').click();await page.waitForFunction(()=>window.poetryShop?.snapshot().orders.length===1,{},{timeout:30000});assert.equal(await page.locator('.order-record a').first().textContent(),copy.SHOP_COPY.orderPdf[index]);assert((await page.locator('.order-strip-proof figcaption').first().textContent()).includes(copy.SHOP_COPY.continuousEdition[index]));
  const snapshot=await page.evaluate(()=>poetryShop.snapshot().orders[0]),href=await page.locator('.order-record a').first().getAttribute('href');
  assert.equal(snapshot.lines[0].locale,lang==='zh-Hans'?'zh-Hans':'zh-Hant');assert.deepEqual(snapshot.lines[0].translations,['en','ja','de','fr','ru'].includes(lang)?[lang]:[]);assert.equal(snapshot.units,2);assert.equal(snapshot.lines[0].title,expected.original.title,lang+': the order keeps the full title for the paper');
  const downloading=page.waitForEvent('download');await page.locator('.order-record a').first().click();const download=await downloading;const pdf=(await readFile(await download.path())).toString('latin1');assert(pdf.startsWith('%PDF-1.4'));assert(Number(pdf.match(/\/Count (\d+)/)[1])>=3);
  const nextIndex=(index+1)%7,next=copy.SHOP_LANGS[nextIndex];await page.locator(`[data-locale="${next}"]`).click();assert.deepEqual(await page.evaluate(()=>poetryShop.snapshot().orders[0]),snapshot);assert.equal(await page.locator('.order-record a').first().getAttribute('href'),href);assert.equal(await page.locator('.order-record a').first().textContent(),copy.SHOP_COPY.orderPdf[nextIndex]);
  await page.locator(`[data-locale="${lang}"]`).click();
  assert(new URL(page.url()).pathname.endsWith('/order.html'));assert.equal(await page.locator('[data-price-list]').count(),0,'an order page carries no list');
  const orderAudit=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']).analyze();assert.deepEqual(orderAudit.violations.map(v=>({id:v.id,target:v.nodes.map(n=>n.target)})),[],lang+' order axe');
  assert((await page.locator('.order-text-copy').textContent()).includes(copy.SHOP_COPY.personalUse[index]),lang+' personal-use notice');
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),lang+' completed order overflow '+width);}
  await page.reload();await page.waitForFunction(()=>window.poetryShop?.snapshot().orders.length===1);assert.equal((await page.evaluate(()=>poetryShop.snapshot().orders[0])).ref,snapshot.ref);
  await page.locator('#keep-shopping').click();await page.waitForFunction(count=>window.poetryShop&&document.querySelectorAll('.shop-line').length===count,catalogueSize);
  assert.equal(await page.locator('#custom-work').count(),0);await page.locator('.shop-line').first().click();await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);assert(await page.locator('#poem').evaluate(n=>n.readOnly));assert.equal(await page.locator('#work option[value=custom]').count(),0);await page.locator('#edition-back').click();await page.waitForURL(/\/poetry-voucher\/shop\.html\?/);
  console.log(lang+': full reading, original script and translation selection, bag, checkout, real PDF download, order language switch and validation passed');await context.close();
 }
 // What a reader sees first is what stays: once a page shows itself, no word on it turns into another.
 // A Chinese page waits for its typeface where the system's own has no height when it is set upright.
 for(const lang of copy.SHOP_LANGS)for(const flat of lang.startsWith('zh')?[false,true]:[false])for(const path of ['shop.html?','edition.html?work=jia-yi-b3-text&','order.html?']){
  const page=await browser.newPage({viewport:{width:1440,height:900}}),where=`${lang} ${path}${flat?' in a face without height':''}`;
  if(flat)await page.addInitScript(...withFlat(':root{--han:"Hanpu Chinese Common","Hanpu Chinese","Hanpu CJK Gap",Flat!important}'));
  await page.addInitScript(()=>{
   window.wordsShown=()=>{
    const texts=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),shown=new Map();
    while(texts.nextNode()){const host=texts.currentNode.parentElement;if(texts.currentNode.data.trim()&&host.checkVisibility({visibilityProperty:true}))shown.set(host,host.textContent.replace(/\s+/g,' ').trim());}
    return shown;
   };
   new MutationObserver((_,observer)=>{const {uiLocale,hanWait}=document.documentElement.dataset;if(!uiLocale||hanWait!==undefined)return;observer.disconnect();window.shownFirst=wordsShown();}).observe(document,{subtree:true,attributes:true,attributeFilter:['data-ui-locale','data-han-wait']});
  });
  await page.route(/(gallery|shop)\.js/,async route=>{await new Promise(done=>setTimeout(done,150));await route.continue();});
  await page.goto(base+'/poetry-voucher/'+path+'lang='+lang);
  await page.waitForFunction(product=>window.poetryShop&&works.length&&!(product&&document.querySelector('.it-wait')),path.startsWith('edition'),{timeout:20000});
  const [first,changed]=await page.evaluate(()=>{const now=wordsShown();return [shownFirst.size,[...shownFirst].filter(([host,words])=>now.get(host)!==words).map(([host,words])=>words+' -> '+(now.get(host)??'nothing'))];});
  assert(first>20,`${where}: the page shows itself before the catalogue is there (${first})`);
  assert.deepEqual(changed,[],`${where}: words that changed under the reader`);
  await page.close();
 }
 const context=await browser.newContext({locale:'fr-FR'});const page=await context.newPage();await page.goto(base+'/poetry-voucher/shop.html');await page.waitForFunction(count=>window.poetryShop&&document.querySelectorAll('.shop-line').length===count,catalogueSize);assert.equal(await page.locator('html').getAttribute('data-ui-locale'),'fr');await context.close();
 assert.deepEqual(errors,[]);console.log('shoplocalecheck: all 7 complete purchase/download journeys, 14 checkout/order axe scans, 28 completed-order layouts, no word changing under the reader on 21 pages, and on six in a face without height, dictionary completeness and browser-language detection OK');
}finally{await browser.close();server?.kill('SIGTERM');}
